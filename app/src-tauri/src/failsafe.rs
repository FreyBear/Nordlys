/// Watchdog timings shared with the Python DMX keeper.
/// The shell does not send DMX. The keeper process does, and it outlives the engine.

pub const ALIVE_MS: u64 = 100;
pub const HOLD_MS: u64 = 2_500;
pub const FADE_MS: u64 = 4_000;

#[tauri::command]
pub fn failsafe_phase(silence_ms: u64) -> &'static str {
    phase(silence_ms)
}

pub fn phase(silence_ms: u64) -> &'static str {
    if silence_ms < ALIVE_MS {
        "live"
    } else if silence_ms < HOLD_MS {
        "hold"
    } else if silence_ms < HOLD_MS + FADE_MS {
        "fade"
    } else {
        "work"
    }
}

#[cfg(test)]
mod tests {
    use super::phase;

    #[test]
    fn hold_then_fade_then_work() {
        assert_eq!(phase(0), "live");
        assert_eq!(phase(99), "live");
        assert_eq!(phase(100), "hold");
        assert_eq!(phase(2_499), "hold");
        assert_eq!(phase(2_500), "fade");
        assert_eq!(phase(6_499), "fade");
        assert_eq!(phase(6_500), "work");
    }
}
