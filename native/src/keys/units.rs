pub(super) fn classify(id: &str) -> Option<(&'static str, &'static str)> {
    if let Some((_, unit)) = id.split_once('/') {
        return Some(match unit {
            "Adept" => ("使徒", "单位"),
            "Baneling" | "BanelingBurrowed" => ("爆虫", "单位"),
            "Battlecruiser" => ("战列巡航舰", "单位"),
            "Carrier" => ("航母", "单位"),
            "Corruptor" => ("腐化者", "单位"),
            "Cyclone" => ("飓风", "单位"),
            "DarkTemplar" => ("黑暗圣堂武士", "单位"),
            "Disruptor" => ("干扰者", "单位"),
            "Drone" => ("工蜂", "单位"),
            "Ghost" => ("幽灵", "单位"),
            "Hellion" => ("恶火与恶蝠", "单位"),
            "HighTemplar" => ("高阶圣堂武士", "单位"),
            "Hydralisk" => ("刺蛇", "单位"),
            "Infestor" | "InfestorBurrowed" => ("感染者", "单位"),
            "Larva" => ("幼虫", "单位"),
            "Liberator" => ("解放者", "单位"),
            "LocustMPFlying" => ("蝗虫", "单位"),
            "LurkerMP" => ("潜伏者", "单位"),
            "Medivac" => ("医疗运输机", "单位"),
            "Mothership" => ("母舰", "单位"),
            "MothershipCore" => ("母舰核心", "单位"),
            "NovaStoneHeroic" => ("诺娃", "单位"),
            "Observer" => ("观察者", "单位"),
            "Oracle" => ("先知", "单位"),
            "Overlord" => ("王虫", "单位"),
            "Overseer" => ("眼虫", "单位"),
            "Phoenix" => ("凤凰", "单位"),
            "Probe" => ("探机", "单位"),
            "Queen" => ("虫后", "单位"),
            "Ravager" => ("破坏者", "单位"),
            "Raven" => ("铁鸦", "单位"),
            "Reaper" => ("死神", "单位"),
            "Roach" => ("蟑螂", "单位"),
            "SCV" => ("SCV（太空工程车）", "单位"),
            "Sentry" => ("机械哨兵", "单位"),
            "Stalker" => ("追猎者", "单位"),
            "SwarmHostBurrowedMP" | "SwarmHostMP" => ("虫群宿主", "单位"),
            "Viper" => ("飞蛇", "单位"),
            "VoidRay" => ("虚空辉光舰", "单位"),
            "WarpPrism" => ("折跃棱镜", "单位"),
            "WidowMine" => ("寡妇雷", "单位"),
            "Zealot" => ("狂热者", "单位"),
            "Zergling" => ("跳虫", "单位"),
            "Armory" => ("军械库", "建筑"),
            "BanelingNest" => ("爆虫巢", "建筑"),
            "Barracks" => ("兵营", "建筑"),
            "BarracksTechLab" => ("兵营科技实验室", "建筑"),
            "Bunker" => ("地堡", "建筑"),
            "CommandCenter" => ("指挥中心", "建筑"),
            "CreepTumorBurrowed" => ("菌毯肿瘤", "建筑"),
            "CyberneticsCore" => ("控制芯核", "建筑"),
            "DarkShrine" => ("黑暗圣所", "建筑"),
            "EngineeringBay" => ("工程站", "建筑"),
            "EvolutionChamber" => ("进化腔", "建筑"),
            "Factory" => ("重工厂", "建筑"),
            "FactoryTechLab" => ("重工厂科技实验室", "建筑"),
            "FleetBeacon" => ("舰队航标", "建筑"),
            "Forge" => ("锻炉", "建筑"),
            "FusionCore" => ("聚变芯体", "建筑"),
            "Gateway" => ("传送门", "建筑"),
            "GhostAcademy" => ("幽灵军校", "建筑"),
            "Hatchery" => ("孵化场", "建筑"),
            "HydraliskDen" => ("刺蛇巢", "建筑"),
            "InfestationPit" => ("感染深渊", "建筑"),
            "Lair" => ("虫穴", "建筑"),
            "LurkerDenMP" => ("潜伏者巢", "建筑"),
            "Nexus" => ("星灵枢纽", "建筑"),
            "NydusNetwork" => ("坑道网络", "建筑"),
            "OrbitalCommand" => ("轨道控制基地", "建筑"),
            "PlanetaryFortress" => ("行星要塞", "建筑"),
            "RoachWarren" => ("蟑螂温室", "建筑"),
            "RoboticsBay" => ("机械研究所", "建筑"),
            "RoboticsFacility" => ("机械台", "建筑"),
            "ShieldBattery" => ("护盾充能器", "建筑"),
            "SpawningPool" => ("分裂池", "建筑"),
            "SpineCrawler" | "SpineCrawlerUprooted" => ("脊针爬虫", "建筑"),
            "Spire" => ("尖塔", "建筑"),
            "SporeCrawler" | "SporeCrawlerUprooted" => ("孢子爬虫", "建筑"),
            "Stargate" => ("星门", "建筑"),
            "Starport" => ("星港", "建筑"),
            "StarportTechLab" => ("星港科技实验室", "建筑"),
            "SupplyDepot" | "SupplyDepotLowered" => ("补给站", "建筑"),
            "TemplarArchive" => ("圣堂武士文献馆", "建筑"),
            "TwilightCouncil" => ("暮光议会", "建筑"),
            "UltraliskCavern" => ("雷兽窟", "建筑"),
            "WarpGate" => ("折跃门", "建筑"),
            _ => return None,
        });
    }
    Some(match id {
        "Stim" => ("陆战队员、劫掠者", "单位"),
        "SiegeMode" | "Unsiege" => ("攻城坦克", "单位"),
        "ArmorpiercingMode" | "ExplosiveMode" => ("雷神", "单位"),
        "FighterMode" | "AssaultMode" => ("维京战机", "单位"),
        "CloakOnBanshee" => ("女妖", "单位"),
        "CloakOff" => ("女妖、幽灵", "单位"),
        "YamatoGun" => ("战列巡航舰", "单位"),
        "SuperStimpackStone" => ("诺娃", "单位"),
        "BurrowDown" | "BurrowUp" => ("可潜地单位", "单位"),
        "StopGenerateCreep" => ("王虫", "单位"),
        "BurrowLurkerMP" | "LurkerBurrowUp" => ("潜伏者", "单位"),
        "SwarmHostBurrowDown" | "SwarmHostBurrowUp" => ("虫群宿主", "单位"),
        "AWrp" => ("高阶圣堂武士、黑暗圣堂武士", "单位"),
        "SCV" => ("指挥中心、轨道控制基地、行星要塞", "建筑"),
        "CommandCenterLoad" | "CommandCenterUnloadAll" => ("指挥中心、行星要塞", "建筑"),
        "Larva" | "Queen" | "ResearchBurrow" | "overlordspeed" | "RallyEgg" => {
            ("孵化场、虫穴、主巢", "建筑")
        }
        "zergflyerattack1" | "zergflyerarmor1" => ("尖塔、巨型尖塔", "建筑"),
        "Zealot" | "Sentry" | "Stalker" | "HighTemplar" | "DarkTemplar" => {
            ("传送门、折跃门", "建筑")
        }
        _ => return None,
    })
}

#[cfg(test)]
mod tests {
    use super::classify;

    #[test]
    fn every_race_command_has_an_owner_without_changing_its_storage_id() {
        for line in include_str!("commands.tsv").lines() {
            let mut fields = line.split('\t');
            let id = fields.next().unwrap();
            if matches!(fields.nth(1), Some("人类" | "异虫" | "星灵")) {
                assert!(classify(id).is_some(), "{id}");
            }
        }
        assert_eq!(classify("Marine/Barracks"), Some(("兵营", "建筑")));
        assert_eq!(classify("Stim"), Some(("陆战队员、劫掠者", "单位")));
        assert_eq!(classify("Other/CustomMapUnit"), None);
    }
}
