//! One program to play: it starts the local server emulator, waits until it answers, starts the game, and stops the
//! server when the game ends. See docs/launcher.md.
#![windows_subsystem = "windows"]

mod win;

use std::env;
use std::fs::{self, File};
use std::io::{self, Write};
use std::net::{Ipv4Addr, TcpListener, TcpStream, UdpSocket};
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, ExitCode, ExitStatus, Stdio};
use std::thread::sleep;
use std::time::{Duration, Instant};

const DEFAULT_PORT: u16 = 47000;
const CREATE_NO_WINDOW: u32 = 0x0800_0000;
/// The first start makes the emulator's certificates and keys, which takes a few seconds.
const SERVER_START: Duration = Duration::from_secs(60);

const HELP: &str = "lightkeeper [--root DIR] [--port N] [--check] [--no-dialogs] [drloader options]
  --root DIR     the folder of the project (default: found from where this program is)
  --port N       port of the local server (default: 47000, or a free one if that is taken)
  --check        only look whether everything is there
  --no-dialogs   report errors in the terminal and the log only
All other options go to drloader, for example --fullscreen or --width 1920 --height 1080. The game gets its own mouse
and keyboard controls (--mouse) unless --touch-keys or --touch is given; --touch is the mouse as a finger.";

#[derive(Default, Debug, PartialEq)]
struct Options {
    root: Option<PathBuf>,
    port: Option<u16>,
    check: bool,
    no_dialogs: bool,
    help: bool,
    game: Vec<String>,
}

fn parse(args: impl IntoIterator<Item = String>) -> Result<Options, String> {
    let mut o = Options::default();
    let mut touch = false;
    let mut args = args.into_iter();
    while let Some(a) = args.next() {
        match a.as_str() {
            "--root" => o.root = Some(args.next().ok_or("--root needs a folder")?.into()),
            "--port" => {
                let n = args.next().and_then(|v| v.parse().ok()).filter(|n| *n != 0);
                o.port = Some(n.ok_or("--port needs a number from 1 to 65535")?);
            }
            "--check" => o.check = true,
            "--no-dialogs" => o.no_dialogs = true,
            "--help" | "-h" => o.help = true,
            "--touch" => touch = true,
            "--server" => return Err("--server is chosen by this program; use --port".into()),
            _ => o.game.push(a),
        }
    }
    if !touch && !o.game.iter().any(|a| a == "--mouse" || a == "--touch-keys") {
        o.game.push("--mouse".into());
    }
    Ok(o)
}

/// The project's folder: the first one, from `start` upwards, that has the server and the loader.
fn find_root(start: &Path) -> Option<PathBuf> {
    start.ancestors().find(|d| d.join("server/drserver.py").is_file() && d.join("loader").is_dir()).map(Path::to_path_buf)
}

struct Paths {
    root: PathBuf,
    runtime: PathBuf,
    dump: PathBuf,
    loader: PathBuf,
}

impl Paths {
    fn new(root: PathBuf) -> Paths {
        Paths {
            runtime: root.join("runtime"),
            dump: root.join("dump"),
            loader: root.join("build").join("loader").join("drloader.exe"),
            root,
        }
    }

    /// What is missing, in words for the player.
    fn missing(&self) -> Vec<String> {
        let mut list = Vec::new();
        if !self.loader.is_file() {
            list.push(format!("The loader has not been built: {}\n(run loader\\run.ps1 once)", self.loader.display()));
        }
        for file in ["apk/base.apk", "apk/lib/x86_64/libGame.so"] {
            let file = self.dump.join(file);
            if !file.is_file() {
                list.push(format!("Your copy of the game lacks {}\n(see CONTRIBUTING.md, 3.2)", file.display()));
            }
        }
        list
    }
}

/// A Python that can run the server, which needs compression.zstd (3.14). `py` and the python.exe of a virtual
/// environment only start another process, so ask for the real one: that is the process to stop later.
fn find_python(root: &Path) -> Option<PathBuf> {
    let venv = root.join(r"tools\venv\Scripts\python.exe").to_string_lossy().into_owned();
    let candidates: [&[&str]; 3] = [&[&venv], &["py", "-3.14"], &["python"]];
    candidates.iter().find_map(|python| {
        let out = Command::new(python[0])
            .args(&python[1..])
            .args(["-I", "-X", "utf8", "-c", "import compression.zstd, sys; print(sys._base_executable)"])
            .creation_flags(CREATE_NO_WINDOW)
            .stdin(Stdio::null())
            .output()
            .ok()?;
        let path = PathBuf::from(String::from_utf8(out.stdout).ok()?.trim());
        (out.status.success() && path.is_file()).then_some(path)
    })
}

