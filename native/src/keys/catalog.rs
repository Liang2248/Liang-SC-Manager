use super::Section;
use std::sync::OnceLock;

#[derive(Clone, Copy)]
pub(super) struct Layout {
    pub id: &'static str,
    pub name: &'static str,
    pub description: &'static str,
    pub suffix: &'static str,
    pub profile: &'static str,
    index: usize,
}

pub(super) const LAYOUTS: [Layout; 7] = [
    Layout {
        id: "standard",
        name: "标准排列",
        description: "右手握鼠标，使用常规命令快捷键。",
        suffix: "",
        profile: "0_Default",
        index: 0,
    },
    Layout {
        id: "standard-left",
        name: "标准排列（惯用左手）",
        description: "左手握鼠标，主要快捷键移至键盘右侧。",
        suffix: "_NRS",
        profile: "1_NameRightSide",
        index: 1,
    },
    Layout {
        id: "grid",
        name: "顺序排列",
        description: "按命令面板位置使用 QWERT、ASDFG、ZXCVB。",
        suffix: "_GLS",
        profile: "2_GridLeftSide",
        index: 3,
    },
    Layout {
        id: "grid-left",
        name: "顺序排列（惯用左手）",
        description: "左手握鼠标，命令面板映射到 U、I、O 等右侧按键。",
        suffix: "_GRS",
        profile: "3_GridRightSide",
        index: 4,
    },
    Layout {
        id: "classic",
        name: "传统排列",
        description: "沿用经典星际争霸的常用按键，允许同组指令共用按键。",
        suffix: "_SC1",
        profile: "4_Classic",
        index: 2,
    },
    Layout {
        id: "us",
        name: "美国标准排列",
        description: "使用游戏的美国英语标准键位。",
        suffix: "_USD",
        profile: "5_enUSDefault",
        index: 5,
    },
    Layout {
        id: "us-left",
        name: "美国标准排列（惯用左手）",
        description: "美国英语标准键位的左手排列。",
        suffix: "_USDL",
        profile: "6_enUSDefaultLeft",
        index: 6,
    },
];

pub(super) fn layout(new: bool, id: &str, suffix: &str) -> Result<Layout, String> {
    let template = LAYOUTS
        .iter()
        .find(|layout| {
            if new && !id.is_empty() {
                layout.id == id
            } else {
                layout.suffix.eq_ignore_ascii_case(suffix)
            }
        })
        .copied()
        .ok_or("无法识别这个基础布局，请在游戏中核实该方案。")?;
    if !id.is_empty() && template.id != id {
        return Err("当前布局与预览时不同，请重新打开方案。".into());
    }
    Ok(template)
}

impl Layout {
    pub(super) fn grid(self) -> bool {
        matches!(self.index, 3 | 4)
    }

    pub(super) fn template(self) -> String {
        let mut text = String::from("[Settings]\r\n");
        if self.grid() {
            text.push_str("Grid=1\r\n");
        }
        if self.id == "classic" {
            text.push_str("AllowSetConflicts=1\r\n");
        }
        if !self.suffix.is_empty() {
            text.push_str(&format!("Suffix={}\r\n", self.suffix));
        }
        text
    }
}

pub(super) struct Entry {
    pub id: String,
    pub name: &'static str,
    pub group: &'static str,
    pub section: Section,
    bindings: [&'static str; 5],
}

impl Entry {
    pub(super) fn binding(&self, layout: Layout) -> &'static str {
        self.bindings.get(layout.index).copied().unwrap_or_default()
    }
}

pub(super) fn entries() -> &'static [Entry] {
    static TABLE: OnceLock<Vec<Entry>> = OnceLock::new();
    TABLE.get_or_init(|| {
        let mut items = Vec::new();
        for (section, data) in [
            (Section::Hotkeys, include_str!("global.tsv")),
            (Section::Commands, include_str!("commands.tsv")),
        ] {
            for line in data.lines() {
                let mut fields = line.split('\t');
                let id = fields.next().unwrap().to_owned();
                let name = fields.next().unwrap();
                let group = fields.next().unwrap();
                let mut bindings = [""; 5];
                for (index, key) in fields.enumerate() {
                    bindings[index] = match key {
                        "=" => bindings[0],
                        "-" => "",
                        value => value,
                    };
                }
                items.push(Entry {
                    id,
                    name,
                    group,
                    section,
                    bindings,
                });
            }
        }
        items
    })
}

pub(super) fn extra_name(id: &str) -> String {
    let (action, target) = id.split_once('/').unwrap_or((id, ""));
    let name = match action {
        "AlarakKnockback" => "阿拉纳克 · 毁灭波",
        "ArtanisLightningDash" | "ArtanisLightningDash2" => "阿塔尼斯 · 闪电冲锋",
        "Charge2" => "冲锋",
        "DarkArchonMindControl32" => "黑暗执政官 · 精神控制",
        "DarkTemplarShadowDash" => "黑暗圣堂武士 · 暗影步",
        "DevastatingShot" => "毁灭射击",
        "Drag" => "德哈卡 · 拉拽",
        "FenixSOACharge" => "菲尼克斯 · 冲锋",
        "KerriganEpilogue03QuantumRay" => "凯瑞甘 · 量子射线",
        "KerriganVoidKineticBlast" => "凯瑞甘 · 动能冲击",
        "LightningBomb2" => "风暴战舰 · 分解",
        "MindBolt" => "凯瑞甘 · 心灵冲击",
        "NiadraFly" => "尼雅德拉 · 飞行",
        "NovaWeaponCanisterRifleSnipe" => "诺娃 · 狙击",
        "ParasiticInvasion" | "SwarmQueenParasiticInvasion" => "寄生入侵",
        "Reclamation" => "凯拉克斯 · 回收",
        "SJHyperionBlink" => "休伯利安号 · 跳跃",
        "VoidDarkTemplarShadowFury" => "暗影之怒",
        "VoidRay" => "折跃虚空辉光舰",
        "VoidSentryShieldRepair" | "VoidSentryShieldRepairDouble" => "机械哨兵 · 护盾恢复",
        "VorazunBlink" => "沃拉尊 · 闪烁",
        _ => {
            return if target.is_empty() {
                format!("地图命令 · {action}")
            } else {
                format!("{target} · {action}")
            }
        }
    };
    name.to_owned()
}
