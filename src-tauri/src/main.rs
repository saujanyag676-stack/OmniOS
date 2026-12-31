#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde::{Deserialize, Serialize};
use std::{
    fs::{self, File},
    io::{BufRead, BufReader},
    path::PathBuf,
    process::{Child, Command, Stdio},
    sync::{Arc, Mutex},
};
use tauri::Manager;

#[derive(Clone, Serialize)]
struct Session { port: u16, token: String }

#[derive(Deserialize)]
struct Ready { port: u16 }

struct Service {
    child: Mutex<Option<Child>>,
    credentials: Arc<Mutex<Result<Session, String>>>,
}

impl Drop for Service {
    fn drop(&mut self) {
        if let Ok(Some(mut child)) = self.child.get_mut().map(Option::take) {
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

#[tauri::command]
fn workspace_session(state: tauri::State<Service>) -> Result<Session, String> {
    state.credentials.lock().map_err(|_| "Service state unavailable".to_owned())?.clone()
}

#[tauri::command]
async fn pick_workspace_path(kind: String) -> Result<Option<String>, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let dialog = rfd::FileDialog::new();
        let selected = match kind.as_str() {
            "project" => dialog.set_title("Choose a project folder").pick_folder(),
            "iso" => dialog.set_title("Choose a Linux installer").add_filter("ISO image", &["iso"]).pick_file(),
            "key" => dialog.set_title("Choose a guest SSH identity").pick_file(),
            _ => return Err("Unknown file selection".to_owned()),
        };
        Ok(selected.map(|p| p.to_string_lossy().into_owned()))
    }).await.map_err(|e| e.to_string())?
}

fn start_service(log_dir: PathBuf) -> Result<Service, Box<dyn std::error::Error>> {
    let mut command = if cfg!(debug_assertions) {
        let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).parent().unwrap().to_path_buf();
        let python = std::env::var_os("OMNIOS_PYTHON").map(PathBuf::from)
            .unwrap_or_else(|| root.join(if cfg!(windows) { ".venv/Scripts/python.exe" } else { ".venv/bin/python" }));
        let mut cmd = Command::new(python);
        cmd.arg("-u").arg(root.join("backend/service.py"));
        cmd
    } else {
        let filename = format!("omnios-service{}", std::env::consts::EXE_SUFFIX);
        Command::new(std::env::current_exe()?.with_file_name(filename))
    };
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000);
    }
    fs::create_dir_all(&log_dir)?;
    let log = File::create(log_dir.join("service.log"))?;
    let token = format!("{}{}", uuid::Uuid::new_v4().simple(), uuid::Uuid::new_v4().simple());
    let mut child = command.env("OMNIOS_SESSION_TOKEN", &token).env("OMNIOS_PORT", "0")
        .env("OMNIOS_PARENT_PID", std::process::id().to_string())
        .stdout(Stdio::piped()).stderr(log).stdin(Stdio::null()).spawn()?;
    let stdout = child.stdout.take().unwrap();
    let credentials = Arc::new(Mutex::new(Err("Starting the local service".to_owned())));
    let slot = Arc::clone(&credentials);
    std::thread::spawn(move || {
        let result = BufReader::new(stdout).lines().next().and_then(Result::ok)
            .and_then(|line| serde_json::from_str::<Ready>(&line).ok())
            .map(|ready| Session { port: ready.port, token })
            .ok_or_else(|| "Service startup failed. Check the local service.log file.".to_owned());
        if let Ok(mut value) = slot.lock() { *value = result; }
    });
    Ok(Service { child: Mutex::new(Some(child)), credentials })
}

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let service = start_service(app.path().app_log_dir()?)?;
            app.manage(service);
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![workspace_session, pick_workspace_path])
        .run(tauri::generate_context!())
        .expect("OmniOS could not launch");
}
