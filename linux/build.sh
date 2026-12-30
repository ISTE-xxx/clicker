#!/usr/bin/env bash
set -eu

cd "$(dirname "$0")"
python3 -m PyInstaller \
  --clean \
  --noconfirm \
  --onefile \
  --name AutoClicker \
  --distpath dist \
  --workpath build/autoclicker \
  --specpath build \
  --hidden-import pynput.keyboard._xorg \
  --hidden-import pynput.mouse._xorg \
  --hidden-import pynput._util.xorg \
  --hidden-import Xlib \
  --hidden-import Xlib.ext.xtest \
  --add-data "$(pwd)/theme.qss:." \
  autoclicker.py
