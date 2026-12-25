//! The window: display, controls and saves. Only what user32 offers, without a library.
use crate::saves::{valid_name, Backup, Save, Saves, State};
use crate::settings::{Settings, UPSCALERS};
use crate::win::{wide, Handle};
use std::ffi::c_void;
use std::io;
use std::ptr::{null, null_mut};

#[repr(C)]
struct Class {
    style: u32,
    procedure: extern "system" fn(Handle, u32, usize, isize) -> isize,
    class_extra: i32,
    window_extra: i32,
    instance: Handle,
    icon: Handle,
    cursor: Handle,
    background: Handle,
    menu: *const u16,
    name: *const u16,
}

#[repr(C)]
struct Message {
    window: Handle,
    message: u32,
    w: usize,
    l: isize,
    time: u32,
    point: [i32; 2],
    private: u32,
}

#[link(name = "user32")]
extern "system" {
    fn RegisterClassW(class: *const Class) -> u16;
    fn CreateWindowExW(
        extended: u32,
        class: *const u16,
        text: *const u16,
        style: u32,
        x: i32,
        y: i32,
        w: i32,
        h: i32,
        parent: Handle,
        id: Handle,
        instance: Handle,
        param: *const c_void,
    ) -> Handle;
    fn ShowWindow(window: Handle, how: i32) -> i32;
    fn GetFocus() -> Handle;
    fn DestroyWindow(window: Handle) -> i32;
    fn DefWindowProcW(window: Handle, message: u32, w: usize, l: isize) -> isize;
    fn GetMessageW(message: *mut Message, window: Handle, first: u32, last: u32) -> i32;
    fn TranslateMessage(message: *const Message) -> i32;
    fn DispatchMessageW(message: *const Message) -> isize;
    fn IsDialogMessageW(window: Handle, message: *mut Message) -> i32;
    fn SendMessageW(window: Handle, message: u32, w: usize, l: isize) -> isize;
    fn PostMessageW(window: Handle, message: u32, w: usize, l: isize) -> i32;
    fn EnableWindow(window: Handle, enable: i32) -> i32;
    fn SetFocus(window: Handle) -> Handle;
    fn SetForegroundWindow(window: Handle) -> i32;
    fn GetSystemMetrics(index: i32) -> i32;
    fn GetDpiForSystem() -> u32;
    fn AdjustWindowRectEx(rect: *mut [i32; 4], style: u32, menu: i32, extended: u32) -> i32;
    fn LoadCursorW(instance: Handle, name: *const u16) -> Handle;
    fn FindWindowW(class: *const u16, title: *const u16) -> Handle;
    fn MessageBoxW(window: Handle, text: *const u16, title: *const u16, kind: u32) -> i32;
}
#[link(name = "gdi32")]
extern "system" {
    fn CreateFontW(
        height: i32,
        width: i32,
        escapement: i32,
        orientation: i32,
        weight: i32,
        italic: u32,
        underline: u32,
        strike: u32,
        charset: u32,
        precision: u32,
        clip: u32,
        quality: u32,
        pitch: u32,
        face: *const u16,
    ) -> Handle;
}
#[link(name = "kernel32")]
extern "system" {
    fn GetModuleHandleW(name: *const u16) -> Handle;
    fn GetUserDefaultUILanguage() -> u16;
}

const WM_CLOSE: u32 = 0x10;
const WM_SETTEXT: u32 = 0x0C;
const WM_GETTEXT: u32 = 0x0D;
const WM_SETFONT: u32 = 0x30;
const WM_COMMAND: u32 = 0x111;
/// Our own: a command, taken by the loop of `show`
const WM_DO: u32 = 0x8000;
const CHILD: u32 = 0x5000_0000; // and visible
const TAB: u32 = 0x1_0000;
const GROUP: u32 = 0x2_0000;
const SCROLL: u32 = 0x20_0000;

const PLAY: u16 = 1; // IDOK: Enter
const CLOSE: u16 = 2; // IDCANCEL: Escape
const SIZE: u16 = 10;
const FULLSCREEN: u16 = 11;
const MOUSE: u16 = 12;
const TOUCH: u16 = 13;
const SAVES: u16 = 20;
const BACK_UP: u16 = 21;
const DELETE: u16 = 22;
const NAME: u16 = 23;
const CREATE: u16 = 24;
const BACKUPS: u16 = 25;
const RESTORE: u16 = 26;
const UPSCALE: u16 = 30;

