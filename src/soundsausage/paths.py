"""Platform differences in one place: user folders, bundled binaries, file locks and child processes.

Linux keeps the XDG folders and the build/ layout of the source tree and the packages.
The Windows program (PyInstaller) carries build/ and docs/ inside its _internal folder,
next to the third-party DLLs and ffmpeg.exe it ships with.
"""
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

WINDOWS = sys.platform == 'win32'
FROZEN = bool(getattr(sys, 'frozen', False))

# Child processes of the windowless Windows program must not open a console window.
NO_WINDOW = subprocess.CREATE_NO_WINDOW if WINDOWS else 0


def app_root():
    """Folder that holds build/ (native libraries) and docs/."""
    if FROZEN:
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[2]


def data_home():
    if WINDOWS:
        return Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData/Local')
    return Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local/share')))


def config_home():
    if WINDOWS:
        return Path(os.environ.get('APPDATA') or Path.home() / 'AppData/Roaming')
    return Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config')))


def native_library(name):
    """Our own C++ library: build/libNAME.so on Linux, build/NAME.dll on Windows."""
    return app_root() / 'build' / (name + '.dll' if WINDOWS else 'lib' + name + '.so')


def native_program(name):
    """Our own helper program: build/NAME.exe (Windows only)."""
    return app_root() / 'build' / (name + '.exe')


def bundled(filename):
    """A third-party DLL or program shipped in build/ of the Windows program, else None."""
    if not WINDOWS:
        return None
    path = app_root() / 'build' / filename
    return path if path.is_file() else None


def program(name):
    """Full path of an external program: the bundled copy on Windows, otherwise PATH."""
    path = bundled(name + '.exe')
    return str(path) if path else shutil.which(name)


def lock(file):
    """Exclusive, non-blocking lock on an open file; raises OSError when it is taken."""
    if WINDOWS:
        import msvcrt
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)


def unlock(file):
    if WINDOWS:
        import msvcrt
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(file, fcntl.LOCK_UN)


def save_mode(path):
    """Permissions for a saved file: those of the file it replaces, else what the umask allows."""
    try:
        return stat.S_IMODE(os.stat(path).st_mode)
    except FileNotFoundError:
        # The umask can only be read by setting it; the strict value keeps other threads private.
        mask = os.umask(0o077)
        os.umask(mask)
        return 0o666 & ~mask


def file_stamp(path):
    """Size and modification time, to notice a change by another program; None without a file."""
    try:
        status = os.stat(path)
    except OSError:
        return None
    return status.st_size, status.st_mtime_ns


def changed_since(path, stamp):
    """True when the file differs from the stamp taken when it was opened or saved."""
    current = file_stamp(path)
    if stamp is None or current is None:
        return False
    # FAT and network shares round or adjust the time of a file that was just written.
    return current[0] != stamp[0] or abs(current[1] - stamp[1]) > 2_000_000_000


def fsync_file(path):
    """Flush a closed file to disk. Windows only flushes through a handle that may write."""
    with open(path, "r+b" if WINDOWS else "rb") as file:
        os.fsync(file.fileno())


def fsync_directory(path):
    """Make a rename durable. Windows has no directory handles for this; NTFS journals the rename."""
    if WINDOWS:
        return
    directory = os.open(path, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
