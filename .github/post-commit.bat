@echo off
REM 每次提交后自动记录到日志
set LOG_FILE=.git/commit_history.log
echo [%date% %time%] Commit: >> "%LOG_FILE%"
git log -1 --format="%%h - %%s" >> "%LOG_FILE%"
echo. >> "%LOG_FILE%"
