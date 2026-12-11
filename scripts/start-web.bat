@echo off
call .venv\Scripts\activate.bat
cd src
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
