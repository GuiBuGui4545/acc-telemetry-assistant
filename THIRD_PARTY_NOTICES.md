# 第三方许可与署名

本软件（ACC MoTeC 助手）以 MIT 许可发布，署名 **GuiBuGui4545**，见 `LICENSE`。

下面列出随软件分发或移植了代码的第三方组件。

---

## dsh-ui-appearance（移植外观设计系统）

- 项目：https://github.com/TQSY114514/dsh-ui-appearance
- 版本：0.1.25
- 许可：MIT，Copyright (c) 2026 TQSY114514
- 移植位置：`ui/appearance.js` 的 6 色角色、暗色预设、`mixHex`/`withAlpha`/
  `contrastRatio`/`a11yLabelStep` 等纯逻辑，以及配色方案 JSON 格式。
- 说明：本软件**不加载**该 DSH WebUI 插件，只复用其纯逻辑；插件本身仍只服务
  DeepSeek Harness WebUI/Desktop。

```
MIT License

Copyright (c) 2026 TQSY114514

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## pywebview

- 项目：https://github.com/r0x0r/pywebview
- 许可：BSD 3-Clause，Copyright (c) 2014-2017, Roman Sirokov
- 用途：桌面窗口 + WebView2 + JS↔Python 桥。

```
Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

* Redistributions of source code must retain the above copyright notice, this
  list of conditions and the following disclaimer.
* Redistributions in binary form must reproduce the above copyright notice,
  this list of conditions and the following disclaimer in the documentation
  and/or other materials provided with the distribution.
* Neither the name of the copyright holder nor the names of its contributors
  may be used to endorse or promote products derived from this software
  without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
POSSIBILITY OF SUCH DAMAGE.
```

---

## 其他运行时依赖（未修改，随 onedir 分发）

| 组件 | 许可 | 项目 |
|---|---|---|
| pythonnet / clr_loader | MIT | https://github.com/pythonnet/pythonnet |
| bottle | MIT | https://github.com/bottlepy/bottle |
| proxy_tools | MIT | https://pypi.org/project/proxy-tools/ |
| cffi / pycparser | MIT / BSD-3-Clause | https://cffi.readthedocs.io/ |
| numpy | BSD-3-Clause | https://numpy.org/ |
| Pillow | HPND | https://python-pillow.org/ |
| Microsoft Edge WebView2 Runtime | Microsoft 许可 | 系统组件，不随包分发 |
