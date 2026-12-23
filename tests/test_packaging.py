"""Check the staged application without using the source tree as an import path."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipIf(sys.platform=='win32','The Linux package layout; Windows has its own packaging check.')
class PackagingTests(unittest.TestCase):
    def test_staged_install_runs_from_an_unrelated_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary) / "stage"
            subprocess.run(["sh", "packaging/stage.sh", str(stage)], cwd=ROOT, check=True)
            app = stage / "usr/lib/soundsausage"
            self.assertFalse(list(app.rglob("__pycache__")))
            self.assertTrue(os.access(stage / "usr/bin/soundsausage", os.X_OK))
            self.assertTrue((stage / "usr/share/licenses/soundsausage/LICENSE").is_file())
            env = os.environ | {"PYTHONPATH": str(app / "src"), "PYTHONDONTWRITEBYTECODE": "1", "QT_QPA_PLATFORM": "offscreen"}
            result = subprocess.run([sys.executable, "-m", "soundsausage", "--selftest"],
                cwd=temporary, env=env, text=True, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("selftest OK", result.stdout)

    def test_launcher_ignores_modules_in_the_folder_of_an_opened_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            foreign = Path(temporary) / "recordings"
            (foreign / "soundsausage").mkdir(parents=True)
            for name in ("argparse.py", "numpy.py", "soundsausage/__init__.py", "soundsausage/__main__.py"):
                (foreign / name).write_text("raise SystemExit(77)")
            launcher = Path(temporary) / "launcher.sh"
            text = (ROOT / "packaging/soundsausage-launcher.sh").read_text()
            launcher.write_text(text.replace("/usr/lib/soundsausage/src", str(ROOT / "src")).replace("/usr/bin/python3", sys.executable))
            result = subprocess.run(["sh", str(launcher), "--help"], cwd=foreign, text=True, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("SoundSausage", result.stdout)
