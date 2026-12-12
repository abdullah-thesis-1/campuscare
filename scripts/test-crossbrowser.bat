@echo off
REM Cross-browser run (constitution Art. 13, compatibility): the browser tests on Chromium, Firefox and WebKit.
call .venv\Scripts\activate.bat
pytest -m "e2e and not accessibility" --browser chromium --browser firefox --browser webkit --junitxml=reports\crossbrowser.xml %*
