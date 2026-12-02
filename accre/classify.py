"""松散识别：文件名 + `.ld` 文件头关键词 → 赛道/车型/日期。

为什么不再用严格正则：ACC / MoTeC 导出的名字五花八门（``296 GT3 MIS E Q02 MOTEC.ld``
这种完全不含分隔格式），旧规则会把它们全判成「认不出」。实测 `.ld` 文件头里就有
日期、时间、赛道、车型（``misano`` / ``296 GT3``），比文件名可靠得多。

本模块只读文件前 64 KB，不加载整份 `.ld`（43 MB 的会话也只读一小段）。
"""
from __future__ import annotations

import datetime as _dt
import os
import re
from pathlib import Path

from .track import (
    lookup_car,
    lookup_track,
    match_car,
    match_track,
    parse_ld_name,
)

HEADER_LIMIT = 64 * 1024

# 文件头里的固定字段（MoTeC i2）：日期 10 字节、时间 8 字节
_SLOT_DATE = (0x5E, 10)
_SLOT_TIME = (0x7E, 8)

_DATE_RE = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")
_TIME_RE = re.compile(r"\b(\d{2}):(\d{2}):(\d{2})\b")


def _printable_runs(data: bytes, min_len: int = 3) -> str:
    """把二进制里的可打印串抽出来，用空格分开。"""
    out: list[str] = []
    run: list[str] = []
    for byte in data + b"\x00":
        if 32 <= byte < 127:
            run.append(chr(byte))
        else:
            if len(run) >= min_len:
                out.append("".join(run))
            run = []
    return " ".join(out)


def _slot_text(data: bytes, offset: int, size: int) -> str:
    if offset + size > len(data):
        return ""
    raw = data[offset:offset + size]
    text = raw.split(b"\x00")[0].decode("latin-1", "replace").strip()
    return text if text.isprintable() else ""


def read_header(path: str | Path, limit: int = HEADER_LIMIT) -> dict:
    """读 `.ld` 头部，抽日期/时间/可打印关键词。失败返回空结构，不抛异常。"""
    out = {"text": "", "date": "", "time": "", "date_source": "", "time_source": ""}
    try:
        with open(path, "rb") as fh:
            data = fh.read(limit)
    except OSError:
        return out
    if not data:
        return out

    raw_date = _slot_text(data, *_SLOT_DATE)
    raw_time = _slot_text(data, *_SLOT_TIME)
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}", raw_date):
        d, m, y = raw_date.split("/")
        out["date"] = f"{y}.{m}.{d}"
        out["date_source"] = "header"
    if re.fullmatch(r"\d{2}:\d{2}:\d{2}", raw_time):
        out["time"] = raw_time
        out["time_source"] = "header"

    text = _printable_runs(data)
    out["text"] = text
    if not out["date"]:
        m = _DATE_RE.search(text)
        if m:
            d, mo, y = m.groups()
            out["date"] = f"{y}.{mo}.{d}"
            out["date_source"] = "header"
    if not out["time"]:
        m = _TIME_RE.search(text)
        if m:
            out["time"] = ":".join(m.groups())
            out["time_source"] = "header"
    return out


def _pick_track(name: str, header_text: str, override: dict | None) -> dict:
    if override and override.get("track"):
        key = str(override["track"]).strip()
        info = lookup_track(key)
        info["source"] = "manual"
        return info
    for text, source in ((header_text, "header"), (name, "name")):
        hits = match_track(text)
        if hits:
            info = lookup_track(hits[0]["key"])
            info["source"] = source
            info["matched"] = hits[0]["matched"]
            return info
    return {"key": "", "label": "", "length_m": None, "known": False,
            "source": "", "matched": ""}


def _pick_car(name: str, header_text: str, override: dict | None) -> dict:
    if override and override.get("car"):
        key = str(override["car"]).strip()
        info = lookup_car(key)
        info["source"] = "manual"
        return info
    for text, source in ((header_text, "header"), (name, "name")):
        hits = match_car(text)
        if hits:
            info = lookup_car(hits[0]["key"])
            info["source"] = source
            info["matched"] = hits[0]["matched"]
            return info
    return {"key": "", "label": "", "class": "其他", "known": False,
            "source": "", "matched": ""}


