// The desktop app's entry point: it starts the app that lib.rs builds.
// Release builds on Windows open no console window next to the app. Debug builds keep it for logs.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    horkos_desktop_lib::run();
}
