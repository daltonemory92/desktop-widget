# desktop-widget

A two-column desktop widget for Windows 11 that keeps my calendar, task list and notes on my desktop, blended into my wallpaper. Built in Python using only the standard library (`tkinter`), with no extra installs.

![Screenshot of the desktop widget](screenshot.png)

## Why I built it
I wanted my schedule and to-dos visible at a glance without opening an app, and nothing I found looked the way I wanted. So I built my own and refined it over many versions until it fit my desktop.

## Features
- **Calendar with Month, Week and Day views.** The Day view has hourly time slots (6 AM to 9 PM) for school and work schedules.
- **Color-coded events** by category: Appointment, Work, School, Personal, Urgent and General.
- **Flexible time entry.** Type times like `9`, `9:30`, or `2:15 PM` and the widget understands them.
- **Task list** to add, check off, delete and clear finished tasks.
- **Notes panel** that saves automatically a moment after you stop typing.
- **Saves everything locally** to a `data.json` file next to the script.
- **Draggable**, with a slightly translucent frame so the wallpaper shows through.

## How it works
- The interface is built with `tkinter`, Python's built-in GUI library.
- To make the widget sit on the desktop behind other windows (instead of floating on top), it uses Python's `ctypes` to call the Windows API and attach itself to the desktop's background layer (the "WorkerW" window).
- A timer checks once a minute whether the date has changed, so "today" stays highlighted correctly overnight.

## Running it
1. Install [Python for Windows](https://www.python.org/downloads/) (native Windows Python, not WSL, because the widget needs a real Windows display). Check "Add Python to PATH" during install.
2. Download `widget.py` and `launch_widget.bat` into the same folder.
3. Double-click `launch_widget.bat`. It runs with `pythonw`, so no console window opens.

**Start it automatically at login:** press `Win + R`, type `shell:startup`, and put a shortcut to `launch_widget.bat` in the folder that opens.

## Customizing
Colors and size are set near the top of `widget.py` (`BG`, `ACCENT`, `WIDGET_W`, `WIDGET_H`, and `ALPHA` for translucency).

## Built with
Python, `tkinter`, `ctypes` (Windows API), `json`
