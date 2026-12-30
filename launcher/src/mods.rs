//! Mods that the player adds from a zip file. A mod is data only: what uses it is in the loader and in the server, so a zip can
//! never bring a program. There is one so far, Osiris (docs/osiris.md): his body, his idle and his pictures, in runtime\osiris. Nothing is
//! downloaded, and the project has no models: the zip is made from the player's own files (tools/osiris_mod.py).
use crate::game::{names_in_zip, set_aside};
use crate::json::Json;
use std::fs::{self, File};
use std::io::{self, Read};
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::thread::{spawn, JoinHandle};

const FORMAT: &str = "lightkeeper-mod-1";
const ABOUT: &str = "mod.json";
const BODY: &str = "body.osm";
const IDLE: &str = "preview.dat";
const PORTRAIT: &str = "portrait.dat";
const PORTRAIT_KIND: &[u8; 4] = b"OPT6";
/// Fourteen pictures, a byte for each texel, after those 4 letters (portrait.c)
const PORTRAIT_SIZE: u64 = 4
    + 3 * 148 * 148
    + 52 * 52
    + 2048 * 2048
    + 632 * 1080
    + 1476 * 1916
    + 804 * 956
    + 624 * 1272
    + 956 * 1140
    + 312 * 480
    + 324 * 332
    + 340 * 168
    + 1476 * 1916;
/// The mark on an enemy: one picture in eight sizes, from 512 x 512 to 4 x 4
const MARK: &str = "mark.dat";
const MARK_KIND: &[u8; 4] = b"OMK1";
const MARK_SIZE: u64 = 4 + 512 * 512 + 256 * 256 + 128 * 128 + 64 * 64 + 32 * 32 + 16 * 16 + 8 * 8 + 4 * 4;
/// His signature: one picture of 320 x 320
const SIGNATURE: &str = "signature.dat";
const SIGNATURE_KIND: &[u8; 4] = b"OSG1";
const SIGNATURE_SIZE: u64 = 4 + 320 * 320;
/// His texts in the languages of the game: the server only takes those that it knows (osiris.py)
const TEXTS: &str = "texts.json";
const TEXTS_MOST: u64 = 256 << 10;
/// A picture of 1024 x 1024
const PICTURE: u64 = 4 << 20;
const VERTEX: u64 = 44;
const BONES: u64 = 68;
/// The most that the loader takes, see `own_body.c`
const MOST: u64 = 1 << 20;

/// Why a file cannot be used
#[derive(Debug)]
pub enum Problem {
    NotAMod,
    /// For another program, or for a later version of this one
    Unknown,
    /// The loader would not take the model
    Damaged,
    Failed(io::Error),
}

impl From<io::Error> for Problem {
    fn from(e: io::Error) -> Problem {
        Problem::Failed(e)
    }
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Model {
    None,
    /// Files that the player put there without this program
    Own,
    FromZip,
}

#[derive(Clone)]
pub struct Mods {
    runtime: PathBuf,
}

pub type Task = JoinHandle<Result<(), Problem>>;

impl Mods {
    pub fn new(runtime: &Path) -> Mods {
        Mods { runtime: runtime.into() }
    }

    fn folder(&self) -> PathBuf {
        self.runtime.join("osiris")
    }

    pub fn model(&self) -> Model {
        match (self.folder().join(BODY).is_file(), self.folder().join(ABOUT).is_file()) {
            (false, _) => Model::None,
            (true, false) => Model::Own,
            (true, true) => Model::FromZip,
        }
    }

    /// Without this file the server cannot tell the client of him (server/hotfix.py)
    pub fn has_opcodes(&self) -> bool {
        self.runtime.join("opmap.json").is_file()
    }

    pub fn start(&self, zip: PathBuf) -> Task {
        let mods = self.clone();
        spawn(move || mods.add(&zip))
    }

