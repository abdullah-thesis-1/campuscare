@echo off
call .venv\Scripts\activate.bat
pytest -m smoke --browser chromium
