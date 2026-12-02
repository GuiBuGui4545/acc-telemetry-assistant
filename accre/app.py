"""应用外壳：pywebview + WebView2 承载 ui/，JS API 在这里。

    python run_app.py                打开窗口
    python run_app.py --self-test    无窗口自检（打包后验证用）
    python run_app.py --cli …        转命令行
"""
from __future__ import annotations

import argparse
import ctypes
import logging
import os
import sys
import threading
from datetime import datetime
from pathlib import Path

from . import appearance as AP
from . import cli, paths, plot, raster
from .analysis import AnalysisError, analyze
from .classify import classify_ld
from .library import Library, norm_key
from .track import CARS, TRACKS
from .version import APP_NAME, AUTHOR, COPYRIGHT, VERSION

log = logging.getLogger("accre")


# ----------------------------------------------------------------- 基础 ---
def _stdout_guard() -> None:
    """console=False 冻结后 sys.stdout 可能是 None/无效句柄，堵住裸 print。"""
    try:
        if sys.stdout is None:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        if sys.stderr is None:
            sys.stderr = open(os.devnull, "w", encoding="utf-8")
    except Exception:
        pass


def _init_logging() -> None:
    try:
        d = paths.log_dir()
        d.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(d / f"app-{datetime.now():%Y%m%d}.log",
                                 encoding="utf-8")
        fh.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root = logging.getLogger()
        if not root.handlers:
            root.addHandler(fh)
            root.setLevel(logging.INFO)
    except Exception:
        pass


def _msgbox(text: str, title: str = APP_NAME, error: bool = True) -> None:
    try:
        ctypes.windll.user32.MessageBoxW(0, text, title, 0x10 if error else 0x40)
    except Exception:
        paths.safe_print(f"{title}: {text}")


def _ensure_pywebview():
    try:
        import webview  # noqa: F401
        return webview
    except Exception as e:  # noqa: BLE001
        _msgbox("缺少 WebView2 / pywebview 运行环境：\n\n"
                f"{type(e).__name__}: {e}\n\n"
                "请安装 Microsoft Edge WebView2 Runtime 后重试。\n"
                f"日志：{paths.log_dir()}", title=f"{APP_NAME} · 启动失败")
        log.exception("pywebview import failed")
        return None


def _sanitize_name(s: str) -> str:
    for ch in '<>:"/\\|?*':
        s = s.replace(ch, "_")
    return s.strip().strip(".") or "session"