    /// The new files are checked in a folder of their own before any of the old ones goes
    fn add(&self, zip: &Path) -> Result<(), Problem> {
        let new = self.runtime.join("mod.new"); // only this program makes it, and an earlier try may have left it
        let _ = fs::remove_dir_all(&new);
        fs::create_dir_all(&new)?;
        let result = self.add_from(zip, &new);
        let _ = fs::remove_dir_all(&new);
        result
    }

    fn add_from(&self, zip: &Path, new: &Path) -> Result<(), Problem> {
        let names = names_in_zip(zip).map_err(|e| match e.kind() {
            io::ErrorKind::InvalidData | io::ErrorKind::UnexpectedEof => Problem::NotAMod,
            _ => Problem::Failed(e),
        })?;
        let has = |name: &str| names.iter().any(|n| n == name);
        if !has(ABOUT) {
            return Err(Problem::NotAMod);
        }
        fs::copy(zip, new.join("mod.zip"))?; // under a short name: tar is not good at accents
        take(new, ABOUT, ABOUT, 64 << 10)?;
        let about = fs::read_to_string(new.join(ABOUT)).ok().and_then(|t| Json::parse(&t)).ok_or(Problem::NotAMod)?;
        let is = |key: &str, value: &str| matches!(about.get(key), Some(Json::Text(t)) if t == value);
        if !is("format", FORMAT) || !is("id", "osiris") {
            return Err(Problem::Unknown);
        }
        if !has("osiris/body.osm") {
            return Err(Problem::Damaged);
        }
        take(new, "osiris/body.osm", BODY, body_size(4 * MOST, MOST, 64))?;
        if !is_body(&new.join(BODY))? {
            return Err(Problem::Damaged);
        }
        let idle = has("osiris/preview.dat");
        if idle {
            take(new, "osiris/preview.dat", IDLE, idle_size(600, MOST, 4 * MOST, 3))?;
            if !is_idle(&new.join(IDLE))? {
                return Err(Problem::Damaged);
            }
        }
        let portrait = has("osiris/portrait.dat");
        if portrait {
            take(new, "osiris/portrait.dat", PORTRAIT, PORTRAIT_SIZE)?;
            let bytes = fs::read(new.join(PORTRAIT))?;
            if bytes.len() as u64 != PORTRAIT_SIZE || !bytes.starts_with(PORTRAIT_KIND) {
                return Err(Problem::Damaged);
            }
        }
        let mark = has("osiris/mark.dat");
        if mark {
            take(new, "osiris/mark.dat", MARK, MARK_SIZE)?;
            let bytes = fs::read(new.join(MARK))?;
            if bytes.len() as u64 != MARK_SIZE || !bytes.starts_with(MARK_KIND) {
                return Err(Problem::Damaged);
            }
        }
        let signature = has("osiris/signature.dat");
        if signature {
            take(new, "osiris/signature.dat", SIGNATURE, SIGNATURE_SIZE)?;
            let bytes = fs::read(new.join(SIGNATURE))?;
            if bytes.len() as u64 != SIGNATURE_SIZE || !bytes.starts_with(SIGNATURE_KIND) {
                return Err(Problem::Damaged);
            }
        }
        let texts = has("osiris/texts.json");
        if texts {
            take(new, "osiris/texts.json", TEXTS, TEXTS_MOST)?;
            if !fs::read_to_string(new.join(TEXTS)).is_ok_and(|t| Json::parse(&t).is_some()) {
                return Err(Problem::Damaged);
            }
        }
        self.remove()?;
        fs::create_dir_all(self.folder())?;
        // That which says that they are from a zip goes first: a try that ends half way is then replaced, not kept
        let (portrait, mark, signature) = (portrait.then_some(PORTRAIT), mark.then_some(MARK), signature.then_some(SIGNATURE));
        let files = [Some(ABOUT), idle.then_some(IDLE), portrait, mark, signature, texts.then_some(TEXTS), Some(BODY)];
        for name in files.into_iter().flatten() {
            fs::rename(new.join(name), self.folder().join(name))?;
        }
        Ok(())
    }

