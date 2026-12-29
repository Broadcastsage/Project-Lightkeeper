//! Makes what the server reads from the player's copy of the game: people, enemies, shops and the first mission. `tools\prepare.py`
//! does the work with a game and a server of its own; this starts it, listens to it and stops it.
use crate::win::Job;
use std::ffi::OsString;
use std::io::{self, BufRead, BufReader};
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::thread;

const CREATE_NO_WINDOW: u32 = 0x0800_0000;

/// How much of the whole time has gone when each step begins, in percent (the 7th is the end)
const PARTS: [u32; 7] = [0, 8, 35, 43, 63, 99, 100];

/// What was there before, as `tools\prepare.py` found it
#[derive(Clone, Copy, Default, Debug, PartialEq)]
pub enum Kind {
    #[default]
    New,
    /// All of it: the game did not start
    Reused,
    /// A part of it, from a time that was stopped
    Resumed,
    /// Most of it: only what is missing is made
    Repaired,
}

#[derive(Clone, Default, Debug, PartialEq)]
pub struct Progress {
    /// From 1. 0: it looks at what is there
    pub step: usize,
    pub kind: Kind,
    /// None while it works
    pub end: Option<Result<(), String>>,
}

impl Progress {
    fn hear(&mut self, line: &str) {
        let (word, rest) = line.trim().split_once(' ').unwrap_or((line.trim(), ""));
        match word {
            "step" => self.step = rest.split(' ').next().and_then(|n| n.parse().ok()).unwrap_or(self.step),
            "resumed" => self.kind = Kind::Resumed,
            "repaired" => self.kind = Kind::Repaired,
            "reused" => (self.kind, self.end) = (Kind::Reused, Some(Ok(()))),
            "done" => self.end = Some(Ok(())),
            "failed" => self.end = Some(Err(rest.into())),
            _ => {}
        }
    }

    pub fn percent(&self) -> u32 {
        PARTS[self.step.clamp(1, PARTS.len()) - 1]
    }
}

/// Knows how to do it
pub struct Preparer {
    runtime: PathBuf,
    command: Vec<OsString>,
}

impl Preparer {
    pub fn new(python: &Path, root: &Path, runtime: &Path, loader: &Path, dump: &Path) -> Preparer {
        let words: [&dyn AsRef<std::ffi::OsStr>; 7] =
            [&python, &"-I", &root.join(r"tools\prepare.py"), &"--loader", &loader, &"--dump", &dump];
        Preparer { runtime: runtime.into(), command: words.iter().map(|w| w.as_ref().into()).collect() }
    }

    #[cfg(test)]
    pub fn with(runtime: &Path, command: &[&str]) -> Preparer {
        Preparer { runtime: runtime.into(), command: command.iter().map(OsString::from).collect() }
    }

    /// The files that nobody can play well without. `tools\generation.py` knows all of them, and which game they are of. While it moves
    /// a new generation in, there is a journal: if it was stopped then, it ends that in the next try.
    pub fn is_done(&self) -> bool {
        if self.runtime.join(r"prepare\activate.json").exists() {
            return false;
        }
        let tables = self.runtime.join("tables");
        ["SpaceData.json", r"BasePrefab\NpcPrefab.json", r"BasePrefab\MonsterPrefab.json"]
            .iter()
            .all(|t| tables.join(t).is_file())
            && self.runtime.join("levels").read_dir().is_ok_and(|files| files.take(100).count() == 100)
    }

    pub fn start(&self) -> io::Result<Work> {
        let job = Job::new()?;
        let mut child = Command::new(&self.command[0])
            .args(&self.command[1..])
            .creation_flags(CREATE_NO_WINDOW)
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .spawn()?;
        // Before it starts the game, which takes it a while: what it starts belongs to the job too
        if let Err(e) = job.add(&child) {
            let _ = child.kill();
            return Err(e);
        }
        let progress = Arc::new(Mutex::new(Progress::default()));
        let (heard, output) = (progress.clone(), child.stdout.take().expect("it is piped"));
        thread::spawn(move || {
            for line in BufReader::new(output).lines().map_while(Result::ok) {
                heard.lock().unwrap().hear(&line);
            }
            let mut p = heard.lock().unwrap();
            if p.end.is_none() {
                p.end = Some(Err("tools\\prepare.py stopped".into()));
            }
        });
        Ok(Work { progress, job, child })
    }
}

/// While it is done. It stops when this is dropped, with the game and the server.
pub struct Work {
    progress: Arc<Mutex<Progress>>,
    job: Job,
    child: Child,
}

impl Work {
    pub fn progress(&self) -> Progress {
        self.progress.lock().unwrap().clone()
    }
}

impl Drop for Work {
    fn drop(&mut self) {
        self.job.end();
        let _ = self.child.wait();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{Duration, Instant};

    fn end(work: &Work) -> Progress {
        let start = Instant::now();
        while work.progress().end.is_none() && start.elapsed() < Duration::from_secs(10) {
            thread::sleep(Duration::from_millis(20));
        }
        work.progress()
    }

    #[test]
    fn it_hears_the_steps_and_the_end() {
        let run = |text: &str| end(&Preparer::with(Path::new(""), &["cmd", "/c", text]).start().unwrap());
        assert_eq!(run("echo step 4 6 load& echo done"), Progress { step: 4, end: Some(Ok(())), kind: Kind::New });
        assert_eq!(run("echo step 2 6 read& echo failed no Haven").end, Some(Err("no Haven".into())));
        assert!(run("echo step 2 6 read").end.unwrap().is_err());
        assert_eq!(run("echo reused"), Progress { step: 0, end: Some(Ok(())), kind: Kind::Reused });
        assert_eq!(run("echo resumed& echo step 3 6 start& echo done").kind, Kind::Resumed);
        let failed = run("echo repaired& echo step 4 6 load& echo failed no Haven");
        assert_eq!(failed, Progress { step: 4, end: Some(Err("no Haven".into())), kind: Kind::Repaired });
    }

    #[test]
    fn half_moved_is_not_done() {
        let dir = std::env::temp_dir().join(format!("lightkeeper-prepare-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        for name in ["SpaceData", r"BasePrefab\NpcPrefab", r"BasePrefab\MonsterPrefab"] {
            let file = dir.join("tables").join(name).with_extension("json");
            std::fs::create_dir_all(file.parent().unwrap()).unwrap();
            std::fs::write(file, "{}").unwrap();
        }
        std::fs::create_dir_all(dir.join("levels")).unwrap();
        (0..100).for_each(|n| std::fs::write(dir.join("levels").join(format!("{n}.json")), "{}").unwrap());
        let preparer = Preparer::with(&dir, &["cmd"]);
        assert!(preparer.is_done());
        std::fs::create_dir_all(dir.join("prepare")).unwrap();
        std::fs::write(dir.join(r"prepare\activate.json"), "{}").unwrap();
        assert!(!preparer.is_done());
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn it_stops_when_dropped() {
        let start = Instant::now();
        let work = Preparer::with(Path::new(""), &["cmd", "/c", "ping -n 30 127.0.0.1"]).start().unwrap();
        assert_eq!(work.progress().end, None);
        drop(work);
        assert!(start.elapsed() < Duration::from_secs(5));
    }

    #[test]
    fn the_percent_only_grows() {
        let all: Vec<u32> = (0..=7).map(|step| Progress { step, ..Progress::default() }.percent()).collect();
        assert!(all.is_sorted() && all[0] == 0 && all[7] == 100);
    }
}
