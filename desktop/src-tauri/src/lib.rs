//! The Gatehouse desktop app.
//!
//! For now it opens one window on a bundled placeholder page. Later it will open the room's web UI,
//! served by the local server.

/// Builds the app from `tauri.conf.json` and runs it until the last window closes.
///
/// # Panics
///
/// Panics if Tauri cannot start, for example when there is no display to open the window on.
pub fn run() {
    tauri::Builder::default()
        .run(tauri::generate_context!())
        .expect("the Gatehouse desktop app failed to start");
}

#[cfg(test)]
mod tests {
    use tauri::utils::config::FrontendDist;

    // Reads the configuration that `run` uses, without opening a window.
    fn config() -> tauri::Config {
        let context: tauri::Context<tauri::Wry> = tauri::generate_context!(test = true);
        context.config().clone()
    }

    #[test]
    fn config_sets_app_identity_and_one_window() {
        let config = config();
        assert_eq!(config.identifier, "dev.thomasbernier.gatehouse");
        assert_eq!(config.product_name.as_deref(), Some("Gatehouse"));

        let [window] = config.app.windows.as_slice() else {
            panic!("expected exactly one window");
        };
        assert_eq!(window.label, "main");
        assert_eq!(window.title, "Gatehouse");
        assert_eq!((window.width, window.height), (1200.0, 800.0));
    }

    #[test]
    fn config_loads_the_bundled_ui_with_a_csp() {
        let config = config();
        assert!(config.build.dev_url.is_none());
        assert!(matches!(
            config.build.frontend_dist,
            Some(FrontendDist::Directory(ref path)) if path.ends_with("ui")
        ));
        assert!(config.app.security.csp.is_some());
    }
}
