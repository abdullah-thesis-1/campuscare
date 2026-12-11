@echo off
REM Starts PostgreSQL, Redis and Mailpit in Docker
docker compose up -d db redis mail
echo Mailpit inbox: http://localhost:8025
