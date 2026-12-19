use super::Parsed;
use std::collections::HashSet;

struct Bits<'data> {
    data: &'data [u8],
    offset: usize,
}

impl<'data> Bits<'data> {
    fn skip(&mut self, count: usize) -> Parsed<()> {
        if count > self.data.len() * 8 - self.offset {
            return Err("游戏事件不完整");
        }
        self.offset += count;
        Ok(())
    }

    fn number(&mut self, mut count: usize) -> Parsed<usize> {
        let mut value = 0usize;
        while count > 0 {
            let byte = self.data.get(self.offset / 8).ok_or("游戏事件不完整")?;
            let first = self.offset % 8;
            let width = count.min(8 - first);
            value = (value << width) | (((byte >> first) as usize) & ((1 << width) - 1));
            count -= width;
            self.offset += width;
        }
        Ok(value)
    }

    fn frame(&mut self) -> Parsed<usize> {
        let first = self.number(8)?;
        let mut value = first >> 2;
        for _ in 0..(first & 3) {
            value = value << 8 | self.number(8)?;
        }
        Ok(value)
    }

    fn align(&mut self) {
        self.offset = self.offset.div_ceil(8) * 8;
    }

    fn bytes(&mut self, bits: usize) -> Parsed<&'data [u8]> {
        let length = self.number(bits)?;
        self.align();
        let start = self.offset / 8;
        self.skip(length * 8)?;
        Ok(&self.data[start..start + length])
    }

    fn dialog(&mut self) -> Parsed<()> {
        self.skip(64)?;
        match self.number(3)? {
            0 => Ok(()),
            1 => self.skip(1),
            2 | 3 | 5 => self.skip(32),
            4 => self.bytes(11).map(|_| ()),
            _ => Err("无法识别的游戏事件"),
        }
    }
}

fn safe_name(raw: &[u8]) -> Option<&str> {
    let name = std::str::from_utf8(raw).ok()?.trim();
    if name.is_empty()
        || name == "."
        || name == ".."
        || name.contains(['/', '\\', ':', '"', '<', '>', '|', '?', '*'])
        || name.chars().any(char::is_control)
    {
        return None;
    }
    Some(name)
}

pub(super) fn names(data: &[u8], build: i64) -> Parsed<(Vec<String>, &'static str)> {
    if !(15405..=98370).contains(&build) {
        return Err("此版本只读取对局摘要");
    }
    let mut input = Bits { data, offset: 0 };
    let mut names = Vec::new();
    let mut seen = HashSet::new();
    let mut events = 0;
    let first = if build >= 24247 { 9 } else { 7 };
    while input.offset < data.len() * 8 {
        if events >= 262_144 {
            return Ok((names, "只读取了部分游戏事件"));
        }
        events += 1;
        let frame = input.frame()?;
        if frame != 0 {
            break;
        }
        input.skip(5)?;
        let code = input.number(7)?;
        if (first..first + 5).contains(&code) {
            match code - first {
                0 => {
                    if let Some(name) = safe_name(input.bytes(7)?) {
                        if seen.insert(name.to_lowercase()) {
                            if names.len() >= 512 {
                                return Ok((names, "存档名称过多，仅显示前 512 个"));
                            }
                            names.push(name.to_owned());
                        }
                    }
                }
                1 => {
                    input.bytes(6)?;
                }
                2 => {
                    input.bytes(6)?;
                    input.skip(32)?;
                    input.bytes(7)?;
                }
                3 => {
                    input.skip(32)?;
                    input.bytes(6)?;
                    input.bytes(12)?;
                }
                _ => {
                    let size = input.number(if build >= 17326 { 5 } else { 4 })?;
                    input.skip(size * 8)?;
                    if build >= 24247 {
                        input.bytes(7)?;
                    }
                }
            }
        } else {
            match code {
                5 => (),
                7 if build >= 34784 => {
                    input.skip(if build >= 38215 { 106 } else { 107 })?;
                    input.bytes(9)?;
                }
                45 => input.skip(64)?,
                55 => input.dialog()?,
                56 => {
                    for _ in 0..2 {
                        let size = input.number(if build >= 23260 { 7 } else { 8 })?;
                        input.skip(size * 32)?;
                    }
                }
                88 | 98 | 116 | 117 => input.skip(32)?,
                101 if build >= 34784 => input.skip(4)?,
                _ => return Ok((names, "只读取了部分开局事件")),
            }
        }
        input.align();
    }
    Ok((names, ""))
}
