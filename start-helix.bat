@echo off
setlocal
cd /d "%~dp0"

rem AUD-20 (SEC-10): resolve a verified Python >= 3.9 interpreter instead
rem of trusting bare PATH "python" blindly. Prefer the py launcher (not
rem the WindowsApps PATH stub), fall back to PATH python, and verify the
rem version of whichever candidate is chosen before trusting it with the
rem database restore and the server launch.
set "PY_CMD="
where py >nul 2>&1
if not errorlevel 1 (
  py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
  if not errorlevel 1 set "PY_CMD=py -3"
)
if not defined PY_CMD (
  where python >nul 2>&1
  if not errorlevel 1 (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
    if not errorlevel 1 set "PY_CMD=python"
  )
)
if not defined PY_CMD (
  echo Python 3.9 or newer was not found. Install Python 3.9 or newer - the py launcher or python on PATH - and try again.
  pause
  exit /b 1
)

if not exist "data\snpedia.sqlite" (
  if not exist "data\snpedia.sqlite.gz" (
    echo The SNPedia database is missing. Restore data\snpedia.sqlite first.
    pause
    exit /b 1
  )
  echo Restoring the local SNPedia database from data\snpedia.sqlite.gz...
  if exist "data\snpedia.sqlite.tmp" del /f /q "data\snpedia.sqlite.tmp"
  %PY_CMD% -c "import gzip,shutil; shutil.copyfileobj(gzip.open('data/snpedia.sqlite.gz','rb'), open('data/snpedia.sqlite.tmp','wb'))"
  if errorlevel 1 goto restore_failed
  %PY_CMD% -c "import sqlite3,sys; conn=sqlite3.connect('file:data/snpedia.sqlite.tmp?mode=ro', uri=True); rows=conn.execute('PRAGMA integrity_check').fetchall(); pages=conn.execute('SELECT COUNT(*) FROM pages').fetchone()[0] if rows and rows[0][0]=='ok' else 0; conn.close(); raise SystemExit(0 if rows and rows[0][0]=='ok' and pages > 0 else 1)"
  if errorlevel 1 goto restore_failed
  move /y "data\snpedia.sqlite.tmp" "data\snpedia.sqlite" >nul
  if errorlevel 1 goto restore_failed
)
goto launch

:restore_failed
echo Could not restore the SNPedia database from data\snpedia.sqlite.gz.
echo The incomplete file was not installed. Restore data\snpedia.sqlite and try again.
if exist "data\snpedia.sqlite.tmp" del /f /q "data\snpedia.sqlite.tmp"
pause
exit /b 1

:launch
start "Helix local analysis" %PY_CMD% -u server.py
for /l %%i in (1,1,20) do (
  powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 http://127.0.0.1:4173/api/health; $j = $r.Content | ConvertFrom-Json; if ($r.StatusCode -eq 200 -and $j.local -eq $true) { exit 0 } } catch { }; exit 1" >nul 2>&1
  if not errorlevel 1 goto ready
  timeout /t 1 /nobreak >nul
)

echo Helix did not start. Check that port 4173 is free and run "%PY_CMD% -u server.py" in this folder for details.
pause
exit /b 1

:ready
start "" http://127.0.0.1:4173
