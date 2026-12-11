@echo off
call .venv\Scripts\activate.bat
cd src
celery -A campuscare beat -l info
