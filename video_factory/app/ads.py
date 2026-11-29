"""Boosting a video's Facebook post with Facebook Ads - real money, so everything here is capped.

A boost = one campaign (engagement on the post) with one ad set and one ad, for a fixed total budget over a
fixed number of days. Rules the code enforces, whatever asks for a boost (the owner's button or the
automatic mode):
  - one boost per video;
  - the budgets committed in a calendar month never exceed the channel's monthly cap (0 = no boosting at all);
  - the daily amount is never below what the ad account allows, and the run always has an end date;
  - unless the channel's "run for real" switch is on, the campaign is created PAUSED: it spends nothing
    until the owner turns it on in Ads Manager;
  - if any step fails, the campaign already created is deleted, so nothing half-made is left spending.

Automatic mode (per channel): a video whose Facebook views reach the owner's threshold within the first
hours after posting is boosted by itself, under the same caps.

Every boost is recorded in data/ads.json with what it has spent so far.
"""
from __future__ import annotations

import json
import threading
import time

from . import config, db
from .pipeline import facebook
from .pipeline.facebook import FacebookError, call

_lock = threading.Lock()
# currencies whose amounts the Marketing API takes as written (no cents); every other one is in hundredths
ZERO_DECIMAL = {"VND", "JPY", "KRW", "IDR", "CLP", "COP", "CRC", "HUF", "ISK", "PYG", "TWD"}


class AdsError(RuntimeError):
    pass


def _file():
    return config.DATA / "ads.json"


def all_boosts() -> list[dict]:
    try:
        return json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(rows: list[dict]) -> None:
    tmp = _file().with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(_file())


def of_video(vid: int) -> dict | None:
    return next((b for b in all_boosts() if b["vid"] == vid and b.get("status") != "failed"), None)


def month_committed(cid: int) -> float:
    """Budget committed by this channel's boosts created in the current calendar month."""
    month = time.strftime("%Y-%m")
    return sum(float(b["budget"]) for b in all_boosts() if b["cid"] == cid and b.get("status") != "failed" and time.strftime("%Y-%m", time.localtime(b["created"])) == month)


def _account(cfg: dict) -> str:
    raw = str(cfg.get("fb_ad_account") or "").strip().replace("act_", "")
    if not raw.isdigit():
        raise AdsError("Chưa nhập mã tài khoản quảng cáo (dãy số, xem trong Trình quản lý quảng cáo) ở Thiết lập kênh.")
    return "act_" + raw


def _token(cid: int) -> str:
    p = facebook.page(cid) or {}
    if not p.get("user_token") or float(p.get("user_expires") or 0) < time.time():
        raise AdsError("Quyền chạy quảng cáo đã hết hạn hoặc chưa có: kết nối lại Trang Facebook bằng cách đăng nhập (không phải dán token của Trang).")
    return p["user_token"]


def account_info(cid: int) -> dict:
    """{"currency", "status_ok", "min_daily", "spent"} of the channel's ad account, in the currency's own units."""
    ch = db.get_channel(cid)
    got = call("GET", _account(ch["config"]), {"fields": "name,currency,account_status,min_daily_budget,amount_spent"}, _token(cid))
    cur = got.get("currency") or "USD"
    off = 1 if cur in ZERO_DECIMAL else 100
    return {"name": got.get("name", ""), "currency": cur, "offset": off, "status_ok": int(got.get("account_status") or 0) == 1,
            "min_daily": float(got.get("min_daily_budget") or 0) / off, "spent": float(got.get("amount_spent") or 0) / off}


