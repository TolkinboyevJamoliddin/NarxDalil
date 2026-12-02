@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul && (py -3 -V >nul 2>nul && goto pyready)
if exist "%LOCALAPPDATA%\Python\bin\python.exe" (
  "%LOCALAPPDATA%\Python\bin\python.exe" -V >nul 2>nul && goto pythonmanager
)
where python >nul 2>nul && (python -V >nul 2>nul && goto pythonready)
for /d %%D in ("%ProgramFiles%\WindowsApps\OpenAI.CodexPrimaryRuntime.*") do if exist "%%D\dependencies\python\python.exe" (
  "%%D\dependencies\python\python.exe" app.py --open
  goto done
)
echo Python 3.9+ kerak. Python o'rnatilgach shu faylni yana oching.
goto done
:pyready
py -3 app.py --open
goto done
:pythonready
python app.py --open
goto done
:pythonmanager
"%LOCALAPPDATA%\Python\bin\python.exe" app.py --open
:done
pause
