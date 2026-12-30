@echo off
rem Local Avito monitor that pushes new listings straight to Amvera.
rem One-time setup: close Chrome, then run:  .venv\Scripts\python.exe monitor.py --copy-profile-only
cd /d "%~dp0"
".venv\Scripts\python.exe" monitor.py --server https://flipscope-vaakuum.msk1.amvera.tech --batch-size 3 --interval 60
