@echo off
call .venv\Scripts\activate.bat
pytest -m e2e --browser chromium --browser firefox --browser webkit --tracing retain-on-failure --video retain-on-failure --screenshot only-on-failure
