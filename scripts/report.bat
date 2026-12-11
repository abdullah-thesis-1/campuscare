@echo off
REM Builds the Allure report from allure-results and opens it
copy /Y dashboards\allure\categories.json allure-results\ >nul 2>&1
allure generate allure-results -o allure-report
allure open allure-report
