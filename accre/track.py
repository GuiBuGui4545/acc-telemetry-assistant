"""赛道元数据、车型显示名、`.ld` 文件名解析。

按规划只保留「底层」需要的东西：
* 赛道：key → 显示名 + 官方圈长（**只用于里程闸门校验**，不做弯号/弯表/赛道图）。
* 车型：key → 中文显示名（只做展示，不参与判定）。
* 文件名：``<赛道>-<车型>-<车号>-<日期>-<时间>.ld``。

**坑**：不能用 ``Path.stem`` —— ``…-13.41.58.ld`` 会被当成扩展名 ``.58`` 而丢掉秒数
（旧项目实测 157 个真实文件用 stem 解析成功 0 个）。
"""
from __future__ import annotations

import re
from pathlib import Path

# key -> (显示名, 官方圈长 m)
TRACKS: dict[str, dict] = {
    "barcelona": {"label": "巴塞罗那-加泰罗尼亚", "length_m": 4657},
    "brands_hatch": {"label": "布兰兹哈奇", "length_m": 3916},
    "hungaroring": {"label": "匈牙利环", "length_m": 4381},
    "misano": {"label": "米萨诺", "length_m": 4226},
    "monza": {"label": "蒙扎", "length_m": 5793},
    "paul_ricard": {"label": "保罗·里卡尔", "length_m": 5842},
    "silverstone": {"label": "银石", "length_m": 5891},
    "spa": {"label": "斯帕-弗朗科尔尚", "length_m": 7004},
    "zolder": {"label": "佐尔德", "length_m": 4011},
    "imola": {"label": "伊莫拉", "length_m": 4909},
    "zandvoort": {"label": "赞德福特", "length_m": 4259},
    "mount_panorama": {"label": "帕诺拉马山", "length_m": 6213},
    "nurburgring": {"label": "纽博格林GP", "length_m": 5137},
    "suzuka": {"label": "铃鹿", "length_m": 5807},
    "laguna_seca": {"label": "拉古纳塞卡", "length_m": 3602},
    "kyalami": {"label": "卡拉米", "length_m": 4522},
    "oulton_park": {"label": "奥尔顿公园", "length_m": 4307},
    "donington": {"label": "多宁顿公园", "length_m": 4020},
    "snetterton": {"label": "斯奈特顿", "length_m": 4779},
    "indianapolis": {"label": "印第安纳波利斯", "length_m": 4167},
    "watkins_glen": {"label": "沃特金斯格伦", "length_m": 5552},
    "cota": {"label": "美洲赛道", "length_m": 5513},
    "valencia": {"label": "里卡多·托尔莫", "length_m": 4005},
    "red_bull_ring": {"label": "红牛环", "length_m": 4318},
}

