"""The work bucket on Cloudflare R2 (vf-work): the safety net of "GPU thuê".

The rented machine copies every result there as soon as it is made (gpubox/vf_gpu/backup.py), under a key computed
from what was asked: the same ComfyUI prompt, the same voice job, gives the same key. When this PC loses the rented
machine's answer (a power cut, the network, the app restarted), asking again for the same thing finds the result
here instead of paying the GPU for it twice.

    r/comfy/<sha256 of the prompt>/<node>_<file>, outputs.json
    r/job/<job key>/<file>, result.json

R2 deletes everything in the bucket after 7 days by itself (a lifecycle rule). This PC holds a key limited to the
work bucket (gpu_r2_work_key_id / gpu_r2_work_secret); the rented machine gets temporary credentials made from it
for its rental only (limited to r/, a few hours), when a Cloudflare API token is set (gpu_cf_api_token), else the
same bucket-limited key.

A small S3 client (AWS Signature V4) so the app needs no SDK: GET, LIST (by prefix) and DELETE are all it does.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import hmac
import json
import re
import urllib.parse
import xml.etree.ElementTree as ET

from . import config, http

PREFIX = "r/"
_EMPTY = hashlib.sha256(b"").hexdigest()


def prompt_key(prompt: dict) -> str:
    """The key of a ComfyUI prompt: the same here and on the rented machine (backup.prompt_key)."""
    return hashlib.sha256(json.dumps(prompt, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def job_key(kind: str, spec: dict) -> str:
    """The key of a vf-gpu job (its spec without the key itself)."""
    body = {k: v for k, v in spec.items() if k != "key"}
    return hashlib.sha256((kind + "|" + json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)).encode("utf-8")).hexdigest()


def _setting(name: str) -> str:
    return str(config.get(name) or "").strip()


def endpoint() -> str:
    return (_setting("gpu_r2_work_endpoint") or _setting("gpu_r2_endpoint")).rstrip("/")


def bucket() -> str:
    return _setting("gpu_r2_work_bucket") or "vf-work"


def account_id() -> str:
    m = re.match(r"https://([0-9a-f]{32})\.r2\.cloudflarestorage\.com", endpoint())
    return m.group(1) if m else ""


def enabled() -> bool:
    return bool(endpoint() and _setting("gpu_r2_work_key_id") and _setting("gpu_r2_work_secret"))


def _sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _request(method: str, key: str = "", query: dict | None = None, timeout: float = 120, creds: tuple | None = None) -> bytes:
    """One signed request to the work bucket (path style: <endpoint>/<bucket>/<key>); creds = (endpoint, bucket, key id,
    secret) for another bucket (the models)."""
    ep, bk, kid, sec = creds or (endpoint(), bucket(), _setting("gpu_r2_work_key_id"), _setting("gpu_r2_work_secret"))
    host = urllib.parse.urlparse(ep).netloc
    path = "/" + bk + ("/" + urllib.parse.quote(key, safe="/~") if key else "")
    q = sorted((query or {}).items())
    qs = "&".join(f"{urllib.parse.quote(str(k), safe='~')}={urllib.parse.quote(str(v), safe='~')}" for k, v in q)
    now = _dt.datetime.now(_dt.timezone.utc)
    amz, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    headers = {"host": host, "x-amz-content-sha256": _EMPTY, "x-amz-date": amz}
    signed = ";".join(sorted(headers))
    canonical = "\n".join([method, path, qs, "".join(f"{k}:{headers[k]}\n" for k in sorted(headers)), signed, _EMPTY])
    scope = f"{day}/auto/s3/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz, scope, hashlib.sha256(canonical.encode("utf-8")).hexdigest()])
    k = _sign(_sign(_sign(_sign(("AWS4" + sec).encode("utf-8"), day), "auto"), "s3"), "aws4_request")
    sig = hmac.new(k, to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    auth = f"AWS4-HMAC-SHA256 Credential={kid}/{scope}, SignedHeaders={signed}, Signature={sig}"
    url = ep.rstrip("/") + path + ("?" + qs if qs else "")
    return http.request(url, method=method, headers={"Authorization": auth, "x-amz-content-sha256": _EMPTY, "x-amz-date": amz}, timeout=timeout)


def presign(method: str, key: str, expires: int = 6 * 3600) -> str:
    """A URL that lets whoever holds it do `method` (PUT, GET) on r/<key> of the work bucket for `expires` seconds and
    nothing else: how another of the owner's machines puts a rendered video here without holding a key."""
    ep, bk, kid, sec = endpoint(), bucket(), _setting("gpu_r2_work_key_id"), _setting("gpu_r2_work_secret")
    host = urllib.parse.urlparse(ep).netloc
    path = "/" + bk + "/" + urllib.parse.quote(PREFIX + key, safe="/~")
    now = _dt.datetime.now(_dt.timezone.utc)
    amz, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    scope = f"{day}/auto/s3/aws4_request"
    q = {"X-Amz-Algorithm": "AWS4-HMAC-SHA256", "X-Amz-Credential": f"{kid}/{scope}", "X-Amz-Date": amz,
         "X-Amz-Expires": str(int(min(expires, 7 * 86400))), "X-Amz-SignedHeaders": "host"}
    qs = "&".join(f"{urllib.parse.quote(k, safe='~')}={urllib.parse.quote(v, safe='~')}" for k, v in sorted(q.items()))
    canonical = "\n".join([method, path, qs, f"host:{host}\n", "host", "UNSIGNED-PAYLOAD"])
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz, scope, hashlib.sha256(canonical.encode("utf-8")).hexdigest()])
    k = _sign(_sign(_sign(_sign(("AWS4" + sec).encode("utf-8"), day), "auto"), "s3"), "aws4_request")
    sig = hmac.new(k, to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{ep.rstrip('/')}{path}?{qs}&X-Amz-Signature={sig}"


def remove(key: str) -> None:
    """r/<key> deleted (the bucket's 7-day rule takes it anyway)."""
    try:
        _request("DELETE", PREFIX + key, timeout=60)
    except http.HttpError:
        pass


def get(key: str) -> bytes | None:
    """r/<key> from the work bucket, None when it is not there (or R2 is not set up, or does not answer)."""
    if not enabled():
        return None
    try:
        return _request("GET", PREFIX + key, timeout=600)
    except http.HttpError:
        return None


def names(prefix: str) -> list[str]:
    """The keys under r/<prefix> (relative to it), [] when none or R2 is not reachable."""
    if not enabled():
        return []
    out: list[str] = []
    token = ""
    full = PREFIX + prefix
    try:
        while True:
            q = {"list-type": "2", "prefix": full, "max-keys": "1000", **({"continuation-token": token} if token else {})}
            root = ET.fromstring(_request("GET", query=q, timeout=60))
            ns = {"s3": root.tag.split("}")[0].strip("{")} if root.tag.startswith("{") else {}
            find = (lambda e, t: e.findall(f"s3:{t}", ns)) if ns else (lambda e, t: e.findall(t))
            for c in find(root, "Contents"):
                k = (c.find("s3:Key", ns) if ns else c.find("Key")).text or ""
                out.append(k[len(full):])
            trunc = (root.find("s3:IsTruncated", ns) if ns else root.find("IsTruncated"))
            nxt = (root.find("s3:NextContinuationToken", ns) if ns else root.find("NextContinuationToken"))
            if trunc is None or trunc.text != "true" or nxt is None:
                return out
            token = nxt.text or ""
    except (http.HttpError, ET.ParseError):
        return out


def model_files() -> list[dict]:
    """What the rented machine can load: every file in the models bucket (vf-models), with its size, read with the
    read-only key the rented machine gets. [] when that key is not set."""
    ep, kid, sec = (_setting(k) for k in ("gpu_r2_endpoint", "gpu_r2_key_id", "gpu_r2_secret"))
    if not (ep and kid and sec):
        return []
    out, token = [], ""
    while True:
        q = {"list-type": "2", "max-keys": "1000", **({"continuation-token": token} if token else {})}
        root = ET.fromstring(_request("GET", query=q, timeout=60, creds=(ep.rstrip("/"), "vf-models", kid, sec)))
        ns = root.tag.split("}")[0] + "}" if root.tag.startswith("{") else ""
        for c in root.findall(ns + "Contents"):
            out.append({"key": c.findtext(ns + "Key") or "", "size": int(c.findtext(ns + "Size") or 0)})
        if root.findtext(ns + "IsTruncated") != "true":
            return out
        token = root.findtext(ns + "NextContinuationToken") or ""


def delete(prefix: str) -> int:
    """Remove everything under r/<prefix> (this PC has the files now). The 7-day rule would do it anyway."""
    n = 0
    for k in names(prefix):
        try:
            _request("DELETE", PREFIX + prefix + k, timeout=60)
            n += 1
        except http.HttpError:
            pass
    return n


# ------------------------------------------------------------------------------------------------ for the rented machine
def pod_env(hours: float = 10.0, log=print) -> dict:
    """The rented machine's keys for the work bucket (VF_WORK_*): temporary credentials limited to r/ for `hours`
    when a Cloudflare API token is set, else this PC's bucket-limited key. {} when the work bucket is not set up."""
    if not enabled():
        return {}
    env = {"VF_WORK_ENDPOINT": endpoint(), "VF_WORK_BUCKET": bucket()}
    token, acct = _setting("gpu_cf_api_token"), account_id()
    if token and acct:
        try:
            d = http.post_json(f"https://api.cloudflare.com/client/v4/accounts/{acct}/r2/temp-access-credentials",
                               body={"bucket": bucket(), "parentAccessKeyId": _setting("gpu_r2_work_key_id"), "permission": "object-read-write",
                                     "ttlSeconds": int(hours * 3600), "prefixes": [PREFIX]},
                               headers={"Authorization": f"Bearer {token}"}, timeout=30)
            r = d.get("result") or {}
            if r.get("accessKeyId") and r.get("secretAccessKey"):
                return {**env, "VF_WORK_KEY_ID": r["accessKeyId"], "VF_WORK_SECRET": r["secretAccessKey"], "VF_WORK_SESSION": r.get("sessionToken") or ""}
            log(f"R2 không cấp khoá tạm ({str(d.get('errors') or d)[:160]}): máy thuê dùng khoá của bucket vf-work.")
        except http.HttpError as e:
            log(f"R2 không cấp khoá tạm ({str(e)[:160]}): máy thuê dùng khoá của bucket vf-work.")
    return {**env, "VF_WORK_KEY_ID": _setting("gpu_r2_work_key_id"), "VF_WORK_SECRET": _setting("gpu_r2_work_secret")}
