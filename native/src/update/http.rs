const BAD_URL: &str = "更新链接不在许可范围内。";

fn split(url: &str) -> Result<(&str, String), String> {
    if !url.bytes().all(|byte| byte.is_ascii_graphic())
        || url.contains(['#', '\\'])
        || url.len() > 8192
    {
        return Err(BAD_URL.into());
    }
    let (host, path) = url
        .strip_prefix("https://")
        .and_then(|text| text.split_once('/'))
        .ok_or(BAD_URL)?;
    if !matches!(
        host,
        "github.com" | "release-assets.githubusercontent.com" | "objects.githubusercontent.com"
    ) || path.starts_with('/')
    {
        return Err(BAD_URL.into());
    }
    Ok((host, format!("/{path}")))
}

fn redirect(host: &str, location: &str) -> Result<String, String> {
    let url = if location.starts_with('/') {
        format!("https://{host}{location}")
    } else {
        location.to_owned()
    };
    split(&url)?;
    Ok(url)
}

#[cfg(windows)]
pub(super) use windows::fetch;

#[cfg(not(windows))]
pub(super) fn fetch(_: &str) -> Result<std::io::Empty, String> {
    Err("仅支持 Windows x64 更新。".into())
}

#[cfg(windows)]
mod windows {
    use super::{redirect, split};
    use std::ffi::c_void;
    use std::io::Read;
    use std::ptr::{null, null_mut};
    use windows_sys::Win32::Networking::WinHttp::*;

    const NETWORK: &str = "无法从 GitHub 获取更新，请检查网络、系统时间和证书后重试。";

    struct Handle(*mut c_void);

    impl Handle {
        fn new(raw: *mut c_void) -> Result<Self, String> {
            if raw.is_null() {
                return Err(NETWORK.into());
            }
            Ok(Self(raw))
        }
    }

    impl Drop for Handle {
        fn drop(&mut self) {
            unsafe {
                WinHttpCloseHandle(self.0);
            }
        }
    }

    pub(in super::super) struct Response {
        request: Handle,
        _server: Handle,
        _session: Handle,
    }

    impl Read for Response {
        fn read(&mut self, buffer: &mut [u8]) -> std::io::Result<usize> {
            let mut count = 0;
            let length = buffer.len().min(u32::MAX as usize) as u32;
            if unsafe {
                WinHttpReadData(
                    self.request.0,
                    buffer.as_mut_ptr().cast(),
                    length,
                    &mut count,
                )
            } == 0
            {
                return Err(std::io::Error::last_os_error());
            }
            Ok(count as usize)
        }
    }

    fn wide(text: &str) -> Vec<u16> {
        text.encode_utf16().chain([0]).collect()
    }

    fn ensure(value: i32) -> Result<(), String> {
        if value == 0 {
            return Err(NETWORK.into());
        }
        Ok(())
    }

    pub(in super::super) fn fetch(start: &str) -> Result<Response, String> {
        let mut url = start.to_owned();
        let session = Handle::new(unsafe {
            WinHttpOpen(
                wide("LiangSCManager-Updater/2").as_ptr(),
                WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY,
                null(),
                null(),
                0,
            )
        })?;
        unsafe {
            ensure(WinHttpSetTimeouts(session.0, 15000, 15000, 15000, 15000))?;
        }
        for _ in 0..6 {
            let (host, path) = split(&url)?;
            let server =
                Handle::new(unsafe { WinHttpConnect(session.0, wide(host).as_ptr(), 443, 0) })?;
            let request = Handle::new(unsafe {
                WinHttpOpenRequest(
                    server.0,
                    wide("GET").as_ptr(),
                    wide(&path).as_ptr(),
                    null(),
                    null(),
                    null(),
                    WINHTTP_FLAG_SECURE | WINHTTP_FLAG_ESCAPE_DISABLE,
                )
            })?;
            let disable = WINHTTP_DISABLE_REDIRECTS
                | WINHTTP_DISABLE_COOKIES
                | WINHTTP_DISABLE_AUTHENTICATION;
            let mut status = 0u32;
            let mut bytes = 4;
            unsafe {
                ensure(WinHttpSetOption(
                    request.0,
                    WINHTTP_OPTION_DISABLE_FEATURE,
                    (&disable as *const u32).cast(),
                    4,
                ))?;
                ensure(WinHttpSendRequest(
                    request.0,
                    wide("Accept-Encoding: identity\r\n").as_ptr(),
                    u32::MAX,
                    null(),
                    0,
                    0,
                    0,
                ))?;
                ensure(WinHttpReceiveResponse(request.0, null_mut()))?;
                ensure(WinHttpQueryHeaders(
                    request.0,
                    WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                    null(),
                    (&mut status as *mut u32).cast(),
                    &mut bytes,
                    null_mut(),
                ))?;
            }
            match status {
                200 => {
                    return Ok(Response {
                        request,
                        _server: server,
                        _session: session,
                    })
                }
                301 | 302 | 303 | 307 | 308 => {
                    let mut target = [0u16; 8193];
                    bytes = (target.len() * 2) as u32;
                    unsafe {
                        ensure(WinHttpQueryHeaders(
                            request.0,
                            WINHTTP_QUERY_LOCATION,
                            null(),
                            target.as_mut_ptr().cast(),
                            &mut bytes,
                            null_mut(),
                        ))?;
                    }
                    let location =
                        String::from_utf16(&target[..bytes as usize / 2]).map_err(|_| NETWORK)?;
                    url = redirect(host, &location)?;
                }
                _ => return Err(format!("更新源返回 HTTP {status}，请稍后重试。")),
            }
        }
        Err("更新源重定向次数过多。".into())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn restricts_every_redirect_and_preserves_asset_parameters() {
        let valid = "https://release-assets.githubusercontent.com/assets/a?sig=ab%2Fcd&x=1";
        assert_eq!(redirect("github.com", valid).unwrap(), valid);
        assert_eq!(
            redirect("github.com", "/a/b").unwrap(),
            "https://github.com/a/b"
        );
        for url in [
            "http://github.com/path",
            "https://github.com.example/path",
            "https://github.com:443/path",
            "//outside.test/path",
            "https://github.com/a#b",
            "https://github.com/a\\b",
            "https://github.com/path\r\n",
            "https://github.com@example.net/any",
        ] {
            assert!(redirect("github.com", url).is_err());
        }
    }
}
