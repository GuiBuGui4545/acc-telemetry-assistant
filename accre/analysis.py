"""分析编排：多个 `.ld` → 去重 → 每场切圈 → 双闸门 → 前三 → 1 m 对齐 → 结果。

对外只暴露 :func:`analyze` 与 :class:`AnalysisError`；结果对象负责
payload（给前端）与导出（SVG/PNG/说明）。
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import plot
from . import raster
from .channels import REQUIRED, MissingChannels, required_missing, resample
from .classify import classify_ld, display_name
from .distance import common_length, speed_cum, to_grid
from .lap import LapScan, Segment, find_laps
from .ld_reader import LdFile, acc_ms, acc_time
from .library import Library, norm_key
from .track import lookup_car, lookup_track
from .version import APP_NAME, AUTHOR, COPYRIGHT, VERSION

STEP_M = 1.0


class AnalysisError(Exception):
    def __init__(self, code: str, message: str, detail: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail or {}

    def to_dict(self) -> dict:
        return {"ok": False, "error": {"code": self.code,
                                       "message": self.message,
                                       "detail": self.detail}}


class MultiTrackError(AnalysisError):
    def __init__(self, tracks: list[dict]):
        super().__init__("multi_track", "所选文件不在同一条赛道，请只选同一条赛道",
                         {"tracks": tracks})
        self.tracks = tracks


class NoValidLaps(AnalysisError):
    def __init__(self, sources: list[dict], warnings: list[dict]):
        super().__init__("no_laps", "没有合格计时圈（只有碎片或多圈记录分段）",
                         {"sources": sources, "warnings": warnings})
        self.sources = sources
        self.warnings = warnings


@dataclass
class _Source:
    path: Path
    name: str
    info: dict
    ld: LdFile
    uniform: object
    scan: LapScan
    track: dict
    car: dict
    driver: str = ""
    best_ms: int | None = None
    display: str = ""
    merged_from: list[str] = field(default_factory=list)


@dataclass
class LapData:
    rank: int
    color: str
    dur_raw: float
    dur_ms: int
    dur_str: str
    segment: int
    dist_m: float
    source_name: str
    source_path: str
    axis: np.ndarray
    speed: np.ndarray
    throttle: np.ndarray
    brake: np.ndarray

    def plotlap(self) -> plot.PlotLap:
        return plot.PlotLap(
            rank=self.rank, color=self.color, time_str=self.dur_str,
            segment=self.segment, source_name=self.source_name,
            speed=self.speed, throttle=self.throttle, brake=self.brake,
        )


@dataclass
class Result:
    track: dict
    axis: np.ndarray
    sources: list[dict]
    laps: list[LapData]
    warnings: list[dict]
    elapsed_ms: int
    _axis_map: plot.AxisMap | None = field(default=None, init=False, repr=False,
                                            compare=False)

    @property
    def axis_map(self) -> plot.AxisMap:
        if self._axis_map is None:
            self._axis_map = plot.make_axis_map(
                self.axis, [l.plotlap() for l in self.laps])
        return self._axis_map

    @property
    def app_info(self) -> dict:
        return {"name": APP_NAME, "version": VERSION, "author": AUTHOR}

    def payload(self) -> dict:
        return {
            "ok": True,
            "elapsed_ms": self.elapsed_ms,
            "app": self.app_info,
            "track": self.track,
            "axis": {"distance_m": int(self.axis[-1]), "step_m": STEP_M},
            "sources": self.sources,
            "laps": [{
                "rank": l.rank, "color": l.color, "time_s": float(l.dur_raw),
                "time_ms": l.dur_ms, "time_str": l.dur_str,
                "source": l.source_name, "source_path": l.source_path,
                "segment": l.segment, "distance_m": round(float(l.dist_m), 1),
            } for l in self.laps],
            "charts": self.charts_ui(),
            "warnings": self.warnings,
        }

    def charts_ui(self) -> dict:
        singles = []
        for lap in self.laps:
            pl = lap.plotlap()
            for ch in ("speed", "throttle", "brake"):
                singles.append({
                    "id": f"rank{lap.rank}_{ch}",
                    "rank": lap.rank,
                    "channel": ch,
                    "svg": plot.single_svg(self.axis, pl, ch, plot.SINGLE_UI,
                                           plot.DEFAULT_STYLE, show_header=False,
                                           amap=self.axis_map),
                })
        overlay = plot.overlay_svg(self.axis, [l.plotlap() for l in self.laps],
                                   plot.OVERLAY_UI, plot.DEFAULT_STYLE,
                                   amap=self.axis_map)
        return {"single": singles, "overlay": {"id": "overlay", "svg": overlay}}

    def chart_svg(self, chart_id: str) -> dict:
        """展开图专用大图；按需生成，不参与 analyze payload。"""
        if chart_id == "overlay":
            svg = plot.overlay_svg(self.axis, [l.plotlap() for l in self.laps],
                                   plot.OVERLAY_LARGE, plot.DEFAULT_STYLE,
                                   show_header=False, amap=self.axis_map)
            return {"id": "overlay", "svg": svg,
                    "title": "三圈叠加 · 速度 / 油门 / 刹车"}
        m = re.fullmatch(r"rank(\d+)_(speed|throttle|brake)", str(chart_id))
        if not m:
            raise ValueError(f"未知图表：{chart_id}")
        rank, ch = int(m.group(1)), m.group(2)
        lap = next((l for l in self.laps if l.rank == rank), None)
        if lap is None:
            raise ValueError(f"没有第 {rank} 快圈")
        cfg = plot.CHANNELS[ch]
        svg = plot.single_svg(self.axis, lap.plotlap(), ch, plot.SINGLE_LARGE,
                              plot.DEFAULT_STYLE, show_header=False,
                              amap=self.axis_map)
        return {
            "id": chart_id, "svg": svg,
            "title": f"第 {rank} 快 · {cfg['title']} ({cfg['unit']}) · "
                     f"{lap.dur_str} · 分段 {lap.segment}",
        }

    # ------------------------------------------------------------ export
    def export(self, outdir: Path) -> dict:
        outdir = Path(outdir)
        outdir.mkdir(parents=True, exist_ok=True)
        st = plot.EXPORT_STYLE
        files: list[str] = []
        for lap in self.laps:
            pl = lap.plotlap()
            for ch in ("speed", "throttle", "brake"):
                stem = f"rank{lap.rank}_{ch}"
                svg = plot.single_svg(self.axis, pl, ch, plot.SINGLE_EXPORT, st,
                                      amap=self.axis_map)
                sp = outdir / f"{stem}.svg"
                sp.write_text(svg, encoding="utf-8")
                png = outdir / f"{stem}.png"
                raster.svg_to_png(svg, png, bg=st.bg or "#0B0D12", supersample=2)
                files += [str(sp), str(png)]
        overlay = plot.overlay_svg(self.axis, [l.plotlap() for l in self.laps],
                                   plot.OVERLAY_EXPORT, st, amap=self.axis_map)
        sp = outdir / "overlay.svg"
        sp.write_text(overlay, encoding="utf-8")
        png = outdir / "overlay.png"
        raster.svg_to_png(overlay, png, bg=st.bg or "#0B0D12", supersample=2)
        files += [str(sp), str(png)]
        note = outdir / "_说明.txt"
        note.write_text(self._note(), encoding="utf-8")
        files.append(str(note))
        return {"dir": str(outdir), "files": files}

    def _note(self) -> str:
        lines = [
            f"{APP_NAME} v{VERSION}",
            f"{COPYRIGHT} · {AUTHOR}",
            "",
            f"赛道：{self.track.get('label')}（{self.track.get('key')}）",
            f"公共距离轴：0 .. {int(self.axis[-1])} m（1 m 网格，截到最短圈）",
            "横轴：可变比例（全油门/零刹车直道压缩，踏板变化区展开，"
            "前后保留约 40 m 上下文）；刻度为实际米数。",
            "",
            "三圈（颜色固定：第1紫 / 第2绿 / 第3黄）：",
        ]
        for l in self.laps:
            lines.append(f"  第{l.rank}快  {l.dur_str}  颜色 {l.color}  分段 {l.segment}  "
                         f"里程 {l.dist_m:.0f} m  来源 {l.source_name}")
        lines += ["", "来源文件："]
        for s in self.sources:
            lines.append(f"  {s.get('name')}  （合格 {s.get('valid_laps', '—')}/"
                         f"{s.get('segments', '—')} 段）")
        if self.warnings:
            lines += ["", "警告："]
            for w in self.warnings:
                lines.append(f"  · {w['message']}")
        lines += ["", "说明：横轴为赛道距离；三圈按 1 m 网格对齐并截到最短圈。",
                  "      .ld 的 TIME 分段在多圈记录时无法逐圈切分，已跳过并在警告中说明。"]
        return "\n".join(lines) + "\n"


def _source_payload(s: _Source) -> dict:
    return {
        "ok": True,
        "name": s.name,
        "path": str(s.path),
        "display_name": s.display or s.name,
        "track": s.track["key"],
        "track_label": s.track["label"],
        "track_source": s.info.get("track_source", ""),
        "car": s.car["key"],
        "car_label": s.car["label"],
        "car_source": s.info.get("car_source", ""),
        "driver": s.driver,
        "date": s.info.get("date"),
        "time": s.info.get("time"),
        "segments": len(s.scan.segments),
        "valid_laps": len(s.scan.valid),
        "merged_from": s.merged_from,
        "best_lap_ms": s.best_ms,
        "best_lap_str": acc_time(s.best_ms / 1000.0) if s.best_ms else "",
        "manual": bool(s.info.get("manual")),
        "errors": [],
    }


def _info_for(path: Path, meta: dict | None, lib: Library | None) -> dict:
    info = None
    if meta:
        info = meta.get(norm_key(path)) or meta.get(str(path))
    if info is None:
        override = lib.get_override(path) if lib else None
        info = classify_ld(path, override=override)
    return info


def _content_dedupe(raw_paths: list[Path], lib: Library | None) -> tuple[list[Path], list[str]]:
    """按字节内容去重（同 sha1 只留最新一份）；返回 (保留, 被忽略的文件名)。"""
    if lib is None or len(raw_paths) < 2:
        return raw_paths, []
    dup = lib.duplicates(raw_paths)
    if not dup:
        return raw_paths, []
    kept, ignored = [], []
    for p in raw_paths:
        if norm_key(p) in dup:
            ignored.append(p.name)
        else:
            kept.append(p)
    return kept, ignored


def analyze(paths: list[str | Path], top_n: int = 3,
            meta: dict | None = None,
            library: Library | None = None) -> Result:
    """分析若干 `.ld`。

    ``meta`` 是扫描结果（``norm_key(path) -> classify_ld(...)`` 的字典），
    传了就用里面的赛道/车型/车手，避免重复读文件头；不传就现场识别。
    ``library`` 用来做内容去重与最快圈缓存，可省略（省略则不写用户数据）。
    """
    t_start = time.perf_counter()
    raw_paths: list[Path] = []
    seen = set()
    for p in paths:
        q = Path(p)
        if str(q.resolve()).lower() in seen:
            continue
        seen.add(str(q.resolve()).lower())
        raw_paths.append(q)
    if not raw_paths:
        raise AnalysisError("no_files", "没有选择 .ld 文件")

    raw_paths, ignored_dups = _content_dedupe(raw_paths, library)

    loaded: list[_Source] = []
    failed: list[dict] = []
    need_manual: list[dict] = []
    for p in raw_paths:
        name = p.name
        if not p.is_file():
            failed.append({"ok": False, "name": name, "path": str(p),
                           "error": "文件不存在", "errors": ["文件不存在"]})
            continue
        info = _info_for(p, meta, library)
        if not info.get("ok"):
            item = {"ok": False, "name": name, "path": str(p),
                    "error": info.get("reason") or "认不出赛道，可手动指定",
                    "errors": [info.get("reason") or "认不出赛道"],
                    "need_manual": True}
            failed.append(item)
            need_manual.append(item)
            continue
        try:
            ld = LdFile(str(p), load_only=REQUIRED)
            missing = required_missing(ld)
            if missing:
                raise MissingChannels(missing)
            track_key = info.get("track") or ""
            track = lookup_track(track_key) if track_key else {
                "key": "__unknown__", "label": "未识别赛道",
                "length_m": None, "known": False,
            }
            if not track_key:
                track["key"] = "__unknown__"
            uni = resample(ld)
            scan = find_laps(ld, uni, track["length_m"])
            best_ms = acc_ms(min((s.dur for s in scan.valid), default=0.0)) or None
            if best_ms and library is not None:
                library.remember_best_lap(p, best_ms)
            driver = (meta or {}).get(norm_key(p), {}).get("driver", "") if meta else ""
            if library is not None and not driver:
                driver = library.get_driver(p)
            loaded.append(_Source(
                path=p, name=name, info=info, ld=ld, uniform=uni, scan=scan,
                track=track, car=lookup_car(info.get("car") or ""),
                driver=driver, best_ms=best_ms,
                display=display_name(info, driver),
            ))
        except MissingChannels as e:
            failed.append({"ok": False, "name": name, "path": str(p),
                           "error": "缺少通道：" + ", ".join(e.missing),
                           "errors": ["缺少通道：" + ", ".join(e.missing)]})
        except Exception as e:  # noqa: BLE001
            failed.append({"ok": False, "name": name, "path": str(p),
                           "error": f"{type(e).__name__}: {e}",
                           "errors": [f"{type(e).__name__}: {e}"]})

    if not loaded:
        if need_manual:
            raise AnalysisError(
                "need_manual", "有文件认不出赛道，请先在列表里手动指定",
                {"files": [{"name": x["name"], "path": x["path"]} for x in need_manual]})
        raise AnalysisError("ld_parse_error", "所有文件都无法读取",
                            {"sources": failed})

    # ---- 同场重写去重：同一场只留最完整的一份
    groups: dict[tuple, list[_Source]] = {}
    for s in loaded:
        b = s.scan.bounds
        key = (s.track["key"], s.info.get("car") or "",
               s.info.get("date"), round(b[1], 1) if len(b) > 1 else 0.0)
        groups.setdefault(key, []).append(s)
    kept: list[_Source] = []
    dup_warnings: list[dict] = []
    for key, items in groups.items():
        items.sort(key=lambda x: (x.ld.duration, x.path.stat().st_mtime), reverse=True)
        main = items[0]
        if len(items) > 1:
            main.merged_from = [x.name for x in items[1:]]
            dup_warnings.append({
                "code": "duplicate_sessions",
                "message": f"{len(items)} 个文件属于同一场次，已合并，使用最完整的 {main.name}",
                "detail": {"kept": main.name, "merged": main.merged_from},
            })
        kept.append(main)

    tracks: dict[str, dict] = {}
    for s in kept:
        tracks[s.track["key"]] = s.track
    if len(tracks) > 1:
        raise MultiTrackError(list(tracks.values()))
    track = next(iter(tracks.values()))

    # ---- 汇总合格圈
    candidates: list[tuple[Segment, _Source]] = []
    for s in kept:
        for seg in s.scan.valid:
            candidates.append((seg, s))
    candidates.sort(key=lambda x: x[0].dur)

    warnings: list[dict] = []
    for msg in dup_warnings:
        warnings.append(msg)
    if ignored_dups:
        warnings.append({
            "code": "duplicate_content",
            "message": f"{len(ignored_dups)} 个内容完全相同的文件已忽略："
                       + "、".join(ignored_dups[:3]) + ("…" if len(ignored_dups) > 3 else ""),
            "detail": {"ignored": ignored_dups},
        })
    if any(s.info.get("manual") for s in kept):
        warnings.append({"code": "manual_override",
                         "message": "部分文件的赛道/车型来自手动指定"})
    cars = {s.info.get("car") or "" for s in kept}
    if len(cars) > 1:
        warnings.append({"code": "mixed_cars",
                         "message": "所选文件跨越多个车型，对比仅按圈速，不区分车型条件"})
    if any(not (s.info.get("car") or "") for s in kept):
        warnings.append({"code": "unknown_car",
                         "message": "有文件没认出车型，只影响展示，不参与判定"})
    drivers = {s.driver for s in kept if s.driver}
    if len(drivers) > 1:
        warnings.append({"code": "mixed_drivers",
                         "message": f"所选文件涉及 {len(drivers)} 位车手，对比不区分车手"})
    for s in kept:
        for w in s.scan.warnings:
            ww = dict(w)
            ww["message"] = f"{s.name}：{ww['message']}"
            warnings.append(ww)

    if not candidates:
        raise NoValidLaps([_source_payload(s) for s in kept], warnings)

    chosen = candidates[:top_n]

    # ---- 切片 + 1 m 对齐
    sliced: list[dict] = []
    for seg, s in chosen:
        a, b = s.scan.bounds[seg.index], s.scan.bounds[seg.index + 1]
        t, cols = s.uniform.window(a, b)
        if len(cols.get("SPEED", ())) < 2:
            continue
        speed = cols["SPEED"]
        cum = speed_cum(speed, s.uniform.rate)
        sliced.append({"seg": seg, "src": s, "cum": cum,
                       "speed": speed, "throttle": cols["THROTTLE"],
                       "brake": cols["BRAKE"]})
    if not sliced:
        raise NoValidLaps([_source_payload(s) for s in kept], warnings)

    n_axis = common_length([x["cum"] for x in sliced], STEP_M)
    axis = np.arange(0, n_axis + 1, dtype=float) * STEP_M
    laps: list[LapData] = []
    for rank, x in enumerate(sliced, 1):
        _g, grid = to_grid(x["cum"], {"speed": x["speed"],
                                      "throttle": x["throttle"],
                                      "brake": x["brake"]}, n_axis, STEP_M)
        seg, s = x["seg"], x["src"]
        laps.append(LapData(
            rank=rank,
            color=plot.RANK_COLORS.get(rank, "#8A93A6"),
            dur_raw=seg.dur,
            dur_ms=acc_ms(seg.dur),
            dur_str=acc_time(seg.dur),
            segment=seg.index,
            dist_m=float(x["cum"][-1]),
            source_name=s.name,
            source_path=str(s.path),
            axis=axis,
            speed=grid["speed"],
            throttle=grid["throttle"],
            brake=grid["brake"],
        ))

    min_dist = min(l.dist_m for l in laps)
    if min_dist - n_axis > 0.5:
        warnings.append({"code": "axis_truncated",
                         "message": f"三圈按 1 m 对齐，截到最短圈 {n_axis} m"})
    if any(not s.track["known"] for s in kept):
        warnings.append({"code": "unknown_track",
                         "message": f"赛道 {track['key']} 未收录圈长，里程按数据中位数校验"})

    sources_payload = [_source_payload(s) for s in kept] + failed
    elapsed = int(round((time.perf_counter() - t_start) * 1000))
    return Result(track=track, axis=axis, sources=sources_payload,
                  laps=laps, warnings=warnings, elapsed_ms=elapsed)
