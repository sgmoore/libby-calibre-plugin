@echo off
Call lint.cmd

IF ERRORLEVEL 1 (
    echo Errors or Warnings occurred running ruff/mypy :  %ERRORLEVEL%
    echo Press Ctrl-C to abort or
    pause
)

call runtests.cmd

IF ERRORLEVEL 1 (
    echo Error occurred running tests :  %ERRORLEVEL%
    exit /b %ERRORLEVEL%
)

call gitleaks_files.cmd
echo %errorlevel%
call gitleaks_repo.cmd
echo %errorlevel%
calibre-debug -g
call gitleaks_files.cmd
echo %errorlevel%