/// The server listens on the same number for TCP and UDP.
fn port_is_free(port: u16) -> bool {
    TcpListener::bind((Ipv4Addr::LOCALHOST, port)).is_ok() && UdpSocket::bind((Ipv4Addr::LOCALHOST, port)).is_ok()
}

fn choose_port(wanted: Option<u16>) -> Result<u16, String> {
    if let Some(port) = wanted {
        return if port_is_free(port) { Ok(port) } else { Err(format!("Port {port} is already in use.")) };
    }
    if port_is_free(DEFAULT_PORT) {
        return Ok(DEFAULT_PORT);
    }
    (0..50)
        .filter_map(|_| Some(TcpListener::bind((Ipv4Addr::LOCALHOST, 0)).ok()?.local_addr().ok()?.port()))
        .find(|port| port_is_free(*port))
        .ok_or_else(|| "There is no free port for the server.".into())
}

/// The server opens its UDP port last, when its keys are ready.
fn wait_for_server(server: &mut Child, port: u16, limit: Duration) -> Result<(), String> {
    let start = Instant::now();
    while start.elapsed() < limit {
        if let Some(status) = server.try_wait().map_err(|e| e.to_string())? {
            return Err(format!("The server stopped while starting ({status})."));
        }
        if UdpSocket::bind((Ipv4Addr::LOCALHOST, port)).is_err() && TcpStream::connect((Ipv4Addr::LOCALHOST, port)).is_ok() {
            return Ok(());
        }
        sleep(Duration::from_millis(100));
    }
    Err(format!("The server did not answer within {} seconds.", limit.as_secs()))
}

/// Writes to runtime\launcher.log, and to the terminal if there is one.
struct Log(Option<File>);

impl Log {
    fn line(&mut self, text: &str) {
        if let Some(file) = &mut self.0 {
            let _ = writeln!(file, "{text}");
        }
        let _ = writeln!(io::stdout(), "{text}"); // println! would panic without a terminal
    }
}

fn game_command(paths: &Paths, port: u16, extra: &[String]) -> Command {
    let mut c = Command::new(&paths.loader);
    c.arg("--lib-dir").arg(paths.dump.join(r"apk\lib\x86_64"));
    c.arg("--data-root").arg(&paths.runtime);
    c.arg("--dump-root").arg(&paths.dump);
    c.arg("--apk").arg(paths.dump.join(r"apk\base.apk"));
    c.args(["--server", &port.to_string(), "--run-seconds", "0"]).args(extra); // 0: until the window is closed
    c.current_dir(&paths.root).creation_flags(CREATE_NO_WINDOW);
    c.stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null()); // it has its own log
    c
}

/// Waits for the game. If the server stops first, the game cannot go on for long: say so, but let the player close it.
fn wait_for_game(game: &mut Child, server: &mut Child) -> io::Result<(ExitStatus, Option<ExitStatus>)> {
    let mut server_end = None;
    loop {
        if let Some(status) = game.try_wait()? {
            return Ok((status, server_end));
        }
        if server_end.is_none() {
            server_end = server.try_wait()?;
        }
        sleep(Duration::from_millis(200));
    }
}

