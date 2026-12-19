use super::{entry_id, files, persist, preference_path, Answer, Change, Desktop};
use serde_json::json;
use std::collections::{HashMap, HashSet};

fn parked(operation: &str, path_id: &str) -> String {
    format!("removed:{operation}:{path_id}")
}

impl Desktop {
    pub(super) fn commit_files(
        &mut self,
        title: &str,
        changes: Vec<Change>,
        mut moved: HashMap<String, String>,
        undo: Option<&str>,
    ) -> Answer {
        let mut added = HashSet::new();
        let mut removed = HashSet::new();
        for change in &changes {
            if change.external
                || change.backup_only
                || !change
                    .path
                    .extension()
                    .is_some_and(|ext| ext.eq_ignore_ascii_case("sc2replay"))
            {
                continue;
            }
            let id = entry_id(&change.path);
            if change.data.is_none() {
                removed.insert(id);
            } else if change.expected.is_none() {
                added.insert(id);
            }
        }
        if let Some(previous) = undo.and_then(|id| self.prefs["replayMoves"][id].as_object()) {
            for (source, target) in previous {
                if let Some(target) = target.as_str() {
                    if added.contains(source) && removed.contains(target) {
                        moved.insert(target.to_owned(), source.clone());
                    }
                }
            }
        }
        if !moved.is_empty()
            && !self.prefs["replayMoves"].is_null()
            && !self.prefs["replayMoves"].is_object()
        {
            return Err("本地录像移动记录格式异常，请先备份并检查本机设置。".into());
        }
        let receipt = files::apply(&self.root, &self.storage, title, changes)?;
        if added.is_empty() && removed.is_empty() {
            return Ok(receipt);
        }
        let operation = receipt["id"].as_str().ok_or("无法核对操作编号。")?;
        let mut next = self.prefs.clone();
        if !moved.is_empty() {
            next["replayMoves"][operation] = json!(moved);
            for target in moved.values() {
                added.remove(target);
            }
        }
        for source in removed {
            moved
                .entry(source.clone())
                .or_insert_with(|| parked(operation, &source));
        }
        if let Some(previous) = undo {
            for target in added {
                moved.insert(parked(previous, &target), target);
            }
        }
        if let Some(marks) = next["marks"].as_object_mut() {
            for (source, target) in &moved {
                if let Some(mark) = marks.remove(source) {
                    marks.insert(target.clone(), mark);
                }
            }
        }
        if let Some(links) = next["links"].as_object_mut() {
            for link in links.values_mut() {
                if let Some(target) = link["replayId"]
                    .as_str()
                    .and_then(|source| moved.get(source))
                {
                    link["replayId"] = json!(target);
                }
            }
        }
        if next != self.prefs {
            persist(&preference_path(&self.storage, &self.root), &next)
                .map_err(|_| "文件操作已完成，但录像标记保存失败。请刷新并核对备注和存档来源。")?;
            self.prefs = next;
        }
        Ok(receipt)
    }
}
