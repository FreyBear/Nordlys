mod failsafe;

/// Opens a window. The DMX watchdog command reports the failsafe phase; the
/// keeper process, not this shell, owns the network stream.
#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![failsafe::failsafe_phase])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
