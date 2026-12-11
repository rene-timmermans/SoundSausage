"""Build small native test fixtures with the platform compiler: c++ on Linux, MSVC (cl) on Windows."""
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = sys.platform == 'win32'
# A Windows VST3 binary is a DLL with the .vst3 extension.
PLUGIN_SUFFIX = '.vst3' if WINDOWS else '.so'
PLUGIN_ARCHITECTURE = 'x86_64-win' if WINDOWS else 'x86_64-linux'


def vst3_fixture(output, *defines):
    """Compile tests/fixtures/vst3_gain.cpp; cl must be on PATH (a Visual Studio developer shell) on Windows."""
    sources = ['tests/fixtures/vst3_gain.cpp', 'third_party/vst3/pluginterfaces/base/funknown.cpp']
    if WINDOWS:
        with tempfile.TemporaryDirectory() as objects:
            # cl reports errors on stdout: keep it for the failure message.
            result = subprocess.run(['cl', '/nologo', '/O2', '/std:c++20', '/EHsc', '/MT', '/LD', '/Ithird_party/vst3',
                                     *('/D' + define for define in defines), *sources, '/Fo' + objects + '\\',
                                     '/Fe' + str(output), '/link', 'ole32.lib', 'user32.lib'],
                                    cwd=ROOT, capture_output=True, text=True, errors='replace')
            if result.returncode:
                raise RuntimeError('cl could not build the VST3 test fixture:\n' + result.stdout + result.stderr)
        # cl leaves an import library and an export file next to the DLL.
        for extra in ('.lib', '.exp'):
            Path(output).with_suffix(extra).unlink(missing_ok=True)
    else:
        subprocess.run(['c++', '-std=c++20', '-O2', '-fPIC', '-shared', '-Ithird_party/vst3',
                        *('-D' + define for define in defines), *sources, '-o', str(output)],
                       cwd=ROOT, check=True)