def _mtime_parts(path: str | Path) -> tuple[str, str]:
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        return "", ""
    dt = _dt.datetime.fromtimestamp(stamp)
    return dt.strftime("%Y.%m.%d"), dt.strftime("%H:%M:%S")


def classify_ld(path: str | Path, override: dict | None = None) -> dict:
    """识别一个 `.ld`：赛道/车型/日期/时间/置信度/证据。

    ``ok`` 只表示**赛道能确定**（含手动指定）——车型未知只影响展示，不阻止分析。
    """
    p = Path(path)
    name = p.name
    header = read_header(p)
    track = _pick_track(name, header["text"], override)
    car = _pick_car(name, header["text"], override)

    strict = parse_ld_name(name)
    date = header["date"] or strict.get("date") or ""
    time = header["time"] or strict.get("time") or ""
    date_src = header["date_source"] or ("name" if strict.get("date") else "")
    time_src = header["time_source"] or ("name" if strict.get("time") else "")
    if not date or not time:
        mt_date, mt_time = _mtime_parts(p)
        date = date or mt_date
        time = time or mt_time
        date_src = date_src or "mtime"
        time_src = time_src or "mtime"

    evidence = []
    if track.get("matched"):
        evidence.append(f"赛道关键词「{track['matched']}」来自"
                        + ("文件头" if track["source"] == "header" else "文件名"))
    if car.get("matched"):
        evidence.append(f"车型关键词「{car['matched']}」来自"
                        + ("文件头" if car["source"] == "header" else "文件名"))
    if override and (override.get("track") or override.get("car")):
        evidence.append("使用了手动指定")

    ok = bool(track.get("key"))
    if ok and car.get("source") == "header" and track.get("source") == "header":
        confidence = "high"
    elif ok:
        confidence = "medium"
    elif car.get("key"):
        confidence = "low"
    else:
        confidence = "none"

    reason = ""
    if not ok:
        reason = "没认出赛道：文件名和文件头都没有可用关键词，可手动指定"
    elif not car.get("key"):
        reason = "没认出车型：只影响展示，不阻止分析"

    return {
        "ok": ok,
        "name": name,
        "path": str(p),
        "track": track.get("key") or "",
        "track_label": track.get("label") or "",
        "track_source": track.get("source") or "",
        "car": car.get("key") or "",
        "car_label": car.get("label") or "",
        "car_source": car.get("source") or "",
        "num": strict.get("num"),
        "date": date,
        "time": time,
        "date_source": date_src,
        "time_source": time_src,
        "confidence": confidence,
        "evidence": evidence,
        "candidates": {
            "tracks": [lookup_track(h["key"]) for h in match_track(
                header["text"] + " " + name)[:3]],
            "cars": [lookup_car(h["key"]) for h in match_car(
                header["text"] + " " + name)[:3]],
        },
        "manual": bool(override and (override.get("track") or override.get("car"))),
        "reason": reason,
    }


def short_stamp(date: str, time: str) -> str:
    """``2026.10.26`` + ``21:40:23`` → ``10-26 21:40``。"""
    d = (date or "").replace(".", "-")
    t = (time or "")[:5]
    if len(d) == 10:
        d = d[5:]
    return (d + " " + t).strip()


def display_name(info: dict, driver: str = "", max_car_len: int = 22) -> str:
    """侧栏/已选清单用的短名：车手 · 车型 · 月-日 时:分。"""
    car = (info.get("car_label") or "").strip()
    if not car:
        stem = Path(str(info.get("name") or "")).name
        if stem.lower().endswith(".ld"):
            stem = stem[:-3]
        car = stem[:max_car_len] or "未知车型"
    stamp = short_stamp(info.get("date", ""), info.get("time", ""))
    parts = [driver.strip(), car] if driver and driver.strip() else [car]
    if stamp:
        parts.append(stamp)
    return " · ".join(p for p in parts if p)