    /// What came from a zip is deleted, as the player still has the zip. Other files only get another name.
    pub fn remove(&self) -> io::Result<()> {
        let ours = self.folder().join(ABOUT).is_file();
        for name in [BODY, IDLE, PORTRAIT, MARK, SIGNATURE, TEXTS, ABOUT] {
            let file = self.folder().join(name);
            if !ours {
                set_aside(&file)?;
            } else if file.is_file() {
                fs::remove_file(file)?;
            }
        }
        Ok(())
    }
}

/// One file out of mod.zip, by its whole name. It comes through a pipe, so nothing in the zip decides where it is written.
fn take(folder: &Path, name: &str, to: &str, most: u64) -> Result<(), Problem> {
    let tar = Path::new(&std::env::var_os("SystemRoot").unwrap_or("C:\\Windows".into())).join("System32\\tar.exe");
    let mut child = Command::new(tar)
        .args(["-xOf", "mod.zip", name])
        .current_dir(folder)
        .creation_flags(crate::CREATE_NO_WINDOW)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()?;
    let copied =
        File::create(folder.join(to)).and_then(|mut file| io::copy(&mut child.stdout.take().unwrap().take(most + 1), &mut file));
    if !matches!(copied, Ok(n) if n <= most) {
        let _ = child.kill();
    }
    let status = child.wait()?;
    if copied? > most || !status.success() {
        return Err(Problem::Damaged);
    }
    Ok(())
}

fn body_size(indices: u64, vertices: u64, pictures: u64) -> u64 {
    32 + vertices * VERTEX + indices * 4 + pictures * PICTURE
}

fn idle_size(poses: u64, vertices: u64, indices: u64, pictures: u64) -> u64 {
    20 + poses * BONES * 48 + vertices * VERTEX + indices * 4 + pictures * PICTURE
}

/// The numbers at the start, and the size of the file
fn numbers<const N: usize>(path: &Path) -> io::Result<Option<([u64; N], u64)>> {
    let mut file = File::open(path)?;
    let size = file.metadata()?.len();
    if size < 4 * N as u64 {
        return Ok(None);
    }
    let mut list = [0; N];
    for n in &mut list {
        let mut bytes = [0; 4];
        file.read_exact(&mut bytes)?;
        *n = u32::from_le_bytes(bytes) as u64;
    }
    Ok(Some((list, size)))
}

/// As `read_body` in own_body.c, which also looks at each vertex
fn is_body(path: &Path) -> io::Result<bool> {
    Ok(numbers::<8>(path)?.is_some_and(|([magic, version, vertices, indices, bones, stride, pictures, side], size)| {
        (magic, version, bones, stride, side) == (0x314D_534F, 2, BONES, VERTEX, 1024)
            && (1..=MOST).contains(&vertices)
            && (1..=4 * MOST).contains(&indices)
            && indices % 3 == 0
            && (1..=64).contains(&pictures)
            && pictures % 2 == 0
            && size == body_size(indices, vertices, pictures)
    }))
}

/// As `read_preview` in own_body.c
fn is_idle(path: &Path) -> io::Result<bool> {
    Ok(numbers::<5>(path)?.is_some_and(|([magic, poses, rate, vertices, indices], size)| {
        let pictures = match magic {
            0x3157_504F => 0,
            0x3257_504F => 2,
            0x3357_504F => 3,
            _ => return false,
        };
        (2..=600).contains(&poses)
            && (1..=60).contains(&rate)
            && (1..=MOST).contains(&vertices)
            && (1..=4 * MOST).contains(&indices)
            && indices % 3 == 0
            && size == idle_size(poses, vertices, indices, pictures)
    }))
}

#[cfg(test)]
pub mod tests {
    use super::*;

    fn bytes(numbers: &[u32], size: u64) -> Vec<u8> {
        let mut all: Vec<u8> = numbers.iter().flat_map(|n| n.to_le_bytes()).collect();
        all.resize(size as usize, 0);
        all
    }

