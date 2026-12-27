#![windows_subsystem = "windows"]
use std::{env, io, process::Command};
use std::os::windows::process::CommandExt;

#[link(name="user32")]
extern "system" {
    fn MessageBoxW(window: isize, text: *const u16, title: *const u16, mode: u32) -> i32;
}
fn warn() {
    let wide = |s:&str| s.encode_utf16().chain(Some(0)).collect::<Vec<_>>();
    let text = wide("تعذر تشغيل مدار. تحقق من مجلد البرنامج وبيئة بايثون أو أعد تثبيت التطبيق. تبقى مساحات التدريب في مجلدها المستقل.");
    let title = wide("MADAR 360");
    unsafe { MessageBoxW(0,text.as_ptr(),title.as_ptr(),0x180010); }
}
fn launch() -> io::Result<bool> {
    let exe=env::current_exe()?;
    let dir=exe.parent().ok_or(io::ErrorKind::NotFound)?;
    let root=dir.join("source").join("server");
    let test=env::args_os().nth(1).is_some_and(|v|v=="--self-test");
    let py=dir.join("runtime").join("Scripts").join(if test {"python.exe"} else {"pythonw.exe"});
    let mut command=Command::new(py);
    command.current_dir(&root).env_remove("PYTHONHOME").env_remove("PYTHONPATH")
        .env_remove("MADAR_UI_TEST").args(["-B","-E","-s","-X","utf8"]).creation_flags(0x08000000);
    if test {
        command.args(["-m","unittest","test_desktop_ui"]);
    } else {
        command.arg(root.join("desktop_app.py"));
    }
    Ok(command.status()?.success())
}
fn main() {
    if !launch().unwrap_or(false) {
        if env::args_os().nth(1).is_none() { warn() }
        std::process::exit(1)
    }
}
