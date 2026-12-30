# AutoClicker for Windows

The Windows app supports multiple independent profiles. Each profile can click
the current mouse position or repeatedly press a keyboard key, with its own
binding, interval, and hold/toggle mode.

Inputs are sent only while the foreground window title contains "Minecraft".
This keeps a profile from typing or clicking in unrelated applications. `F12`
is a global stop key while the app is running.

## Run

Install Python 3.10 or later, then from this directory run:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
py autoclicker.py
```

The initial profiles demonstrate `R` for left-click and `T` for pressing `E`.
Intervals are milliseconds and are limited to 50–600000 ms. Global keyboard
hooks use the normal Windows desktop input APIs; the app does not bypass
Minecraft protections or send input while another window is foreground.