    /// A made-up body: one triangle and two pictures
    fn body() -> Vec<u8> {
        bytes(&[0x314D_534F, 2, 3, 3, 68, 44, 2, 1024], body_size(3, 3, 2))
    }

    fn idle() -> Vec<u8> {
        bytes(&[0x3157_504F, 2, 30, 3, 3], idle_size(2, 3, 3, 0))
    }

    fn portrait() -> Vec<u8> {
        bytes(&[u32::from_le_bytes(*PORTRAIT_KIND)], PORTRAIT_SIZE)
    }

    const TEXT: &str = "{\"ja\": {\"Osiris\": \"オシリス\"}}";

    fn mark() -> Vec<u8> {
        bytes(&[u32::from_le_bytes(*MARK_KIND)], MARK_SIZE)
    }

    fn signature() -> Vec<u8> {
        bytes(&[u32::from_le_bytes(*SIGNATURE_KIND)], SIGNATURE_SIZE)
    }

    fn about(id: &str) -> Vec<u8> {
        format!("{{\"format\": \"{FORMAT}\", \"id\": \"{id}\"}}").into()
    }

    /// An empty runtime folder, with an accent and a space
    pub fn runtime(test: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("lightkeeper-mods-{}-{test} ñ", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    fn zip(dir: &Path, name: &str, files: &[(&str, Vec<u8>)]) -> PathBuf {
        let build = dir.join("zip");
        let _ = fs::remove_dir_all(&build);
        for (name, bytes) in files {
            let file = build.join(name);
            fs::create_dir_all(file.parent().unwrap()).unwrap();
            fs::write(file, bytes).unwrap();
        }
        let mut tar = Command::new("C:\\Windows\\System32\\tar.exe");
        tar.args(["-a", "-cf", "made.zip"]).args(files.iter().map(|f| f.0)).current_dir(&build);
        assert!(tar.status().unwrap().success());
        fs::rename(build.join("made.zip"), dir.join(name)).unwrap();
        dir.join(name)
    }

    pub fn osiris(dir: &Path) -> PathBuf {
        zip(
            dir,
            "Osiris año.zip",
            &[
                (ABOUT, about("osiris")),
                ("osiris/body.osm", body()),
                ("osiris/preview.dat", idle()),
                ("osiris/portrait.dat", portrait()),
                ("osiris/mark.dat", mark()),
                ("osiris/signature.dat", signature()),
                ("osiris/texts.json", TEXT.into()),
            ],
        )
    }

    #[test]
    fn a_mod_is_added_replaced_and_removed() {
        let dir = runtime("add");
        let mods = Mods::new(&dir);
        assert_eq!(mods.model(), Model::None);
        mods.start(osiris(&dir)).join().unwrap().unwrap();
        assert_eq!(mods.model(), Model::FromZip);
        assert!(
            fs::read(dir.join("osiris/body.osm")).unwrap() == body()
                && fs::read(dir.join("osiris/preview.dat")).unwrap() == idle()
                && fs::read(dir.join("osiris/portrait.dat")).unwrap() == portrait()
                && fs::read(dir.join("osiris/mark.dat")).unwrap() == mark()
                && fs::read(dir.join("osiris/signature.dat")).unwrap() == signature()
                && fs::read_to_string(dir.join("osiris/texts.json")).unwrap() == TEXT
        );
        // Without an idle and a portrait: those of the other one go too
        let plain = zip(&dir, "plain.zip", &[(ABOUT, about("osiris")), ("osiris/body.osm", body()), ("evil.exe", vec![1])]);
        mods.add(&plain).unwrap();
        assert!(
            !dir.join("osiris/preview.dat").exists()
                && !dir.join("osiris/portrait.dat").exists()
                && !dir.join("osiris/mark.dat").exists()
                && !dir.join("osiris/signature.dat").exists()
                && !dir.join("osiris/texts.json").exists()
                && !dir.join("osiris/evil.exe").exists()
                && !dir.join("mod.new").exists()
        );
        mods.remove().unwrap();
        assert_eq!((mods.model(), fs::read_dir(dir.join("osiris")).unwrap().count()), (Model::None, 0));
    }

    #[test]
    fn files_of_the_player_are_kept() {
        let dir = runtime("own");
        let mods = Mods::new(&dir);
        fs::create_dir(dir.join("osiris")).unwrap();
        fs::write(dir.join("osiris/body.osm"), "mine").unwrap();
        assert_eq!(mods.model(), Model::Own);
        mods.add(&osiris(&dir)).unwrap();
        assert_eq!(fs::read_to_string(dir.join("osiris/body.osm.old1")).unwrap(), "mine");
        mods.remove().unwrap();
        assert!(dir.join("osiris/body.osm.old1").exists());
    }

    #[test]
    fn other_files_are_refused_and_change_nothing() {
        let dir = runtime("refused");
        let mods = Mods::new(&dir);
        mods.add(&osiris(&dir)).unwrap();
        fs::write(dir.join("text.zip"), "hello").unwrap();
        let short = body()[..5000].to_vec();
        let add = |files: &[(&str, Vec<u8>)]| mods.add(&zip(&dir, "bad.zip", files)).unwrap_err();
        assert!(matches!(mods.add(&dir.join("text.zip")), Err(Problem::NotAMod)));
        assert!(matches!(add(&[("osiris/body.osm", body())]), Problem::NotAMod));
        assert!(matches!(add(&[(ABOUT, "hello".into()), ("osiris/body.osm", body())]), Problem::NotAMod));
        assert!(matches!(add(&[(ABOUT, about("saladin")), ("osiris/body.osm", body())]), Problem::Unknown));
        assert!(matches!(add(&[(ABOUT, about("osiris"))]), Problem::Damaged));
        assert!(matches!(add(&[(ABOUT, about("osiris")), ("osiris/body.osm", short)]), Problem::Damaged));
        let bad_idle = [(ABOUT, about("osiris")), ("osiris/body.osm", body()), ("osiris/preview.dat", vec![0; 100])];
        assert!(matches!(add(&bad_idle), Problem::Damaged));
        let bad_portrait =
            [(ABOUT, about("osiris")), ("osiris/body.osm", body()), ("osiris/portrait.dat", portrait()[1..].to_vec())];
        assert!(matches!(add(&bad_portrait), Problem::Damaged));
        let bad_mark = [(ABOUT, about("osiris")), ("osiris/body.osm", body()), ("osiris/mark.dat", mark()[1..].to_vec())];
        assert!(matches!(add(&bad_mark), Problem::Damaged));
        let bad_signature = [(ABOUT, about("osiris")), ("osiris/body.osm", body()), ("osiris/signature.dat", mark())];
        assert!(matches!(add(&bad_signature), Problem::Damaged));
        let bad_texts = [(ABOUT, about("osiris")), ("osiris/body.osm", body()), ("osiris/texts.json", b"{\"ja\": ".to_vec())];
        assert!(matches!(add(&bad_texts), Problem::Damaged));
        assert!(mods.model() == Model::FromZip && fs::read(dir.join("osiris/body.osm")).unwrap() == body());
        assert!(!dir.join("mod.new").exists());
    }

    /// Set LIGHTKEEPER_MOD to a zip and LIGHTKEEPER_RUNTIME to a folder: adds it there, as the window does
    #[test]
    #[ignore]
    fn a_real_zip() {
        let path = |name| PathBuf::from(std::env::var_os(name).unwrap());
        let mods = Mods::new(&path("LIGHTKEEPER_RUNTIME"));
        mods.add(&path("LIGHTKEEPER_MOD")).unwrap();
        assert_eq!(mods.model(), Model::FromZip);
    }
}
