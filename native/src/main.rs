#![windows_subsystem = "windows"]
use liang_sc_manager::{
    desktop::Desktop,
    files,
    library::{label, Answer},
    update,
};
use serde_json::{json, Value};
use std::{
    fs,
    io::Write,
    os::windows::fs::OpenOptionsExt,
    path::PathBuf,
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc, Arc, Mutex,
    },
    thread,
    time::Instant,
};
use tao::platform::windows::{IconExtWindows, WindowBuilderExtWindows};
use tao::{
    dpi::{LogicalSize, PhysicalSize},
    event::{Event, WindowEvent},
    event_loop::{ControlFlow, EventLoopBuilder},
    window::{Icon, ResizeDirection, WindowBuilder},
};
use wry::{NewWindowResponse, WebContext, WebViewBuilder, WebViewBuilderExtWindows};

#[derive(Debug)]
enum Message {
    Response(String),
    Exit(i32),
    FrameReady,
    Minimize,
    ToggleMaximize,
    Drag,
    Resize(ResizeDirection),
}

fn window_command(args: &Value) -> Option<Message> {
    use ResizeDirection::*;
    Some(match args["operation"].as_str()? {
        "minimize" => Message::Minimize,
        "toggleMaximize" => Message::ToggleMaximize,
        "drag" => Message::Drag,
        "resize" => Message::Resize(match args["edge"].as_str()? {
            "n" => North,
            "ne" => NorthEast,
            "e" => East,
            "se" => SouthEast,
            "s" => South,
            "sw" => SouthWest,
            "w" => West,
            "nw" => NorthWest,
            _ => return None,
        }),
        _ => return None,
    })
}