# key -> (中文名, 组别)；只做展示
CARS: dict[str, dict[str, str]] = {
    "amr_v12_vantage_gt3": {"label": "马丁 V12 GT3", "class": "GT3"},
    "amr_v8_vantage_gt3": {"label": "马丁 V8 GT3", "class": "GT3"},
    "audi_r8_lms": {"label": "奥迪 R8 LMS", "class": "GT3"},
    "audi_r8_lms_evo": {"label": "奥迪 R8 Evo", "class": "GT3"},
    "audi_r8_lms_evo_ii": {"label": "奥迪 R8 Evo2", "class": "GT3"},
    "bentley_continental_gt3_2016": {"label": "宾利欧陆 '16", "class": "GT3"},
    "bentley_continental_gt3_2018": {"label": "宾利欧陆 '18", "class": "GT3"},
    "bmw_m4_gt3": {"label": "宝马 M4 GT3", "class": "GT3"},
    "bmw_m6_gt3": {"label": "宝马 M6 GT3", "class": "GT3"},
    "ferrari_296_gt3": {"label": "法拉利 296 GT3", "class": "GT3"},
    "ferrari_488_gt3": {"label": "法拉利 488 GT3", "class": "GT3"},
    "ferrari_488_gt3_evo": {"label": "法拉利 488 Evo", "class": "GT3"},
    "ford_mustang_gt3": {"label": "福特野马 GT3", "class": "GT3"},
    "honda_nsx_gt3": {"label": "本田 NSX GT3", "class": "GT3"},
    "honda_nsx_gt3_evo": {"label": "本田 NSX Evo", "class": "GT3"},
    "jaguar_g3": {"label": "捷豹 G3", "class": "GT3"},
    "lamborghini_gallardo_rex": {"label": "盖拉多 R-EX", "class": "GT3"},
    "lamborghini_huracan_gt3": {"label": "兰博基尼小牛 GT3", "class": "GT3"},
    "lamborghini_huracan_gt3_evo": {"label": "兰博基尼 Evo", "class": "GT3"},
    "lamborghini_huracan_gt3_evo2": {"label": "兰博基尼 Evo2", "class": "GT3"},
    "lexus_rc_f_gt3": {"label": "凌志 RC F GT3", "class": "GT3"},
    "mclaren_650s_gt3": {"label": "迈凯伦 650S GT3", "class": "GT3"},
    "mclaren_720s_gt3": {"label": "迈凯伦 720S GT3", "class": "GT3"},
    "mclaren_720s_gt3_evo": {"label": "迈凯伦 720S Evo", "class": "GT3"},
    "mercedes_amg_gt3": {"label": "奔驰 AMG GT3 '15", "class": "GT3"},
    "mercedes_amg_gt3_evo": {"label": "奔驰 AMG GT3 '20", "class": "GT3"},
    "nissan_gt_r_gt3_2017": {"label": "日产 GT-R '17", "class": "GT3"},
    "nissan_gt_r_gt3_2018": {"label": "日产 GT-R '18", "class": "GT3"},
    "porsche_991_gt3_r": {"label": "保时捷 991 GT3 R", "class": "GT3"},
    "porsche_991ii_gt3_r": {"label": "保时捷 991.2", "class": "GT3"},
    "porsche_992_gt3_r": {"label": "保时捷 992 GT3 R", "class": "GT3"},
    "alpine_a110_gt4": {"label": "Alpine A110 GT4", "class": "GT4"},
    "amr_v8_vantage_gt4": {"label": "马丁 V8 GT4", "class": "GT4"},
    "audi_r8_gt4": {"label": "奥迪 R8 GT4", "class": "GT4"},
    "bmw_m4_gt4": {"label": "宝马 M4 GT4", "class": "GT4"},
    "chevrolet_camaro_gt4r": {"label": "雪佛兰科迈罗 GT4", "class": "GT4"},
    "ginetta_g55_gt4": {"label": "Ginetta G55 GT4", "class": "GT4"},
    "ktm_xbow_gt4": {"label": "KTM X-Bow GT4", "class": "GT4"},
    "maserati_mc_gt4": {"label": "玛莎拉蒂 GT MC", "class": "GT4"},
    "mclaren_570s_gt4": {"label": "迈凯伦 570S GT4", "class": "GT4"},
    "mercedes_amg_gt4": {"label": "奔驰 AMG GT4", "class": "GT4"},
    "porsche_718_cayman_gt4_mr": {"label": "保时捷 718 Cayman", "class": "GT4"},
    "ferrari_488_challenge_evo": {"label": "法拉利 488 Challenge Evo", "class": "挑战车"},
    "lamborghini_huracan_st_evo2": {"label": "兰博基尼 ST Evo2", "class": "挑战车"},
    "porsche_992_gt3_cup": {"label": "保时捷 992 Cup", "class": "杯赛"},
    "bmw_m2_cs_racing": {"label": "宝马 M2 CS Racing", "class": "其他"},
}

