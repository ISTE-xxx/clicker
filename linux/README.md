# AutoClicker for Linux

The compact desktop app supports multiple profiles. Each profile can repeat a
mouse click or keyboard key on its own binding, interval, and hold/toggle mode.
It starts with `R` for left-click and `T` for pressing `E`.

## Requirements

- Python 3.10+
- Tkinter
- An X11 desktop session

Global keyboard hooks are provided by `pynput`. They work on X11; Wayland
compositors may block global key capture by design. Actions run only while the
active window title contains "Minecraft". `Esc` and `F12` stop all profiles.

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
python multiclicker.py
```

Use Add/Edit to configure the trigger, action, interval, and activation mode.
Intervals are limited to 50–600000 ms. Close the app or press Stop to disable
all profiles.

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
