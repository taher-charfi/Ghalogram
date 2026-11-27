@echo off
chcp 65001 >nul
title Serveur Ghalogram
cd /d "D:\IEEE FILE\TSYP 14\AOTN\Ghalograme_phase3\software\backend"
set PY="D:\IEEE FILE\TSYP 14\AOTN\phase 3\application mobile\Ghalogram-main\Ghalogram-main\software\backend\.venv\Scripts\python.exe"
%PY% make_https_cert.py
echo.
echo  ===== Serveur Ghalogram =====
echo.
echo  Application (Reglages - Serveur) :
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do (
  for /f "tokens=* delims= " %%b in ("%%a") do if not "%%b"=="192.168.56.1" echo     http://%%b:8000
)
echo.
echo  Site web dans le navigateur du telephone (necessaire pour "Me localiser") :
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do (
  for /f "tokens=* delims= " %%b in ("%%a") do if not "%%b"=="192.168.56.1" echo     https://%%b:8443
)
echo     (avertissement la premiere fois : "Parametres avances" puis "Continuer")
echo.
echo  Laissez cette fenetre ouverte pendant la visite. Pour arreter : fermez-la ou Ctrl+C.
echo.
start "Serveur Ghalogram HTTPS (8443)" /min %PY% -m uvicorn app.main:app --host 0.0.0.0 --port 8443 --ssl-keyfile .keys\https-key.pem --ssl-certfile .keys\https-cert.pem
%PY% -m uvicorn app.main:app --host 0.0.0.0 --port 8000
pause