# ------------------------------------------------------------------ API ---
class Api:
    """暴露给 JS 的方法；返回必须是 JSON 可序列化对象。"""

    def __init__(self) -> None:
        self._window = None
        self._lock = threading.Lock()
        self._result = None
        self._settings = AP.load_settings()
        self._library = Library.load()
        self._last_export = ""

    # -------------------------------------------------------- 基础数据
    def _dir(self, d: str | None = None) -> Path:
        if d:
            return Path(d)
        saved = self._settings.get("last_dir") or ""
        if saved and Path(saved).is_dir():
            return Path(saved)
        return paths.default_motec_dir()

    def _sessions(self, d: Path) -> list[dict]:
        return cli.list_sessions(d, self._library)

    def _remember_dir(self, d: Path) -> None:
        self._settings["last_dir"] = str(d)
        try:
            AP.save_settings(self._settings)
        except Exception:
            log.exception("save last_dir failed")

    def bootstrap(self) -> dict:
        d = self._dir()
        self._remember_dir(d)
        bg = AP.current_background_data_url()
        return {
            "ok": True,
            "app": {"name": APP_NAME, "version": VERSION, "author": AUTHOR,
                    "copyright": COPYRIGHT},
            "dir": str(d),
            "sessions": self._sessions(d),
            "drivers": self._library.driver_names(),
            "catalog": {
                "tracks": [
                    {"key": key, "label": info["label"],
                     "length_m": info["length_m"]}
                    for key, info in TRACKS.items()
                ],
                "cars": [
                    {"key": key, "label": info["label"],
                     "class": info.get("class", "其他")}
                    for key, info in CARS.items()
                ],
            },
            "last_track": self._settings.get("last_track", ""),
            "appearance": self._settings.get("appearance"),
            "background": bg,
        }

    def choose_folder(self) -> dict:
        try:
            import webview
            kind = getattr(getattr(webview, "FileDialog", None), "FOLDER", None)
            if kind is None:
                kind = webview.FOLDER_DIALOG
            res = self._window.create_file_dialog(kind, directory=str(self._dir()))
            if not res:
                return {"ok": False, "canceled": True}
            d = Path(res[0] if isinstance(res, (list, tuple)) else res)
            if not d.is_dir():
                return {"ok": False, "error": {"message": "不是文件夹"}}
            self._remember_dir(d)
            return {"ok": True, "dir": str(d), "sessions": self._sessions(d),
                    "drivers": self._library.driver_names()}
        except Exception as e:  # noqa: BLE001
            log.exception("choose_folder")
            return {"ok": False, "error": {"message": f"{type(e).__name__}: {e}"}}

    def scan(self, d: str | None = None) -> dict:
        try:
            target = self._dir(d)
            if not target.is_dir():
                return {"ok": False, "error": {"message": f"目录不存在：{target}"}}
            self._remember_dir(target)
            return {"ok": True, "dir": str(target), "sessions": self._sessions(target),
                    "drivers": self._library.driver_names()}
        except Exception as e:  # noqa: BLE001
            log.exception("scan")
            return {"ok": False, "error": {"message": f"{type(e).__name__}: {e}"}}

    # ------------------------------------------------------------ 分析
    def _meta_for(self, paths_in: list[str]) -> dict:
        """给每个文件准备识别结果 + 车手，避免 analyze 再读一遍文件头。"""
        meta: dict = {}
        for raw in paths_in or []:
            try:
                p = Path(raw)
                info = classify_ld(p, override=self._library.get_override(p))
                info["driver"] = self._library.get_driver(p)
                meta[norm_key(p)] = info
            except Exception:
                log.exception("classify %s failed", raw)
        return meta

    def analyze(self, paths_in: list[str]) -> dict:
        with self._lock:
            try:
                log.info("analyze %s", paths_in)
                meta = self._meta_for(list(paths_in or []))
                self._result = analyze(list(paths_in or []), meta=meta,
                                       library=self._library)
                payload = self._result.payload()
                payload["drivers"] = self._library.driver_names()
                log.info("analyze ok: %d laps, %d ms", len(payload["laps"]),
                         payload["elapsed_ms"])
                return payload
            except AnalysisError as e:
                log.warning("analyze error %s: %s", e.code, e.message)
                self._result = None
                return e.to_dict()
            except Exception as e:  # noqa: BLE001
                log.exception("analyze crash")
                self._result = None
                return {"ok": False, "error": {
                    "code": "internal", "message": f"{type(e).__name__}: {e}"}}

    def _export_dir(self) -> Path:
        r = self._result
        src = next((s for s in r.sources if s.get("ok")), {}) if r else {}
        track = r.track.get("label") if r else "session"
        date = (src.get("date") or "").replace(".", "-")
        clock = (src.get("time") or "")[:5].replace(":", "")
        base = _sanitize_name(f"{track}_{date}_{clock}".strip("_"))
        root = paths.export_root()
        cand = root / base
        i = 2
        while cand.exists():
            cand = root / f"{base}_{i}"
            i += 1
        return cand

    def export_all(self) -> dict:
        with self._lock:
            if self._result is None:
                return {"ok": False, "error": {"message": "还没有分析结果"}}
            try:
                d = self._export_dir()
                info = self._result.export(d)
                self._last_export = info["dir"]
                log.info("export_all %s", info["dir"])
                return {"ok": True, **info}
            except Exception as e:  # noqa: BLE001
                log.exception("export_all")
                return {"ok": False, "error": {"message": f"{type(e).__name__}: {e}"}}

    def chart_svg(self, chart_id: str) -> dict:
        """展开图大图：按需渲染，不放进 analyze payload。"""
        with self._lock:
            if self._result is None:
                return {"ok": False, "error": {"code": "no_result",
                                               "message": "还没有分析结果"}}
            try:
                info = self._result.chart_svg(str(chart_id))
                return {"ok": True, **info}
            except ValueError as e:
                return {"ok": False, "error": {"code": "bad_chart",
                                               "message": str(e)}}
            except Exception as e:  # noqa: BLE001
                log.exception("chart_svg")
                return {"ok": False, "error": {"message": f"{type(e).__name__}: {e}"}}

    def save_last_track(self, track: str) -> dict:
        try:
            self._settings["last_track"] = str(track or "")
            AP.save_settings(self._settings)
            return {"ok": True}
        except Exception as e:  # noqa: BLE001
            log.exception("save_last_track")
            return {"ok": False, "error": {"message": str(e)}}

    def export_overlay(self) -> dict:
        with self._lock:
            if self._result is None:
                return {"ok": False, "error": {"message": "还没有分析结果"}}
            try:
                d = self._export_dir()
                d.mkdir(parents=True, exist_ok=True)
                svg = plot.overlay_svg(
                    self._result.axis,
                    [l.plotlap() for l in self._result.laps],
                    plot.OVERLAY_EXPORT, plot.EXPORT_STYLE)
                sp = d / "overlay.svg"
                sp.write_text(svg, encoding="utf-8")
                png = d / "overlay.png"
                raster.svg_to_png(svg, png, bg=plot.EXPORT_STYLE.bg or "#0B0D12",
                                  supersample=2)
                self._last_export = str(d)
                log.info("export_overlay %s", png)
                return {"ok": True, "dir": str(d), "path": str(png)}
            except Exception as e:  # noqa: BLE001
                log.exception("export_overlay")
                return {"ok": False, "error": {"message": f"{type(e).__name__}: {e}"}}

    # ------------------------------------------------------------ 外观
    def save_appearance(self, appearance: dict) -> dict:
        try:
            clean = AP.sanitize_appearance(appearance)
            self._settings["appearance"] = clean
            AP.save_settings(self._settings)
            return {"ok": True, "appearance": clean}
        except Exception as e:  # noqa: BLE001
            log.exception("save_appearance")
            return {"ok": False, "error": {"message": f"{type(e).__name__}: {e}"}}

    def choose_background(self) -> dict:
        try:
            import webview
            kind = getattr(getattr(webview, "FileDialog", None), "LOAD", None)
            if kind is None:
                kind = webview.OPEN_DIALOG
            res = self._window.create_file_dialog(
                kind,
                file_types=("图片 (*.jpg;*.jpeg;*.png;*.webp)", "所有文件 (*.*)"),
            )
            if not res:
                return {"ok": False, "canceled": True}
            src = res[0] if isinstance(res, (list, tuple)) else res
            info = AP.process_background(src)
            return {"ok": True, **info}
        except Exception as e:  # noqa: BLE001
            log.exception("choose_background")
            return {"ok": False, "error": {"message": str(e)}}

    def clear_background(self) -> dict:
        try:
            AP.clear_background()
            return {"ok": True}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": {"message": str(e)}}

    def open_path(self, path: str) -> dict:
        try:
            p = Path(path)
            if not p.exists():
                return {"ok": False, "error": {"message": "路径不存在"}}
            os.startfile(str(p))  # noqa: S606
            return {"ok": True}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": {"message": str(e)}}

    def _row_for(self, path: str) -> dict | None:
        try:
            p = Path(path)
            wanted = norm_key(p)
            for row in self._sessions(p.parent):
                if norm_key(row.get("path", "")) == wanted:
                    return row
        except Exception:
            log.exception("row_for %s", path)
        return None

    def _rows_for(self, paths_in: list[str]) -> list[dict]:
        seen: dict[str, dict] = {}
        for raw in paths_in or []:
            row = self._row_for(str(raw))
            if row:
                seen[row["path"]] = row
        return list(seen.values())

    def classify_override(self, path: str, track: str = "", car: str = "") -> dict:
        """手动指定赛道/车型（只对这个文件生效，写 library.json）。"""
        if not path:
            return {"ok": False, "error": {"message": "缺少文件路径"}}
        if not str(track or "").strip():
            return {"ok": False, "error": {"message": "赛道不能为空"}}
        with self._lock:
            try:
                self._library.set_override(path, track, car)
                row = self._row_for(str(path))
                return {"ok": True, "session": row,
                        "drivers": self._library.driver_names()}
            except Exception as e:  # noqa: BLE001
                log.exception("classify_override")
                return {"ok": False, "error": {"message": f"{type(e).__name__}: {e}"}}

    def clear_override(self, path: str) -> dict:
        with self._lock:
            try:
                self._library.clear_override(path)
                return {"ok": True, "session": self._row_for(str(path))}
            except Exception as e:  # noqa: BLE001
                log.exception("clear_override")
                return {"ok": False, "error": {"message": f"{type(e).__name__}: {e}"}}

    def set_driver(self, paths_in: list[str], name: str = "") -> dict:
        """给一个或多个文件设置车手；name 为空 = 清除。"""
        with self._lock:
            try:
                self._library.set_driver(paths_in or [], name)
                return {"ok": True, "sessions": self._rows_for(paths_in or []),
                        "drivers": self._library.driver_names()}
            except Exception as e:  # noqa: BLE001
                log.exception("set_driver")
                return {"ok": False, "error": {"message": f"{type(e).__name__}: {e}"}}

    def clear_driver(self, paths_in: list[str]) -> dict:
        return self.set_driver(paths_in or [], "")

    def drivers(self) -> dict:
        return {"ok": True, "names": self._library.driver_names()}

    def version(self) -> dict:
        return {"name": APP_NAME, "version": VERSION, "author": AUTHOR}


