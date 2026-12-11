@echo off
REM Celery on Windows needs --pool=solo
call .venv\Scripts\activate.bat
cd src
celery -A campuscare worker --pool=solo -l info
