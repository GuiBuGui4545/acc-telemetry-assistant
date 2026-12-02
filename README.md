# ACC MoTeC 助手

把 ACC（Assetto Corsa Competizione）导出的 `.ld` 遥测文件读进来，自动挑出 **3 个最快圈**，
画成 **9 张单圈图 + 1 张三圈叠加图**（速度 / 油门 / 刹车），并支持 PNG / SVG 导出。

不是 MoTeC i2 的替代品，也不联网、不改你的原始数据——只做「读进来、对齐好、画出来」。

![单圈明细](docs/截图/main.png)

![三圈叠加](docs/截图/overlay.png)

![展开图-单圈](docs/截图/lap.png)

![赛道选择](docs/截图/track-select.png)

![识别、车手与筛选](docs/截图/detect-driver.png)

![外观系统](docs/截图/appearance.png)

---

## 功能

- **自动选圈**：按「里程≈官方圈长 + 时长中位数」双闸门筛出合格整圈，按圈速取前三；
  不足三圈按实际画，0 圈会说明原因。
- **9 张单圈图**：3 圈 × 速度 / 油门 / 刹车，横轴是赛道距离（1 m 网格，跨圈截到最短）。
- **三圈叠加图**：速度 / 油门 / 刹车三行，三圈三色（最快紫 `#A78BFA`、第二绿 `#34D399`、
  第三黄 `#FACC15`），三行纵轴独立对齐。
- **可变横轴**：全油门 / 零刹车的直道压缩到约 20% 权重，弯道与踏板变化区展开，
  前后各保留约 40 m 上下文；刻度仍是实际米数。
- **展开图**：卡片是缩略图，点开走独立大图（单圈 2850×520、叠加 5200×800），
  支持滚轮缩放（100%–800%）、拖动、「适应」。
- **松散识别**：文件名 + `.ld` 文件头关键词双通道；认不出可以手动指定赛道 / 车型。
- **车手与筛选**：每个文件可挂车手（单个或批量），支持赛道 → 车型 → 车手多层筛选。
- **去重**：内容完全相同的重复文件默认隐藏（只隐藏，不删除）。
- **外观系统**：6 个颜色角色、6 套暗色预设、毛玻璃 / 透明度 / 背景模糊 / 遮罩、背景图；
  配色 JSON 可导入导出。
- **导出**：10 张 PNG（叠加图 3200×1024）+ 10 个 SVG + `_说明.txt`。
- **同场合并**：同一场 ACC 会写多个 `.ld`，同时选中会自动合并，只用最完整的那份。

---

## 快速开始

需要 **Python 3.12+** 和 **Microsoft Edge WebView2 Runtime**（Windows 10/11 通常自带）。

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python run_app.py
```

默认扫描 `%USERPROFILE%\Documents\Assetto Corsa Competizione\MoTeC`，也可以在界面里
「选择文件夹」换目录。

### 命令行

```powershell
.venv\Scripts\python -m accre.cli list
.venv\Scripts\python -m accre.cli analyze "<file.ld>" --out build\_out
.venv\Scripts\python -m accre.cli self-test --report build\_selftest.json
```

---

## 判定与限制

- **只认完整圈**：里程在官方圈长的 97%–106% 之间，且时长在中位数 ±25% 内。
- `.ld` 的 `TIME` 分段在某些场次不是一圈一段（进站 / 暂停会合并多圈），
  这类分段会被跳过并计数，**不猜、不硬切**。
- 三圈按 1 m 网格对齐，**截到最短圈**。
- 单圈图横轴是赛道距离（m），不是时间。
- 缺 `TIME` / `SPEED` / `THROTTLE` / `BRAKE` 的文件会被跳过并提示。

---

## 目录

```
accre/        .ld 解析、切圈、距离对齐、SVG 出图、pywebview 外壳、CLI
ui/           前端（HTML / CSS / ES 模块 + 外观系统）
build/        PyInstaller spec / Inno Setup / 打包脚本 / 图标
docs/         契约、外观系统、用户手册、更新记录
tests/        unittest + Node 外观单测（样本缺失时 skip）
samples/      样本放置说明（仓库不附带任何 .ld 数据）
```

---

## 测试

```powershell
.venv\Scripts\python -m unittest discover -s tests -v
node tests\test_appearance.mjs
```

部分用例依赖本地 `.ld` 样本，样本缺失时自动 skip。

---

## 构建

```powershell
python build\icon_make.py          # 图标
python build\build_pack.py         # exe（onedir）
python build\build_installer.py    # 安装包
python build\build_portable.py     # 便携 zip
```

产物在 `build/out/`。构建走 ASCII 中转目录，原因与坑见
[打包说明](build/打包说明.md)。

---

## 文档

- [用户手册](docs/用户手册.md)
- [契约](docs/契约.md) —— 模块 / API / schema
- [外观系统](docs/外观系统.md)
- [更新记录](docs/更新记录.md)

---

## 许可与声明

MIT © 2026 GuiBuGui4545，第三方许可见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

本项目是非官方工具，与 MoTeC Pty Ltd 无关联；「MoTeC」是其各自权利人的商标，
此处仅用于说明数据来源与用途。Assetto Corsa Competizione 及其相关内容归 Kunos Simulazioni 所有。
