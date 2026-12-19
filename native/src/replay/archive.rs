use super::{tagged, Field, Parsed};
use nom_mpq::{MPQ, MPQ_FILE_COMPRESS, MPQ_FILE_ENCRYPTED, MPQ_FILE_EXISTS, MPQ_FILE_SINGLE_UNIT};
use std::io::Read;

pub(super) struct Package<'data> {
    archive: MPQ,
    bytes: &'data [u8],
}

fn word(data: &[u8], start: usize) -> Parsed<usize> {
    let source = data.get(start..start + 4).ok_or("录像归档不完整")?;
    let mut value = [0u8; 4];
    value.copy_from_slice(source);
    Ok(u32::from_le_bytes(value) as usize)
}

fn halfword(data: &[u8], start: usize) -> Parsed<usize> {
    let source = data.get(start..start + 2).ok_or("录像归档不完整")?;
    Ok(u16::from_le_bytes([source[0], source[1]]) as usize)
}

pub(super) fn open(bytes: &[u8]) -> Parsed<(Field<'_>, Package<'_>)> {
    if !bytes.starts_with(b"MPQ\x1b") {
        return Err("文件不是星际争霸 II 录像");
    }
    let offset = word(bytes, 8)?;
    let length = word(bytes, 12)?;
    if length == 0 || length > 65_536 || offset < 16 + length || offset > 1024 * 1024 {
        return Err("录像头长度无效");
    }
    let table = bytes.get(offset..offset + 32).ok_or("录像归档不完整")?;
    if !table.starts_with(b"MPQ\x1a") || halfword(table, 14)? > 14 {
        return Err("录像归档头无效");
    }
    for index in [16, 20] {
        let position = word(table, index)?;
        let count = word(table, index + 8)?;
        if !(1..=65_536).contains(&count) || offset + position + count * 16 > bytes.len() {
            return Err("录像文件表不完整");
        }
    }
    let header = tagged::decode(&bytes[16..16 + length])?;
    let (_, archive) = nom_mpq::parser::parse(bytes).map_err(|_| "无法读取录像文件表")?;
    Ok((header, Package { archive, bytes }))
}

impl Package<'_> {
    pub(super) fn member(&self, name: &str, limit: usize) -> Parsed<Option<Vec<u8>>> {
        let Ok(entry) = self.archive.get_hash_table_entry(name) else {
            return Ok(None);
        };
        let block = self
            .archive
            .block_table_entries
            .get(entry.block_table_index as usize)
            .ok_or("录像成员索引无效")?;
        if block.flags & MPQ_FILE_EXISTS == 0 || block.size == 0 {
            return Ok(None);
        }
        if block.flags & (MPQ_FILE_ENCRYPTED | 0x100) != 0 {
            return Err("录像成员类型不支持");
        }
        let size = block.size as usize;
        let stored = block.archived_size as usize;
        if size.max(stored) > limit {
            return Err("录像成员超过读取限制");
        }
        let start = self.archive.archive_header.offset + block.offset as usize;
        let data = self
            .bytes
            .get(start..start + stored)
            .ok_or("录像成员不完整")?;
        if block.flags & MPQ_FILE_COMPRESS == 0 {
            if size != stored {
                return Err("录像成员长度不符");
            }
            return Ok(Some(data.to_vec()));
        }
        let mut result = Vec::with_capacity(size);
        if block.flags & MPQ_FILE_SINGLE_UNIT != 0 {
            sector(data, size, &mut result)?;
        } else {
            let sector_size = 512usize << self.archive.archive_header.sector_size_shift;
            let sectors = size.div_ceil(sector_size);
            let mut cursor = word(data, 0)?;
            if cursor < (sectors + 1) * 4 {
                return Err("录像分区表不完整");
            }
            for index in 1..=sectors {
                let end = word(data, index * 4)?;
                let raw = data.get(cursor..end).ok_or("录像分区长度无效")?;
                let expected = sector_size.min(size - result.len());
                sector(raw, expected, &mut result)?;
                cursor = end;
            }
        }
        Ok(Some(result))
    }
}

fn sector(raw: &[u8], size: usize, out: &mut Vec<u8>) -> Parsed<()> {
    if raw.len() == size {
        out.extend_from_slice(raw);
        return Ok(());
    }
    let start = out.len();
    let limit = size as u64 + 1;
    let result = match raw {
        [2, rest @ ..] => flate2::read::ZlibDecoder::new(rest)
            .take(limit)
            .read_to_end(out),
        [16, rest @ ..] => bzip2_rs::DecoderReader::new(rest)
            .take(limit)
            .read_to_end(out),
        _ => return Err("录像分区的压缩类型不受支持"),
    };
    if result.map_err(|_| "录像分区解压失败")? != size || out.len() != start + size {
        return Err("录像分区长度不符");
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    #[test]
    fn compressed_output_is_bounded_and_checked() {
        let mut encoder = flate2::write::ZlibEncoder::new(vec![2], flate2::Compression::default());
        encoder.write_all(&[42; 256]).unwrap();
        let compressed = encoder.finish().unwrap();
        let mut decoded = Vec::new();
        sector(&compressed, 256, &mut decoded).unwrap();
        assert_eq!(decoded, [42; 256]);
        assert!(sector(&compressed, 64, &mut decoded).is_err());
        assert_eq!(decoded.len(), 256 + 65);
        assert!(sector(&compressed, 512, &mut Vec::new()).is_err());
        assert!(sector(&[1, 2, 3], 200, &mut Vec::new()).is_err());
    }

    #[test]
    fn mpq_sector_shift_follows_format_version_and_rejects_truncated_data() {
        let mut header = [0; 32];
        header[12..14].copy_from_slice(&3u16.to_le_bytes());
        header[14..16].copy_from_slice(&5u16.to_le_bytes());
        assert_eq!(halfword(&header, 14), Ok(5));
        assert!(halfword(&header[..15], 14).is_err());
    }
}
