# AutoClicker for Linux

This is a small desktop version of the clicker. It clicks the selected mouse
button at the pointer's current position until stopped.

## Requirements

- Python 3.10+
- Tkinter
- An X11 desktop session

Global keyboard hooks are provided by `pynput`. They work on X11; Wayland
compositors may block global key capture by design.

## Run

On Debian/Ubuntu, install Tkinter if needed:

```sh
sudo apt install python3-tk
```

Then install the Python dependency and launch:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python autoclicker.py
```

Set the interval in milliseconds, choose left/right/middle click, and set
shortcuts in `modifier+key` form (for example `F6` or `ctrl+alt+c`). The
default toggle shortcut is `F6`; `Esc` always stops clicking immediately.
Custom shortcuts are global while the program is running. Stop clicking before
closing the window.

## Build a standalone Linux executable

The repository includes an x86-64 build at `dist/AutoClicker`. To rebuild it:

```sh
python3 -m venv .build-venv
. .build-venv/bin/activate
python -m pip install -r build-requirements.txt
./build.sh
```

The build needs the same Tkinter/X11 system libraries as the app. The resulting
executable is in `dist/AutoClicker`.
