@echo off

rem example of batch file to run ruff and mypy for both python 3.8 and 3.13  

set "ORIGINAL_PATH=%PATH%"
pushd %CD%

rem cd calibre-plugin

echo Checking ruff for python 3.8
set path=%localappdata%\Programs\Python\Python38;%localappdata%\Programs\Python\Python38\Scripts\
ruff version
ruff check calibre-plugin tests %*
echo Checking mypy for python 3.8
mypy -V
mypy --package calibre-plugin
mypy --package tests
echo.

set path=C:\Python313;C:\Python313\scripts;%AppData%\Python\Python313\Scripts\
echo Checking ruff for python 3.11/3.13
ruff version
ruff check calibre-plugin tests %*
echo Checking mypy for python 3.11/3.13
mypy -V
mypy --config-file .mypy311.ini --package calibre-plugin 
mypy --config-file .mypy311.ini --package tests
popd
set "PATH=%ORIGINAL_PATH%"

