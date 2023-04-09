@echo off

echo This script will install all dependencies

call python3 -m pip install -r requirements.txt --upgrade

:end
pause
