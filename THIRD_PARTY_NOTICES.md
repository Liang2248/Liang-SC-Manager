# 第三方组件、版权与许可

Liang SC Manager 是独立的社区工具。StarCraft II 及相关商标归各自权利人所有。随副本保留本文件及项目的 [MIT 许可](LICENSE)。

本清单适用于 Windows x64 原生版。窗口使用 [Tao](https://github.com/tauri-apps/tao) 和 [Wry](https://github.com/tauri-apps/wry)，界面使用 React、Radix UI、TanStack Virtual 和 Lucide。录像读取使用 [nom-mpq](https://github.com/sebosp/nom-mpq)、flate2 和 bzip2-rs；文件校验与更新使用 sha2 和 ed25519-dalek。

- Rust 版本以 [native/Cargo.lock](native/Cargo.lock) 为准。本清单列出 x86_64-pc-windows-gnu 的普通依赖和构建依赖，含过程宏。前端列出 [web/package-lock.json](web/package-lock.json) 中未标记为开发专用的包，含类型声明和对等依赖。列出某包不表示其全部代码都嵌入程序。
- 版本链接指向对应源码包。多重许可中选择的条款列在下表；附加的著作权声明、数据许可及例外见后文。许可正文相同时合并收录，版权声明按组件分别保留。
- 0.1 系列使用 Python、Qt、PyInstaller 等组件，原有声明保留在该系列的源码和发行包中。原生版使用 Node.js、TypeScript、esbuild、Rust 编译器、Python 构建脚本和 [WiX](https://github.com/wixtoolset/wix3) 生成程序和安装包。构建工具无需随程序安装。

## Microsoft WebView2 与 Windows

**Microsoft Edge Embedded Browser WebView Loader — WebView2Loader.dll (x64), 1.0.3650.58**

Copyright Microsoft Corporation. All rights reserved.

GNU x64 版本动态链接该 DLL，随应用放在 EXE 同一目录。文件来自 [webview2-com-sys 0.38.2](https://docs.rs/crate/webview2-com-sys/0.38.2/source/) 的 x64 目录。DLL 的使用与分发遵循 [Microsoft.Web.WebView2 1.0.3650.58 SDK 许可](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.3650.58/License)。[webview2-rs](https://github.com/wravery/webview2-rs) 的 Rust 绑定按 MIT 许可提供，该许可不覆盖 Microsoft 的 DLL。

应用调用系统的 Windows API 和 [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)。Loader 只负责加载运行时；完整运行时由系统或用户单独安装，适用 Microsoft 的相应条款。运行时部署方式见 [Microsoft 文档](https://learn.microsoft.com/microsoft-edge/webview2/concepts/distribution)。

## 快捷键数据来源

- [jcfieldsdev/starcraft2-hotkey-editor 数据目录](https://github.com/jcfieldsdev/starcraft2-hotkey-editor/blob/1ea15f9b4c80d0bc7256d42146387bedbd87f7ea/www/scripts/data.js) 与 [编辑器格式说明](https://github.com/jcfieldsdev/starcraft2-hotkey-editor/blob/1ea15f9b4c80d0bc7256d42146387bedbd87f7ea/README.md)：命令标识、键位、坐标、指挥官分类及布局后缀。采用具名命令，剔除 15 条无名称的占位槽。未随软件分发图标或游戏画面。
- [BeedeBdoo/Sc2HotkeyData 的 core 全局键值](https://github.com/BeedeBdoo/Sc2HotkeyData/blob/01d5cfed97ebe902b0448fc29a517db99fa3f1c4/data/core/GameHotkeys.txt) 及 [liberty 全局键值](https://github.com/BeedeBdoo/Sc2HotkeyData/blob/01d5cfed97ebe902b0448fc29a517db99fa3f1c4/data/liberty/GameHotkeys.txt)：核对按键名称、网格行列、编队、镜头和左右手布局差异。

### jcfieldsdev/starcraft2-hotkey-editor — MIT

[上游许可](https://github.com/jcfieldsdev/starcraft2-hotkey-editor/blob/1ea15f9b4c80d0bc7256d42146387bedbd87f7ea/LICENSE.md)

Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to
use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
the Software, and to permit persons to whom the Software is furnished to do so,
subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS
FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER
IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN
CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## 版本与署名

下表的 MIT 指下文的通用 MIT 许可。Microsoft Rust 包的原文另列。若许可文件没有单列版权行，表中保留上游项目名和来源链接作为署名。Rust 标准库见 [The Rust Project Developers](https://github.com/rust-lang/rust/blob/master/COPYRIGHT) 及其 [MIT](https://github.com/rust-lang/rust/blob/master/LICENSE-MIT) 和 [Apache-2.0](https://github.com/rust-lang/rust/blob/master/LICENSE-APACHE) 条款。

### Web 界面

| 组件与版本 | 收录条款 | 署名 |
| --- | --- | --- |
| [@floating-ui/core 1.8.1](https://www.npmjs.com/package/@floating-ui/core/v/1.8.1) | MIT | Copyright (c) 2021-present Floating UI contributors |
| [@floating-ui/dom 1.8.1](https://www.npmjs.com/package/@floating-ui/dom/v/1.8.1) | MIT | Copyright (c) 2021-present Floating UI contributors |
| [@floating-ui/react-dom 2.1.10](https://www.npmjs.com/package/@floating-ui/react-dom/v/2.1.10) | MIT | Copyright (c) 2021-present Floating UI contributors |
| [@floating-ui/utils 0.2.13](https://www.npmjs.com/package/@floating-ui/utils/v/0.2.13) | MIT | Copyright (c) 2021-present Floating UI contributors |
| [@radix-ui/react-arrow 1.1.21](https://www.npmjs.com/package/@radix-ui/react-arrow/v/1.1.21) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-collection 1.2.4](https://www.npmjs.com/package/@radix-ui/react-collection/v/1.2.4) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-compose-refs 1.1.7](https://www.npmjs.com/package/@radix-ui/react-compose-refs/v/1.1.7) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-context 1.3.2](https://www.npmjs.com/package/@radix-ui/react-context/v/1.3.2) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-dialog 1.3.6](https://www.npmjs.com/package/@radix-ui/react-dialog/v/1.3.6) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-direction 1.2.2](https://www.npmjs.com/package/@radix-ui/react-direction/v/1.2.2) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-dismissable-layer 1.2.5](https://www.npmjs.com/package/@radix-ui/react-dismissable-layer/v/1.2.5) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-dropdown-menu 2.3.1](https://www.npmjs.com/package/@radix-ui/react-dropdown-menu/v/2.3.1) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-focus-guards 1.2.2](https://www.npmjs.com/package/@radix-ui/react-focus-guards/v/1.2.2) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-focus-scope 1.3.5](https://www.npmjs.com/package/@radix-ui/react-focus-scope/v/1.3.5) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-id 1.1.7](https://www.npmjs.com/package/@radix-ui/react-id/v/1.1.7) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-menu 2.3.1](https://www.npmjs.com/package/@radix-ui/react-menu/v/2.3.1) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-popover 1.4.1](https://www.npmjs.com/package/@radix-ui/react-popover/v/1.4.1) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-popper 1.5.1](https://www.npmjs.com/package/@radix-ui/react-popper/v/1.5.1) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-portal 1.3.1](https://www.npmjs.com/package/@radix-ui/react-portal/v/1.3.1) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-presence 1.1.15](https://www.npmjs.com/package/@radix-ui/react-presence/v/1.1.15) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-primitive 2.2.4](https://www.npmjs.com/package/@radix-ui/react-primitive/v/2.2.4) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-roving-focus 1.2.6](https://www.npmjs.com/package/@radix-ui/react-roving-focus/v/1.2.6) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-slot 1.5.4](https://www.npmjs.com/package/@radix-ui/react-slot/v/1.5.4) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-use-callback-ref 1.1.7](https://www.npmjs.com/package/@radix-ui/react-use-callback-ref/v/1.1.7) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-use-controllable-state 1.3.4](https://www.npmjs.com/package/@radix-ui/react-use-controllable-state/v/1.3.4) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-use-effect-event 0.0.7](https://www.npmjs.com/package/@radix-ui/react-use-effect-event/v/0.0.7) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-use-is-hydrated 0.1.5](https://www.npmjs.com/package/@radix-ui/react-use-is-hydrated/v/0.1.5) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-use-layout-effect 1.1.6](https://www.npmjs.com/package/@radix-ui/react-use-layout-effect/v/1.1.6) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/react-use-size 1.1.8](https://www.npmjs.com/package/@radix-ui/react-use-size/v/1.1.8) | MIT | Copyright (c) 2022 WorkOS |
| [@radix-ui/utils 0.0.6](https://www.npmjs.com/package/@radix-ui/utils/v/0.0.6) | MIT | Copyright (c) 2022 WorkOS |
| [@tanstack/react-virtual 3.15.4](https://www.npmjs.com/package/@tanstack/react-virtual/v/3.15.4) | MIT | Copyright (c) 2021-present Tanner Linsley |
| [@tanstack/virtual-core 3.22.2](https://www.npmjs.com/package/@tanstack/virtual-core/v/3.22.2) | MIT | Copyright (c) 2021-present Tanner Linsley |
| [@types/react 19.3.4](https://www.npmjs.com/package/@types/react/v/19.3.4) | MIT (Microsoft) | 见许可原文 |
| [@types/react-dom 19.3.0](https://www.npmjs.com/package/@types/react-dom/v/19.3.0) | MIT (Microsoft) | 见许可原文 |
| [csstype 3.2.4](https://www.npmjs.com/package/csstype/v/3.2.4) | MIT | Copyright (c) 2017-2018 Fredrik Nicol |
| [detect-node-es 1.1.0](https://www.npmjs.com/package/detect-node-es/v/1.1.0) | MIT | Copyright (c) 2017 Ilya Kantor |
| [get-nonce 1.0.1](https://www.npmjs.com/package/get-nonce/v/1.0.1) | MIT | Copyright (c) 2020 Anton Korzunov |
| [lucide-react 0.560.0](https://www.npmjs.com/package/lucide-react/v/0.560.0) | ISC + MIT | 见许可原文 |
| [react 19.3.1](https://www.npmjs.com/package/react/v/19.3.1) | MIT | Copyright (c) Meta Platforms, Inc. and affiliates. |
| [react-dom 19.3.1](https://www.npmjs.com/package/react-dom/v/19.3.1) | MIT | Copyright (c) Meta Platforms, Inc. and affiliates. |
| [react-remove-scroll 2.7.2](https://www.npmjs.com/package/react-remove-scroll/v/2.7.2) | MIT | Copyright (c) 2017 Anton Korzunov |
| [react-remove-scroll-bar 2.3.9](https://www.npmjs.com/package/react-remove-scroll-bar/v/2.3.9) | MIT | Copyright (c) 2025 Anton Korzunov &lt;thekashey@gmail.com&gt; |
| [react-style-singleton 2.2.3](https://www.npmjs.com/package/react-style-singleton/v/2.2.3) | MIT | Copyright (c) 2017 Anton Korzunov |
| [scheduler 0.28.0](https://www.npmjs.com/package/scheduler/v/0.28.0) | MIT | Copyright (c) Meta Platforms, Inc. and affiliates. |
| [tslib 2.9.1](https://www.npmjs.com/package/tslib/v/2.9.1) | 0BSD | 见许可原文 |
| [use-callback-ref 1.3.3](https://www.npmjs.com/package/use-callback-ref/v/1.3.3) | MIT | Copyright (c) 2017 Anton Korzunov |
| [use-sidecar 1.1.3](https://www.npmjs.com/package/use-sidecar/v/1.1.3) | MIT | Copyright (c) 2017 Anton Korzunov |

### Rust 和 Windows 接口

| 组件与版本 | 收录条款 | 署名 |
| --- | --- | --- |
| [adler2 2.0.1](https://crates.io/crates/adler2/2.0.1) | MIT | Copyright (C) Jonas Schievink &lt;jonasschievink@gmail.com&gt; |
| [autocfg 1.5.2](https://crates.io/crates/autocfg/1.5.2) | MIT | Copyright (c) 2018 Josh Stone |
| [base64 0.22.1](https://crates.io/crates/base64/0.22.1) | MIT | Copyright (c) 2015 Alice Maz |
| [bitflags 2.13.2](https://crates.io/crates/bitflags/2.13.2) | MIT | Copyright (c) 2014 The Rust Project Developers |
| [block-buffer 0.10.4](https://crates.io/crates/block-buffer/0.10.4) | MIT | Copyright (c) 2018-2019 The RustCrypto Project Developers |
| [bytes 1.12.2](https://crates.io/crates/bytes/1.12.2) | MIT | Copyright (c) 2018 Carl Lerche |
| [bzip2-rs 0.1.2](https://crates.io/crates/bzip2-rs/0.1.2) | MIT | Copyright (c) 2021 Paolo Barbolini |
| [cfg-if 1.0.5](https://crates.io/crates/cfg-if/1.0.5) | MIT | Copyright (c) 2014 Alex Crichton |
| [chrono 0.4.46](https://crates.io/crates/chrono/0.4.46) | MIT | Copyright (c) 2014--2026, Kang Seonghoon and contributors.<br>Copyright (c) 2014, Kang Seonghoon. |
| [convert_case 0.12.0](https://crates.io/crates/convert_case/0.12.0) | MIT | Copyright (c) 2025 rutrum |
| [cookie 0.18.4](https://crates.io/crates/cookie/0.18.4) | MIT | Copyright (c) 2017 Sergio Benitez<br>Copyright (c) 2014 Alex Crichton |
| [core_detect 1.0.0](https://crates.io/crates/core_detect/1.0.0) | MIT | Copyright (c) 2017-2020 The Rust Project Developers |
| [cpufeatures 0.2.17](https://crates.io/crates/cpufeatures/0.2.17) | MIT | Copyright (c) 2020-2025 The RustCrypto Project Developers |
| [crc32fast 1.5.6](https://crates.io/crates/crc32fast/1.5.6) | MIT | Copyright (c) 2018 Sam Rijs, Alex Crichton and contributors |
| [crossbeam-channel 0.5.17](https://crates.io/crates/crossbeam-channel/0.5.17) | MIT | Copyright (c) 2019 The Crossbeam Project Developers |
| [crossbeam-utils 0.8.23](https://crates.io/crates/crossbeam-utils/0.8.23) | MIT | Copyright (c) 2019 The Crossbeam Project Developers |
| [crypto-common 0.1.7](https://crates.io/crates/crypto-common/0.1.7) | MIT | Copyright (c) 2021 RustCrypto Developers |
| [curve25519-dalek 4.1.3](https://crates.io/crates/curve25519-dalek/4.1.3) | BSD-3-Clause | 见许可原文 |
| [curve25519-dalek-derive 0.1.1](https://crates.io/crates/curve25519-dalek-derive/0.1.1) | MIT | [curve25519-dalek-derive](https://github.com/dalek-cryptography/curve25519-dalek) |
| [deranged 0.5.9](https://crates.io/crates/deranged/0.5.9) | MIT | Copyright (c) 2024 Jacob Pratt et al. |
| [digest 0.10.7](https://crates.io/crates/digest/0.10.7) | MIT | Copyright (c) 2017 Artyom Pavlov |
| [displaydoc 0.2.7](https://crates.io/crates/displaydoc/0.2.7) | MIT | [displaydoc](https://github.com/yaahc/displaydoc) |
| [dpi 0.1.2](https://crates.io/crates/dpi/0.1.2) | Apache-2.0 + MIT (libm) | 见许可原文 |
| [dunce 1.0.5](https://crates.io/crates/dunce/1.0.5) | CC0-1.0 | 见许可原文 |
| [ed25519 2.2.3](https://crates.io/crates/ed25519/2.2.3) | MIT | Copyright (c) 2018-2023 RustCrypto Developers |
| [ed25519-dalek 2.2.0](https://crates.io/crates/ed25519-dalek/2.2.0) | BSD-3-Clause | 见许可原文 |
| [encoding_rs 0.8.44](https://crates.io/crates/encoding_rs/0.8.44) | MIT + BSD-3-Clause | Copyright Mozilla Foundation |
| [flate2 1.1.11](https://crates.io/crates/flate2/1.1.11) | MIT | Copyright (c) 2014-2026 Alex Crichton |
| [form_urlencoded 1.2.3](https://crates.io/crates/form_urlencoded/1.2.3) | MIT | Copyright (c) 2013-2016 The rust-url developers |
| [generic-array 0.14.7](https://crates.io/crates/generic-array/0.14.7) | MIT | Copyright (c) 2015 Bartłomiej Kamiński |
| [http 1.6.0](https://crates.io/crates/http/1.6.0) | MIT | Copyright (c) 2017 http-rs authors |
| [icu_collections 2.4.0](https://crates.io/crates/icu_collections/2.4.0) | Unicode-3.0 | 见许可原文 |
| [icu_locale_core 2.4.0](https://crates.io/crates/icu_locale_core/2.4.0) | Unicode-3.0 | 见许可原文 |
| [icu_normalizer 2.4.0](https://crates.io/crates/icu_normalizer/2.4.0) | Unicode-3.0 | 见许可原文 |
| [icu_normalizer_data 2.4.0](https://crates.io/crates/icu_normalizer_data/2.4.0) | Unicode-3.0 | 见许可原文 |
| [icu_properties 2.4.0](https://crates.io/crates/icu_properties/2.4.0) | Unicode-3.0 | 见许可原文 |
| [icu_properties_data 2.4.0](https://crates.io/crates/icu_properties_data/2.4.0) | Unicode-3.0 | 见许可原文 |
| [icu_provider 2.4.0](https://crates.io/crates/icu_provider/2.4.0) | Unicode-3.0 | 见许可原文 |
| [idna 1.1.0](https://crates.io/crates/idna/1.1.0) | MIT | Copyright (c) 2013-2025 The rust-url developers |
| [idna_adapter 1.2.2](https://crates.io/crates/idna_adapter/1.2.2) | MIT | Copyright (c) The rust-url developers |
| [itoa 1.0.19](https://crates.io/crates/itoa/1.0.19) | MIT | [itoa](https://github.com/dtolnay/itoa) |
| [libc 0.2.191](https://crates.io/crates/libc/0.2.191) | MIT | Copyright (c) The Rust Project Developers |
| [litemap 0.8.3](https://crates.io/crates/litemap/0.8.3) | Unicode-3.0 | 见许可原文 |
| [lock_api 0.4.14](https://crates.io/crates/lock_api/0.4.14) | MIT | Copyright (c) 2016 The Rust Project Developers |
| [log 0.4.35](https://crates.io/crates/log/0.4.35) | MIT | Copyright (c) 2014 The Rust Project Developers |
| [memchr 2.8.4](https://crates.io/crates/memchr/2.8.4) | MIT | Copyright (c) 2015 Andrew Gallant |
| [miniz_oxide 0.9.1](https://crates.io/crates/miniz_oxide/0.9.1) | MIT | Copyright 2013-2014 RAD Game Tools and Valve Software<br>Copyright 2010-2014 Rich Geldreich and Tenacious Software LLC<br>Copyright (c) 2017 Frommi<br>Copyright (c) 2017-2024 oyvindln |
| [multiversion_no_op 1.0.0](https://crates.io/crates/multiversion_no_op/1.0.0) | MIT | Copyright Mozilla Foundation |
| [nom 8.0.0](https://crates.io/crates/nom/8.0.0) | MIT | Copyright (c) 2014-2019 Geoffroy Couprie |
| [nom-mpq 2.0.14](https://crates.io/crates/nom-mpq/2.0.14) | MIT | Copyright (c) 2022 Seb Ospina |
| [num-conv 0.2.2](https://crates.io/crates/num-conv/0.2.2) | MIT | Copyright (c) Jacob Pratt |
| [num-traits 0.2.19](https://crates.io/crates/num-traits/0.2.19) | MIT | Copyright (c) 2014 The Rust Project Developers |
| [once_cell 1.21.4](https://crates.io/crates/once_cell/1.21.4) | MIT | [once_cell](https://github.com/matklad/once_cell) |
| [parking_lot 0.12.5](https://crates.io/crates/parking_lot/0.12.5) | MIT | Copyright (c) 2016 The Rust Project Developers |
| [parking_lot_core 0.9.12](https://crates.io/crates/parking_lot_core/0.9.12) | MIT | Copyright (c) 2016 The Rust Project Developers |
| [percent-encoding 2.3.2](https://crates.io/crates/percent-encoding/2.3.2) | MIT | Copyright (c) 2013-2025 The rust-url developers |
| [pin-project-lite 0.2.19](https://crates.io/crates/pin-project-lite/0.2.19) | MIT | [pin-project-lite](https://github.com/taiki-e/pin-project-lite) |
| [potential_utf 0.1.6](https://crates.io/crates/potential_utf/0.1.6) | Unicode-3.0 | 见许可原文 |
| [powerfmt 0.2.1](https://crates.io/crates/powerfmt/0.2.1) | MIT | Copyright (c) 2023 Jacob Pratt et al. |
| [proc-macro2 1.0.107](https://crates.io/crates/proc-macro2/1.0.107) | MIT | [proc-macro2](https://github.com/dtolnay/proc-macro2) |
| [quote 1.0.47](https://crates.io/crates/quote/1.0.47) | MIT | [quote](https://github.com/dtolnay/quote) |
| [raw-window-handle 0.6.2](https://crates.io/crates/raw-window-handle/0.6.2) | MIT | Copyright (c) 2019 Osspial |
| [rfd 0.15.4](https://crates.io/crates/rfd/0.15.4) | MIT | Copyright (c) 2022 Bartłomiej Maryńczak |
| [rustc_version 0.4.1](https://crates.io/crates/rustc_version/0.4.1) | MIT | Copyright (c) 2016 The Rust Project Developers |
| [rustversion 1.0.23](https://crates.io/crates/rustversion/1.0.23) | MIT | [rustversion](https://github.com/dtolnay/rustversion) |
| [scopeguard 1.2.0](https://crates.io/crates/scopeguard/1.2.0) | MIT | Copyright (c) 2016-2019 Ulrik Sverdrup "bluss" and scopeguard developers |
| [semver 1.0.28](https://crates.io/crates/semver/1.0.28) | MIT | [semver](https://github.com/dtolnay/semver) |
| [serde 1.0.230](https://crates.io/crates/serde/1.0.230) | MIT | [serde](https://github.com/serde-rs/serde) |
| [serde_core 1.0.230](https://crates.io/crates/serde_core/1.0.230) | MIT | [serde_core](https://github.com/serde-rs/serde) |
| [serde_derive 1.0.230](https://crates.io/crates/serde_derive/1.0.230) | MIT | [serde_derive](https://github.com/serde-rs/serde) |
| [serde_json 1.0.157](https://crates.io/crates/serde_json/1.0.157) | MIT | [serde_json](https://github.com/serde-rs/json) |
| [sha2 0.10.9](https://crates.io/crates/sha2/0.10.9) | MIT | Copyright (c) 2006-2009 Graydon Hoare<br>Copyright (c) 2009-2013 Mozilla Foundation<br>Copyright (c) 2016 Artyom Pavlov |
| [signature 2.2.0](https://crates.io/crates/signature/2.2.0) | MIT | Copyright (c) 2018-2023 RustCrypto Developers |
| [simd-adler32 0.3.10](https://crates.io/crates/simd-adler32/0.3.10) | MIT | Copyright (c) [2021] [Marvin Countryman] |
| [simdutf8 0.1.5](https://crates.io/crates/simdutf8/0.1.5) | MIT | [simdutf8](https://github.com/rusticstuff/simdutf8) |
| [smallvec 1.16.7](https://crates.io/crates/smallvec/1.16.7) | MIT | Copyright (c) 2018 The Servo Project Developers |
| [stable_deref_trait 1.2.1](https://crates.io/crates/stable_deref_trait/1.2.1) | MIT | Copyright (c) 2017 Robert Grosse |
| [subtle 2.6.1](https://crates.io/crates/subtle/2.6.1) | BSD-3-Clause | 见许可原文 |
| [syn 2.0.119](https://crates.io/crates/syn/2.0.119) | MIT | [syn](https://github.com/dtolnay/syn) |
| [syn 3.0.10](https://crates.io/crates/syn/3.0.10) | MIT | [syn](https://github.com/dtolnay/syn) |
| [synstructure 0.14.0](https://crates.io/crates/synstructure/0.14.0) | MIT | Copyright 2016 Nika Layzell |
| [tao 0.34.8](https://crates.io/crates/tao/0.34.8) | Apache-2.0 | 2021-2023, The Tauri Programme in the Commons Conservancy |
| [thiserror 2.0.21](https://crates.io/crates/thiserror/2.0.21) | MIT | [thiserror](https://github.com/dtolnay/thiserror) |
| [thiserror-impl 2.0.21](https://crates.io/crates/thiserror-impl/2.0.21) | MIT | [thiserror-impl](https://github.com/dtolnay/thiserror) |
| [time 0.3.55](https://crates.io/crates/time/0.3.55) | MIT | Copyright (c) Jacob Pratt et al. |
| [time-core 0.1.9](https://crates.io/crates/time-core/0.1.9) | MIT | Copyright (c) Jacob Pratt et al. |
| [time-macros 0.2.32](https://crates.io/crates/time-macros/0.2.32) | MIT | Copyright (c) Jacob Pratt et al. |
| [tinystr 0.8.5](https://crates.io/crates/tinystr/0.8.5) | Unicode-3.0 | 见许可原文 |
| [tinyvec 1.13.3](https://crates.io/crates/tinyvec/1.13.3) | MIT | [tinyvec](https://github.com/Lokathor/tinyvec) |
| [tracing 0.1.45](https://crates.io/crates/tracing/0.1.45) | MIT | Copyright (c) 2019 Tokio Contributors |
| [tracing-attributes 0.1.32](https://crates.io/crates/tracing-attributes/0.1.32) | MIT | Copyright (c) 2019 Tokio Contributors |
| [tracing-core 0.1.37](https://crates.io/crates/tracing-core/0.1.37) | MIT | Copyright (c) 2019 Tokio Contributors |
| [typenum 1.20.1](https://crates.io/crates/typenum/1.20.1) | MIT | Copyright (c) 2014 Paho Lurie-Gregg |
| [unicode-ident 1.0.27](https://crates.io/crates/unicode-ident/1.0.27) | MIT + Unicode-3.0 | [unicode-ident](https://github.com/dtolnay/unicode-ident) |
| [unicode-segmentation 1.14.0](https://crates.io/crates/unicode-segmentation/1.14.0) | MIT | Copyright (c) 2015 The Rust Project Developers |
| [url 2.5.9](https://crates.io/crates/url/2.5.9) | MIT | Copyright (c) 2013-2025 The rust-url developers |
| [utf8_iter 1.1.0](https://crates.io/crates/utf8_iter/1.1.0) | MIT | Copyright Mozilla Foundation |
| [utf_types 1.0.0](https://crates.io/crates/utf_types/1.0.0) | MIT | Copyright Mozilla Foundation |
| [version_check 0.9.5](https://crates.io/crates/version_check/0.9.5) | MIT | Copyright (c) 2017-2018 Sergio Benitez |
| [webview2-com 0.38.2](https://crates.io/crates/webview2-com/0.38.2) | MIT | [wravery/webview2-rs](https://github.com/wravery/webview2-rs) |
| [webview2-com-macros 0.8.1](https://crates.io/crates/webview2-com-macros/0.8.1) | MIT | [wravery/webview2-rs](https://github.com/wravery/webview2-rs) |
| [webview2-com-sys 0.38.2](https://crates.io/crates/webview2-com-sys/0.38.2) | MIT | [wravery/webview2-rs](https://github.com/wravery/webview2-rs) |
| [windows 0.61.3](https://crates.io/crates/windows/0.61.3) | MIT (Microsoft) | 见许可原文 |
| [windows-collections 0.2.0](https://crates.io/crates/windows-collections/0.2.0) | MIT (Microsoft) | 见许可原文 |
| [windows-core 0.61.2](https://crates.io/crates/windows-core/0.61.2) | MIT (Microsoft) | 见许可原文 |
| [windows-future 0.2.1](https://crates.io/crates/windows-future/0.2.1) | MIT (Microsoft) | 见许可原文 |
| [windows-implement 0.60.2](https://crates.io/crates/windows-implement/0.60.2) | MIT (Microsoft) | 见许可原文 |
| [windows-interface 0.59.3](https://crates.io/crates/windows-interface/0.59.3) | MIT (Microsoft) | 见许可原文 |
| [windows-link 0.1.3](https://crates.io/crates/windows-link/0.1.3) | MIT (Microsoft) | 见许可原文 |
| [windows-link 0.2.1](https://crates.io/crates/windows-link/0.2.1) | MIT (Microsoft) | 见许可原文 |
| [windows-numerics 0.2.0](https://crates.io/crates/windows-numerics/0.2.0) | MIT (Microsoft) | 见许可原文 |
| [windows-result 0.3.4](https://crates.io/crates/windows-result/0.3.4) | MIT (Microsoft) | 见许可原文 |
| [windows-strings 0.4.2](https://crates.io/crates/windows-strings/0.4.2) | MIT (Microsoft) | 见许可原文 |
| [windows-sys 0.59.0](https://crates.io/crates/windows-sys/0.59.0) | MIT (Microsoft) | 见许可原文 |
| [windows-sys 0.61.2](https://crates.io/crates/windows-sys/0.61.2) | MIT (Microsoft) | 见许可原文 |
| [windows-targets 0.52.6](https://crates.io/crates/windows-targets/0.52.6) | MIT (Microsoft) | 见许可原文 |
| [windows-threading 0.1.0](https://crates.io/crates/windows-threading/0.1.0) | MIT (Microsoft) | 见许可原文 |
| [windows-version 0.1.7](https://crates.io/crates/windows-version/0.1.7) | MIT (Microsoft) | 见许可原文 |
| [windows_x86_64_gnu 0.52.6](https://crates.io/crates/windows_x86_64_gnu/0.52.6) | MIT (Microsoft) | 见许可原文 |
| [writeable 0.6.4](https://crates.io/crates/writeable/0.6.4) | Unicode-3.0 | 见许可原文 |
| [wry 0.53.5](https://crates.io/crates/wry/0.53.5) | MIT | Copyright (c) 2020-2023 Ngo Iok Ui & Tauri Programme within The Commons Conservancy<br>2020-2023, The Tauri Programme in the Commons Conservancy |
| [yoke 0.8.4](https://crates.io/crates/yoke/0.8.4) | Unicode-3.0 | 见许可原文 |
| [yoke-derive 0.8.4](https://crates.io/crates/yoke-derive/0.8.4) | Unicode-3.0 | 见许可原文 |
| [zerofrom 0.1.8](https://crates.io/crates/zerofrom/0.1.8) | Unicode-3.0 | 见许可原文 |
| [zerofrom-derive 0.1.8](https://crates.io/crates/zerofrom-derive/0.1.8) | Unicode-3.0 | 见许可原文 |
| [zeroize 1.9.2](https://crates.io/crates/zeroize/1.9.2) | MIT | Copyright (c) 2018-2026 The RustCrypto Project Developers |
| [zerotrie 0.2.5](https://crates.io/crates/zerotrie/0.2.5) | Unicode-3.0 | 见许可原文 |
| [zerovec 0.11.9](https://crates.io/crates/zerovec/0.11.9) | Unicode-3.0 | 见许可原文 |
| [zerovec-derive 0.11.7](https://crates.io/crates/zerovec-derive/0.11.7) | Unicode-3.0 | 见许可原文 |
| [zmij 1.0.23](https://crates.io/crates/zmij/1.0.23) | MIT | [zmij](https://github.com/dtolnay/zmij) |

## MIT 许可

```text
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

### Microsoft Windows Rust 包

```text
MIT License

    Copyright (c) Microsoft Corporation.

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
    SOFTWARE
```

### Lucide 与 Feather

```text
ISC License

Copyright (c) for portions of Lucide are held by Cole Bemis 2013-2023 as part of Feather (MIT). All other copyright (c) for Lucide are held by Lucide Contributors 2025.

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

---

The MIT License (MIT) (for portions derived from Feather)

Copyright (c) 2013-2023 Cole Bemis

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

### tslib

```text
/******************************************************************************
Copyright (c) Microsoft Corporation.

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH
REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY
AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT,
INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM
LOSS OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR
OTHER TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR
PERFORMANCE OF THIS SOFTWARE.
***************************************************************************** */
```

```text
Copyright (c) Microsoft Corporation.

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH
REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY
AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT,
INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM
LOSS OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR
OTHER TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR
PERFORMANCE OF THIS SOFTWARE.
```

## BSD 条款与数据声明

### [curve25519-dalek 4.1.3](https://crates.io/crates/curve25519-dalek/4.1.3)

```text
Copyright (c) 2016-2021 isis agora lovecruft. All rights reserved.
Copyright (c) 2016-2021 Henry de Valence. All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

1. Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright
notice, this list of conditions and the following disclaimer in the
documentation and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
contributors may be used to endorse or promote products derived from
this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS
IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED
TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A
PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED
TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR
PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

========================================================================

Portions of curve25519-dalek were originally derived from Adam Langley's
Go ed25519 implementation, found at <https://github.com/agl/ed25519/>,
under the following licence:

========================================================================

Copyright (c) 2012 The Go Authors. All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

   * Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.
   * Redistributions in binary form must reproduce the above
copyright notice, this list of conditions and the following disclaimer
in the documentation and/or other materials provided with the
distribution.
   * Neither the name of Google Inc. nor the names of its
contributors may be used to endorse or promote products derived from
this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS
IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED
TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A
PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER
OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL,
EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO,
PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR
PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

### [ed25519-dalek 2.2.0](https://crates.io/crates/ed25519-dalek/2.2.0)

```text
Copyright (c) 2017-2019 isis agora lovecruft. All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

1. Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright
notice, this list of conditions and the following disclaimer in the
documentation and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
contributors may be used to endorse or promote products derived from
this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS
IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED
TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A
PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED
TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR
PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

### [subtle 2.6.1](https://crates.io/crates/subtle/2.6.1)

```text
Copyright (c) 2016-2017 Isis Agora Lovecruft, Henry de Valence. All rights reserved.
Copyright (c) 2016-2024 Isis Agora Lovecruft. All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

1. Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright
notice, this list of conditions and the following disclaimer in the
documentation and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
contributors may be used to endorse or promote products derived from
this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS
IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED
TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A
PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED
TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR
PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

### encoding_rs 与 WHATWG 数据

```text
encoding_rs is copyright Mozilla Foundation.

Licensed under the Apache License, Version 2.0
<LICENSE-APACHE or
https://www.apache.org/licenses/LICENSE-2.0> or the MIT
license <LICENSE-MIT or https://opensource.org/licenses/MIT>,
at your option. All files in the project carrying such
notice may not be copied, modified, or distributed except
according to those terms.

This crate includes data derived from the data files supplied
with the WHATWG Encoding Standard, which, when incorporated into
source code, are licensed under the BSD 3-Clause License
<LICENSE-WHATWG>.

Test code within encoding_rs is dedicated to the Public Domain when so
designated (see the individual files for PD/CC0-dedicated sections).
```

```text
Copyright © WHATWG (Apple, Google, Mozilla, Microsoft).

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
   contributors may be used to endorse or promote products derived from
   this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## Unicode 数据与相关组件

### ICU4X 及相关组件

```text
UNICODE LICENSE V3

COPYRIGHT AND PERMISSION NOTICE

Copyright © 2020-2024 Unicode, Inc.

NOTICE TO USER: Carefully read the following legal agreement. BY
DOWNLOADING, INSTALLING, COPYING OR OTHERWISE USING DATA FILES, AND/OR
SOFTWARE, YOU UNEQUIVOCALLY ACCEPT, AND AGREE TO BE BOUND BY, ALL OF THE
TERMS AND CONDITIONS OF THIS AGREEMENT. IF YOU DO NOT AGREE, DO NOT
DOWNLOAD, INSTALL, COPY, DISTRIBUTE OR USE THE DATA FILES OR SOFTWARE.

Permission is hereby granted, free of charge, to any person obtaining a
copy of data files and any associated documentation (the "Data Files") or
software and any associated documentation (the "Software") to deal in the
Data Files or Software without restriction, including without limitation
the rights to use, copy, modify, merge, publish, distribute, and/or sell
copies of the Data Files or Software, and to permit persons to whom the
Data Files or Software are furnished to do so, provided that either (a)
this copyright and permission notice appear with all copies of the Data
Files or Software, or (b) this copyright and permission notice appear in
associated Documentation.

THE DATA FILES AND SOFTWARE ARE PROVIDED "AS IS", WITHOUT WARRANTY OF ANY
KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT OF
THIRD PARTY RIGHTS.

IN NO EVENT SHALL THE COPYRIGHT HOLDER OR HOLDERS INCLUDED IN THIS NOTICE
BE LIABLE FOR ANY CLAIM, OR ANY SPECIAL INDIRECT OR CONSEQUENTIAL DAMAGES,
OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS,
WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION,
ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THE DATA
FILES OR SOFTWARE.

Except as contained in this notice, the name of a copyright holder shall
not be used in advertising or otherwise to promote the sale, use or other
dealings in these Data Files or Software without prior written
authorization of the copyright holder.

SPDX-License-Identifier: Unicode-3.0

—

Portions of ICU4X may have been adapted from ICU4C and/or ICU4J.
ICU 1.8.1 to ICU 57.1 © 1995-2016 International Business Machines Corporation and others.
```

### unicode-ident

```text
UNICODE LICENSE V3

COPYRIGHT AND PERMISSION NOTICE

Copyright © 1991-2023 Unicode, Inc.

NOTICE TO USER: Carefully read the following legal agreement. BY
DOWNLOADING, INSTALLING, COPYING OR OTHERWISE USING DATA FILES, AND/OR
SOFTWARE, YOU UNEQUIVOCALLY ACCEPT, AND AGREE TO BE BOUND BY, ALL OF THE
TERMS AND CONDITIONS OF THIS AGREEMENT. IF YOU DO NOT AGREE, DO NOT
DOWNLOAD, INSTALL, COPY, DISTRIBUTE OR USE THE DATA FILES OR SOFTWARE.

Permission is hereby granted, free of charge, to any person obtaining a
copy of data files and any associated documentation (the "Data Files") or
software and any associated documentation (the "Software") to deal in the
Data Files or Software without restriction, including without limitation
the rights to use, copy, modify, merge, publish, distribute, and/or sell
copies of the Data Files or Software, and to permit persons to whom the
Data Files or Software are furnished to do so, provided that either (a)
this copyright and permission notice appear with all copies of the Data
Files or Software, or (b) this copyright and permission notice appear in
associated Documentation.

THE DATA FILES AND SOFTWARE ARE PROVIDED "AS IS", WITHOUT WARRANTY OF ANY
KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT OF
THIRD PARTY RIGHTS.

IN NO EVENT SHALL THE COPYRIGHT HOLDER OR HOLDERS INCLUDED IN THIS NOTICE
BE LIABLE FOR ANY CLAIM, OR ANY SPECIAL INDIRECT OR CONSEQUENTIAL DAMAGES,
OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS,
WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION,
ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THE DATA
FILES OR SOFTWARE.

Except as contained in this notice, the name of a copyright holder shall
not be used in advertising or otherwise to promote the sale, use or other
dealings in these Data Files or Software without prior written
authorization of the copyright holder.
```

### [unicode-segmentation 1.14.0](https://crates.io/crates/unicode-segmentation/1.14.0)

```text
Licensed under the Apache License, Version 2.0
<LICENSE-APACHE or
http://www.apache.org/licenses/LICENSE-2.0> or the MIT
license <LICENSE-MIT or http://opensource.org/licenses/MIT>,
at your option. All files in the project carrying such
notice may not be copied, modified, or distributed except
according to those terms.
```

### [multiversion_no_op 1.0.0](https://crates.io/crates/multiversion_no_op/1.0.0)

```text
Copyright Mozilla Foundation

Licensed under the Apache License (Version 2.0), or the MIT license,
(the "Licenses") at your option. You may not use this file except in
compliance with one of the Licenses. You may obtain copies of the
Licenses at:

   https://www.apache.org/licenses/LICENSE-2.0
   https://opensource.org/licenses/MIT

Unless required by applicable law or agreed to in writing, software
distributed under the Licenses is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the Licenses for the specific language governing permissions and
limitations under the Licenses.
```

### [utf8_iter 1.1.0](https://crates.io/crates/utf8_iter/1.1.0)

```text
Copyright Mozilla Foundation

Licensed under the Apache License (Version 2.0), or the MIT license,
(the "Licenses") at your option. You may not use this file except in
compliance with one of the Licenses. You may obtain copies of the
Licenses at:

   https://www.apache.org/licenses/LICENSE-2.0
   https://opensource.org/licenses/MIT

Unless required by applicable law or agreed to in writing, software
distributed under the Licenses is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the Licenses for the specific language governing permissions and
limitations under the Licenses.

--

Test code is dedicated to the Public Domain when so designated (see
the individual files for PD/CC0-dedicated sections).

--

The implementation for Utf8CharIndices was adapted from the
CharIndices implementation of the Rust standard library at revision
ab32548539ec38a939c1b58599249f3b54130026
(https://github.com/rust-lang/rust/blob/ab32548539ec38a939c1b58599249f3b54130026/library/core/src/str/iter.rs).

Excerpt from https://github.com/rust-lang/rust/blob/ab32548539ec38a939c1b58599249f3b54130026/COPYRIGHT ,
which refers to
https://github.com/rust-lang/rust/blob/ab32548539ec38a939c1b58599249f3b54130026/LICENSE-APACHE
and
https://github.com/rust-lang/rust/blob/ab32548539ec38a939c1b58599249f3b54130026/LICENSE-MIT
:

For full authorship information, see the version control history or
https://thanks.rust-lang.org

Except as otherwise noted (below and/or in individual files), Rust is
licensed under the Apache License, Version 2.0 <LICENSE-APACHE> or
<http://www.apache.org/licenses/LICENSE-2.0> or the MIT license
<LICENSE-MIT> or <http://opensource.org/licenses/MIT>, at your option.
```

### [utf_types 1.0.0](https://crates.io/crates/utf_types/1.0.0)

```text
Copyright Mozilla Foundation

Licensed under the Apache License (Version 2.0), or the MIT license,
(the "Licenses") at your option. You may not use this file except in
compliance with one of the Licenses. You may obtain copies of the
Licenses at:

   https://www.apache.org/licenses/LICENSE-2.0
   https://opensource.org/licenses/MIT

Unless required by applicable law or agreed to in writing, software
distributed under the Licenses is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the Licenses for the specific language governing permissions and
limitations under the Licenses.

--

Test code is dedicated to the Public Domain when so designated (see
the individual files for PD/CC0-dedicated sections).
```

## 其他许可与附加声明

### tracing-core：src/spin

```text
The MIT License (MIT)

Copyright (c) 2014 Mathijs van de Nes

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

### crossbeam-channel：附带代码声明

```text
===============================================================================

matching.go
https://creativecommons.org/licenses/by/3.0/legalcode

Creative Commons Legal Code

Attribution 3.0 Unported

    CREATIVE COMMONS CORPORATION IS NOT A LAW FIRM AND DOES NOT PROVIDE
    LEGAL SERVICES. DISTRIBUTION OF THIS LICENSE DOES NOT CREATE AN
    ATTORNEY-CLIENT RELATIONSHIP. CREATIVE COMMONS PROVIDES THIS
    INFORMATION ON AN "AS-IS" BASIS. CREATIVE COMMONS MAKES NO WARRANTIES
    REGARDING THE INFORMATION PROVIDED, AND DISCLAIMS LIABILITY FOR
    DAMAGES RESULTING FROM ITS USE.

License

THE WORK (AS DEFINED BELOW) IS PROVIDED UNDER THE TERMS OF THIS CREATIVE
COMMONS PUBLIC LICENSE ("CCPL" OR "LICENSE"). THE WORK IS PROTECTED BY
COPYRIGHT AND/OR OTHER APPLICABLE LAW. ANY USE OF THE WORK OTHER THAN AS
AUTHORIZED UNDER THIS LICENSE OR COPYRIGHT LAW IS PROHIBITED.

BY EXERCISING ANY RIGHTS TO THE WORK PROVIDED HERE, YOU ACCEPT AND AGREE
TO BE BOUND BY THE TERMS OF THIS LICENSE. TO THE EXTENT THIS LICENSE MAY
BE CONSIDERED TO BE A CONTRACT, THE LICENSOR GRANTS YOU THE RIGHTS
CONTAINED HERE IN CONSIDERATION OF YOUR ACCEPTANCE OF SUCH TERMS AND
CONDITIONS.

1. Definitions

 a. "Adaptation" means a work based upon the Work, or upon the Work and
    other pre-existing works, such as a translation, adaptation,
    derivative work, arrangement of music or other alterations of a
    literary or artistic work, or phonogram or performance and includes
    cinematographic adaptations or any other form in which the Work may be
    recast, transformed, or adapted including in any form recognizably
    derived from the original, except that a work that constitutes a
    Collection will not be considered an Adaptation for the purpose of
    this License. For the avoidance of doubt, where the Work is a musical
    work, performance or phonogram, the synchronization of the Work in
    timed-relation with a moving image ("synching") will be considered an
    Adaptation for the purpose of this License.
 b. "Collection" means a collection of literary or artistic works, such as
    encyclopedias and anthologies, or performances, phonograms or
    broadcasts, or other works or subject matter other than works listed
    in Section 1(f) below, which, by reason of the selection and
    arrangement of their contents, constitute intellectual creations, in
    which the Work is included in its entirety in unmodified form along
    with one or more other contributions, each constituting separate and
    independent works in themselves, which together are assembled into a
    collective whole. A work that constitutes a Collection will not be
    considered an Adaptation (as defined above) for the purposes of this
    License.
 c. "Distribute" means to make available to the public the original and
    copies of the Work or Adaptation, as appropriate, through sale or
    other transfer of ownership.
 d. "Licensor" means the individual, individuals, entity or entities that
    offer(s) the Work under the terms of this License.
 e. "Original Author" means, in the case of a literary or artistic work,
    the individual, individuals, entity or entities who created the Work
    or if no individual or entity can be identified, the publisher; and in
    addition (i) in the case of a performance the actors, singers,
    musicians, dancers, and other persons who act, sing, deliver, declaim,
    play in, interpret or otherwise perform literary or artistic works or
    expressions of folklore; (ii) in the case of a phonogram the producer
    being the person or legal entity who first fixes the sounds of a
    performance or other sounds; and, (iii) in the case of broadcasts, the
    organization that transmits the broadcast.
 f. "Work" means the literary and/or artistic work offered under the terms
    of this License including without limitation any production in the
    literary, scientific and artistic domain, whatever may be the mode or
    form of its expression including digital form, such as a book,
    pamphlet and other writing; a lecture, address, sermon or other work
    of the same nature; a dramatic or dramatico-musical work; a
    choreographic work or entertainment in dumb show; a musical
    composition with or without words; a cinematographic work to which are
    assimilated works expressed by a process analogous to cinematography;
    a work of drawing, painting, architecture, sculpture, engraving or
    lithography; a photographic work to which are assimilated works
    expressed by a process analogous to photography; a work of applied
    art; an illustration, map, plan, sketch or three-dimensional work
    relative to geography, topography, architecture or science; a
    performance; a broadcast; a phonogram; a compilation of data to the
    extent it is protected as a copyrightable work; or a work performed by
    a variety or circus performer to the extent it is not otherwise
    considered a literary or artistic work.
 g. "You" means an individual or entity exercising rights under this
    License who has not previously violated the terms of this License with
    respect to the Work, or who has received express permission from the
    Licensor to exercise rights under this License despite a previous
    violation.
 h. "Publicly Perform" means to perform public recitations of the Work and
    to communicate to the public those public recitations, by any means or
    process, including by wire or wireless means or public digital
    performances; to make available to the public Works in such a way that
    members of the public may access these Works from a place and at a
    place individually chosen by them; to perform the Work to the public
    by any means or process and the communication to the public of the
    performances of the Work, including by public digital performance; to
    broadcast and rebroadcast the Work by any means including signs,
    sounds or images.
 i. "Reproduce" means to make copies of the Work by any means including
    without limitation by sound or visual recordings and the right of
    fixation and reproducing fixations of the Work, including storage of a
    protected performance or phonogram in digital form or other electronic
    medium.

2. Fair Dealing Rights. Nothing in this License is intended to reduce,
limit, or restrict any uses free from copyright or rights arising from
limitations or exceptions that are provided for in connection with the
copyright protection under copyright law or other applicable laws.

3. License Grant. Subject to the terms and conditions of this License,
Licensor hereby grants You a worldwide, royalty-free, non-exclusive,
perpetual (for the duration of the applicable copyright) license to
exercise the rights in the Work as stated below:

 a. to Reproduce the Work, to incorporate the Work into one or more
    Collections, and to Reproduce the Work as incorporated in the
    Collections;
 b. to create and Reproduce Adaptations provided that any such Adaptation,
    including any translation in any medium, takes reasonable steps to
    clearly label, demarcate or otherwise identify that changes were made
    to the original Work. For example, a translation could be marked "The
    original work was translated from English to Spanish," or a
    modification could indicate "The original work has been modified.";
 c. to Distribute and Publicly Perform the Work including as incorporated
    in Collections; and,
 d. to Distribute and Publicly Perform Adaptations.
 e. For the avoidance of doubt:

     i. Non-waivable Compulsory License Schemes. In those jurisdictions in
        which the right to collect royalties through any statutory or
        compulsory licensing scheme cannot be waived, the Licensor
        reserves the exclusive right to collect such royalties for any
        exercise by You of the rights granted under this License;
    ii. Waivable Compulsory License Schemes. In those jurisdictions in
        which the right to collect royalties through any statutory or
        compulsory licensing scheme can be waived, the Licensor waives the
        exclusive right to collect such royalties for any exercise by You
        of the rights granted under this License; and,
   iii. Voluntary License Schemes. The Licensor waives the right to
        collect royalties, whether individually or, in the event that the
        Licensor is a member of a collecting society that administers
        voluntary licensing schemes, via that society, from any exercise
        by You of the rights granted under this License.

The above rights may be exercised in all media and formats whether now
known or hereafter devised. The above rights include the right to make
such modifications as are technically necessary to exercise the rights in
other media and formats. Subject to Section 8(f), all rights not expressly
granted by Licensor are hereby reserved.

4. Restrictions. The license granted in Section 3 above is expressly made
subject to and limited by the following restrictions:

 a. You may Distribute or Publicly Perform the Work only under the terms
    of this License. You must include a copy of, or the Uniform Resource
    Identifier (URI) for, this License with every copy of the Work You
    Distribute or Publicly Perform. You may not offer or impose any terms
    on the Work that restrict the terms of this License or the ability of
    the recipient of the Work to exercise the rights granted to that
    recipient under the terms of the License. You may not sublicense the
    Work. You must keep intact all notices that refer to this License and
    to the disclaimer of warranties with every copy of the Work You
    Distribute or Publicly Perform. When You Distribute or Publicly
    Perform the Work, You may not impose any effective technological
    measures on the Work that restrict the ability of a recipient of the
    Work from You to exercise the rights granted to that recipient under
    the terms of the License. This Section 4(a) applies to the Work as
    incorporated in a Collection, but this does not require the Collection
    apart from the Work itself to be made subject to the terms of this
    License. If You create a Collection, upon notice from any Licensor You
    must, to the extent practicable, remove from the Collection any credit
    as required by Section 4(b), as requested. If You create an
    Adaptation, upon notice from any Licensor You must, to the extent
    practicable, remove from the Adaptation any credit as required by
    Section 4(b), as requested.
 b. If You Distribute, or Publicly Perform the Work or any Adaptations or
    Collections, You must, unless a request has been made pursuant to
    Section 4(a), keep intact all copyright notices for the Work and
    provide, reasonable to the medium or means You are utilizing: (i) the
    name of the Original Author (or pseudonym, if applicable) if supplied,
    and/or if the Original Author and/or Licensor designate another party
    or parties (e.g., a sponsor institute, publishing entity, journal) for
    attribution ("Attribution Parties") in Licensor's copyright notice,
    terms of service or by other reasonable means, the name of such party
    or parties; (ii) the title of the Work if supplied; (iii) to the
    extent reasonably practicable, the URI, if any, that Licensor
    specifies to be associated with the Work, unless such URI does not
    refer to the copyright notice or licensing information for the Work;
    and (iv) , consistent with Section 3(b), in the case of an Adaptation,
    a credit identifying the use of the Work in the Adaptation (e.g.,
    "French translation of the Work by Original Author," or "Screenplay
    based on original Work by Original Author"). The credit required by
    this Section 4 (b) may be implemented in any reasonable manner;
    provided, however, that in the case of a Adaptation or Collection, at
    a minimum such credit will appear, if a credit for all contributing
    authors of the Adaptation or Collection appears, then as part of these
    credits and in a manner at least as prominent as the credits for the
    other contributing authors. For the avoidance of doubt, You may only
    use the credit required by this Section for the purpose of attribution
    in the manner set out above and, by exercising Your rights under this
    License, You may not implicitly or explicitly assert or imply any
    connection with, sponsorship or endorsement by the Original Author,
    Licensor and/or Attribution Parties, as appropriate, of You or Your
    use of the Work, without the separate, express prior written
    permission of the Original Author, Licensor and/or Attribution
    Parties.
 c. Except as otherwise agreed in writing by the Licensor or as may be
    otherwise permitted by applicable law, if You Reproduce, Distribute or
    Publicly Perform the Work either by itself or as part of any
    Adaptations or Collections, You must not distort, mutilate, modify or
    take other derogatory action in relation to the Work which would be
    prejudicial to the Original Author's honor or reputation. Licensor
    agrees that in those jurisdictions (e.g. Japan), in which any exercise
    of the right granted in Section 3(b) of this License (the right to
    make Adaptations) would be deemed to be a distortion, mutilation,
    modification or other derogatory action prejudicial to the Original
    Author's honor and reputation, the Licensor will waive or not assert,
    as appropriate, this Section, to the fullest extent permitted by the
    applicable national law, to enable You to reasonably exercise Your
    right under Section 3(b) of this License (right to make Adaptations)
    but not otherwise.

5. Representations, Warranties and Disclaimer

UNLESS OTHERWISE MUTUALLY AGREED TO BY THE PARTIES IN WRITING, LICENSOR
OFFERS THE WORK AS-IS AND MAKES NO REPRESENTATIONS OR WARRANTIES OF ANY
KIND CONCERNING THE WORK, EXPRESS, IMPLIED, STATUTORY OR OTHERWISE,
INCLUDING, WITHOUT LIMITATION, WARRANTIES OF TITLE, MERCHANTIBILITY,
FITNESS FOR A PARTICULAR PURPOSE, NONINFRINGEMENT, OR THE ABSENCE OF
LATENT OR OTHER DEFECTS, ACCURACY, OR THE PRESENCE OF ABSENCE OF ERRORS,
WHETHER OR NOT DISCOVERABLE. SOME JURISDICTIONS DO NOT ALLOW THE EXCLUSION
OF IMPLIED WARRANTIES, SO SUCH EXCLUSION MAY NOT APPLY TO YOU.

6. Limitation on Liability. EXCEPT TO THE EXTENT REQUIRED BY APPLICABLE
LAW, IN NO EVENT WILL LICENSOR BE LIABLE TO YOU ON ANY LEGAL THEORY FOR
ANY SPECIAL, INCIDENTAL, CONSEQUENTIAL, PUNITIVE OR EXEMPLARY DAMAGES
ARISING OUT OF THIS LICENSE OR THE USE OF THE WORK, EVEN IF LICENSOR HAS
BEEN ADVISED OF THE POSSIBILITY OF SUCH DAMAGES.

7. Termination

 a. This License and the rights granted hereunder will terminate
    automatically upon any breach by You of the terms of this License.
    Individuals or entities who have received Adaptations or Collections
    from You under this License, however, will not have their licenses
    terminated provided such individuals or entities remain in full
    compliance with those licenses. Sections 1, 2, 5, 6, 7, and 8 will
    survive any termination of this License.
 b. Subject to the above terms and conditions, the license granted here is
    perpetual (for the duration of the applicable copyright in the Work).
    Notwithstanding the above, Licensor reserves the right to release the
    Work under different license terms or to stop distributing the Work at
    any time; provided, however that any such election will not serve to
    withdraw this License (or any other license that has been, or is
    required to be, granted under the terms of this License), and this
    License will continue in full force and effect unless terminated as
    stated above.

8. Miscellaneous

 a. Each time You Distribute or Publicly Perform the Work or a Collection,
    the Licensor offers to the recipient a license to the Work on the same
    terms and conditions as the license granted to You under this License.
 b. Each time You Distribute or Publicly Perform an Adaptation, Licensor
    offers to the recipient a license to the original Work on the same
    terms and conditions as the license granted to You under this License.
 c. If any provision of this License is invalid or unenforceable under
    applicable law, it shall not affect the validity or enforceability of
    the remainder of the terms of this License, and without further action
    by the parties to this agreement, such provision shall be reformed to
    the minimum extent necessary to make such provision valid and
    enforceable.
 d. No term or provision of this License shall be deemed waived and no
    breach consented to unless such waiver or consent shall be in writing
    and signed by the party to be charged with such waiver or consent.
 e. This License constitutes the entire agreement between the parties with
    respect to the Work licensed here. There are no understandings,
    agreements or representations with respect to the Work not specified
    here. Licensor shall not be bound by any additional provisions that
    may appear in any communication from You. This License may not be
    modified without the mutual written agreement of the Licensor and You.
 f. The rights granted under, and the subject matter referenced, in this
    License were drafted utilizing the terminology of the Berne Convention
    for the Protection of Literary and Artistic Works (as amended on
    September 28, 1979), the Rome Convention of 1961, the WIPO Copyright
    Treaty of 1996, the WIPO Performances and Phonograms Treaty of 1996
    and the Universal Copyright Convention (as revised on July 24, 1971).
    These rights and subject matter take effect in the relevant
    jurisdiction in which the License terms are sought to be enforced
    according to the corresponding provisions of the implementation of
    those treaty provisions in the applicable national law. If the
    standard suite of rights granted under applicable copyright law
    includes additional rights not granted under this License, such
    additional rights are deemed to be included in the License; this
    License is not intended to restrict the license of any rights under
    applicable law.


Creative Commons Notice

    Creative Commons is not a party to this License, and makes no warranty
    whatsoever in connection with the Work. Creative Commons will not be
    liable to You or any party on any legal theory for any damages
    whatsoever, including without limitation any general, special,
    incidental or consequential damages arising in connection to this
    license. Notwithstanding the foregoing two (2) sentences, if Creative
    Commons has expressly identified itself as the Licensor hereunder, it
    shall have all rights and obligations of Licensor.

    Except for the limited purpose of indicating to the public that the
    Work is licensed under the CCPL, Creative Commons does not authorize
    the use by either party of the trademark "Creative Commons" or any
    related trademark or logo of Creative Commons without the prior
    written consent of Creative Commons. Any permitted use will be in
    compliance with Creative Commons' then-current trademark usage
    guidelines, as may be published on its website or otherwise made
    available upon request from time to time. For the avoidance of doubt,
    this trademark restriction does not form part of this License.

    Creative Commons may be contacted at https://creativecommons.org/.

===============================================================================

The Go Programming Language
https://golang.org/LICENSE

Copyright (c) 2009 The Go Authors. All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

   * Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.
   * Redistributions in binary form must reproduce the above
copyright notice, this list of conditions and the following disclaimer
in the documentation and/or other materials provided with the
distribution.
   * Neither the name of Google Inc. nor the names of its
contributors may be used to endorse or promote products derived from
this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

===============================================================================

The Rust Programming Language
https://github.com/rust-lang/rust/blob/master/LICENSE-MIT

Permission is hereby granted, free of charge, to any
person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the
Software without restriction, including without
limitation the rights to use, copy, modify, merge,
publish, distribute, sublicense, and/or sell copies of
the Software, and to permit persons to whom the Software
is furnished to do so, subject to the following
conditions:

The above copyright notice and this permission notice
shall be included in all copies or substantial portions
of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF
ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED
TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A
PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT
SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY
CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR
IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
DEALINGS IN THE SOFTWARE.

===============================================================================

The Rust Programming Language
https://github.com/rust-lang/rust/blob/master/LICENSE-APACHE

                              Apache License
                        Version 2.0, January 2004
                     http://www.apache.org/licenses/

TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION

1. Definitions.

   "License" shall mean the terms and conditions for use, reproduction,
   and distribution as defined by Sections 1 through 9 of this document.

   "Licensor" shall mean the copyright owner or entity authorized by
   the copyright owner that is granting the License.

   "Legal Entity" shall mean the union of the acting entity and all
   other entities that control, are controlled by, or are under common
   control with that entity. For the purposes of this definition,
   "control" means (i) the power, direct or indirect, to cause the
   direction or management of such entity, whether by contract or
   otherwise, or (ii) ownership of fifty percent (50%) or more of the
   outstanding shares, or (iii) beneficial ownership of such entity.

   "You" (or "Your") shall mean an individual or Legal Entity
   exercising permissions granted by this License.

   "Source" form shall mean the preferred form for making modifications,
   including but not limited to software source code, documentation
   source, and configuration files.

   "Object" form shall mean any form resulting from mechanical
   transformation or translation of a Source form, including but
   not limited to compiled object code, generated documentation,
   and conversions to other media types.

   "Work" shall mean the work of authorship, whether in Source or
   Object form, made available under the License, as indicated by a
   copyright notice that is included in or attached to the work
   (an example is provided in the Appendix below).

   "Derivative Works" shall mean any work, whether in Source or Object
   form, that is based on (or derived from) the Work and for which the
   editorial revisions, annotations, elaborations, or other modifications
   represent, as a whole, an original work of authorship. For the purposes
   of this License, Derivative Works shall not include works that remain
   separable from, or merely link (or bind by name) to the interfaces of,
   the Work and Derivative Works thereof.

   "Contribution" shall mean any work of authorship, including
   the original version of the Work and any modifications or additions
   to that Work or Derivative Works thereof, that is intentionally
   submitted to Licensor for inclusion in the Work by the copyright owner
   or by an individual or Legal Entity authorized to submit on behalf of
   the copyright owner. For the purposes of this definition, "submitted"
   means any form of electronic, verbal, or written communication sent
   to the Licensor or its representatives, including but not limited to
   communication on electronic mailing lists, source code control systems,
   and issue tracking systems that are managed by, or on behalf of, the
   Licensor for the purpose of discussing and improving the Work, but
   excluding communication that is conspicuously marked or otherwise
   designated in writing by the copyright owner as "Not a Contribution."

   "Contributor" shall mean Licensor and any individual or Legal Entity
   on behalf of whom a Contribution has been received by Licensor and
   subsequently incorporated within the Work.

2. Grant of Copyright License. Subject to the terms and conditions of
   this License, each Contributor hereby grants to You a perpetual,
   worldwide, non-exclusive, no-charge, royalty-free, irrevocable
   copyright license to reproduce, prepare Derivative Works of,
   publicly display, publicly perform, sublicense, and distribute the
   Work and such Derivative Works in Source or Object form.

3. Grant of Patent License. Subject to the terms and conditions of
   this License, each Contributor hereby grants to You a perpetual,
   worldwide, non-exclusive, no-charge, royalty-free, irrevocable
   (except as stated in this section) patent license to make, have made,
   use, offer to sell, sell, import, and otherwise transfer the Work,
   where such license applies only to those patent claims licensable
   by such Contributor that are necessarily infringed by their
   Contribution(s) alone or by combination of their Contribution(s)
   with the Work to which such Contribution(s) was submitted. If You
   institute patent litigation against any entity (including a
   cross-claim or counterclaim in a lawsuit) alleging that the Work
   or a Contribution incorporated within the Work constitutes direct
   or contributory patent infringement, then any patent licenses
   granted to You under this License for that Work shall terminate
   as of the date such litigation is filed.

4. Redistribution. You may reproduce and distribute copies of the
   Work or Derivative Works thereof in any medium, with or without
   modifications, and in Source or Object form, provided that You
   meet the following conditions:

   (a) You must give any other recipients of the Work or
       Derivative Works a copy of this License; and

   (b) You must cause any modified files to carry prominent notices
       stating that You changed the files; and

   (c) You must retain, in the Source form of any Derivative Works
       that You distribute, all copyright, patent, trademark, and
       attribution notices from the Source form of the Work,
       excluding those notices that do not pertain to any part of
       the Derivative Works; and

   (d) If the Work includes a "NOTICE" text file as part of its
       distribution, then any Derivative Works that You distribute must
       include a readable copy of the attribution notices contained
       within such NOTICE file, excluding those notices that do not
       pertain to any part of the Derivative Works, in at least one
       of the following places: within a NOTICE text file distributed
       as part of the Derivative Works; within the Source form or
       documentation, if provided along with the Derivative Works; or,
       within a display generated by the Derivative Works, if and
       wherever such third-party notices normally appear. The contents
       of the NOTICE file are for informational purposes only and
       do not modify the License. You may add Your own attribution
       notices within Derivative Works that You distribute, alongside
       or as an addendum to the NOTICE text from the Work, provided
       that such additional attribution notices cannot be construed
       as modifying the License.

   You may add Your own copyright statement to Your modifications and
   may provide additional or different license terms and conditions
   for use, reproduction, or distribution of Your modifications, or
   for any such Derivative Works as a whole, provided Your use,
   reproduction, and distribution of the Work otherwise complies with
   the conditions stated in this License.

5. Submission of Contributions. Unless You explicitly state otherwise,
   any Contribution intentionally submitted for inclusion in the Work
   by You to the Licensor shall be under the terms and conditions of
   this License, without any additional terms or conditions.
   Notwithstanding the above, nothing herein shall supersede or modify
   the terms of any separate license agreement you may have executed
   with Licensor regarding such Contributions.

6. Trademarks. This License does not grant permission to use the trade
   names, trademarks, service marks, or product names of the Licensor,
   except as required for reasonable and customary use in describing the
   origin of the Work and reproducing the content of the NOTICE file.

7. Disclaimer of Warranty. Unless required by applicable law or
   agreed to in writing, Licensor provides the Work (and each
   Contributor provides its Contributions) on an "AS IS" BASIS,
   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or
   implied, including, without limitation, any warranties or conditions
   of TITLE, NON-INFRINGEMENT, MERCHANTABILITY, or FITNESS FOR A
   PARTICULAR PURPOSE. You are solely responsible for determining the
   appropriateness of using or redistributing the Work and assume any
   risks associated with Your exercise of permissions under this License.

8. Limitation of Liability. In no event and under no legal theory,
   whether in tort (including negligence), contract, or otherwise,
   unless required by applicable law (such as deliberate and grossly
   negligent acts) or agreed to in writing, shall any Contributor be
   liable to You for damages, including any direct, indirect, special,
   incidental, or consequential damages of any character arising as a
   result of this License or out of the use or inability to use the
   Work (including but not limited to damages for loss of goodwill,
   work stoppage, computer failure or malfunction, or any and all
   other commercial damages or losses), even if such Contributor
   has been advised of the possibility of such damages.

9. Accepting Warranty or Additional Liability. While redistributing
   the Work or Derivative Works thereof, You may choose to offer,
   and charge a fee for, acceptance of support, warranty, indemnity,
   or other liability obligations and/or rights consistent with this
   License. However, in accepting such obligations, You may act only
   on Your own behalf and on Your sole responsibility, not on behalf
   of any other Contributor, and only if You agree to indemnify,
   defend, and hold each Contributor harmless for any liability
   incurred by, or claims asserted against, such Contributor by reason
   of your accepting any such warranty or additional liability.

END OF TERMS AND CONDITIONS

APPENDIX: How to apply the Apache License to your work.

   To apply the Apache License to your work, attach the following
   boilerplate notice, with the fields enclosed by brackets "[]"
   replaced with your own identifying information. (Don't include
   the brackets!)  The text should be enclosed in the appropriate
   comment syntax for the file format. We also recommend that a
   file or class name and description of purpose be included on the
   same "printed page" as the copyright notice for easier
   identification within third-party archives.

Copyright [yyyy] [name of copyright owner]

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

	http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
```

### dpi：libm

上游将 libm 作为关闭 std 功能时使用的实现，适用下列条款。

```text
rust-lang/libm as a whole is available for use under the MIT license:

------------------------------------------------------------------------------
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
------------------------------------------------------------------------------

This Rust library contains the following copyrights:

    Copyright (c) 2018 Jorge Aparicio

Portions of this software are derived from third-party works licensed under
terms compatible with the above MIT license:

* musl libc https://www.musl-libc.org/. This library contains the following
  copyright:

      Copyright © 2005-2020 Rich Felker, et al.

* The CORE-MATH project https://core-math.gitlabpages.inria.fr/. CORE-MATH
  routines are available under the MIT license on a per-file basis.

The musl libc COPYRIGHT file also includes the following notice relevant to
math portions of the library:

------------------------------------------------------------------------------
Much of the math library code (src/math/* and src/complex/*) is
Copyright © 1993,2004 Sun Microsystems or
Copyright © 2003-2011 David Schultz or
Copyright © 2003-2009 Steven G. Kargl or
Copyright © 2003-2009 Bruce D. Evans or
Copyright © 2008 Stephen L. Moshier or
Copyright © 2017-2018 Arm Limited
and labelled as such in comments in the individual source files. All
have been licensed under extremely permissive terms.
------------------------------------------------------------------------------
```

### dunce — CC0 1.0

```text
Creative Commons Legal Code

CC0 1.0 Universal

    CREATIVE COMMONS CORPORATION IS NOT A LAW FIRM AND DOES NOT PROVIDE
    LEGAL SERVICES. DISTRIBUTION OF THIS DOCUMENT DOES NOT CREATE AN
    ATTORNEY-CLIENT RELATIONSHIP. CREATIVE COMMONS PROVIDES THIS
    INFORMATION ON AN "AS-IS" BASIS. CREATIVE COMMONS MAKES NO WARRANTIES
    REGARDING THE USE OF THIS DOCUMENT OR THE INFORMATION OR WORKS
    PROVIDED HEREUNDER, AND DISCLAIMS LIABILITY FOR DAMAGES RESULTING FROM
    THE USE OF THIS DOCUMENT OR THE INFORMATION OR WORKS PROVIDED
    HEREUNDER.

Statement of Purpose

The laws of most jurisdictions throughout the world automatically confer
exclusive Copyright and Related Rights (defined below) upon the creator
and subsequent owner(s) (each and all, an "owner") of an original work of
authorship and/or a database (each, a "Work").

Certain owners wish to permanently relinquish those rights to a Work for
the purpose of contributing to a commons of creative, cultural and
scientific works ("Commons") that the public can reliably and without fear
of later claims of infringement build upon, modify, incorporate in other
works, reuse and redistribute as freely as possible in any form whatsoever
and for any purposes, including without limitation commercial purposes.
These owners may contribute to the Commons to promote the ideal of a free
culture and the further production of creative, cultural and scientific
works, or to gain reputation or greater distribution for their Work in
part through the use and efforts of others.

For these and/or other purposes and motivations, and without any
expectation of additional consideration or compensation, the person
associating CC0 with a Work (the "Affirmer"), to the extent that he or she
is an owner of Copyright and Related Rights in the Work, voluntarily
elects to apply CC0 to the Work and publicly distribute the Work under its
terms, with knowledge of his or her Copyright and Related Rights in the
Work and the meaning and intended legal effect of CC0 on those rights.

1. Copyright and Related Rights. A Work made available under CC0 may be
protected by copyright and related or neighboring rights ("Copyright and
Related Rights"). Copyright and Related Rights include, but are not
limited to, the following:

  i. the right to reproduce, adapt, distribute, perform, display,
     communicate, and translate a Work;
 ii. moral rights retained by the original author(s) and/or performer(s);
iii. publicity and privacy rights pertaining to a person's image or
     likeness depicted in a Work;
 iv. rights protecting against unfair competition in regards to a Work,
     subject to the limitations in paragraph 4(a), below;
  v. rights protecting the extraction, dissemination, use and reuse of data
     in a Work;
 vi. database rights (such as those arising under Directive 96/9/EC of the
     European Parliament and of the Council of 11 March 1996 on the legal
     protection of databases, and under any national implementation
     thereof, including any amended or successor version of such
     directive); and
vii. other similar, equivalent or corresponding rights throughout the
     world based on applicable law or treaty, and any national
     implementations thereof.

2. Waiver. To the greatest extent permitted by, but not in contravention
of, applicable law, Affirmer hereby overtly, fully, permanently,
irrevocably and unconditionally waives, abandons, and surrenders all of
Affirmer's Copyright and Related Rights and associated claims and causes
of action, whether now known or unknown (including existing as well as
future claims and causes of action), in the Work (i) in all territories
worldwide, (ii) for the maximum duration provided by applicable law or
treaty (including future time extensions), (iii) in any current or future
medium and for any number of copies, and (iv) for any purpose whatsoever,
including without limitation commercial, advertising or promotional
purposes (the "Waiver"). Affirmer makes the Waiver for the benefit of each
member of the public at large and to the detriment of Affirmer's heirs and
successors, fully intending that such Waiver shall not be subject to
revocation, rescission, cancellation, termination, or any other legal or
equitable action to disrupt the quiet enjoyment of the Work by the public
as contemplated by Affirmer's express Statement of Purpose.

3. Public License Fallback. Should any part of the Waiver for any reason
be judged legally invalid or ineffective under applicable law, then the
Waiver shall be preserved to the maximum extent permitted taking into
account Affirmer's express Statement of Purpose. In addition, to the
extent the Waiver is so judged Affirmer hereby grants to each affected
person a royalty-free, non transferable, non sublicensable, non exclusive,
irrevocable and unconditional license to exercise Affirmer's Copyright and
Related Rights in the Work (i) in all territories worldwide, (ii) for the
maximum duration provided by applicable law or treaty (including future
time extensions), (iii) in any current or future medium and for any number
of copies, and (iv) for any purpose whatsoever, including without
limitation commercial, advertising or promotional purposes (the
"License"). The License shall be deemed effective as of the date CC0 was
applied by Affirmer to the Work. Should any part of the License for any
reason be judged legally invalid or ineffective under applicable law, such
partial invalidity or ineffectiveness shall not invalidate the remainder
of the License, and in such case Affirmer hereby affirms that he or she
will not (i) exercise any of his or her remaining Copyright and Related
Rights in the Work or (ii) assert any associated claims and causes of
action with respect to the Work, in either case contrary to Affirmer's
express Statement of Purpose.

4. Limitations and Disclaimers.

 a. No trademark or patent rights held by Affirmer are waived, abandoned,
    surrendered, licensed or otherwise affected by this document.
 b. Affirmer offers the Work as-is and makes no representations or
    warranties of any kind concerning the Work, express, implied,
    statutory or otherwise, including without limitation warranties of
    title, merchantability, fitness for a particular purpose, non
    infringement, or the absence of latent or other defects, accuracy, or
    the present or absence of errors, whether or not discoverable, all to
    the greatest extent permissible under applicable law.
 c. Affirmer disclaims responsibility for clearing rights of other persons
    that may apply to the Work or any use thereof, including without
    limitation any person's Copyright and Related Rights in the Work.
    Further, Affirmer disclaims responsibility for obtaining any necessary
    consents, permissions or other rights required for any use of the
    Work.
 d. Affirmer understands and acknowledges that Creative Commons is not a
    party to this document and has no duty or obligation with respect to
    this CC0 or use of the Work.
```

## Apache License 2.0

适用于 Tao 和 dpi 的 Apache 许可部分。

```text
Apache License
                           Version 2.0, January 2004
                        http://www.apache.org/licenses/

   TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION

   1. Definitions.

      "License" shall mean the terms and conditions for use, reproduction,
      and distribution as defined by Sections 1 through 9 of this document.

      "Licensor" shall mean the copyright owner or entity authorized by
      the copyright owner that is granting the License.

      "Legal Entity" shall mean the union of the acting entity and all
      other entities that control, are controlled by, or are under common
      control with that entity. For the purposes of this definition,
      "control" means (i) the power, direct or indirect, to cause the
      direction or management of such entity, whether by contract or
      otherwise, or (ii) ownership of fifty percent (50%) or more of the
      outstanding shares, or (iii) beneficial ownership of such entity.

      "You" (or "Your") shall mean an individual or Legal Entity
      exercising permissions granted by this License.

      "Source" form shall mean the preferred form for making modifications,
      including but not limited to software source code, documentation
      source, and configuration files.

      "Object" form shall mean any form resulting from mechanical
      transformation or translation of a Source form, including but
      not limited to compiled object code, generated documentation,
      and conversions to other media types.

      "Work" shall mean the work of authorship, whether in Source or
      Object form, made available under the License, as indicated by a
      copyright notice that is included in or attached to the work
      (an example is provided in the Appendix below).

      "Derivative Works" shall mean any work, whether in Source or Object
      form, that is based on (or derived from) the Work and for which the
      editorial revisions, annotations, elaborations, or other modifications
      represent, as a whole, an original work of authorship. For the purposes
      of this License, Derivative Works shall not include works that remain
      separable from, or merely link (or bind by name) to the interfaces of,
      the Work and Derivative Works thereof.

      "Contribution" shall mean any work of authorship, including
      the original version of the Work and any modifications or additions
      to that Work or Derivative Works thereof, that is intentionally
      submitted to Licensor for inclusion in the Work by the copyright owner
      or by an individual or Legal Entity authorized to submit on behalf of
      the copyright owner. For the purposes of this definition, "submitted"
      means any form of electronic, verbal, or written communication sent
      to the Licensor or its representatives, including but not limited to
      communication on electronic mailing lists, source code control systems,
      and issue tracking systems that are managed by, or on behalf of, the
      Licensor for the purpose of discussing and improving the Work, but
      excluding communication that is conspicuously marked or otherwise
      designated in writing by the copyright owner as "Not a Contribution."

      "Contributor" shall mean Licensor and any individual or Legal Entity
      on behalf of whom a Contribution has been received by Licensor and
      subsequently incorporated within the Work.

   2. Grant of Copyright License. Subject to the terms and conditions of
      this License, each Contributor hereby grants to You a perpetual,
      worldwide, non-exclusive, no-charge, royalty-free, irrevocable
      copyright license to reproduce, prepare Derivative Works of,
      publicly display, publicly perform, sublicense, and distribute the
      Work and such Derivative Works in Source or Object form.

   3. Grant of Patent License. Subject to the terms and conditions of
      this License, each Contributor hereby grants to You a perpetual,
      worldwide, non-exclusive, no-charge, royalty-free, irrevocable
      (except as stated in this section) patent license to make, have made,
      use, offer to sell, sell, import, and otherwise transfer the Work,
      where such license applies only to those patent claims licensable
      by such Contributor that are necessarily infringed by their
      Contribution(s) alone or by combination of their Contribution(s)
      with the Work to which such Contribution(s) was submitted. If You
      institute patent litigation against any entity (including a
      cross-claim or counterclaim in a lawsuit) alleging that the Work
      or a Contribution incorporated within the Work constitutes direct
      or contributory patent infringement, then any patent licenses
      granted to You under this License for that Work shall terminate
      as of the date such litigation is filed.

   4. Redistribution. You may reproduce and distribute copies of the
      Work or Derivative Works thereof in any medium, with or without
      modifications, and in Source or Object form, provided that You
      meet the following conditions:

      (a) You must give any other recipients of the Work or
          Derivative Works a copy of this License; and

      (b) You must cause any modified files to carry prominent notices
          stating that You changed the files; and

      (c) You must retain, in the Source form of any Derivative Works
          that You distribute, all copyright, patent, trademark, and
          attribution notices from the Source form of the Work,
          excluding those notices that do not pertain to any part of
          the Derivative Works; and

      (d) If the Work includes a "NOTICE" text file as part of its
          distribution, then any Derivative Works that You distribute must
          include a readable copy of the attribution notices contained
          within such NOTICE file, excluding those notices that do not
          pertain to any part of the Derivative Works, in at least one
          of the following places: within a NOTICE text file distributed
          as part of the Derivative Works; within the Source form or
          documentation, if provided along with the Derivative Works; or,
          within a display generated by the Derivative Works, if and
          wherever such third-party notices normally appear. The contents
          of the NOTICE file are for informational purposes only and
          do not modify the License. You may add Your own attribution
          notices within Derivative Works that You distribute, alongside
          or as an addendum to the NOTICE text from the Work, provided
          that such additional attribution notices cannot be construed
          as modifying the License.

      You may add Your own copyright statement to Your modifications and
      may provide additional or different license terms and conditions
      for use, reproduction, or distribution of Your modifications, or
      for any such Derivative Works as a whole, provided Your use,
      reproduction, and distribution of the Work otherwise complies with
      the conditions stated in this License.

   5. Submission of Contributions. Unless You explicitly state otherwise,
      any Contribution intentionally submitted for inclusion in the Work
      by You to the Licensor shall be under the terms and conditions of
      this License, without any additional terms or conditions.
      Notwithstanding the above, nothing herein shall supersede or modify
      the terms of any separate license agreement you may have executed
      with Licensor regarding such Contributions.

   6. Trademarks. This License does not grant permission to use the trade
      names, trademarks, service marks, or product names of the Licensor,
      except as required for reasonable and customary use in describing the
      origin of the Work and reproducing the content of the NOTICE file.

   7. Disclaimer of Warranty. Unless required by applicable law or
      agreed to in writing, Licensor provides the Work (and each
      Contributor provides its Contributions) on an "AS IS" BASIS,
      WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or
      implied, including, without limitation, any warranties or conditions
      of TITLE, NON-INFRINGEMENT, MERCHANTABILITY, or FITNESS FOR A
      PARTICULAR PURPOSE. You are solely responsible for determining the
      appropriateness of using or redistributing the Work and assume any
      risks associated with Your exercise of permissions under this License.

   8. Limitation of Liability. In no event and under no legal theory,
      whether in tort (including negligence), contract, or otherwise,
      unless required by applicable law (such as deliberate and grossly
      negligent acts) or agreed to in writing, shall any Contributor be
      liable to You for damages, including any direct, indirect, special,
      incidental, or consequential damages of any character arising as a
      result of this License or out of the use or inability to use the
      Work (including but not limited to damages for loss of goodwill,
      work stoppage, computer failure or malfunction, or any and all
      other commercial damages or losses), even if such Contributor
      has been advised of the possibility of such damages.

   9. Accepting Warranty or Additional Liability. While redistributing
      the Work or Derivative Works thereof, You may choose to offer,
      and charge a fee for, acceptance of support, warranty, indemnity,
      or other liability obligations and/or rights consistent with this
      License. However, in accepting such obligations, You may act only
      on Your own behalf and on Your sole responsibility, not on behalf
      of any other Contributor, and only if You agree to indemnify,
      defend, and hold each Contributor harmless for any liability
      incurred by, or claims asserted against, such Contributor by reason
      of your accepting any such warranty or additional liability.

   END OF TERMS AND CONDITIONS

   APPENDIX: How to apply the Apache License to your work.

      To apply the Apache License to your work, attach the following
      boilerplate notice, with the fields enclosed by brackets "{}"
      replaced with your own identifying information. (Don't include
      the brackets!)  The text should be enclosed in the appropriate
      comment syntax for the file format. We also recommend that a
      file or class name and description of purpose be included on the
      same "printed page" as the copyright notice for easier
      identification within third-party archives.

   Copyright {yyyy} {name of copyright owner}

   Licensed under the Apache License, Version 2.0 (the "License");
   you may not use this file except in compliance with the License.
   You may obtain a copy of the License at

       http://www.apache.org/licenses/LICENSE-2.0

   Unless required by applicable law or agreed to in writing, software
   distributed under the License is distributed on an "AS IS" BASIS,
   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
   See the License for the specific language governing permissions and
   limitations under the License.
```