const SIZES: [(u32, u32); 8] =
    [(1280, 720), (1366, 768), (1600, 900), (1920, 1080), (2560, 1080), (2560, 1440), (3440, 1440), (3840, 2160)];

/// The loader's window: a game that somebody started, with or without this program
pub fn game_is_open() -> bool {
    // SAFETY: the name ends with a zero.
    unsafe { !FindWindowW(wide("DrLoaderWindow").as_ptr(), null()).is_null() }
}

/// The sizes that fit on the monitor as a window, and the chosen one, whatever it is
fn sizes(monitor: (u32, u32), chosen: (u32, u32)) -> Vec<(u32, u32)> {
    let mut list: Vec<_> = SIZES.into_iter().filter(|s| s.0 < monitor.0 && s.1 < monitor.1).collect();
    if !list.contains(&chosen) {
        list.push(chosen);
        list.sort();
    }
    list
}

/// Commands are sent, also from inside a message box. They wait in the queue for the loop of `show`, which has the
/// state; so this needs none.
extern "system" fn procedure(window: Handle, message: u32, w: usize, l: isize) -> isize {
    let command = match message {
        WM_COMMAND => w,
        WM_CLOSE => CLOSE as usize,
        // SAFETY: called by Windows with its own values.
        _ => return unsafe { DefWindowProcW(window, message, w, l) },
    };
    // SAFETY: no pointers
    unsafe { PostMessageW(window, WM_DO, command, 0) };
    0
}

struct Window<'a> {
    window: Handle,
    font: Handle,
    scale: u32,
    spanish: bool,
    controls: Vec<(u16, Handle)>,
    sizes: Vec<(u32, u32)>,
    saves: &'a Saves,
    list: Vec<Save>,
    backups: Vec<Backup>,
    in_use: &'a dyn Fn() -> bool,
}

