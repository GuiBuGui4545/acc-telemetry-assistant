# ACC MoTeC 助手

跑完一圈 ACC，游戏会在 `Documents\Assetto Corsa Competizione\MoTeC` 下面写一个 `.ld`，
一圈的速度、油门、刹车都在里面。文件是二进制的，想看懂要么开 MoTeC i2，要么自己写解析。

这个就是那个「自己写」的版本。选一下文件夹，它把完整的圈挑出来，按圈速取最快三个，
画成九张单圈图（三圈 × 速度 / 油门 / 刹车）和一张三圈叠在一起的对比图。

写它的原因很简单：练车的时候盯着数字表看不出来哪儿慢，画成曲线一眼就知道
这段直道没跑满、那个弯刹车带多了。全程本地跑，不联网，也不改你的 `.ld`。

![单圈明细](docs/截图/main.png)

![三圈叠加](docs/截图/overlay.png)

![展开图-单圈](docs/截图/lap.png)

![赛道选择](docs/截图/track-select.png)

![识别、车手与筛选](docs/截图/detect-driver.png)

![外观系统](docs/截图/appearance.png)

---

## 打开以后

左边选赛道，右边就是这场跑的圈。它会自己判断哪些是完整圈——里程得对得上官方圈长
（97%–106%），时长不能偏离中位数太远（±25%），两者都过才算数。合格的按圈速排，
取前三；不够三圈就画几圈，一圈都没有会告诉你为什么。

每张卡片是一圈的一个通道，横轴是赛道距离，不是时间。点开能看大图，滚轮缩放、按住拖动。

三圈叠加图最下面那张是刹车，中间油门，上面速度。紫的最快、绿的第二、黄的第三，
这个配色从 v0.1 定下来就没改过。

直道那一段会被压扁到 20% 左右，弯道和踏板变化的地方展开，前后各留 40 米左右——
不然一条长直道就占掉半张图。刻度还是真实米数，不是等距的。

文件识别靠两层：先看 `.ld` 文件头里的赛道和车型，认不出再看文件名。
ACC 的命名不太统一，有 `MIS` 这种缩写，也有乱写的，认不出来可以手动指定。
每个文件可以挂个车手名字，方便同一辆车几个人换着开的时候分开看。

## 装和跑

去 [Releases](https://github.com/GuiBuGui4545/acc-telemetry-assistant/releases) 下安装包，
双击装完直接用。便携版解压就能开。需要 WebView2 Runtime，Win10/11 一般自带。

想改代码的话：

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python run_app.py
```

命令行也能跑：

```powershell
.venv\Scripts\python -m accre.cli list
.venv\Scripts\python -m accre.cli analyze "<file.ld>" --out build\_out
```

## 一些边界

- 只认完整圈。进站、暂停的时候游戏可能把好几圈写进一个分段里，这种分段直接跳过，
  不猜也不硬切，界面上会告诉你跳了几个。
- 三圈按 1 米网格对齐，长的截到最短那圈。
- 缺 `TIME` / `SPEED` / `THROTTLE` / `BRAKE` 的文件会跳过，不会画半张图糊弄你。
- 导出是 10 张 PNG + 10 个 SVG，加一个说明文件。

## 目录

```
accre/     .ld 解析、切圈、距离对齐、出图、CLI
ui/        界面，HTML/CSS/ES 模块
build/     打包脚本（PyInstaller + Inno Setup）
docs/      契约、外观系统、用户手册、更新记录
tests/     单测，缺样本的会 skip
samples/   样本放这里（仓库不带 .ld）
```

## 测试和打包

```powershell
.venv\Scripts\python -m unittest discover -s tests -v
node tests\test_appearance.mjs
```

打包要 PyInstaller 和 Inno Setup：

```powershell
python build\icon_make.py
python build\build_pack.py
python build\build_installer.py
python build\build_portable.py
```

产物在 `build/out/`。构建目录得是纯 ASCII 路径，原因写在 [打包说明](build/打包说明.md) 里了。

## 文档

- [用户手册](docs/用户手册.md)
- [契约](docs/契约.md)
- [外观系统](docs/外观系统.md)
- [更新记录](docs/更新记录.md)

## 许可

MIT，见 [LICENSE](LICENSE)。用到的第三方代码和许可见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

这个工具跟 MoTeC Pty Ltd 没关系，也不是官方产品，名字里的 MoTeC 只是说明它处理的是那种数据。
ACC 和它相关的东西都归 Kunos Simulazioni。
