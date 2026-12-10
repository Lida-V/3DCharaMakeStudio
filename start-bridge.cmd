@echo off
rem 3D Chara Make Studio - open the app with the agent bridge (this PC only)
python "%~dp0bridge\chara_bridge.py" serve --open %*
pause
