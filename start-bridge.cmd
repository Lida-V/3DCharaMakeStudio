@echo off
rem 3D Chara Make Studio - open the app with the agent bridge (this PC only)
cd /d "%~dp0"
python "bridge\chara_bridge.py" serve --open
pause