#[derive(Clone)]
struct Audit {
    start: Instant,
    log: Option<Arc<Mutex<fs::File>>>,
}
impl Audit {
    fn mark(&self, event: &str) {
        if let Some(log) = &self.log {
            if let Ok(mut file) = log.lock() {
                let _ = writeln!(file, "{} {event}", self.start.elapsed().as_millis());
            }
        }
    }
}
fn reply(id: &Value, result: Answer) -> Message {
    let reply = match result {
        Ok(value) => json!({"id":id,"value":value}),
        Err(error) => json!({"id":id,"error":error}),
    };
    Message::Response(format!("window.__liangReceive?.({reply})"))
}
fn run(checking: bool) -> Answer<()> {
    let start = Instant::now();
    let args: Vec<_> = std::env::args_os().collect();
    let root = args
        .windows(2)
        .find(|pair| pair[0] == "--documents")
        .map(|pair| PathBuf::from(&pair[1]));
    if checking && root.is_none() {
        return Err("自检需要指定 --documents。".into());
    }
    let storage = if checking {
        std::env::temp_dir().join(format!(
            "LiangCheck-{}-{}",
            std::process::id(),
            chrono::Local::now().timestamp_millis()
        ))
    } else {
        PathBuf::from(std::env::var_os("LOCALAPPDATA").ok_or("找不到本地应用数据。")?)
            .join("LiangSCManager")
            .join("Native")
    };
    files::local(&storage, true)?;
    fs::create_dir_all(&storage).map_err(|_| "无法创建应用数据目录。")?;
    let audit = Audit {
        start,
        log: if checking {
            let file = fs::File::create_new(storage.join("check.log"))
                .map_err(|_| "无法记录自检结果。")?;
            Some(Arc::new(Mutex::new(file)))
        } else {
            None
        },
    };
    audit.mark("start");
    let lockpath = storage.join("session.lock");
    files::local(&lockpath, true)?;
    let lock = fs::OpenOptions::new()
        .read(true)
        .write(true)
        .create(true)
        .truncate(false)
        .share_mode(0)
        .open(lockpath)
        .map_err(|_| "应用已经在运行，或本地目录不可写。")?;
    let browser_path = storage.join("WebView2");
    files::local(&browser_path, true)?;
    let mut context = WebContext::new(Some(browser_path));
    let event_loop = EventLoopBuilder::<Message>::with_user_event().build();
    let icon = Icon::from_resource(1, None).ok();
    let taskbar_icon = Icon::from_resource(1, Some(PhysicalSize::new(64, 64))).ok();
    if checking && (icon.is_none() || taskbar_icon.is_none()) {
        return Err("应用图标无法加载。".into());
    }
    let window = WindowBuilder::new()
        .with_title("Liang SC Manager")
        .with_inner_size(LogicalSize::new(1190., 780.))
        .with_min_inner_size(LogicalSize::new(910., 595.))
        .with_decorations(false)
        .with_resizable(true)
        .with_undecorated_shadow(true)
        .with_window_icon(icon)
        .with_taskbar_icon(taskbar_icon)
        .with_visible(!checking)
        .build(&event_loop)
        .map_err(|_| "窗口初始化失败。")?;
    if checking {
        if window.is_decorated() || !window.is_resizable() {
            return Err("窗口样式未生效。".into());
        }
        audit.mark("frameless");
    }
    let proxy = event_loop.create_proxy();
    let frame = proxy.clone();
    let background = proxy.clone();
    let (sender, receiver) = mpsc::sync_channel::<Value>(64);
    let mut desktop = Desktop::new(storage.clone(), root, checking)?;
    let closing = Arc::new(AtomicBool::new(false));
    let exiting = closing.clone();
    let update_thread = Arc::new(Mutex::new(None::<thread::JoinHandle<()>>));
    let pending = update_thread.clone();
    let worker_log = audit.clone();
    thread::spawn(move || {
        for request in receiver {
            let action = label(&request, "action");
            if action == "finish" {
                let handle = pending.lock().unwrap().take();
                if let Some(handle) = handle {
                    let _ = handle.join();
                }
            }
            if checking
                && matches!(
                    action.as_str(),
                    "bootstrap"
                        | "keysView"
                        | "batch"
                        | "history"
                        | "finish"
                        | "uiReady"
                        | "checkFailed"
                )
            {
                worker_log.mark(&action);
                if action == "checkFailed" {
                    let _ = background.send_event(Message::Exit(6));
                    break;
                }
            }
            let result = desktop.dispatch(&action, &request["args"]);
            if checking && result.is_err() {
                worker_log.mark("request-error");
            }
            if checking && action == "bootstrap" && result.is_ok() {
                worker_log.mark("scanned");
            }
            if action == "finish" && result.is_ok() {
                worker_log.mark("complete");
                let _ = background.send_event(Message::Exit(0));
                break;
            }
            if action == "finish" {
                exiting.store(false, Ordering::Release);
            }
            if background
                .send_event(reply(&request["id"], result))
                .is_err()
            {
                break;
            }
        }
    });
    if checking {
        let watch = proxy.clone();
        thread::spawn(move || {
            thread::sleep(std::time::Duration::from_secs(35));
            let _ = watch.send_event(Message::Exit(7));
        });
    }
    let cancel = Arc::new(AtomicBool::new(false));
    let bridge = move |request: wry::http::Request<String>| {
        if request.body().len() > 4 * 1024 * 1024 {
            return;
        }
        let Ok(message) = serde_json::from_str::<Value>(request.body()) else {
            return;
        };
        let action = label(&message, "action");
        let id = &message["id"];
        if !id.is_string() || !message["args"].is_object() {
            return;
        }
        if closing.load(Ordering::Acquire) {
            let _ = proxy.send_event(reply(id, Err("正在退出，请稍候。".into())));
            return;
        }
        if action == "window" {
            if let Some(command) = window_command(&message["args"]).filter(|_| !checking) {
                let _ = proxy.send_event(command);
                let _ = proxy.send_event(reply(id, Ok(Value::Null)));
            } else {
                let _ = proxy.send_event(reply(id, Err("不支持的窗口操作。".into())));
            }
            return;
        }
        if action == "finish" {
            closing.store(true, Ordering::Release);
        }
        if action == "finish" || action == "updateCancel" {
            cancel.store(true, Ordering::Release);
        }
        if action == "updateCancel" {
            let _ = proxy.send_event(reply(id, Ok(Value::Null)));
            return;
        }
        if !checking && matches!(action.as_str(), "updateCheck" | "updateDownload") {
            let mut pending = update_thread.lock().unwrap();
            if pending.as_ref().is_some_and(|handle| !handle.is_finished()) {
                let _ = proxy.send_event(reply(id, Err("请等待当前更新任务结束。".into())));
                return;
            }
            let worker = proxy.clone();
            let directory = storage.clone();
            let stop = cancel.clone();
            let channel = message["args"]["channel"].as_str().unwrap_or("").to_owned();
            stop.store(false, Ordering::Release);
            *pending = Some(thread::spawn(move || {
                let result = if action == "updateCheck" {
                    update::check(&channel)
                } else {
                    update::download(&directory, &channel, &message["args"]["manifest"], &stop)
                        .map(|_| Value::Null)
                };
                let _ = worker.send_event(reply(
                    &message["id"],
                    if stop.load(Ordering::Acquire) {
                        Err("已取消更新。".into())
                    } else {
                        result
                    },
                ));
            }));
            return;
        }
        if let Err(error) = sender.try_send(message) {
            if action == "finish" {
                closing.store(false, Ordering::Release);
            }
            let request = match error {
                mpsc::TrySendError::Full(item) | mpsc::TrySendError::Disconnected(item) => item,
            };
            let _ = proxy.send_event(reply(
                &request["id"],
                Err("当前任务尚未完成，请稍后再试。".into()),
            ));
        }
    };
    let first = AtomicBool::new(true);
    let navigation_log = audit.clone();
    let page_log = audit.clone();
    let view = WebViewBuilder::new_with_web_context(&mut context)
        .with_devtools(false)
        .with_browser_accelerator_keys(false)
        .with_ipc_handler(bridge)
        .with_navigation_handler(move |url| {
            let embedded = url.starts_with("data:text/html") || url == "about:blank";
            let allowed = embedded && first.swap(false, Ordering::AcqRel);
            navigation_log.mark(if !allowed {
                "blocked"
            } else if url == "about:blank" {
                "blank"
            } else {
                "inline"
            });
            allowed
        })
        .with_on_page_load_handler(move |event, _| {
            page_log.mark(match event {
                wry::PageLoadEvent::Started => "loading",
                wry::PageLoadEvent::Finished => {
                    let _ = frame.send_event(Message::FrameReady);
                    "loaded"
                }
            })
        })
        .with_new_window_req_handler(|_, _| NewWindowResponse::Deny)
        .with_html(include_str!("../../web/dist/index.html"))
        .build(&window)
        .map_err(|error| format!("无法启动界面，请检查 Microsoft Edge WebView2 运行时。{error}"))?;
    audit.mark("webview");
    let mut maximized = None;
    event_loop.run(move |event, _, control| {
        let _keep = (&window, &context, &lock);
        *control = ControlFlow::Wait;
        match event {
            Event::UserEvent(Message::Response(script)) => {
                if view.evaluate_script(&script).is_err() { audit.mark("reply-error"); }
            }
            Event::UserEvent(Message::Exit(code)) => *control = ControlFlow::ExitWithCode(code),
            Event::UserEvent(Message::Minimize) => window.set_minimized(true),
            Event::UserEvent(Message::ToggleMaximize) => window.set_maximized(!window.is_maximized()),
            Event::UserEvent(Message::Drag) => {
                let _ = window.drag_window();
            }
            Event::UserEvent(Message::Resize(edge)) if !window.is_maximized() => {
                let _ = window.drag_resize_window(edge);
            }
            Event::WindowEvent { event: WindowEvent::CloseRequested, .. } => {
                let _ = view.evaluate_script("window.__liangClose ? window.__liangClose() : window.ipc.postMessage(JSON.stringify({id:'close',action:'finish',args:{}}))");
            }
            Event::UserEvent(Message::FrameReady)
            | Event::WindowEvent { event: WindowEvent::Resized(_), .. } => {
                let current = window.is_maximized();
                if maximized != Some(current) || matches!(event, Event::UserEvent(Message::FrameReady)) {
                    maximized = Some(current);
                    let _ = view.evaluate_script(&format!("window.__liangSetMaximized?.({current})"));
                }
            }
            _ => {}
        }
    })
}
fn main() {
    let checking = std::env::args_os().any(|arg| arg == "--check");
    if let Err(error) = run(checking) {
        if !checking {
            rfd::MessageDialog::new()
                .set_title("Liang SC Manager")
                .set_description(&error)
                .show();
        }
        std::process::exit(2)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn edges_map_to_distinct_native_resize_handles() {
        let mut directions = std::collections::HashSet::new();
        for edge in ["n", "ne", "e", "se", "s", "sw", "w", "nw"] {
            let command = window_command(&json!({"operation":"resize", "edge":edge}));
            let Some(Message::Resize(direction)) = command else {
                panic!("missing resize handle for {edge}");
            };
            assert!(directions.insert(direction));
        }
    }

    #[test]
    fn frame_channel_cannot_bypass_exit_confirmation() {
        for operation in ["close", "finish", "exit", "resize", "unknown"] {
            assert!(window_command(&json!({"operation":operation})).is_none());
        }
        assert!(window_command(&json!({"operation":"resize", "edge":"invalid"})).is_none());
    }
}
