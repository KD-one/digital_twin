@echo off
set "Config=config.ini"

for /f "delims=" %%a in ('type "%Config%"^
|findstr "python_capture script_capture python_feedback script_feedback python_server script_server python_high_server script_high_server python_gui script_gui"') do set "%%a" 

@REM start %python_capture% "%script_capture%"
@REM start %python_feedback% "%script_feedback%"

start /B %python_high_server% "%script_high_server%"
start /B %python_server% "%script_server%"

@REM cd E:\Desktop\Academic\Code\Work\Redis\
@REM redis-server.exe redis.windows.conf