fn run(options: &Options, log: &mut Log) -> Result<(), String> {
    let start = match &options.root {
        Some(root) => std::path::absolute(root),
        None => env::current_exe().and_then(fs::canonicalize),
    };
    let start = start.map_err(|e| e.to_string())?;
    // canonicalize gives \\?\F:\..., which not every program understands
    let start = PathBuf::from(start.to_string_lossy().trim_start_matches(r"\\?\"));
    let root = find_root(&start).ok_or_else(|| {
        format!("The project's folder was not found from {}.\nKeep this program inside it, or use --root.", start.display())
    })?;
    let paths = Paths::new(root);
    fs::create_dir_all(&paths.runtime).map_err(|e| format!("{}: {e}", paths.runtime.display()))?;
    if !win::only_instance("Local\\ProjectLightkeeperLauncher") {
        return Err("Project Lightkeeper is already running.".into());
    }
    log.0 = File::create(paths.runtime.join("launcher.log")).ok();
    log.line(&format!("folder: {}", paths.root.display()));

    let mut missing = paths.missing();
    let python = find_python(&paths.root);
    if python.is_none() {
        missing.push("Python 3.14 is needed for the server and was not found.\n(https://www.python.org)".into());
    }
    let python = match python {
        Some(python) if missing.is_empty() => python,
        _ => return Err(missing.join("\n\n")),
    };
    log.line(&format!("python: {}", python.display()));
    if options.check {
        log.line("everything is there");
        return Ok(());
    }

    let port = choose_port(options.port)?;
    let output = paths.runtime.join("server.out.txt");
    let out = File::create(&output).map_err(|e| format!("{}: {e}", output.display()))?;
    let err = out.try_clone().map_err(|e| e.to_string())?;
    let job = win::Job::new().map_err(|e| format!("No job object: {e}"))?;
    let mut server = Command::new(&python)
        .arg("-I")
        .arg(paths.root.join(r"server\drserver.py"))
        .args(["--port", &port.to_string(), "--log"])
        .arg(paths.runtime.join("server.log"))
        .current_dir(&paths.root)
        .creation_flags(CREATE_NO_WINDOW)
        .stdin(Stdio::null())
        .stdout(out)
        .stderr(err)
        .spawn()
        .map_err(|e| format!("The server could not be started: {e}"))?;
    if let Err(e) = job.add(&server) {
        let _ = server.kill();
        return Err(format!("The server could not be tied to this program: {e}"));
    }
    log.line(&format!("server: process {}, port {port}", server.id()));

    let result = play(&paths, port, options, &job, &mut server, log);
    // Its save is written to a second file that then replaces the first, so it can be stopped at any time.
    let _ = server.kill();
    let _ = server.wait();
    log.line("server: stopped");
    result.map_err(|e| format!("{e}\n\nDetails: {} and {}", paths.runtime.join("drloader.log").display(), output.display()))
}

fn play(paths: &Paths, port: u16, options: &Options, job: &win::Job, server: &mut Child, log: &mut Log) -> Result<(), String> {
    wait_for_server(server, port, SERVER_START)?;
    let mut game = game_command(paths, port, &options.game).spawn().map_err(|e| format!("The game could not be started: {e}"))?;
    if let Err(e) = job.add(&game) {
        log.line(&format!("the game is not tied to this program: {e}"));
    }
    log.line(&format!("game: process {}, options {}", game.id(), options.game.join(" ")));
    let (status, server_end) = wait_for_game(&mut game, server).map_err(|e| e.to_string())?;
    log.line(&format!("game: ended ({status})"));
    if let Some(end) = server_end {
        return Err(format!("The server stopped while the game was running ({end})."));
    }
    if !status.success() {
        return Err(format!("The game ended with an error ({status})."));
    }
    Ok(())
}

fn main() -> ExitCode {
    win::use_parent_console();
    let mut log = Log(None);
    let options = match parse(env::args().skip(1)) {
        Ok(o) => o,
        Err(e) => {
            log.line(&e);
            return ExitCode::from(2);
        }
    };
    if options.help {
        log.line(HELP);
        return ExitCode::SUCCESS;
    }
    match run(&options, &mut log) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            log.line(&format!("error: {e}"));
            if !options.no_dialogs {
                win::error_box(&e);
            }
            ExitCode::FAILURE
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn args(list: &[&str]) -> Result<Options, String> {
        parse(list.iter().map(|s| s.to_string()))
    }

    #[test]
    fn unknown_options_go_to_the_game() {
        let o = args(&["--port", "5000", "--width", "1920", "--fullscreen"]).unwrap();
        assert_eq!(o.port, Some(5000));
        assert_eq!(o.game, ["--width", "1920", "--fullscreen", "--mouse"]);
    }

    #[test]
    fn the_player_chooses_the_controls() {
        assert_eq!(args(&[]).unwrap().game, ["--mouse"]);
        assert_eq!(args(&["--mouse"]).unwrap().game, ["--mouse"]);
        assert_eq!(args(&["--touch-keys"]).unwrap().game, ["--touch-keys"]);
        assert!(args(&["--touch"]).unwrap().game.is_empty());
    }

    #[test]
    fn wrong_options_are_refused() {
        for bad in [&["--port"][..], &["--port", "x"], &["--port", "0"], &["--port", "70000"], &["--root"], &["--server", "1"]] {
            assert!(args(bad).is_err(), "{bad:?}");
        }
    }

    #[test]
    fn the_root_is_found_from_a_folder_below() {
        let root = env::temp_dir().join(format!("lightkeeper-test-{}", std::process::id()));
        let deep = root.join("launcher/target/release");
        for d in ["launcher/target/release", "server", "loader"] {
            fs::create_dir_all(root.join(d)).unwrap();
        }
        assert_eq!(find_root(&deep), None);
        File::create(root.join("server/drserver.py")).unwrap();
        assert_eq!(find_root(&deep), Some(root.clone()));
        assert_eq!(Paths::new(root).missing().len(), 3);
    }

    #[test]
    fn a_taken_port_is_not_used() {
        // UDP only: the server needs both
        let taken = UdpSocket::bind((Ipv4Addr::LOCALHOST, 0)).unwrap();
        let port = taken.local_addr().unwrap().port();
        assert!(choose_port(Some(port)).is_err());
        assert_ne!(choose_port(None).unwrap(), port);
    }
}
