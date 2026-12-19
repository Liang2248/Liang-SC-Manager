use super::Parsed;

#[derive(Debug)]
pub(super) enum Field<'data> {
    Empty,
    Number(i64),
    Bytes(&'data [u8]),
    Array(Vec<Field<'data>>),
    Record(Vec<(i64, Field<'data>)>),
}

impl Field<'_> {
    pub fn get(&self, key: i64) -> &Self {
        if let Self::Record(values) = self {
            if let Some((_, field)) = values.iter().find(|(index, _)| *index == key) {
                return field;
            }
        }
        &Self::Empty
    }

    pub fn number(&self) -> Option<i64> {
        if let Self::Number(number) = self {
            Some(*number)
        } else {
            None
        }
    }

    pub fn text(&self) -> Option<String> {
        let Self::Bytes(raw) = self else { return None };
        let text: String = std::str::from_utf8(raw)
            .ok()?
            .chars()
            .take(512)
            .filter(|ch| {
                !ch.is_control() && !matches!(ch, '\u{202a}'..='\u{202e}' | '\u{2066}'..='\u{2069}')
            })
            .collect();
        let text = text.trim();
        (!text.is_empty()).then(|| text.to_owned())
    }

    pub fn array(&self) -> &[Self] {
        if let Self::Array(items) = self {
            items
        } else {
            &[]
        }
    }
}

struct Reader<'data> {
    input: &'data [u8],
    remaining: usize,
}

impl<'data> Reader<'data> {
    fn take(&mut self, count: usize) -> Parsed<&'data [u8]> {
        let data = self.input.get(..count).ok_or("录像字段不完整")?;
        self.input = &self.input[count..];
        Ok(data)
    }

    fn byte(&mut self) -> Parsed<u8> {
        Ok(self.take(1)?[0])
    }

    fn number(&mut self) -> Parsed<i64> {
        let mut value = 0u64;
        for shift in (0..64).step_by(7) {
            let byte = self.byte()?;
            if shift == 63 && byte > 1 {
                break;
            }
            value |= ((byte & 127) as u64) << shift;
            if byte & 128 == 0 {
                let magnitude = (value >> 1) as i64;
                return Ok(if value & 1 == 0 {
                    magnitude
                } else {
                    -magnitude
                });
            }
        }
        Err("录像数值溢出")
    }

    fn length(&mut self, limit: usize) -> Parsed<usize> {
        match usize::try_from(self.number()?) {
            Ok(count) if count <= limit => Ok(count),
            _ => Err("录像字段超出范围"),
        }
    }

    fn field(&mut self, depth: usize) -> Parsed<Field<'data>> {
        if depth > 32 || self.remaining == 0 {
            return Err("录像字段过多或嵌套过深");
        }
        self.remaining -= 1;
        let field = match self.byte()? {
            0 => {
                let count = self.length(self.remaining.min(4096))?;
                let mut fields = Vec::new();
                for _ in 0..count {
                    fields.push(self.field(depth + 1)?);
                }
                Field::Array(fields)
            }
            1 => {
                let bits = self.length(self.input.len() * 8)?;
                self.take(bits.div_ceil(8))?;
                Field::Empty
            }
            2 => {
                let count = self.length(self.input.len())?;
                Field::Bytes(self.take(count)?)
            }
            3 => {
                self.number()?;
                self.field(depth + 1)?
            }
            4 => match self.byte()? {
                0 => Field::Empty,
                1 => self.field(depth + 1)?,
                _ => return Err("可选字段标记错误"),
            },
            5 => {
                let count = self.length(self.remaining.min(1024))?;
                let mut fields = Vec::new();
                for _ in 0..count {
                    let key = self.number()?;
                    fields.push((key, self.field(depth + 1)?));
                }
                fields.sort_unstable_by_key(|(key, _)| *key);
                if fields.windows(2).any(|pair| pair[0].0 == pair[1].0) {
                    return Err("录像字段编号重复");
                }
                Field::Record(fields)
            }
            6 => Field::Number(self.byte()? as i64),
            7 => Field::Bytes(self.take(4)?),
            8 => {
                let mut raw = [0u8; 8];
                raw.copy_from_slice(self.take(8)?);
                Field::Number(i64::from_be_bytes(raw))
            }
            9 => Field::Number(self.number()?),
            _ => return Err("录像字段类型不受支持"),
        };
        Ok(field)
    }
}

pub(super) fn decode(data: &[u8]) -> Parsed<Field<'_>> {
    let mut reader = Reader {
        input: data,
        remaining: 65_536,
    };
    let root = reader.field(0)?;
    match root {
        Field::Record(_) => Ok(root),
        _ => Err("录像数据不是记录"),
    }
}
