@echo off
call .venv\Scripts\activate.bat
cd src
python manage.py seed_demo %*