# 文件名/文件头里的赛道缩写，归一化后比较（小写、去空格/下划线/连字符/点）
TRACK_ALIASES: dict[str, str] = {
    "mis": "misano", "misano": "misano",
    "spa": "spa", "spafrancorchamps": "spa",
    "mon": "monza", "monza": "monza",
    "imo": "imola", "imola": "imola",
    "zol": "zolder", "zolder": "zolder",
    "brh": "brands_hatch", "brands": "brands_hatch", "brandsh": "brands_hatch",
    "sil": "silverstone", "silver": "silverstone",
    "pri": "paul_ricard", "paulricard": "paul_ricard", "ricard": "paul_ricard",
    "zan": "zandvoort", "zandvoort": "zandvoort",
    "suz": "suzuka", "suzuka": "suzuka",
    "nur": "nurburgring", "nurburgring": "nurburgring", "nurb": "nurburgring",
    "lag": "laguna_seca", "laguna": "laguna_seca", "lagunaseca": "laguna_seca",
    "kya": "kyalami", "kyalami": "kyalami",
    "oul": "oulton_park", "oulton": "oulton_park", "oultonpark": "oulton_park",
    "don": "donington", "donington": "donington",
    "sne": "snetterton", "snetterton": "snetterton",
    "ind": "indianapolis", "indy": "indianapolis", "indianapolis": "indianapolis",
    "wgl": "watkins_glen", "watkins": "watkins_glen", "watkinsglen": "watkins_glen",
    "cot": "cota", "cota": "cota",
    "val": "valencia", "valencia": "valencia",
    "rbr": "red_bull_ring", "redbull": "red_bull_ring", "redbullring": "red_bull_ring",
    "bar": "barcelona", "barca": "barcelona", "barcelona": "barcelona",
    "hun": "hungaroring", "hungaroring": "hungaroring",
    "pan": "mount_panorama", "panorama": "mount_panorama", "bathurst": "mount_panorama",
}

# 车型常见写法（归一化后比较）。完整 key 和「去掉厂商前缀」的形式会自动补进来。
CAR_ALIASES: dict[str, str] = {
    "296gt3": "ferrari_296_gt3",
    "488gt3": "ferrari_488_gt3",
    "488gt3evo": "ferrari_488_gt3_evo",
    "huracangt3": "lamborghini_huracan_gt3",
    "huracanevo": "lamborghini_huracan_gt3_evo",
    "huracanevo2": "lamborghini_huracan_gt3_evo2",
    "huracan": "lamborghini_huracan_gt3",
    "m4gt3": "bmw_m4_gt3",
    "m6gt3": "bmw_m6_gt3",
    "m2csracing": "bmw_m2_cs_racing",
    "991gt3r": "porsche_991_gt3_r",
    "991iigt3r": "porsche_991ii_gt3_r",
    "992gt3r": "porsche_992_gt3_r",
    "992cup": "porsche_992_gt3_cup",
    "718cayman": "porsche_718_cayman_gt4_mr",
    "720sgt3": "mclaren_720s_gt3",
    "720sgt3evo": "mclaren_720s_gt3_evo",
    "650sgt3": "mclaren_650s_gt3",
    "570sgt4": "mclaren_570s_gt4",
    "amggt3": "mercedes_amg_gt3",
    "amggt3evo": "mercedes_amg_gt3_evo",
    "amggt4": "mercedes_amg_gt4",
    "v8vantagegt3": "amr_v8_vantage_gt3",
    "v12vantagegt3": "amr_v12_vantage_gt3",
    "v8vantagegt4": "amr_v8_vantage_gt4",
    "r8lms": "audi_r8_lms",
    "r8lmsevo": "audi_r8_lms_evo",
    "r8lmsevo2": "audi_r8_lms_evo_ii",
    "r8gt4": "audi_r8_gt4",
    "nsxgt3": "honda_nsx_gt3",
    "nsxgt3evo": "honda_nsx_gt3_evo",
    "gtrgt3": "nissan_gt_r_gt3_2018",
    "rcfgt3": "lexus_rc_f_gt3",
    "gallardo": "lamborghini_gallardo_rex",
    "continentalgt3": "bentley_continental_gt3_2018",
    "mustanggt3": "ford_mustang_gt3",
    "camarogt4": "chevrolet_camaro_gt4r",
    "g55gt4": "ginetta_g55_gt4",
    "xbowgt4": "ktm_xbow_gt4",
    "mcgt4": "maserati_mc_gt4",
    "a110gt4": "alpine_a110_gt4",
    "jaguarg3": "jaguar_g3",
    "488challenge": "ferrari_488_challenge_evo",
    "huracanst": "lamborghini_huracan_st_evo2",
}

# 太泛的词不能当别名（否则「GT3」会把所有 GT3 都匹配上）
_GENERIC_CAR_TOKENS = {"gt3", "gt4", "g3", "lms", "evo", "evo2", "cup", "racing"}


def normalize_token(text: str) -> str:
    """归一化关键词：小写，只留字母/数字/汉字。"""
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", str(text or "").lower())


