# PyInstaller spec for the Windows program: one folder with SoundSausage.exe (no console window).
# Built by tools/build_windows.ps1, which first fills build\ with the native libraries,
# soundsausage-loopback.exe, the third-party DLLs and ffmpeg.exe, and creates build\soundsausage.ico.
import os

from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, "..", ".."))  # noqa: F821 (SPECPATH comes from PyInstaller)
BUILD = os.path.join(ROOT, "build")
SOURCE = os.path.join(ROOT, "src", "soundsausage")

# Everything in build\ that the program loads at run time stays in _internal\build (paths.app_root()).
native = [(os.path.join(BUILD, name), "build") for name in sorted(os.listdir(BUILD))
          if name.lower().endswith((".dll", ".exe")) and not name.lower().startswith("vst3-test")]
licenses = os.path.join(BUILD, "licenses")

a = Analysis(  # noqa: F821
    [os.path.join(SPECPATH, "launch.py")],  # noqa: F821
    pathex=[os.path.join(ROOT, "src")],
    binaries=[],
    datas=[(os.path.join(SOURCE, "assets"), os.path.join("soundsausage", "assets")),
           (os.path.join(SOURCE, "locales"), os.path.join("soundsausage", "locales")),
           (os.path.join(ROOT, "docs", "HANDLEIDING.md"), "docs"),
           (os.path.join(ROOT, "docs", "manual"), os.path.join("docs", "manual")),
           (licenses, os.path.join("build", "licenses"))] + native,
    # modules imported on demand (effects, plug-in formats, the helper) are not all visible to the analysis
    hiddenimports=collect_submodules("soundsausage"),
    excludes=["tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="SoundSausage",
    console=False,
    icon=os.path.join(BUILD, "soundsausage.ico"),
    version=os.path.join(BUILD, "version_info.txt"),
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="SoundSausage", upx=False)  # noqa: F821
