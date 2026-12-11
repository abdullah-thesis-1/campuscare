@echo off
call .venv\Scripts\activate.bat
pytest --browser chromium --cov=src --cov-report=html