def _build_alias_tables() -> tuple[dict[str, str], dict[str, str]]:
    tracks = dict(TRACK_ALIASES)
    for key in TRACKS:
        tracks.setdefault(normalize_token(key), key)
    cars = dict(CAR_ALIASES)
    for key in CARS:
        norm = normalize_token(key)
        cars.setdefault(norm, key)
        parts = key.split("_")
        if len(parts) >= 3:
            short = normalize_token("_".join(parts[1:]))
            if len(short) >= 4 and short not in _GENERIC_CAR_TOKENS:
                cars.setdefault(short, key)
    return tracks, cars


_TRACK_TABLE, _CAR_TABLE = _build_alias_tables()


def _match(text: str, table: dict[str, str], limit: int = 3) -> list[dict]:
    hay = normalize_token(text)
    if not hay:
        return []
    best: dict[str, dict] = {}
    for alias, key in table.items():
        if len(alias) < 3 or alias not in hay:
            continue
        cur = best.get(key)
        if cur is None or len(alias) > len(cur["matched"]):
            best[key] = {"key": key, "matched": alias, "score": len(alias)}
    return sorted(best.values(), key=lambda h: h["score"], reverse=True)[:limit]


def match_track(text: str, limit: int = 3) -> list[dict]:
    """从任意文本里找赛道关键词；返回按匹配长度排序的候选。"""
    return _match(text, _TRACK_TABLE, limit)


def match_car(text: str, limit: int = 3) -> list[dict]:
    """从任意文本里找车型关键词；返回按匹配长度排序的候选。"""
    return _match(text, _CAR_TABLE, limit)


def lookup_track_alias(text: str) -> dict | None:
    hits = match_track(text, limit=1)
    if not hits:
        return None
    out = lookup_track(hits[0]["key"])
    out["matched"] = hits[0]["matched"]
    return out


def lookup_car_alias(text: str) -> dict | None:
    hits = match_car(text, limit=1)
    if not hits:
        return None
    out = lookup_car(hits[0]["key"])
    out["matched"] = hits[0]["matched"]
    return out


_LD_RE = re.compile(
    r"^(?P<track>[a-z0-9_]+)-(?P<car>.+?)-(?P<num>\d+)-"
    r"(?P<date>\d{4}\.\d{2}\.\d{2})-(?P<time>\d{2}\.\d{2}\.\d{2})$",
    re.IGNORECASE,
)


def _strip_ld(name: str) -> str:
    """去掉 ``.ld`` 后缀；**不能用 Path.stem**（见模块 docstring）。"""
    s = Path(str(name)).name
    return s[:-3] if s.lower().endswith(".ld") else s


def parse_ld_name(name: str) -> dict:
    """拆 ``<赛道>-<车型>-<车号>-<日期>-<时间>.ld``；失败返回 ``ok=False``。"""
    stem = _strip_ld(str(name))
    m = _LD_RE.match(stem)
    if not m:
        return {"ok": False, "stem": stem,
                "reason": f"文件名不符合 <赛道>-<车型>-<车号>-<日期>-<时间>：{stem}"}
    d = m.groupdict()
    return {
        "ok": True,
        "stem": stem,
        "track": d["track"].strip().lower(),
        "car": d["car"].strip().lower(),
        "num": int(d["num"]),
        "date": d["date"],
        "time": d["time"].replace(".", ":"),
        "when": f"{d['date']} {d['time'].replace('.', ':')}",
    }


def lookup_track(key: str) -> dict:
    k = (key or "").strip().lower()
    hit = TRACKS.get(k)
    if hit:
        return {"key": k, "label": hit["label"], "length_m": hit["length_m"], "known": True}
    return {"key": k, "label": k or "（无赛道）", "length_m": None, "known": False}


def lookup_car(key: str) -> dict:
    k = (key or "").strip().lower().replace("-", "_").replace(" ", "_")
    hit = CARS.get(k)
    if hit:
        return {"key": k, "label": hit["label"], "class": hit["class"], "known": True}
    for name, v in CARS.items():
        if name in k or k in name:
            return {"key": name, "label": v["label"], "class": v["class"],
                    "known": True, "matched_by": "包含匹配"}
    return {"key": k, "label": k or "（无车型）", "class": "其他", "known": False}


def track_label(key: str) -> str:
    return lookup_track(key)["label"]


def car_label(key: str) -> str:
    return lookup_car(key)["label"]
