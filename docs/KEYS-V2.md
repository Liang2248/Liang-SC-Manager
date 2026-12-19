# 原生快捷键编辑器

## 找到并调整快速施法

选择账号和现有方案，查找「选择目标（快速施法）」。主键通常为鼠标左键，其后的每一项都是独立副键。要用 26 个字母触发，保留鼠标左键并把 A–Z 加入副键，已有副键顺序不必调整。有多个技能共用同一按键并不一定有冲突；技能指令与选择目标发生在不同的操作阶段。

「清空」保留空赋值，表明不使用继承值。「恢复默认」移除这条自定义记录，重新使用模板的键值。游戏账户保存的方案只记录覆盖项。即使一个文件只有一条记录，仍可从完整命令列表选择尚未写入文件的功能，并为它添加按键。

## 模板与适用范围

| 名称 | 标识 | Settings / Suffix | 示例 |
|---|---|---|---|
| 标准排列 | standard | 无 | 选择全部部队 F2，攻击 A |
| 标准排列 · 左手 | standard-left | _NRS | 选择全部部队 F5，攻击 K |
| 网格排列 | grid | _GLS | 首排 Q W E R T |
| 网格排列 · 左手 | grid-left | _GRS | 首排 U I O P [ |
| 经典排列 | classic | _SC1 | 训练陆战队员 M |

模板以标准英文键盘为参照。编辑内置方案时，应另存为账号下的自定义方案。网格依据常用命令面板坐标推算，战役、指挥官、地图或补丁更换按钮位置时，面板实际键位可能不同。命令目录是离线参考，不从本机游戏解包，不代表所有版本的所有指挥官或自定义地图均已验证。目录外的自定义命令会保留原始标识并列入「地图与扩展」；没有可靠的基础值时，不推测它的继承键。

## 格式与验证

Rust 模块仅接收和返回内存字节。默认方案仅针对账号 Variables.txt 中唯一可辨认的 hotkeyprofile 字段，保留引号、扩展名、大小写、前后空白、注释、编码和其余字段。若该字段缺失、重复或值有歧义，应回游戏手动选择后再读取，不推断账号或写入文档根配置。游戏内默认选择是否被云同步覆盖，仍需玩家登录后核对。

采用 UTF-8（含可选 BOM）或带 BOM 的 UTF-16。拒绝无效编码、重复命令、未知布局后缀及不合法的键位表达。已有文件只改动所选行或补充缺少的命令。原文不变时按字节保留。

数据表列依次是命令 ID、中文名称、分组、标准、左手标准、经典、网格、左手网格。「=」沿用标准键，「-」表示未绑定。表内有 1,482 条具名单位命令和 211 条全局操作（含 30 条网格专用操作）；另有地图本地扩展。分组和中文均由本项目整理。

独立 Rust 单元测试覆盖五种模板、空赋值、恢复继承、多副键、映射到正确区域、重复和歧义保护、默认方案最小变更、UTF-16 往返。开发机只读核对 7 份本机方案，7 份无修改往返字节一致，最长绑定为 1 个主键和 26 个副键；4 份账号配置在内存中替换后再还原，字节一致。没有写回游戏资料、登录游戏或确认实际游戏内生效。

## 资料来源

- [jcfieldsdev/starcraft2-hotkey-editor 数据目录](https://github.com/jcfieldsdev/starcraft2-hotkey-editor/blob/1ea15f9b4c80d0bc7256d42146387bedbd87f7ea/www/scripts/data.js) 与 [编辑器格式说明](https://github.com/jcfieldsdev/starcraft2-hotkey-editor/blob/1ea15f9b4c80d0bc7256d42146387bedbd87f7ea/README.md)：命令标识、键位、坐标、指挥官分类及布局后缀。采用具名命令，剔除 15 条无名称的占位槽。未随软件分发图标或游戏画面。
- [BeedeBdoo/Sc2HotkeyData 的 core 全局键值](https://github.com/BeedeBdoo/Sc2HotkeyData/blob/01d5cfed97ebe902b0448fc29a517db99fa3f1c4/data/core/GameHotkeys.txt) 及 [liberty 全局键值](https://github.com/BeedeBdoo/Sc2HotkeyData/blob/01d5cfed97ebe902b0448fc29a517db99fa3f1c4/data/liberty/GameHotkeys.txt)：核对按键名称、网格行列、编队、镜头和左右手布局差异。

## jcfieldsdev/starcraft2-hotkey-editor — MIT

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
