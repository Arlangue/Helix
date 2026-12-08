@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
  echo Python was not found on PATH. Install Python 3.9 or newer and try again.
  pause
  exit /b 1
)

if not exist "data\snpedia.sqlite" (
  if exist "data\snpedia.sqlite.gz" (
    echo Restoring the local SNPedia database from data\snpedia.sqlite.gz...
    python -c "import gzip,shutil; shutil.copyfileobj(gzip.open('data/snpedia.sqlite.gz','rb'), open('data/snpedia.sqlite','wb'))"
    if errorlevel 1 (
      echo Could not restore the SNPedia database.
      pause
      exit /b 1
    )
  ) else (
    echo The SNPedia database is missing. Restore data\snpedia.sqlite first.
    pause
    exit /b 1
  )
)

start "Helix local analysis" python -u server.py
for /l %%i in (1,1,20) do (
  powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 http://127.0.0.1:4173/api/health; if ($r.StatusCode -eq 200) { exit 0 } } catch { }; exit 1" >nul 2>&1
  if not errorlevel 1 goto ready
  timeout /t 1 /nobreak >nul
)

echo Helix did not start. Check that port 4173 is free and run "python server.py" in this folder for details.
pause
exit /b 1

:ready
start "" http://127.0.0.1:4173
