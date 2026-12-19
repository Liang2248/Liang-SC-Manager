# 第三方组件

Liang SC Manager 是独立社区工具。StarCraft II 为其权利人的商标。版本以 [构建依赖锁](requirements-lock.txt) 和具体构建清单为准。

| 组件 | 用途 | 上游许可与源码 |
| --- | --- | --- |
| CPython 3.13 | Python 运行时、标准库和随附组件 | [PSF License 及相关声明](https://docs.python.org/3.13/license.html) |
| PySide6 Essentials、Shiboken6、Qt 6.9.2 | 桌面窗口和控件 | [Qt for Python 许可](https://doc.qt.io/qtforpython-6/licenses.html) · [Qt 源码归档](https://download.qt.io/archive/qt/6.9/6.9.2/) · [LGPLv3](https://www.gnu.org/licenses/lgpl-3.0.html) |
| sc2reader 1.9.0 | 录像协议与资源 | [MIT](https://github.com/ggtracker/sc2reader) |
| mpyq 0.2.5 | MPQ 容器 | [上游许可](https://github.com/eagleflo/mpyq) |
| Pillow | sc2reader 依赖 | [MIT-CMU 和附带组件](https://pillow.readthedocs.io/en/stable/about.html#license) |
| cryptography、cffi、pycparser | 更新验签及相关接口 | [Apache-2.0 或 BSD-3-Clause](https://github.com/pyca/cryptography) · [cffi](https://foss.heptapod.net/pypy/cffi) · [pycparser](https://github.com/eliben/pycparser) |
| pywin32 | Windows API | [PSF](https://github.com/mhammond/pywin32) |
| psutil | 进程信息 | [BSD-3-Clause](https://github.com/giampaolo/psutil) |
| PyInstaller | 封装和引导程序 | [GPL 及打包例外](https://pyinstaller.org/en/stable/license.html) |
| WiX Toolset | 开发机生成 MSI | [上游许可](https://github.com/wixtoolset/wix3) |

Qt 及绑定按各自模块的许可分发。用户可按相关许可修改、调试和替换相应库，并使用项目源码和打包脚本重新构建。公开发行前需复核最终构建中的组件、许可全文、版权声明及相应源码的提供方式。
