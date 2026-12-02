# samples

回归样本 **不复制进仓库**：单个 `.ld` 约 10–80 MB，且是用户自己的遥测数据。

测试默认从下面这个目录取样本：

```
%USERPROFILE%\Documents\Assetto Corsa Competizione\MoTeC
```

也可以用环境变量指定：

```powershell
$env:ACCRE_MOTEC_DIR = 'D:\some\MoTeC'
python -m unittest discover -s tests -v
```

当前基线（2026-10-25）：

| 文件 | 分段 | 合格圈 | 前三 |
|---|---|---|---|
| `misano-ferrari_296_gt3-7-2026.10.25-18.47.32.ld` | 12 | 7 | 1:36.220 / 1:36.875 / 1:37.150 |
| `nurburgring-ferrari_296_gt3-13-2026.10.22-21.45.22.ld` | 22 | 18 | 1:57.195 / 1:57.490 / 1:57.535 |
| `misano-ferrari_296_gt3-1-2026.10.25-18.17.02.ld` | 3 | 1 | 1:41.987 |

样本缺失时测试会 skip，不会伪造基线。
