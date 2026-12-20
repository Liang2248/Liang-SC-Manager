# 快捷键编辑器 · 0.3.1

## 核对已有方案

在「快捷键」选择账号，再从顶部下拉框打开方案。程序读取 `Accounts/<账号>/Hotkeys/<名称>.SC2Hotkeys`，按文件中的基础布局和单项覆盖显示键位。外部方案用「导入」添加，先检查格式，目标同名时停止。

方案名用于区分文件，不决定命令的含义或按键。选择一项功能，展开「查看文件绑定」可核对文件名、区域、命令与原始按键顺序；「查看继承来源」表示文件没有单独设置这一项。例如「全局 → 单位管理 → 选择技能或AI目标」对应 `[Hotkeys] TargetChoose`，和其他命令使用同一套编辑规则。

- 逗号分隔的第一项是主键，后续各项是有序副键。点键帽修改、移除或把副键移为主键。移除主键会让第一个副键递补。
- 点击「添加副键」逐个录入；不会按命令、方案名或副键数量补齐、替换或重排。原位保存后仍选中刚编辑的功能。
- 「清空绑定」写入空赋值；「恢复默认」移除覆盖，重新继承预设。「未解析」表示无法核实继承值，与明确的「未绑定」不同。已有的自定义覆盖仍按文件显示。

## 分类、编辑和保存

「人类」「异虫」「星灵」按单位与建筑浏览。「全局」按 AI、镜头、聊天、编组、英雄、物品栏、菜单、观战者、录像、单位管理、用户界面、UI 编辑器和顶部技能条法术分组。顺序布局另有「网格按键」。「更多」包含通用指令、战役、合作任务和地图扩展。目录外的文件命令保留原标识。

可全部展开或折叠分组，在命令树上按方向键移动、展开或折叠，按 Enter 编辑主键。`Ctrl+F` 可跨分类查功能、单位、命令标识或按键，如 `F2`、`Ctrl+F`。筛选「自定义」「待保存」「可能冲突」，或用「比较方案」对照另一套方案。冲突提示仅供核查，不同命令面板或操作阶段可以复用按键。

`Ctrl+Z` 撤销，`Ctrl+Y` 重做。退出游戏和编辑器后，`Ctrl+S` 预览并确认修改，`Ctrl+Shift+S` 另存为。游戏预设只读，修改后另存到所选账号。文件格式支持 UTF-8（可带 BOM）及带 BOM 的 UTF-16。空文件、异常编码、重复命令或无法识别的布局会阻止编辑；原文件被外部改动时请重新打开。

## 游戏预设与参考布局

在「设置 → 资料位置」选择游戏安装目录。匹配已支持的游戏构建及资源时，程序只读访问本机 `SC2Data`，加载预设原文、可用的中文名称、分类和键位。界面显示「本机游戏预设」及版本来源。下表的游戏标识用于账号配置，管理器 ID 仅用于程序内部区分布局。

| 游戏名称 | 游戏预设标识 | 管理器 ID | `[Settings] Suffix` |
|---|---|---|---|
| 标准排列 | `0_Default` | `standard` | 无 |
| 标准排列（惯用左手） | `1_NameRightSide` | `standard-left` | `_NRS` |
| 顺序排列 | `2_GridLeftSide` | `grid` | `_GLS` |
| 顺序排列（惯用左手） | `3_GridRightSide` | `grid-left` | `_GRS` |
| 传统排列 | `4_Classic` | `classic` | `_SC1` |
| 美国标准排列 | `5_enUSDefault` | `us` | `_USD` |
| 美国标准排列（惯用左手） | `6_enUSDefaultLeft` | `us-left` | `_USDL` |

顺序排列按 3 行 × 5 列设置按键。匹配游戏时，15 格按键来自游戏，文件覆盖优先；单位命令落在哪一格采用参考坐标，标为「位置参考」。战役、指挥官、补丁或地图可能改变按钮位置。具体命令的实际键位以游戏面板为准。

没有匹配的游戏资源时，布局标为「离线参考」。此时可查看、编辑自己的方案，或从参考布局另存；美国标准的两套布局缺少可靠继承值时会显示「未解析」。不能直接把离线参考设为游戏默认。

## 设为账号默认

选中已读取的本机游戏预设或已保存的自定义文件，点「设为默认」并确认。程序仅替换所选账号 `Variables.txt` 中唯一可识别的 `hotkeyprofile` 值，保留引号、扩展名、空白、注释、编码和其他字段。同一账号各区服共用这一设置。字段缺失、重复或已变动时，先在游戏中选择一次自定义方案并正常退出，再按 `F5` 重新扫描。

七个游戏预设标识是保留文件名。新建、导入、改名、移动或复制时请避开这些名称。已有同名文件不能当作普通自定义默认方案，先另存为其他名称；当前默认指向同名歧义项时，需在游戏里先核对选择。改名、移动或删除当前默认方案前，先切换默认。

## 本地核验范围

- 游戏 `5.0.17.98370`：七套预设原样复制核验通过，从本机资源取得 262 个名称。普通布局每套 249 个全局项、顺序布局每套 264 个全局项均已解析。非顺序布局的单位、战役及合作命令中，每套仍有 91–104 项因多来源冲突或缺失而标为「未解析」。
- 只读核对 7 份个人方案，未改动时均逐字节往返一致。其中一份的 26 个字母副键顺序与游戏截图相符。统计不包含账号、路径、文件名或个人配置内容。
- 合成测试覆盖分类筛选、命令定位、切换方案、比较和保存确认。用内容相同、文件名不同的方案验证读写一致；把 26 个非字母表顺序的副键绑定到另一条命令，核对显示顺序和单项修改的保存结果。未写入真实账号，也未验证登录后的游戏效果或云同步。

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