impl Window<'_> {
    fn tr(&self, english: &'static str, spanish: &'static str) -> &'static str {
        if self.spanish {
            spanish
        } else {
            english
        }
    }

    fn px(&self, n: i32) -> i32 {
        n * self.scale as i32 / 96
    }

    /// `place`: x, y, width, height at 96 dots per inch
    fn add(&mut self, class: &str, text: &str, style: u32, id: u16, place: [i32; 4]) {
        let [x, y, w, h] = place.map(|n| self.px(n));
        let edge = if class == "LISTBOX" || class == "EDIT" { 0x200 } else { 0 };
        // SAFETY: the strings end with a zero, and Windows copies them. The parent is our window.
        unsafe {
            let (class, text) = (wide(class), wide(text));
            let id_handle = id as usize as Handle;
            let instance = GetModuleHandleW(null());
            let c = CreateWindowExW(
                edge,
                class.as_ptr(),
                text.as_ptr(),
                CHILD | style,
                x,
                y,
                w,
                h,
                self.window,
                id_handle,
                instance,
                null(),
            );
            SendMessageW(c, WM_SETFONT, self.font as usize, 0);
            if id != 0 {
                self.controls.push((id, c));
            }
        }
    }

    fn send(&self, id: u16, message: u32, w: usize, l: isize) -> isize {
        let control = self.controls.iter().find(|c| c.0 == id);
        // SAFETY: `l` is a number or a string that outlives the call.
        control.map_or(0, |c| unsafe { SendMessageW(c.1, message, w, l) })
    }

    fn send_text(&self, id: u16, message: u32, text: &str) {
        self.send(id, message, 0, wide(text).as_ptr() as isize);
    }

    fn enable(&self, id: u16, on: bool) {
        if let Some(c) = self.controls.iter().find(|c| c.0 == id) {
            // SAFETY: our own control
            unsafe { EnableWindow(c.1, on as i32) };
        }
    }

    fn focus(&self, id: u16) {
        if let Some(c) = self.controls.iter().find(|c| c.0 == id) {
            // SAFETY: our own control
            unsafe { SetFocus(c.1) };
        }
    }

    fn checked(&self, id: u16) -> bool {
        self.send(id, 0xF0, 0, 0) == 1 // BM_GETCHECK
    }

    fn check(&self, id: u16, on: bool) {
        self.send(id, 0xF1, on as usize, 0); // BM_SETCHECK
    }

    /// The chosen line of a list (LB_GETCURSEL) or of a combo box (CB_GETCURSEL)
    fn chosen(&self, id: u16) -> Option<usize> {
        let message = if id == SAVES || id == BACKUPS { 0x188 } else { 0x147 };
        usize::try_from(self.send(id, message, 0, 0)).ok()
    }

    fn message(&self, text: &str, kind: u32) -> i32 {
        // SAFETY: both strings end with a zero and outlive the call.
        unsafe { MessageBoxW(self.window, wide(text).as_ptr(), wide("Project Lightkeeper").as_ptr(), kind) }
    }

    /// Yes or no, with no as the default
    fn ask(&self, text: &str) -> bool {
        self.message(text, 0x134) == 6
    }

    fn save_name(&self, name: &str) -> String {
        if name.is_empty() {
            self.tr("Main save", "Partida principal").into()
        } else {
            name.into()
        }
    }

    fn describe(&self, state: &State) -> String {
        match state {
            State::Empty => self.tr("no character yet", "sin personaje todavía").into(),
            State::Characters(names) => names.join(", "),
            State::Unreadable => self.tr("cannot be read", "no se puede leer").into(),
        }
    }

    /// Reads the folders again and chooses the save `name`, or the main one if that is gone.
    fn refresh(&mut self, name: &str) {
        self.list = self.saves.list();
        self.backups = self.saves.backups();
        self.send(SAVES, 0x184, 0, 0); // LB_RESETCONTENT
        for s in &self.list {
            let time = s.time.as_ref().map(|t| format!("  ·  {}", &t[..16])).unwrap_or_default();
            // LB_ADDSTRING
            self.send_text(SAVES, 0x180, &format!("{}  ·  {}{time}", self.save_name(&s.name), self.describe(&s.state)));
        }
        let at = self.list.iter().position(|s| s.name == name).unwrap_or(0);
        self.send(SAVES, 0x186, at, 0); // LB_SETCURSEL
        self.send(BACKUPS, 0x184, 0, 0);
        for b in &self.backups {
            let time = b.time.replace('.', ":");
            self.send_text(BACKUPS, 0x180, &format!("{time}  ·  {}  ·  {}", self.save_name(&b.save), self.describe(&b.state)));
        }
        self.update();
    }

    /// Only what can be done now can be pressed.
    fn update(&self) {
        let file = self.chosen(SAVES).is_some_and(|n| self.list[n].time.is_some());
        self.enable(BACK_UP, file);
        self.enable(DELETE, file);
        self.enable(RESTORE, self.chosen(BACKUPS).is_some());
        self.enable(SIZE, !self.checked(FULLSCREEN));
    }

    fn closed_game(&self) -> bool {
        if !(self.in_use)() {
            return true;
        }
        self.message(
            self.tr(
                "The game or its server is running. Close it first: otherwise it would write over the change.",
                "El juego o su servidor están abiertos. Ciérralos antes: si no, escribirían encima del cambio.",
            ),
            0x30,
        );
        false
    }

    fn report(&self, result: io::Result<()>) -> bool {
        if let Err(e) = &result {
            let text = match e.kind() {
                io::ErrorKind::AlreadyExists => {
                    self.tr("There is already a save with that name.", "Ya hay una partida con ese nombre.").into()
                }
                io::ErrorKind::InvalidData => self
                    .tr("That backup cannot be read. Nothing was changed.", "Esa copia no se puede leer. No se ha cambiado nada.")
                    .into(),
                _ => format!("{}\n\n{e}", self.tr("It could not be done.", "No se ha podido hacer.")),
            };
            self.message(&text, 0x10);
        }
        result.is_ok()
    }

    fn new_save(&mut self) {
        let mut text = [0u16; 200];
        let n = self.send(NAME, WM_GETTEXT, text.len(), text.as_mut_ptr() as isize) as usize;
        let name = String::from_utf16_lossy(&text[..n]).trim().to_string();
        if !valid_name(&name) {
            self.message(
                self.tr(
                    "Write a name for the new save in the field, of up to 40 characters and without \\ / : * ? \" < > |",
                    "Escribe en el campo un nombre para la partida nueva, de hasta 40 caracteres y sin \\ / : * ? \" < > |",
                ),
                0x40,
            );
            self.focus(NAME);
        } else if self.report(self.saves.create(&name)) {
            self.send_text(NAME, WM_SETTEXT, "");
            self.refresh(&name);
        }
    }

    fn back_up(&mut self, name: &str) {
        if self.closed_game() && self.report(self.saves.back_up(name)) {
            self.refresh(name);
        }
    }

    fn delete(&mut self, name: &str) {
        let question = format!(
            "{}\n\n{}\n\n{}",
            self.tr("Delete this save?", "¿Borrar esta partida?"),
            self.save_name(name),
            self.tr(
                "It is kept in the list of backups, from where you can restore it.",
                "Queda guardada en la lista de copias, desde donde puedes restaurarla."
            ),
        );
        if self.closed_game() && self.ask(&question) && self.closed_game() {
            self.report(self.saves.delete(name));
            self.refresh(name);
        }
    }

    fn restore(&mut self, at: usize) {
        let (name, time) = (self.backups[at].save.clone(), self.backups[at].time.replace('.', ":"));
        let question = format!(
            "{}\n\n{}  ·  {time}\n\n{}",
            self.tr("Restore this backup?", "¿Restaurar esta copia?"),
            self.save_name(&name),
            self.tr(
                "If the save still exists, what it has now is kept as another backup.",
                "Si la partida todavía existe, lo que tiene ahora se guarda como otra copia.",
            ),
        );
        if self.closed_game() && self.ask(&question) && self.closed_game() {
            self.report(self.saves.restore(&self.backups[at]));
            self.refresh(&name);
        }
    }

    fn build(&mut self, settings: &Settings, monitor: (u32, u32), bottom: i32) {
        const LABEL: u32 = 0;
        const FRAME: u32 = 7;
        const CHECK: u32 = 3 | TAB;
        const RADIO: u32 = 9;
        const COMBO: u32 = 3 | TAB | SCROLL;
        const LIST: u32 = 0x101 | TAB | SCROLL; // LBS_NOTIFY, and any height
        self.add("BUTTON", self.tr("Display", "Pantalla"), FRAME, 0, [12, 8, 336, 84]);
        self.add("STATIC", self.tr("Size of the window", "Tamaño de la ventana"), LABEL, 0, [26, 33, 150, 18]);
        self.add("COMBOBOX", "", COMBO | GROUP, SIZE, [186, 29, 148, 240]);
        let text = self.tr("Full screen, at the size of the monitor", "Pantalla completa, al tamaño del monitor");
        self.add("BUTTON", &format!("{text} ({}x{})", monitor.0, monitor.1), CHECK, FULLSCREEN, [26, 61, 316, 22]);
        self.add("BUTTON", self.tr("Controls", "Controles"), FRAME, 0, [360, 8, 348, 84]);
        self.add("BUTTON", self.tr("Mouse and keyboard", "Ratón y teclado"), RADIO | GROUP | TAB, MOUSE, [374, 31, 324, 22]);
        let text =
            self.tr("Touch: the mouse is a finger, keys press buttons", "Táctil: el ratón es un dedo y las teclas, botones");
        self.add("BUTTON", text, RADIO, TOUCH, [374, 59, 326, 22]);

        self.add("BUTTON", self.tr("Saves", "Partidas"), FRAME | GROUP, 0, [12, 100, 696, 236]);
        self.add(
            "STATIC",
            self.tr("You play with the selected one:", "Juegas con la que esté seleccionada:"),
            LABEL,
            0,
            [26, 122, 320, 18],
        );
        self.add("LISTBOX", "", LIST, SAVES, [26, 142, 326, 116]);
        self.add("BUTTON", self.tr("Back up", "Hacer copia"), TAB, BACK_UP, [26, 264, 158, 28]);
        self.add("BUTTON", self.tr("Delete...", "Borrar..."), TAB, DELETE, [194, 264, 158, 28]);
        self.add("STATIC", self.tr("New save:", "Partida nueva:"), LABEL, 0, [26, 305, 90, 18]);
        self.add("EDIT", "", TAB | 0x80, NAME, [118, 301, 134, 24]);
        self.send(NAME, 0xC5, 40, 0); // EM_LIMITTEXT
        self.add("BUTTON", self.tr("Create", "Crear"), TAB, CREATE, [260, 299, 92, 28]);
        self.add("STATIC", self.tr("Backups:", "Copias guardadas:"), LABEL, 0, [368, 122, 320, 18]);
        self.add("LISTBOX", "", LIST, BACKUPS, [368, 142, 326, 116]);
        self.add("BUTTON", self.tr("Restore...", "Restaurar..."), TAB, RESTORE, [368, 264, 158, 28]);

        if !UPSCALERS.is_empty() {
            self.add("BUTTON", self.tr("Upscaling", "Reescalado"), FRAME, 0, [12, 344, 696, 58]);
            self.add("COMBOBOX", "", COMBO, UPSCALE, [26, 366, 326, 240]);
            self.send_text(UPSCALE, 0x143, self.tr("Off", "Desactivado")); // CB_ADDSTRING
            for (_, name) in UPSCALERS {
                self.send_text(UPSCALE, 0x143, name);
            }
            let at = UPSCALERS.iter().position(|u| u.0 == settings.upscale).map_or(0, |n| n + 1);
            self.send(UPSCALE, 0x14E, at, 0); // CB_SETCURSEL
        }
        self.add("BUTTON", self.tr("Play", "Jugar"), 1 | TAB | GROUP, PLAY, [460, bottom, 132, 34]);
        self.add("BUTTON", self.tr("Close", "Cerrar"), TAB, CLOSE, [602, bottom, 106, 34]);

        for (w, h) in &self.sizes {
            self.send_text(SIZE, 0x143, &format!("{w} x {h}"));
        }
        let at = self.sizes.iter().position(|s| *s == (settings.width, settings.height)).unwrap_or(0);
        self.send(SIZE, 0x14E, at, 0);
        self.check(FULLSCREEN, settings.fullscreen);
        self.check(if settings.touch { TOUCH } else { MOUSE }, true);
        self.refresh(&settings.save);
    }

    fn read(&self, settings: &mut Settings) {
        if let Some(n) = self.chosen(SIZE) {
            (settings.width, settings.height) = self.sizes[n];
        }
        settings.fullscreen = self.checked(FULLSCREEN);
        settings.touch = self.checked(TOUCH);
        if let Some(n) = self.chosen(SAVES) {
            settings.save = self.list[n].name.clone();
        }
        if !UPSCALERS.is_empty() {
            let n = self.chosen(UPSCALE).unwrap_or(0);
            settings.upscale = n.checked_sub(1).map(|n| UPSCALERS[n].0.into()).unwrap_or_default();
        }
    }

    /// Whether the save can be played with
    fn playable(&self) -> bool {
        let broken = self.chosen(SAVES).is_some_and(|n| self.list[n].state == State::Unreadable);
        if broken {
            self.message(
                self.tr(
                    "The selected save cannot be read. Restore a backup of it or select another one.",
                    "La partida seleccionada no se puede leer. Restaura una copia suya o selecciona otra.",
                ),
                0x30,
            );
        }
        !broken
    }

    /// True when it is time to play, false when the window is closed
    fn run(&mut self) -> Result<bool, String> {
        let mut m = Message { window: null_mut(), message: 0, w: 0, l: 0, time: 0, point: [0; 2], private: 0 };
        // SAFETY: the message is ours, and the window lives until the end of `show`.
        while unsafe { GetMessageW(&mut m, null_mut(), 0, 0) } > 0 {
            if m.window == self.window && m.message == WM_DO {
                let (id, event) = (m.w as u16, (m.w >> 16) as u16);
                let save = self.chosen(SAVES).map(|n| (self.list[n].name.clone(), self.list[n].time.is_some()));
                match (id, event) {
                    (CLOSE, 0) => return Ok(false),
                    // Enter in the field for the name is for that name
                    (PLAY, 0) if self.typing() => self.new_save(),
                    (PLAY, 0) if self.playable() => return Ok(true),
                    (CREATE, 0) => self.new_save(),
                    (BACK_UP, 0) => self.with_file(save, Self::back_up),
                    (DELETE, 0) => self.with_file(save, Self::delete),
                    (RESTORE, 0) => {
                        if let Some(n) = self.chosen(BACKUPS) {
                            self.restore(n);
                        }
                    }
                    (FULLSCREEN, 0) | (SAVES | BACKUPS, 1) => self.update(),
                    _ => {}
                }
                continue;
            }
            // SAFETY: as above
            unsafe {
                if IsDialogMessageW(self.window, &mut m) == 0 {
                    TranslateMessage(&m);
                    DispatchMessageW(&m);
                }
            }
        }
        Err("The window ended without an answer.".into())
    }

    fn with_file(&mut self, save: Option<(String, bool)>, action: fn(&mut Self, &str)) {
        if let Some((name, true)) = save {
            action(self, &name);
        }
    }

    fn typing(&self) -> bool {
        // SAFETY: no pointers
        let focus = unsafe { GetFocus() };
        self.controls.contains(&(NAME, focus)) && self.send(NAME, 0x0E, 0, 0) > 0
        // WM_GETTEXTLENGTH
    }
}