# ------------------------------------------------------------------ GUI ---
def run_gui() -> int:
    webview = _ensure_pywebview()
    if webview is None:
        return 1
    _init_logging()
    paths.ensure_dirs()
    api = Api()

    ui = paths.ui_dir() / "index.html"
    if not ui.is_file():
        _msgbox(f"找不到界面文件：\n{ui}", title=f"{APP_NAME} · 启动失败")
        return 1

    try:
        screen = webview.screens[0] if getattr(webview, "screens", None) else None
        w = min(1440, int((screen.width if screen else 1440) * 0.92))
        h = min(920, int((screen.height if screen else 900) * 0.92))
    except Exception:
        w, h = 1360, 860
    w, h = max(1120, w), max(720, h)

    try:
        window = webview.create_window(
            f"{APP_NAME} v{VERSION}",
            url=str(ui),
            js_api=api,
            width=w, height=h,
            min_size=(1120, 720),
            background_color="#07080D",
            confirm_close=False,
        )
    except Exception as e:  # noqa: BLE001
        log.exception("create_window failed")
        _msgbox(f"创建窗口失败：\n{type(e).__name__}: {e}\n\n日志：{paths.log_dir()}")
        return 1

    api._window = window
    icon = paths.asset("icon.ico")
    def _save_on_close() -> None:
        try:
            AP.save_settings(api._settings)
        except Exception:
            log.exception("save settings on close failed")

    try:
        window.events.closed += _save_on_close
    except Exception:
        pass

    try:
        webview.start(http_server=True, debug=False,
                      icon=str(icon) if icon.is_file() else None)
    except Exception as e:  # noqa: BLE001
        log.exception("webview.start failed")
        _msgbox("WebView2 启动失败：\n\n"
                f"{type(e).__name__}: {e}\n\n"
                "请安装 Microsoft Edge WebView2 Runtime 后重试。\n"
                f"日志：{paths.log_dir()}", title=f"{APP_NAME} · 启动失败")
        return 1
    try:
        AP.save_settings(api._settings)
    except Exception:
        pass
    return 0


# ----------------------------------------------------------------- 入口 ---
def main(argv: list[str] | None = None) -> int:
    _stdout_guard()
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "--cli":
        return cli.main(args[1:])
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--ld")
    ap.add_argument("--report")
    a, rest = ap.parse_known_args(args)
    if a.self_test:
        return cli.self_test(a.ld, a.report)
    if rest:
        paths.safe_print(f"未知参数：{rest}")
        return 2
    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main())


