# AutoClicker for Linux

The PyQt6 app has editable, persistent profiles for mouse clicks and repeated
key presses. It starts with `R` for left-click and `T` for `E`; profiles can
use hold or toggle mode and intervals from 1 to 600000 ms. `Esc` and `F12`
stop all profiles.

The animated dark-red menu uses Qt stylesheets and an original radial emblem.
Input is sent only while Minecraft is the active window. X11 supports global
bindings. The interface launches on Wayland too, but its compositor blocks
global input injection; the app does not bypass that restriction.

## Run from source

For an X11 session on Debian/Ubuntu, install the Qt platform libraries:

```sh
sudo apt install libxcb-cursor0 libxcb-xkb1 libxcb-icccm4 libxcb-keysyms1 \
  libxcb-image0 libxcb-render-util0 libxkbcommon-x11-0
```

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python autoclicker.py
```

## Build

The repository includes an x86-64 executable at `dist/AutoClicker`.

```sh
python3 -m venv .build-venv
. .build-venv/bin/activate
python -m pip install -r build-requirements.txt
./build.sh
```
