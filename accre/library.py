"""用户资料库：手动识别的赛道/车型、每个文件的车手、重复文件指纹、最快圈缓存。

单独存 ``%APPDATA%\\ACCMoTeC助手\\library.json``，**不塞进 settings.json**：
外观设置是另一份 schema，混在一起以后迁移会互相拖累。

键统一用 ``normcase(abspath(path))``；文件改名/移动会丢绑定，这是有意的取舍
（按内容匹配要每次全盘哈希，扫描会变慢）。
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from . import paths

LIBRARY_FILE = "library.json"
SCHEMA_VERSION = 1
MAX_DRIVER_LEN = 24
MAX_DRIVER_NAMES = 30


def norm_key(path: str | Path) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def library_path() -> Path:
    return paths.appdata_dir() / LIBRARY_FILE


def _empty() -> dict:
    return {
        "version": SCHEMA_VERSION,
        "overrides": {},
        "drivers": {},
        "driver_names": [],
        "fingerprints": {},
        "best_laps": {},
    }


def _as_dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def clean_driver(name: str) -> str:
    """车手名：去控制字符/首尾空白，最长 24 字；空串表示清除。"""
    text = "".join(ch for ch in str(name or "") if ch.isprintable())
    return text.strip()[:MAX_DRIVER_LEN]


class Library:
    def __init__(self, data: dict | None = None):
        self.data = _empty()
        if isinstance(data, dict):
            for key in ("overrides", "drivers", "fingerprints", "best_laps"):
                self.data[key] = _as_dict(data.get(key))
            names = data.get("driver_names")
            if isinstance(names, list):
                self.data["driver_names"] = [
                    clean_driver(n) for n in names if clean_driver(n)
                ][:MAX_DRIVER_NAMES]

    # ------------------------------------------------------------ 持久化
    @classmethod
    def load(cls) -> "Library":
        p = library_path()
        try:
            if p.is_file():
                raw = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    return cls(raw)
        except Exception:
            pass
        return cls()

    def save(self) -> None:
        p = library_path()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1),
                           encoding="utf-8")
            os.replace(tmp, p)
        except OSError:
            pass

    # ------------------------------------------------------------ 手动识别
    def get_override(self, path: str | Path) -> dict | None:
        item = self.data["overrides"].get(norm_key(path))
        return dict(item) if isinstance(item, dict) else None

    def set_override(self, path: str | Path, track: str, car: str) -> dict:
        key = norm_key(path)
        item = {"track": str(track or "").strip().lower(),
                "car": str(car or "").strip().lower(),
                "updated": int(__import__("time").time())}
        self.data["overrides"][key] = item
        self.save()
        return item

    def clear_override(self, path: str | Path) -> None:
        self.data["overrides"].pop(norm_key(path), None)
        self.save()

    # ------------------------------------------------------------ 车手
    def get_driver(self, path: str | Path) -> str:
        return str(self.data["drivers"].get(norm_key(path)) or "")

    def set_driver(self, paths_in, name: str) -> list[str]:
        name = clean_driver(name)
        keys = []
        for path in paths_in or []:
            key = norm_key(path)
            keys.append(key)
            if name:
                self.data["drivers"][key] = name
            else:
                self.data["drivers"].pop(key, None)
        if name:
            names = [n for n in self.data["driver_names"] if n != name]
            self.data["driver_names"] = ([name] + names)[:MAX_DRIVER_NAMES]
        self.save()
        return keys

    def clear_driver(self, paths_in) -> list[str]:
        return self.set_driver(paths_in, "")

    def driver_names(self) -> list[str]:
        return list(self.data["driver_names"])

    # ------------------------------------------------------------ 指纹 / 去重
    def fingerprint(self, path: str | Path) -> str:
        """整文件 sha1，带 (size, mtime) 缓存。"""
        p = Path(path)
        key = norm_key(p)
        try:
            st = p.stat()
        except OSError:
            return ""
        cached = self.data["fingerprints"].get(key)
        if (isinstance(cached, dict) and cached.get("size") == st.st_size
                and cached.get("mtime") == int(st.st_mtime)):
            return str(cached.get("sha1") or "")
        sha = hashlib.sha1()
        try:
            with open(p, "rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    sha.update(chunk)
        except OSError:
            return ""
        digest = sha.hexdigest()
        self.data["fingerprints"][key] = {
            "size": st.st_size, "mtime": int(st.st_mtime), "sha1": digest,
        }
        self.save()
        return digest

    def duplicates(self, paths_in) -> dict[str, str]:
        """返回 ``{重复文件 key: 代表文件 key}``；代表取 mtime 最新，并列取路径字典序小。"""
        by_size: dict[int, list[str]] = {}
        for path in paths_in or []:
            key = norm_key(path)
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            by_size.setdefault(size, []).append(key)
        out: dict[str, str] = {}
        for keys in by_size.values():
            if len(keys) < 2:
                continue
            groups: dict[str, list[str]] = {}
            for key in keys:
                digest = self.fingerprint(key)
                if digest:
                    groups.setdefault(digest, []).append(key)
            for group in groups.values():
                if len(group) < 2:
                    continue
                rep = sorted(group, key=lambda k: (-_mtime(k), k))[0]
                for key in group:
                    if key != rep:
                        out[key] = rep
        return out

    # ------------------------------------------------------------ 最快圈缓存
    def remember_best_lap(self, path: str | Path, ms: int | None) -> None:
        if not ms:
            return
        p = Path(path)
        try:
            st = p.stat()
        except OSError:
            return
        self.data["best_laps"][norm_key(p)] = {
            "size": st.st_size, "mtime": int(st.st_mtime), "ms": int(ms),
        }
        self.save()

    def best_lap(self, path: str | Path) -> int | None:
        p = Path(path)
        try:
            st = p.stat()
        except OSError:
            return None
        item = self.data["best_laps"].get(norm_key(p))
        if (isinstance(item, dict) and item.get("size") == st.st_size
                and item.get("mtime") == int(st.st_mtime)):
            try:
                return int(item.get("ms"))
            except (TypeError, ValueError):
                return None
        return None


def _mtime(key: str) -> float:
    try:
        return os.path.getmtime(key)
    except OSError:
        return 0.0
