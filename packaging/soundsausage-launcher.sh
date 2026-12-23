#!/bin/sh
export PYTHONPATH=/usr/lib/soundsausage/src
export PYTHONDONTWRITEBYTECODE=1
# -P keeps the working directory off the module path: file managers start the program in the
# folder of the opened file. The variable does the same for child processes.
export PYTHONSAFEPATH=1
exec /usr/bin/python3 -P -m soundsausage "$@"
