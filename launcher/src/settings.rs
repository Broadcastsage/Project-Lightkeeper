//! What the player chose in the window: runtime\launcher.ini, one `name=value` per line.
use std::fs;
use std::io;
use std::path::Path;

/// The ways of upscaling: the first half of the `--upscale` value of drloader, and the name in the window. The window
/// offers those that the loader that was built knows, and shows the others as not there yet.
pub const UPSCALERS: [(&str, &str); 4] = [("fsr3", "FSR 3.1"), ("fsr1", "FSR 1"), ("sgsr", "SGSR"), ("dlss", "DLSS")];

/// How much of the width and of the height the game draws: the second half of the value, and the ScreenScale of the loader
/// (docs/upscaling.md). From the least to the most.
pub const QUALITIES: [(&str, f32); 4] = [("performance", 0.5), ("balanced", 0.6), ("quality", 0.6667), ("native", 1.0)];

/// The engine gives FSR 3.1 a target of at most this many times the size that it draws (docs/fsr3.md)
pub const FSR3_LIMIT: f32 = 1.7;

/// All values of `--upscale` that the window can give
pub fn upscale_modes() -> Vec<String> {
    let all = UPSCALERS.iter().flat_map(|u| QUALITIES.iter().map(move |q| (u.0, q.0)));
    all.filter(|(way, quality)| has_quality(way, quality)).map(|(way, quality)| format!("{way}-{quality}")).collect()
}

/// Those that only enlarge have nothing to do at the full size
pub fn has_quality(way: &str, quality: &str) -> bool {
    quality != "native" || way == "fsr3"
}

/// The first is that of Windows
pub const LANGUAGES: [&str; 3] = ["", "es", "en"];

#[derive(Clone, Debug, PartialEq)]
pub struct Settings {
    pub width: u32,
    pub height: u32,
    pub fullscreen: bool,
    /// The game's touch controls instead of its own mouse and keyboard controls
    pub touch: bool,
    /// The name of the save; empty for the main one
    pub save: String,
    /// One of `upscale_modes`, or empty
    pub upscale: String,
    /// "es", "en", or empty for that of Windows
    pub language: String,
}

impl Default for Settings {
    fn default() -> Settings {
        Settings {
            width: 1280,
            height: 720,
            fullscreen: false,
            touch: false,
            save: String::new(),
            upscale: String::new(),
            language: String::new(),
        }
    }
}

impl Settings {
    /// Lines that make no sense are left out: the file may be edited by hand.
    fn parse(text: &str) -> Settings {
        let mut s = Settings::default();
        for (name, value) in text.lines().filter_map(|l| l.split_once('=')) {
            let value = value.trim();
            match name.trim() {
                "size" => {
                    let size = value.split_once('x').and_then(|(w, h)| Some((w.parse().ok()?, h.parse().ok()?)));
                    if let Some((w @ 320..=16384, h @ 200..=16384)) = size {
                        (s.width, s.height) = (w, h);
                    }
                }
                "fullscreen" => s.fullscreen = value == "yes",
                "controls" => s.touch = value == "touch",
                "save" => s.save = value.into(),
                "upscale" => s.upscale = value.into(),
                "language" if LANGUAGES.contains(&value) => s.language = value.into(),
                _ => {}
            }
        }
        s
    }

    fn text(&self) -> String {
        format!(
            "size={}x{}\nfullscreen={}\ncontrols={}\nsave={}\nupscale={}\nlanguage={}\n",
            self.width,
            self.height,
            if self.fullscreen { "yes" } else { "no" },
            if self.touch { "touch" } else { "mouse" },
            self.save,
            self.upscale,
            self.language
        )
    }

    /// `system`: is Windows in Spanish?
    pub fn spanish(&self, system: bool) -> bool {
        if self.language.is_empty() {
            system
        } else {
            self.language == "es"
        }
    }

    pub fn load(file: &Path) -> Settings {
        fs::read_to_string(file).map(|t| Settings::parse(&t)).unwrap_or_default()
    }

    pub fn store(&self, file: &Path) -> io::Result<()> {
        let new = file.with_extension("ini.tmp");
        fs::write(&new, self.text())?;
        fs::rename(new, file)
    }

    /// The options for drloader. Those of the command line win: a size there also means a window.
    /// `upscalers`: the modes that the loader knows. With another one it would refuse to start.
    pub fn game_options(&self, given: &[String], touch_given: bool, upscalers: &[String]) -> Vec<String> {
        let has = |names: &[&str]| given.iter().any(|a| names.contains(&a.as_str()));
        let mut list: Vec<String> = Vec::new();
        if !has(&["--width", "--height", "--fullscreen"]) {
            if self.fullscreen {
                list.push("--fullscreen".into()); // always the size of the monitor
            } else {
                list.extend(["--width".into(), self.width.to_string(), "--height".into(), self.height.to_string()]);
            }
        }
        if !touch_given && !has(&["--mouse", "--touch-keys"]) {
            list.push(if self.touch { "--touch-keys" } else { "--mouse" }.into());
        }
        if !has(&["--upscale"]) && upscalers.contains(&self.upscale) {
            list.extend(["--upscale".into(), self.upscale.clone()]);
        }
        list.extend_from_slice(given);
        list
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn what_is_stored_is_read_again() {
        let s = Settings {
            width: 1920,
            height: 1080,
            fullscreen: true,
            touch: true,
            save: "Año 2 = x".into(),
            upscale: "a".into(),
            language: "en".into(),
        };
        assert_eq!(Settings::parse(&s.text()), s);
    }

    #[test]
    fn nonsense_is_left_out() {
        for text in
            ["", "size=", "size=x", "size=0x0", "size=99999x1", "size=-1x5\nhello\n=\n", "fullscreen=\u{0}", "language=xx"]
        {
            assert_eq!(Settings::parse(text), Settings::default(), "{text:?}");
        }
    }

    #[test]
    fn the_modes_are_those_of_the_loader() {
        let modes = upscale_modes();
        assert_eq!(modes.len(), 13);
        assert!(modes.contains(&"fsr3-native".into()) && modes.contains(&"sgsr-balanced".into()));
        assert!(!modes.contains(&"fsr1-native".into()));
    }

    #[test]
    fn the_command_line_wins() {
        let list = |s: &Settings, given: &[&str], touch| {
            s.game_options(&given.iter().map(|a| a.to_string()).collect::<Vec<_>>(), touch, &["fsr3-quality".into()])
        };
        let s = Settings::default();
        assert_eq!(list(&s, &[], false), ["--width", "1280", "--height", "720", "--mouse"]);
        assert_eq!(list(&s, &["--fullscreen", "--touch-keys"], false), ["--fullscreen", "--touch-keys"]);
        let s = Settings { fullscreen: true, touch: true, upscale: "untested".into(), ..s };
        assert_eq!(list(&s, &[], false), ["--fullscreen", "--touch-keys"]);
        assert_eq!(list(&s, &["--width", "800"], true), ["--width", "800"]);
        let s = Settings { upscale: "fsr3-quality".into(), ..Settings::default() };
        assert_eq!(list(&s, &["--fullscreen"], true), ["--upscale", "fsr3-quality", "--fullscreen"]);
        assert!(!s.game_options(&[], false, &["fsr1-quality".into()]).contains(&"--upscale".into()));
    }
}
