@echo off
rem Upload data\avito_live.json to Amvera if it changed since the last upload.
cd /d "%~dp0"
".venv\Scripts\python.exe" sync_amvera.py --if-changed --quiet-if-same
