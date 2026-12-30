# release.py OUT_FOLDER --loader DRLOADER.EXE --launcher LIGHTKEEPER.EXE [--python FOLDER]: makes the .zip that people download, from the
# last commit (not from what is changed since) and the two programs. docs/release.md says how to build those.
#
# FOLDER is an installation of Python 3.14 from python.org (that of this Python if left out). What the server and the tools do not need
# is left out. A zip with anything of the game or of a player in it is refused.
import argparse, hashlib, io, os, re, subprocess, sys, tarfile, zipfile

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PYTHON = ('python.exe', 'python3.dll', 'python314.dll', 'vcruntime140.dll', 'vcruntime140_1.dll', 'LICENSE.txt')
UNUSED = {'__pycache__', 'site-packages', 'test', 'tests', 'idlelib', 'tkinter', 'turtledemo', 'ensurepip', 'lib2to3', 'venv', 'pydoc_data'}
UNUSED_DLLS = re.compile(r'(?i)^(tcl|tk|_tkinter|_test|_ctypes_test|xxlimited|zlib1|py\.ico|pyc\.ico|pyd\.ico)')
FORBIDDEN = re.compile(r'(?i)(^|/)(dump|runtime)/|\.(so|apk|obb|dex|mpk|osm|dat|key|crt|pem|log|pcap|etl|bmp)$')

ap = argparse.ArgumentParser()
ap.add_argument('out')
ap.add_argument('--loader', required=True)
ap.add_argument('--launcher', required=True)
ap.add_argument('--python', default=sys.base_prefix)
args = ap.parse_args()


def python():
    for name in PYTHON:
        yield name, os.path.join(args.python, name)
    for name in sorted(os.listdir(os.path.join(args.python, 'DLLs'))):
        if name.lower().endswith(('.pyd', '.dll')) and not UNUSED_DLLS.match(name):
            yield 'DLLs/' + name, os.path.join(args.python, 'DLLs', name)
    lib = os.path.join(args.python, 'Lib')
    for folder, folders, files in os.walk(lib):
        folders[:] = sorted(set(folders) - UNUSED)
        for name in sorted(files):
            if not name.endswith('.pyc'):
                path = os.path.join(folder, name)
                yield 'Lib/' + os.path.relpath(path, lib).replace(os.sep, '/'), path


version = re.search(r'^version = "(.+)"', open(os.path.join(ROOT, 'launcher', 'Cargo.toml'), encoding='utf-8').read(), re.M)[1]
top = f'Project-Lightkeeper-{version}'
files = {}
archive = subprocess.run(['git', '-C', ROOT, 'archive', '--format=tar', 'HEAD'], capture_output=True, check=True).stdout
with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
    for one in tar:
        if one.isfile():
            files[one.name] = tar.extractfile(one).read()
ours = set(files)
for name, path in (('lightkeeper.exe', args.launcher), ('build/loader/drloader.exe', args.loader), *(('python/' + n, p) for n, p in python())):
    with open(path, 'rb') as f:
        files[name] = f.read()

wrong = [name for name in files if FORBIDDEN.search(name) and not name.startswith('python/')]
home = os.path.expanduser('~').encode().lower()
wrong += [name for name in files if not name.startswith('python/') and home in files[name].lower()]
if wrong: sys.exit('not for others: ' + ', '.join(wrong))
for name in ('lightkeeper.exe', 'build/loader/drloader.exe'):  # they have to run on a computer without the Visual C++ package
    if re.search(rb'(?i)(vcruntime140|msvcp140)(_1)?\.dll', files[name]): sys.exit(f'{name} needs the Visual C++ package, see docs/release.md')

path = os.path.join(args.out, f'{top}-windows-x64.zip')
os.makedirs(args.out, exist_ok=True)
with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for name in sorted(files): z.writestr(f'{top}/{name}', files[name])
with open(path, 'rb') as f: digest = hashlib.sha256(f.read()).hexdigest()
with open(path + '.sha256', 'w', encoding='ascii', newline='\n') as f: f.write(f'{digest}  {os.path.basename(path)}\n')
commit = subprocess.run(['git', '-C', ROOT, 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip()
print(f'{path}: {os.path.getsize(path) / 1e6:.1f} MB, {len(ours)} files of commit {commit}, {len(files) - len(ours)} more')
