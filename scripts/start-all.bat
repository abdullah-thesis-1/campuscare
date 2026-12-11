@echo off
call scripts\start-infra.bat
start "CampusCare web" cmd /k scripts\start-web.bat
start "CampusCare worker" cmd /k scripts\start-worker.bat
start "CampusCare beat" cmd /k scripts\start-beat.bat
echo App: http://localhost:8000   Mail: http://localhost:8025   API docs: http://localhost:8000/api/docs/
