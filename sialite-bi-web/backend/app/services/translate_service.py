"""Fast, cached batch translation service (Google Translate) for full-page VI <-> EN sync."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import re
import threading
from urllib import parse as urllib_parse
from urllib import request as urllib_request
from urllib.error import HTTPError, URLError

_CACHE: dict[tuple[str, str, str], str] = {}
_CACHE_LOCK = threading.Lock()
_DELIM = "\n[[[SEP]]]\n"
_SPLIT_RE = re.compile(r"\s*\[\[\[\s*SEP\s*\]\]\]\s*", re.IGNORECASE)


def _google_translate_raw(text: str, source: str, target: str, timeout: float = 8.0) -> str | None:
    if not text.strip():
        return text
    url = (
        "https://translate.googleapis.com/translate_a/single"
        f"?client=gtx&sl={urllib_parse.quote(source)}&tl={urllib_parse.quote(target)}"
        f"&dt=t&q={urllib_parse.quote(text)}"
    )
    req = urllib_request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib_request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if isinstance(data, list) and data and isinstance(data[0], list):
            return "".join(str(seg[0]) for seg in data[0] if isinstance(seg, list) and seg and seg[0] is not None)
    except (URLError, HTTPError, TimeoutError, ValueError, OSError):
        return None
    return None


def _translate_chunk(chunk: list[str], source: str, target: str) -> dict[str, str]:
    out: dict[str, str] = {}
    if not chunk:
        return out
    if len(chunk) == 1:
        res = _google_translate_raw(chunk[0], source, target)
        out[chunk[0]] = res.strip() if res else chunk[0]
        return out

    joined = _DELIM.join(chunk)
    raw = _google_translate_raw(joined, source, target)
    if raw:
        parts = _SPLIT_RE.split(raw.strip())
        if len(parts) == len(chunk):
            for orig, trans in zip(chunk, parts):
                out[orig] = trans.strip() or orig
            return out

    # Fallback: translate items in parallel individually for 100% alignment
    def _one(s: str) -> tuple[str, str]:
        r = _google_translate_raw(s, source, target)
        return s, (r.strip() if r else s)

    with ThreadPoolExecutor(max_workers=min(6, len(chunk))) as pool:
        for orig, trans in pool.map(_one, chunk):
            out[orig] = trans
    return out


def translate_batch(texts: list[str], source: str = "vi", target: str = "en") -> dict[str, str]:
    src = "en" if str(source).lower().startswith("en") else "vi"
    tgt = "en" if str(target).lower().startswith("en") else "vi"
    if src == tgt:
        return {t: t for t in texts if isinstance(t, str)}

    unique: list[str] = []
    seen: set[str] = set()
    for t in texts:
        if not isinstance(t, str):
            continue
        trimmed = t.strip()
        if not trimmed or len(trimmed) > 600 or trimmed in seen:
            continue
        seen.add(trimmed)
        unique.append(trimmed)

    results: dict[str, str] = {}
    missing: list[str] = []
    with _CACHE_LOCK:
        for s in unique:
            cached = _CACHE.get((src, tgt, s))
            if cached is not None:
                results[s] = cached
            else:
                missing.append(s)

    if not missing:
        return results

    chunks: list[list[str]] = []
    cur: list[str] = []
    cur_len = 0
    for s in missing:
        if cur and (len(cur) >= 20 or cur_len + len(s) > 1400):
            chunks.append(cur)
            cur = []
            cur_len = 0
        cur.append(s)
        cur_len += len(s) + len(_DELIM)
    if cur:
        chunks.append(cur)

    translated_new: dict[str, str] = {}
    if len(chunks) == 1:
        translated_new.update(_translate_chunk(chunks[0], src, tgt))
    else:
        with ThreadPoolExecutor(max_workers=min(4, len(chunks))) as pool:
            for chunk_res in pool.map(lambda c: _translate_chunk(c, src, tgt), chunks):
                translated_new.update(chunk_res)

    with _CACHE_LOCK:
        for k, v in translated_new.items():
            _CACHE[(src, tgt, k)] = v
            results[k] = v

    return results