def plan(cid: int, budget: float, days: int) -> dict:
    """Check a boost against every rule without creating anything. Raises AdsError with the reason."""
    ch = db.get_channel(cid)
    cfg = ch["config"]
    cap = float(cfg.get("boost_monthly_cap") or 0)
    if cap <= 0:
        raise AdsError("Kênh chưa đặt trần ngân sách quảng cáo mỗi tháng (Thiết lập kênh). Trần bằng 0 nghĩa là không chạy quảng cáo.")
    if budget <= 0:
        raise AdsError("Ngân sách phải lớn hơn 0.")
    days = int(days)
    if not 2 <= days <= 30:
        raise AdsError("Số ngày chạy phải từ 2 đến 30.")
    used = month_committed(cid)
    if used + budget > cap + 1e-6:
        raise AdsError(f"Vượt trần tháng: đã dành {used:,.0f}, thêm {budget:,.0f} sẽ quá trần {cap:,.0f}.")
    acc = account_info(cid)
    if not acc["status_ok"]:
        raise AdsError("Tài khoản quảng cáo không ở trạng thái hoạt động (kiểm tra thanh toán trong Trình quản lý quảng cáo).")
    daily = budget / days
    if acc["min_daily"] and daily < acc["min_daily"]:
        raise AdsError(f"Mỗi ngày {daily:,.0f} {acc['currency']} thấp hơn mức tối thiểu của tài khoản ({acc['min_daily']:,.0f} {acc['currency']}/ngày): tăng ngân sách hoặc giảm số ngày.")
    return {"daily": daily, "currency": acc["currency"], "offset": acc["offset"], "used": used, "cap": cap, "account": acc["name"]}


def boost(vid: int, budget: float, days: int, auto: bool = False, log=print) -> dict:
    """Create the campaign for a video's Facebook post. Returns the boost record."""
    with _lock:
        v = db.get_video(vid)
        ch = db.get_channel(v["channel_id"]) if v else None
        if not v or not ch:
            raise AdsError("Không có video này.")
        fb = v["meta"].get("fb") or {}
        if not fb.get("video_id"):
            raise AdsError("Video này chưa được đăng lên Trang Facebook.")
        if of_video(vid):
            raise AdsError("Video này đã được boost rồi (mỗi video chỉ một lần).")
        cid, cfg = ch["id"], ch["config"]
        p = plan(cid, float(budget), int(days))
        if not fb.get("post_id"):
            fb = {**fb, **facebook.locate(cid, fb["video_id"])}
            db.update_video(vid, meta={**db.get_video(vid)["meta"], "fb": fb})
        if not fb.get("post_id"):
            raise AdsError("Chưa xác định được bài đăng của video trên Trang (Facebook có thể đang xử lý video). Thử lại sau ít phút.")
        token, account = _token(cid), _account(cfg)
        live = bool(cfg.get("boost_live"))
        status = "ACTIVE" if live else "PAUSED"
        name = f"VF boost #{vid} - {v['title'][:60]}"
        countries = [c.strip().upper() for c in str(cfg.get("boost_countries") or "VN").replace(";", ",").split(",") if len(c.strip()) == 2] or ["VN"]
        start, end = int(time.time()) + 120, int(time.time()) + 120 + int(days) * 86400
        camp = call("POST", f"{account}/campaigns", {"name": name, "objective": "OUTCOME_ENGAGEMENT", "status": status, "special_ad_categories": [], "is_adset_budget_sharing_enabled": False}, token)["id"]
        try:
            adset = call("POST", f"{account}/adsets", {
                "name": name, "campaign_id": camp, "daily_budget": int(round(p["daily"] * p["offset"])), "billing_event": "IMPRESSIONS",
                "optimization_goal": "POST_ENGAGEMENT", "destination_type": "ON_POST", "bid_strategy": "LOWEST_COST_WITHOUT_CAP",
                "targeting": {"geo_locations": {"countries": countries}, "age_min": max(18, int(cfg.get("boost_age_min") or 18)), "age_max": min(65, int(cfg.get("boost_age_max") or 65)),
                              "targeting_automation": {"advantage_audience": 0}},
                "start_time": start, "end_time": end, "status": status,
            }, token)["id"]
            creative = call("POST", f"{account}/adcreatives", {"name": name, "object_story_id": fb["post_id"]}, token)["id"]
            ad = call("POST", f"{account}/ads", {"name": name, "adset_id": adset, "creative": {"creative_id": creative}, "status": status}, token)["id"]
        except Exception:
            try:  # nothing half-made may stay behind
                call("DELETE", camp, {}, token)
            except FacebookError:
                pass
            raise
        row = {"vid": vid, "cid": cid, "campaign_id": camp, "adset_id": adset, "ad_id": ad, "budget": float(budget), "days": int(days), "currency": p["currency"],
               "created": time.time(), "ends": end, "status": "active" if live else "paused", "live": live, "auto": auto, "spend": 0.0, "results": {}, "checked": 0}
        _save(all_boosts() + [row])
    msg = f"Đã tạo quảng cáo boost: {budget:,.0f} {p['currency']} trong {days} ngày" + ("" if live else " — ĐANG TẠM DỪNG, chưa tiêu tiền; bật trong Trình quản lý quảng cáo (hoặc bật \"chạy thật\" ở Thiết lập kênh cho các lần sau)") + "."
    log(msg)
    db.notify(vid, "done", f"{'Tự boost' if auto else 'Boost'}: {v['title']} — {budget:,.0f} {p['currency']}/{days} ngày" + ("" if live else " (đang tạm dừng)"))
    return row


