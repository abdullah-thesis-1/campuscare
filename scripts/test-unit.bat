@echo off
call .venv\Scripts\activate.bat
pytest -m "not e2e" -n auto --cov=src --cov-report=html --cov-report=term
