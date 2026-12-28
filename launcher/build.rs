//! Puts in the program app.manifest (the current look of buttons and lists, and real pixels on scaled screens) and its icon.
use std::path::Path;

fn main() {
    println!("cargo:rerun-if-changed=app.manifest");
    println!("cargo:rerun-if-changed=assets/icon.ico");
    let folder = std::env::var("CARGO_MANIFEST_DIR").unwrap();
    println!("cargo:rustc-link-arg-bins=/MANIFEST:EMBED");
    println!("cargo:rustc-link-arg-bins=/MANIFESTINPUT:{}", Path::new(&folder).join("app.manifest").display());
    let resources = Path::new(&std::env::var("OUT_DIR").unwrap()).join("icon.res");
    std::fs::write(&resources, icon(&std::fs::read("assets/icon.ico").unwrap())).unwrap();
    println!("cargo:rustc-link-arg-bins={}", resources.display());
}

/// The .ico as a .res file, which the linker takes: so no resource compiler is needed. Each picture is a resource of its own,
/// and the list of them, the icon, has number 1.
fn icon(ico: &[u8]) -> Vec<u8> {
    let number = |at: usize| u32::from_le_bytes(ico[at..at + 4].try_into().unwrap()) as usize;
    let mut out = Vec::new();
    add(&mut out, 0, 0, &[]); // a .res file begins with an empty one
    let mut list = ico[..6].to_vec();
    for n in 0..ico[4] as usize {
        let entry = 6 + 16 * n;
        let (size, start) = (number(entry + 8), number(entry + 12));
        add(&mut out, 3, n as u16 + 1, &ico[start..start + size]); // RT_ICON
        list.extend(&ico[entry..entry + 12]);
        list.extend((n as u16 + 1).to_le_bytes());
    }
    add(&mut out, 14, 1, &list); // RT_GROUP_ICON
    out
}

fn add(out: &mut Vec<u8>, kind: u16, name: u16, data: &[u8]) {
    out.extend((data.len() as u32).to_le_bytes());
    out.extend(32u32.to_le_bytes()); // the size of this header
    for number in [0xFFFF, kind, 0xFFFF, name, 0, 0, 0, 0, 0, 0, 0, 0] {
        out.extend(number.to_le_bytes()); // kind and name are numbers; then version, flags and language, which nobody asks for
    }
    out.extend(data);
    out.resize(out.len().next_multiple_of(4), 0);
}