/// Shows the window until the player starts the game (true) or closes it (false). `settings` gets what was chosen.
/// `in_use` tells whether a game or a server is running, which may have the saves open.
pub fn show(settings: &mut Settings, saves: &Saves, in_use: &dyn Fn() -> bool) -> Result<bool, String> {
    let bottom = if UPSCALERS.is_empty() { 348 } else { 414 };
    // SAFETY: the strings and structures outlive the calls that read them, and end with a zero where they have to.
    unsafe {
        let scale = GetDpiForSystem();
        let px = |n: i32| n * scale as i32 / 96;
        let (class, title, face) = (wide("LightkeeperWindow"), wide("Project Lightkeeper"), wide("Segoe UI"));
        let instance = GetModuleHandleW(null());
        let cursor = LoadCursorW(null_mut(), 32512 as *const u16);
        let background = 16 as Handle; // COLOR_BTNFACE + 1
        RegisterClassW(&Class {
            style: 0,
            procedure,
            class_extra: 0,
            window_extra: 0,
            instance,
            icon: null_mut(),
            cursor,
            background,
            menu: null(),
            name: class.as_ptr(),
        });
        let style = 0x00CA_0000; // a title, the menu of the system and the button to minimise
        let mut r = [0, 0, px(720), px(bottom + 46)];
        AdjustWindowRectEx(&mut r, style, 0, 0);
        let (w, h) = (r[2] - r[0], r[3] - r[1]);
        let monitor = (GetSystemMetrics(0), GetSystemMetrics(1));
        let (x, y) = ((monitor.0 - w) / 2, (monitor.1 - h) / 2);
        let window = CreateWindowExW(
            0x1_0000,
            class.as_ptr(),
            title.as_ptr(),
            style,
            x.max(0),
            y.max(0),
            w,
            h,
            null_mut(),
            null_mut(),
            instance,
            null(),
        );
        if window.is_null() {
            return Err(format!("The window could not be opened: {}", io::Error::last_os_error()));
        }
        let monitor = (monitor.0 as u32, monitor.1 as u32);
        let mut this = Window {
            window,
            font: CreateFontW(-px(12), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, face.as_ptr()),
            scale,
            spanish: GetUserDefaultUILanguage() & 0x3FF == 0x0A,
            controls: Vec::new(),
            sizes: sizes(monitor, (settings.width, settings.height)),
            saves,
            list: Vec::new(),
            backups: Vec::new(),
            in_use,
        };
        this.build(settings, monitor, bottom);
        ShowWindow(window, 1);
        SetForegroundWindow(window);
        this.focus(PLAY);
        let play = this.run();
        this.read(settings);
        DestroyWindow(window);
        play
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_sizes_that_fit_and_the_chosen_one() {
        assert_eq!(sizes((1920, 1080), (1280, 720)), [(1280, 720), (1366, 768), (1600, 900)]);
        assert_eq!(sizes((1920, 1080), (1000, 500)), [(1000, 500), (1280, 720), (1366, 768), (1600, 900)]);
        assert_eq!(sizes((800, 600), (1280, 720)), [(1280, 720)]);
    }
}
