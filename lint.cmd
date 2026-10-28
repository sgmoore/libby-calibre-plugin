@echo off

rem example of batch file to run ruff and mypy for both python 3.8 and 3.13

set "ORIGINAL_PATH=%PATH%"
pushd %CD%

rem cd calibre-plugin

rem Neither ruff nor mypy distinguish "warning" from "error" severity in their exit codes in this project's config 
rem (verified: mypy's own --warn-* checks still report as "error:", and ruff has no severity concept at all) - so 
rem a nonzero exit here always means a real error, never a mere warning. We run every check regardless (so a single 
rem lint.cmd run shows all the problems at once) and track failures in LINT_FAILED, returning it as the exit code so
rem callers like doall.cmd can stop on real errors.

set "LINT_FAILED=0"

echo Checking ruff for python 3.8
set path=%localappdata%\Programs\Python\Python38;%localappdata%\Programs\Python\Python38\Scripts\
ruff version
ruff check calibre-plugin tests %*
if errorlevel 1 echo "Failed"

if errorlevel 1 set "LINT_FAILED=1"
echo Checking mypy for python 3.8
mypy -V
mypy --package calibre-plugin
if errorlevel 1 echo "Failed"
if errorlevel 1 set "LINT_FAILED=1"
mypy --package tests
if errorlevel 1 echo "Failed"
if errorlevel 1 set "LINT_FAILED=1"
echo.

set path=C:\Python313;C:\Python313\scripts;%AppData%\Python\Python313\Scripts\
echo Checking ruff for python 3.11/3.13
ruff version
ruff check calibre-plugin tests %*
if errorlevel 1 echo "Failed"
if errorlevel 1 set "LINT_FAILED=1"
echo Checking mypy for python 3.11/3.13
mypy -V
mypy --config-file .mypy311.ini --package calibre-plugin
if errorlevel 1 echo "Failed"
if errorlevel 1 set "LINT_FAILED=1"
mypy --config-file .mypy311.ini --package tests
if errorlevel 1 echo "Failed"
if errorlevel 1 set "LINT_FAILED=1"
popd
set "PATH=%ORIGINAL_PATH%"

exit /b %LINT_FAILED%
