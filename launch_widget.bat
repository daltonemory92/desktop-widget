@echo off
REM Desktop Widget Launcher
REM Double-click this file OR add it to Windows Startup to run on boot

set "SCRIPT_DIR=%~dp0"
start "" pythonw "%SCRIPT_DIR%widget.py"
