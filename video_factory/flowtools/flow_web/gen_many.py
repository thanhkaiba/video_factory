"""Make many clips with the Flow agent, several rendering at once, within a credit budget. Never closes a tab.

    ..\\dreamina_web\\venv\\Scripts\\python.exe gen_many.py <project url> <out dir> --budget 900 [--parallel 2] sNNN sNNN ...

For each clip: <out>/prompts/<clip>.txt (app.flow_pack) is typed in the first tab, sent and approved like gen.py (cap =
seconds x 3 plus 20 %, owner 2026-12-11); the next one is sent while the others render. The second tab watches the
grid: each new video is opened, the prompt on its page tells which clip it is, and its 720p original is saved as
<out>/clips/<clip>.mp4 with <clip>.json. A clip Flow fails is written down and never sent again (a redo is the owner's
call). It stops sending when the budget left is below the next clip's cap, and ends when nothing renders any more.
"""
from __future__ import annotations

import json
import re
import math
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

import browser as B
import gen as G

FAIL = ("couldn't generate", "failed", "violat", "unable to generate", "invalid argument")


def key_of(prompt: str) -> str:
    """Words of the prompt its video page shows back unchanged: the first shot's line (chips are rewritten there)."""
    i = prompt.find("Shot 1 (")
    i = i if i >= 0 else len(prompt) // 2
    # an @name in it is shown as a chip with other text on the page, and the key was never found (s031b's price was
    # asked and never read, 22:08): the key stops before the first @
    return " ".join(prompt[i:i + 140].split("@")[0].split())


def close_overlay(page: Page) -> None:
    """The account menu (opened by a stray click) covered the panel and every click timed out (20:15): its backdrop
    is clicked away; Escape does not close it."""
    page.keyboard.press("Escape")
    bd = page.locator(".cdk-overlay-backdrop").filter(visible=True)
    if bd.count():
        bd.first.click(timeout=5000, position={"x": 10, "y": 10})
        page.wait_for_timeout(800)


def submit(page: Page, url: str, f: Path, cap: int) -> dict:
    """Type, send, approve one clip in the first tab; returns its record (price, or an error and no credits spent)."""
    meta, prompt = G._read(f)
    rec = {"prompt_file": str(f), "meta": meta, "key": key_of(prompt), "anchor": key_of(prompt)[:120],
           "started": time.strftime("%Y-%m-%d %H:%M:%S"), "cap": cap}
    if not page.url.startswith(url) or "/edit/" in page.url:
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(7000)
    ask = (f"Make exactly 1 video, {meta.get('duration', '10')} seconds long, 16:9, 720p, with your default "
           "video model, using exactly this prompt and the referenced characters and place: ")
    close_overlay(page)
    G._all_media(page, url)
    while G._choice(page, "Approve").count():   # a price asked late for an earlier clip: declined, never read as ours
        G._choice(page, "Reject").last.click()
        page.wait_for_timeout(3000)
    rec["linked"] = G._type_prompt(page, ask + prompt)
    if any(n.endswith("?") for n in rec["linked"]):
        rec["error"] = "có @ không tìm thấy trong menu: " + ", ".join(rec["linked"])
        G._box(page).fill("")
        return rec
    page.get_by_role("button", name="Start generation").last.click()
    price = None
    # 2026-12-12: the agent took over 4 minutes to ask the price for s115 and s121 (asked late, then Flow cancelled it
    # as unanswered): wait up to 10 minutes
    for _ in range(300):
        page.wait_for_timeout(2000)
        text = G._panel(page)
        at = text.rfind(rec["anchor"])
        tail = text[at:] if at >= 0 else ""
        m = list(G.PRICE.finditer(tail))
        # 2026-12-12: out of credits the agent says so and offers a 360p model instead of asking a price; the run
        # waited 10 minutes on each clip for a question that never came
        broke = re.search(r"needs\s+([\d,]+)\s+credits,\s+but you have\s+([\d,]+)\s+credits remaining(?:\s*\(refreshes ([^)]*)\))?", tail)
        if broke:
            rec["error"] = (f"HẾT CREDIT: clip cần {broke.group(1)}, còn {broke.group(2)}"
                            + (f" (làm mới {broke.group(3)})" if broke.group(3) else "") + "; không gửi, không tốn credit")
            rec["broke"] = True
            return rec
        if m and G._choice(page, "Approve").count():
            price = int(m[-1].group(1).replace(",", ""))
            break
    if price is None:
        rec["error"] = "agent không hỏi xác nhận giá trong 10 phút"
        return rec
    rec["price"] = price
    if price > cap:
        G._choice(page, "Reject").last.click()
        rec["error"] = f"giá {price} > mức cho phép {cap}: đã bấm Reject, không tốn credit"
        return rec
    G._choice(page, "Approve").last.click()
    rec["approved"] = time.strftime("%Y-%m-%d %H:%M:%S")
    # written the moment credits are spent: a later run never sends this clip again on its own (s005 was made twice
    # when a run was stopped and restarted while it was still being made)
    f.parent.parent.joinpath("clips", f.stem + ".sent").write_text(json.dumps(
        {"at": time.time(), "approved": rec["approved"], "price": price}), encoding="utf-8")
    page.wait_for_timeout(15000)   # the agent confirms the start before it takes the next prompt
    return rec


