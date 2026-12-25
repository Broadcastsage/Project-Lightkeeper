//! The few Windows calls that the standard library lacks.
use std::ffi::c_void;
use std::io;
use std::os::windows::io::AsRawHandle;
use std::process::Child;

pub type Handle = *mut c_void;

/// SYSTEMTIME: year, month, day of the week, day, hour, minute, second, milliseconds
type SystemTime = [u16; 8];

#[repr(C)]
#[derive(Default)]
struct BasicLimits {
    process_time: i64,
    job_time: i64,
    flags: u32,
    min_working_set: usize,
    max_working_set: usize,
    active_processes: u32,
    affinity: usize,
    priority_class: u32,
    scheduling_class: u32,
}

/// JOBOBJECT_EXTENDED_LIMIT_INFORMATION
#[repr(C)]
#[derive(Default)]
struct ExtendedLimits {
    basic: BasicLimits,
    io_counters: [u64; 6],
    process_memory: usize,
    job_memory: usize,
    peak_process_memory: usize,
    peak_job_memory: usize,
}

const EXTENDED_LIMITS: i32 = 9;
const KILL_ON_JOB_CLOSE: u32 = 0x2000;
const ERROR_ALREADY_EXISTS: u32 = 183;

#[link(name = "kernel32")]
extern "system" {
    fn CreateJobObjectW(security: *const c_void, name: *const u16) -> Handle;
    fn SetInformationJobObject(job: Handle, class: i32, info: *const c_void, size: u32) -> i32;
    fn AssignProcessToJobObject(job: Handle, process: Handle) -> i32;
    fn CreateMutexW(security: *const c_void, owner: i32, name: *const u16) -> Handle;
    fn GetLastError() -> u32;
    fn AttachConsole(process: u32) -> i32;
    fn GetLocalTime(time: *mut SystemTime);
    fn FileTimeToSystemTime(file_time: *const u64, time: *mut SystemTime) -> i32;
    fn SystemTimeToTzSpecificLocalTime(zone: *const c_void, universal: *const SystemTime, local: *mut SystemTime) -> i32;
}
#[link(name = "user32")]
extern "system" {
    fn MessageBoxW(window: Handle, text: *const u16, title: *const u16, kind: u32) -> i32;
}

pub fn wide(s: &str) -> Vec<u16> {
    s.encode_utf16().chain([0]).collect()
}

/// Windows ends every process in it when the launcher ends, however that happens: no server stays behind.
pub struct Job(Handle);

impl Job {
    pub fn new() -> io::Result<Job> {
        let limits =
            ExtendedLimits { basic: BasicLimits { flags: KILL_ON_JOB_CLOSE, ..Default::default() }, ..Default::default() };
        // SAFETY: the structure has the layout and the size that the class asks for, and outlives the call.
        unsafe {
            let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
            let size = std::mem::size_of::<ExtendedLimits>() as u32;
            if job.is_null() || SetInformationJobObject(job, EXTENDED_LIMITS, &limits as *const _ as *const c_void, size) == 0 {
                return Err(io::Error::last_os_error());
            }
            Ok(Job(job)) // never closed by us: that is the point
        }
    }

    pub fn add(&self, child: &Child) -> io::Result<()> {
        // SAFETY: both handles are open.
        match unsafe { AssignProcessToJobObject(self.0, child.as_raw_handle() as Handle) } {
            0 => Err(io::Error::last_os_error()),
            _ => Ok(()),
        }
    }
}

/// False if another launcher has this name. The name is held until the process ends.
pub fn only_instance(name: &str) -> bool {
    // SAFETY: the name ends with a zero. The handle stays open on purpose.
    unsafe { !CreateMutexW(std::ptr::null(), 0, wide(name).as_ptr()).is_null() && GetLastError() != ERROR_ALREADY_EXISTS }
}

/// Started from a terminal: write there.
pub fn use_parent_console() {
    // SAFETY: no pointers. It fails without a terminal, which is fine.
    unsafe { AttachConsole(u32::MAX) };
}

pub fn error_box(text: &str) {
    // SAFETY: both strings end with a zero and outlive the call. 0x10 is the error icon.
    unsafe { MessageBoxW(std::ptr::null_mut(), wide(text).as_ptr(), wide("Project Lightkeeper").as_ptr(), 0x10) };
}

fn time_text(t: SystemTime) -> String {
    format!("{:04}-{:02}-{:02} {:02}:{:02}:{:02}", t[0], t[1], t[3], t[4], t[5], t[6])
}

/// The local time, in a form that sorts
pub fn now() -> String {
    let mut t = SystemTime::default();
    // SAFETY: it fills the structure.
    unsafe { GetLocalTime(&mut t) };
    time_text(t)
}

/// The same for the time of a file (100 ns since 1601)
pub fn local_time(file_time: u64) -> String {
    let (mut universal, mut local) = (SystemTime::default(), SystemTime::default());
    // SAFETY: FILETIME has the layout of a little-endian u64 and needs less alignment; both structures get filled.
    unsafe {
        FileTimeToSystemTime(&file_time, &mut universal);
        SystemTimeToTzSpecificLocalTime(std::ptr::null(), &universal, &mut local);
    }
    time_text(local)
}
