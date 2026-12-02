"""命令行入口：列会话 / 分析导出 / 自检（无窗口）。

    python -m accre.cli list [--dir DIR] [--json]
    python -m accre.cli analyze <ld…> [--out DIR] [--top 3] [--no-export] [--json]
    python -m accre.cli self-test [--ld PATH] [--report PATH]
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

from .analysis import AnalysisError, MultiTrackError, NoValidLaps, analyze
from .paths import default_motec_dir, safe_print
from .track import car_label, lookup_track, parse_ld_name
from .version import APP_NAME, VERSION

EXIT_OK, EXIT_ERR, EXIT_NO_LAPS = 0, 1, 2


def _utf8() -> None:
    try:
        if sys.stdout is not None:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def list_sessions(directory: Path, library=None) -> list[dict]:
    """扫描目录里的 .ld，返回带识别结果/车手/重复标记的会话行。

    识别走 :func:`accre.classify.classify_ld`（文件名 + 文件头关键词）；
    手动指定与车手来自 :class:`accre.library.Library`。
    """
    from .classify import classify_ld, display_name
    from .ld_reader import acc_time
    from .library import Library, norm_key

    lib = library if library is not None else Library.load()
    rows: list[dict] = []
    if not directory.is_dir():
        return rows
    files = sorted(directory.glob("*.ld"))
    dup_map = lib.duplicates(files)
    names = {norm_key(p): p.name for p in files}
    for p in files:
        info = classify_ld(p, override=lib.get_override(p))
        try:
            mt = p.stat().st_mtime
            size = p.stat().st_size / 1e6
        except OSError:
            continue
        key = norm_key(p)
        driver = lib.get_driver(p)
        best_ms = lib.best_lap(p)
        rep_key = dup_map.get(key, "")
        rows.append({
            "ok": bool(info.get("ok")),
            "name": p.name,
            "path": str(p),
            "display_name": display_name(info, driver),
            "track": info.get("track") or None,
            "track_label": info.get("track_label") or "",
            "track_source": info.get("track_source") or "",
            "car": info.get("car") or None,
            "car_label": info.get("car_label") or "",
            "car_source": info.get("car_source") or "",
            "driver": driver,
            "date": info.get("date"),
            "time": info.get("time"),
            "num": info.get("num"),
            "size_mb": round(size, 1),
            "mtime": mt,
            "confidence": info.get("confidence") or "none",
            "evidence": info.get("evidence") or [],
            "candidates": info.get("candidates") or {"tracks": [], "cars": []},
            "manual": bool(info.get("manual")),
            "reason": info.get("reason", ""),
            "is_dup": bool(rep_key),
            "dup_of": names.get(rep_key, ""),
            "dup_key": rep_key,
            "best_lap_ms": best_ms,
            "best_lap_str": acc_time(best_ms / 1000.0) if best_ms else "",
            "analyzed": bool(best_ms),
        })
    rows.sort(key=lambda r: r["mtime"], reverse=True)
    return rows


def cmd_list(a) -> int:
    d = Path(a.dir) if a.dir else default_motec_dir()
    rows = list_sessions(d)
    if a.json:
        safe_print(json.dumps(rows, ensure_ascii=False, indent=1))
        return EXIT_OK
    safe_print(f"遥测目录  {d}")
    safe_print(f"共 {len(rows)} 个 .ld")
    for r in rows:
        dup = "  [重复]" if r["is_dup"] else ""
        driver = f"  车手 {r['driver']}" if r["driver"] else ""
        if r["ok"]:
            safe_print(f"  {r['name']}  {r['track_label']} · {r['car_label'] or '未知车型'} · "
                       f"{r['size_mb']}MB{driver}{dup}")
        else:
            safe_print(f"  {r['name']}  ✗ {r['reason']}{dup}")
    return EXIT_OK


def cmd_analyze(a) -> int:
    from .classify import classify_ld
    from .library import Library, norm_key

    lib = Library.load()
    meta = {}
    for raw in a.files:
        p = Path(raw)
        info = classify_ld(p, override=lib.get_override(p))
        info["driver"] = lib.get_driver(p)
        meta[norm_key(p)] = info
    try:
        res = analyze(a.files, top_n=a.top, meta=meta, library=lib)
    except NoValidLaps as e:
        safe_print("没有合格计时圈：")
        for s in e.sources:
            if s.get("ok"):
                safe_print(f"  {s['name']}  合格 {s['valid_laps']}/{s['segments']} 段")
            else:
                safe_print(f"  {s['name']}  ✗ {s.get('error')}")
        for w in e.warnings:
            safe_print(f"  · {w['message']}")
        return EXIT_NO_LAPS
    except MultiTrackError as e:
        safe_print(e.message)
        for t in e.tracks:
            safe_print(f"  · {t.get('label')}（{t.get('key')}）")
        return EXIT_ERR
    except AnalysisError as e:
        safe_print(f"{e.code}: {e.message}")
        return EXIT_ERR

    safe_print(f"{APP_NAME} v{VERSION}")
    safe_print(f"赛道  {res.track['label']}（{res.track['key']}）"
               f"{'' if res.track['known'] else '  [圈长未收录]'}")
    safe_print(f"耗时  {res.elapsed_ms} ms")
    for s in res.sources:
        if s.get("ok"):
            extra = f"  合并 {', '.join(s['merged_from'])}" if s.get("merged_from") else ""
            safe_print(f"  {s['name']}  合格 {s['valid_laps']}/{s['segments']} 段{extra}")
        else:
            safe_print(f"  {s['name']}  ✗ {s.get('error')}")
    safe_print("")
    safe_print("前三：")
    for l in res.laps:
        safe_print(f"  第{l.rank}快  {l.dur_str}  {l.color}  分段 {l.segment}  "
                   f"{l.dist_m:.0f}m  {l.source_name}")
    for w in res.warnings:
        safe_print(f"  ! {w['message']}")

    if a.json:
        payload = res.payload()
        payload.pop("charts", None)
        safe_print(json.dumps(payload, ensure_ascii=False, indent=1))

    if not a.no_export:
        out = Path(a.out) if a.out else (Path.cwd() / "accre_out")
        info = res.export(out)
        safe_print(f"\n导出  {info['dir']}  ({len(info['files'])} 个文件)")
    return EXIT_OK


def self_test(ld: str | Path | None = None, report: str | Path | None = None) -> int:
    """跑一遍完整链路并断言；返回 0/1。供 --self-test 与打包后验证用。"""
    _utf8()
    t0 = time.perf_counter()
    report_path = Path(report) if report else None
    rep: dict = {"ok": False, "version": VERSION, "app": APP_NAME}
    try:
        if ld:
            targets = [Path(ld)]
        else:
            cands = sorted(default_motec_dir().glob("*.ld"),
                           key=lambda p: p.stat().st_mtime, reverse=True)
            if not cands:
                raise RuntimeError(f"遥测目录里没有 .ld：{default_motec_dir()}")
            # 最新那个可能是只有十几个通道的快照文件；多试几个再判失败
            targets = cands[:8]
        errors: list[str] = []
        res = None
        target = targets[0]
        for cand in targets:
            target = cand
            try:
                res = analyze([cand])
                break
            except AnalysisError as exc:
                errors.append(f"{cand.name}: {exc.code} {exc.message}")
        if res is None:
            raise RuntimeError("候选文件都无法分析：" + "；".join(errors))
        rep["ld"] = str(target)
        res = analyze([target])
        rep.update({
            "track": res.track,
            "segments": res.sources[0].get("segments") if res.sources else None,
            "valid_laps": res.sources[0].get("valid_laps") if res.sources else None,
            "selected_laps": len(res.laps),
            "top3": [l.dur_str for l in res.laps],
            "charts": 3 * len(res.laps) + 1,
        })
        charts = res.charts_ui()
        assert len(charts["single"]) == 3 * len(res.laps), "单圈图数量不对"
        assert charts["overlay"]["svg"].startswith("<svg"), "叠加图 SVG 不对"
        json.dumps(res.payload(), ensure_ascii=False)

        from . import plot, raster
        svg = plot.overlay_svg(res.axis, [l.plotlap() for l in res.laps],
                               plot.OVERLAY_EXPORT, plot.EXPORT_STYLE)
        with tempfile.TemporaryDirectory() as td:
            png = Path(td) / "overlay.png"
            w, h = raster.svg_to_png(svg, png, bg="#0B0D12", supersample=2)
            assert (w, h) == (3200, 1024), f"PNG 尺寸 {w}x{h}"
            assert png.stat().st_size > 5000, "PNG 过小"
            rep["png"] = {"w": w, "h": h, "bytes": png.stat().st_size}
        import numpy as np
        for l in res.laps:
            assert len(l.axis) == len(l.speed) == len(l.throttle) == len(l.brake)
            assert np.all(np.isfinite(l.speed))
        rep["ok"] = True
        rep["elapsed_ms"] = int(round((time.perf_counter() - t0) * 1000))
        safe_print(f"自检通过  {target.name}  "
                   f"合格 {rep['valid_laps']} 圈 · 选中 {rep['selected_laps']} 圈  "
                   f"前三 {', '.join(rep['top3'])}  {rep['elapsed_ms']} ms")
        rc = EXIT_OK
    except Exception as e:  # noqa: BLE001
        rep["error"] = f"{type(e).__name__}: {e}"
        rep["elapsed_ms"] = int(round((time.perf_counter() - t0) * 1000))
        safe_print(f"自检失败  {rep['error']}")
        rc = EXIT_ERR
    if report_path:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(rep, ensure_ascii=False, indent=1),
                               encoding="utf-8")
    return rc


def cmd_self_test(a) -> int:
    return self_test(a.ld, a.report)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="accre", description=f"{APP_NAME} v{VERSION}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("list", help="列出 .ld 会话")
    p.add_argument("--dir")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("analyze", help="分析并导出 10 张图")
    p.add_argument("files", nargs="+")
    p.add_argument("--out")
    p.add_argument("--top", type=int, default=3)
    p.add_argument("--no-export", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_analyze)

    p = sub.add_parser("self-test", help="无窗口自检")
    p.add_argument("--ld")
    p.add_argument("--report")
    p.set_defaults(func=cmd_self_test)
    return ap


def main(argv: list[str] | None = None) -> int:
    _utf8()
    ap = build_parser()
    a = ap.parse_args(argv)
    return int(a.func(a))


if __name__ == "__main__":
    raise SystemExit(main())
