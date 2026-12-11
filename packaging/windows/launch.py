"""Entry point of the packaged Windows program (PyInstaller).

The same SoundSausage.exe also runs the isolated plug-in helper (--plugin-worker),
because a frozen program cannot start "python -m soundsausage.plugin_worker".
"""
import sys

if len(sys.argv) > 1 and sys.argv[1] == "--plugin-worker":
    from soundsausage.plugin_worker import main as worker
    worker(sys.argv[2:])
    sys.exit(0)

from soundsausage.__main__ import main

sys.exit(main())