def videos_view(tab: Page) -> None:
    """The grid's Videos view: in All media the new pictures (plates, stills) push the videos below the fold, where the
    grid draws no thumbnail, so a finished clip was never found (20:40)."""
    b = tab.get_by_role("button").filter(has_text=re.compile(r"(^|\s)Videos$")).filter(visible=True)
    if b.count():
        b.first.click()
    for _ in range(10):
        tab.wait_for_timeout(1500)
        if G._videos(tab):
            break


OUT: Path | None = None   # the run's out folder (main): <out>/clips/_rejected_videos.json, never one episode's


def old_videos() -> set:
    """Flow video ids of clips made again (s040's first take): the redo has the same shot text, so only the id tells."""
    f = OUT / "clips" / "_rejected_videos.json" if OUT else None
    return set(json.loads(f.read_text(encoding="utf-8"))) if f and f.exists() else set()


def collect(tab: Page, url: str, seen: set, pending: dict, out: Path) -> None:
    """In the second tab: open each new video, match its page's prompt to a pending clip, save it."""
    close_overlay(tab)
    # opened afresh every round: the grid left open never showed a video finished after it was drawn, so clips made
    # while the run went on were only ever found by the next run's start (s040b/s043/s031b/s034, 21:44-22:41)
    tab.goto(url, wait_until="domcontentloaded")
    tab.wait_for_timeout(6000)
    videos_view(tab)
    for src in [v for v in G._videos(tab) if v not in seen]:
        # a thumbnail far down the grid is not drawn until scrolled to, and one that never comes is looked at next
        # round instead of ending the run (22:44, the start pass over every video stopped at one)
        thumb = tab.locator(f'img[alt="Generated video thumbnail"][src="{src}"]').first
        try:
            thumb.scroll_into_view_if_needed(timeout=8000)
            thumb.click(timeout=8000)
        except Exception:  # noqa: BLE001
            continue
        tab.wait_for_timeout(5000)
        text = " ".join(tab.locator("body").inner_text().split())
        vid = tab.url.split("/edit/")[-1].split("?")[0] if "/edit/" in tab.url else ""
        if vid and vid in old_videos():   # a video the owner rejected (redo): never taken for its clip again
            seen.add(src)
            tab.goto(url, wait_until="domcontentloaded")
            tab.wait_for_timeout(4000)
            videos_view(tab)
            continue
        # a video still being made shows no prompt yet: looked at again later, not written off (s005/s007 were lost so)
        if "Shot 1 (" in text or tab.get_by_role("button", name="Download media").count():
            seen.add(src)
        clip = next((c for c, r in pending.items() if r["key"] in text), None)
        if clip:
            rec = pending.pop(clip)
            dst = out / "clips" / f"{clip}.mp4"
            flow_name = ""
            try:
                with tab.expect_download(timeout=180000) as d:
                    tab.get_by_role("button", name="Download media").first.click()
                    tab.wait_for_timeout(1500)
                    tab.get_by_role("menuitem").filter(has_text="Original size").first.click()
                G.save(d.value, dst)
                flow_name = d.value.suggested_filename
            except Exception:  # noqa: BLE001  the picture tool attached to Chrome took the download: read the video
                tab.keyboard.press("Escape")
                b64 = tab.evaluate("""async () => { const v = document.querySelector('video'); if (!v) return '';
                    const r = await fetch(v.currentSrc, {credentials: 'include'});
                    const buf = new Uint8Array(await r.arrayBuffer()); let s = '';
                    for (let i = 0; i < buf.length; i += 32768) s += String.fromCharCode(...buf.subarray(i, i + 32768));
                    return btoa(s); }""")
                if not b64:
                    raise
                import base64
                dst.write_bytes(base64.b64decode(b64))
                rec["via"] = "page"
            rec.update(file=str(dst), bytes=dst.stat().st_size, flow_name=flow_name,
                       edit_url=tab.url, result="ok", ended=time.strftime("%Y-%m-%d %H:%M:%S"))
            dst.with_suffix(".json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"OK {clip} ({rec.get('price')} credit)", flush=True)
            # the Characters Flow really used, read off the video's page, against the prompt's: a wrong one is said at
            # once (Tập 5 s040/s043/s049 went out with Cuong in the white shirt and nobody saw it for an hour)
            try:
                # any series' Character (element_name: <series>_char_<who>), not one channel's prefix
                want = set(re.findall(r"@([a-z0-9]+(?:_[a-z0-9]+)*?_char_[a-z0-9_]+)", Path(rec["prompt_file"]).read_text(encoding="utf-8")))
                got = set(re.findall(r"\b[a-z0-9]+(?:_[a-z0-9]+)*?_char_[a-z0-9_]+", text))
                if got and got != want:
                    print(f"LỖI SAI NHÂN VẬT {clip}: Flow dùng {sorted(got)}, lời yêu cầu {sorted(want)}", flush=True)
            except Exception:  # noqa: BLE001
                pass
            (out / "clips" / f"{clip}.sent").unlink(missing_ok=True)
        tab.goto(url, wait_until="domcontentloaded")
        tab.wait_for_timeout(5000)
        videos_view(tab)


def failed(page: Page, pending: dict, out: Path) -> None:
    """A clip whose answer in the agent panel says it failed: written down, never sent again (refunded by Flow)."""
    text = G._panel(page)
    for clip, rec in list(pending.items()):
        at = text.rfind(rec["anchor"])
        # only the agent's answer to this clip: up to the next request typed into the panel (each starts the same)
        nxt = text.find("Make exactly 1 video", at + 1) if at >= 0 else -1
        low = text[at:nxt if nxt > at else len(text)].lower() if at >= 0 else ""
        low = low[:low.find("what do you want to create?")] if "what do you want to create?" in low else low
        if any(w in low for w in FAIL) or time.time() - rec["t"] > 25 * 60:
            rec.update(result="lỗi", error="Flow báo lỗi hoặc quá 25 phút: " + text[at:nxt][-300:])
            (out / "clips" / f"{clip}.json").write_text(json.dumps(pending.pop(clip), ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"LỖI {clip}", flush=True)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    global OUT
    url, out = argv[0], Path(argv[1])
    OUT = out
    budget = int(argv[argv.index("--budget") + 1])
    par = int(argv[argv.index("--parallel") + 1]) if "--parallel" in argv else 2
    flags = {"--budget", "--parallel", "--watch", "--redo"}   # --force: send even prompts the check holds back
    # clips the owner asked to make again: sent fresh, the old video on Flow (same shot text) is never taken for them
    redo = argv[argv.index("--redo") + 1].split(",") if "--redo" in argv else []
    # clips already sent whose fate is unknown: watched (collected when made, dropped after 25 min), never sent again
    watch = argv[argv.index("--watch") + 1].split(",") if "--watch" in argv else []
    todo = [a for i, a in enumerate(argv[2:], 2) if not a.startswith("--") and argv[i - 1] not in flags]
    plan = {c["clip"]: c for c in json.loads((out / "clips.json").read_text(encoding="utf-8"))}
    # every prompt checked before a credit is spent (app/prompt_check.py, owner 2026-12-12): a clip whose prompt has a
    # fault is not sent unless --force; the faults are printed for the owner
    import importlib.util
    spec = importlib.util.spec_from_file_location("prompt_check", r"E:/Kaicode/video_factory/video_factory/app/prompt_check.py")
    pc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pc)
    known = pc.check_dir(out)
    # and the staging faults flow_pack found (out/lint.json): a clip over a faulty scene is held too
    lj = out / "lint.json"
    bad_scenes = {f["scene"]: f["faults"] for f in (json.loads(lj.read_text(encoding="utf-8")).get("staging") or [])} if lj.exists() else {}
    for c, info in plan.items():
        a_, b_ = (info.get("scenes") or [0, 0])[:2]
        hit = [f"cảnh {s}: " + "; ".join(bad_scenes[s]) for s in range(a_, b_ + 1) if s in bad_scenes]
        if hit:
            known.setdefault(c, []).extend(["dàn cảnh lỗi: " + " / ".join(hit)])
    held = [c for c in list(dict.fromkeys(todo + redo)) if c in known]
    if held and "--force" not in argv:
        for c in held:
            print(f"GIỮ LẠI {c}: prompt lỗi: " + " | ".join(known[c]), flush=True)
        todo = [c for c in todo if c not in held]
        redo = [c for c in redo if c not in held]
        if not todo and not redo:
            print("Không còn clip nào để gửi.")
            return 1
    (out / "clips").mkdir(exist_ok=True)
    pending: dict[str, dict] = {}
    spent = 0
    with sync_playwright() as p:
        br, ctx, page = B.connect(p)
        page = B.tab(ctx, "submit", 0)
        tab = B.tab(ctx, "collect", 1)
        if not B.signed_in(page):
            print("Chrome của tool chưa đăng nhập Google")
            return 1
        tab.goto(url, wait_until="domcontentloaded")
        tab.wait_for_timeout(6000)
        G._all_media(tab, url)
        # a clip sent by an earlier run that stopped (its video made, never saved): adopted here, not sent again
        # a clip sent before (its .sent mark) and not saved is never sent again here: watched if recent, else held
        for c in redo:
            (out / "clips" / f"{c}.sent").unlink(missing_ok=True)
            if c not in todo:
                todo.append(c)
        for c in list(todo):
            mark = out / "clips" / f"{c}.sent"
            if mark.exists() and not (out / "clips" / f"{c}.mp4").exists():
                todo.remove(c)
                if time.time() - json.loads(mark.read_text(encoding="utf-8"))["at"] < 30 * 60:
                    watch.append(c)
                else:
                    print(f"LỖI {c}: đã gửi lúc {json.loads(mark.read_text(encoding='utf-8'))['approved']} mà không thấy "
                          f"video; không tự gửi lại (xoá {mark.name} nếu muốn gửi lại)", flush=True)
        # watched clips too: one already made is in the grid before the run starts, so never "new" to it after (20:37)
        made_before = {c: {"key": key_of(G._read(out / "prompts" / f"{c}.txt")[1]), "t": time.time(), "adopted": True}
                       for c in todo + watch if c not in redo and not (out / "clips" / f"{c}.mp4").exists()}
        collect(tab, url, set(), made_before, out)
        todo = [c for c in todo if not (out / "clips" / f"{c}.mp4").exists()]
        seen = set(G._videos(tab))
        for c in watch:
            if not (out / "clips" / f"{c}.mp4").exists():
                k = key_of(G._read(out / "prompts" / f"{c}.txt")[1])
                pending[c] = {"key": k, "anchor": k[:120], "t": time.time(), "adopted": True}
                todo = [x for x in todo if x != c]
        while todo or pending:
            while todo and len(pending) < par:
                clip = todo[0]
                if (out / "clips" / f"{clip}.mp4").exists():
                    todo.pop(0)
                    continue
                # a hand-cut part of a clip (s040b) is not in clips.json: its prompt's own "# seconds" line prices it
                secs = plan[clip]["seconds"] if clip in plan else float(G._read(out / "prompts" / f"{clip}.txt")[0]["seconds"])
                cap = math.ceil(secs * 3 * 1.2)
                if spent + cap > budget:
                    print(f"DỪNG: còn {budget - spent} credit, {clip} cần tới {cap}", flush=True)
                    todo = []
                    break
                todo.pop(0)
                try:
                    rec = submit(page, url, out / "prompts" / f"{clip}.txt", cap)
                except Exception as e:  # noqa: BLE001  never sent again here: if Flow took it, a restart adopts it
                    rec = {"clip": clip, "error": f"{type(e).__name__}: {str(e)[:200]}"}
                if rec.get("error"):
                    rec["result"] = "lỗi"
                    (out / "clips" / f"{clip}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
                    print(f"LỖI {clip}: {rec['error'][:160]}", flush=True)
                    if rec.get("broke"):   # no credits: nothing else can be sent; only what is already made is collected
                        todo.clear()
                    continue
                spent += rec["price"]
                rec["t"] = time.time()
                pending[clip] = rec
                print(f"GỬI {clip} giá {rec['price']} (đã dùng {spent}/{budget})", flush=True)
            page.wait_for_timeout(20000)
            try:
                collect(tab, url, seen, pending, out)
            except Exception as e:  # noqa: BLE001  a click timing out in a busy tab: tried again next round
                print(f"(thu về lỗi, thử lại: {type(e).__name__})", flush=True)
                try:
                    tab.goto(url, wait_until="domcontentloaded")
                except Exception:  # noqa: BLE001
                    pass
            failed(page, pending, out)
    print(f"XONG; đã dùng {spent} credit", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