def stop(vid: int) -> dict:
    """Pause the video's campaign: it stops spending at once."""
    with _lock:
        rows = all_boosts()
        row = next((b for b in rows if b["vid"] == vid and b.get("status") != "failed"), None)
        if not row:
            raise AdsError("Video này chưa có quảng cáo boost.")
        call("POST", row["campaign_id"], {"status": "PAUSED"}, _token(row["cid"]))
        row["status"] = "stopped"
        _save(rows)
    return row


def refresh(row: dict) -> None:
    """Read what a boost has spent and brought (in place)."""
    got = call("GET", f"{row['campaign_id']}/insights", {"fields": "spend,impressions,reach,inline_post_engagement,actions", "date_preset": "maximum"}, _token(row["cid"]))
    data = (got.get("data") or [{}])[0]
    row["spend"] = float(data.get("spend") or 0)
    views = next((float(a.get("value") or 0) for a in data.get("actions") or [] if a.get("action_type") == "video_view"), 0)
    row["results"] = {"impressions": int(float(data.get("impressions") or 0)), "reach": int(float(data.get("reach") or 0)), "engagement": int(float(data.get("inline_post_engagement") or 0)), "views": int(views)}
    row["checked"] = time.time()
    if row["status"] == "active" and time.time() > row["ends"]:
        row["status"] = "ended"


def view(vid: int) -> dict | None:
    return of_video(vid)


def _auto_candidates(ch: dict) -> list[dict]:
    cfg = ch["config"]
    hours = float(cfg.get("boost_window_hours") or 48)
    need = int(cfg.get("boost_min_views") or 0)
    out = []
    for v in db.list_videos(ch["id"]):
        fb = v["meta"].get("fb") or {}
        if v["status"] != "published" or not fb.get("video_id") or of_video(v["id"]):
            continue
        age = time.time() - float(fb.get("at") or 0)
        views = int((fb.get("stats") or {}).get("views") or 0)
        if age <= hours * 3600 and need > 0 and views >= need:
            out.append(v)
    return out


_told: dict[int, float] = {}  # video id -> when its "could not boost" reason was last written to the log


def tick() -> None:
    """One round: refresh what running boosts have spent, then boost the videos that earned it."""
    from . import cloud

    if cloud.gate():  # not a working worker right now: spend nothing, start nothing
        return
    rows = all_boosts()
    changed = False
    for row in rows:
        if row.get("status") in ("active", "paused") and time.time() - float(row.get("checked") or 0) > 3 * 3600:
            try:
                refresh(row)
                changed = True
            except (FacebookError, AdsError):
                pass
    if changed:
        with _lock:
            fresh = {b["campaign_id"]: b for b in rows}
            _save([fresh.get(b["campaign_id"], b) for b in all_boosts()])
    for ch in db.list_channels():
        cfg = ch["config"]
        if cfg.get("handed_over"):
            continue  # another machine runs this channel now
        if (cfg.get("fb_boost") or "off") != "auto" or not facebook.info(ch["id"])["connected"]:
            continue
        for v in _auto_candidates(ch):
            try:
                boost(v["id"], float(cfg.get("boost_budget") or 0), int(cfg.get("boost_days") or 3), auto=True, log=lambda m, vid=v["id"]: db.log(vid, m))
            except (AdsError, FacebookError) as e:
                if time.time() - _told.get(v["id"], 0) > 86400:  # say why once a day, not every round
                    _told[v["id"]] = time.time()
                    db.log(v["id"], f"Chưa tự boost được: {str(e)[:200]}")
                break  # the same reason would stop the next ones too (cap, account, login)


def _loop() -> None:
    time.sleep(150)
    while True:
        try:
            tick()
        except Exception:  # noqa: BLE001 - never let the loop die
            pass
        time.sleep(1800)


def start() -> None:
    threading.Thread(target=_loop, daemon=True).start()
