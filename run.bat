@echo off
chcp 65001 > nul
rem 더블클릭으로 대시보드 실행 (Windows). 처음 한 번은 설치 때문에 몇 분 걸립니다.
rem 설치 도구 uv를 이 폴더 안(.tools)에 받아 Python 3.12와 실행 환경(.venv)을 만든다 (관리자 권한 불필요).
rem uv를 받지 못하면 예전 방식(python.org 설치 파일 + pip)으로 설치한다.
rem 강사용: run.bat --setup-only 는 설치만 하고 대시보드를 켜지 않는다 (설치 시간 측정용).
cd /d "%~dp0"

set "UVVER=0.13.7"
set "UVDIR=%~dp0.tools"
set "UV=%~dp0.tools\uv.exe"
set "PYVER=3.12.10"
set "PYHOME=%LOCALAPPDATA%\Programs\Python\Python312"
set "CHECK=import sys; assert sys.version_info[:2] == (3, 12)"
set "PYEXE="

rem 이미 만든 실행 환경이 3.12면 그대로 쓴다. 다른 버전으로 만들어졌으면 지우고 다시 만든다
if not exist ".venv\Scripts\python.exe" goto :get_uv
".venv\Scripts\python.exe" -c "%CHECK%" > nul 2>&1 && goto :install_packages
echo 실행 환경을 Python 3.12로 다시 만듭니다...
rmdir /s /q ".venv"

:get_uv
if exist "%UV%" goto :uv_venv
echo 처음 실행: 설치 도구(uv)를 받는 중... 이 창을 닫지 마세요.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$env:UV_UNMANAGED_INSTALL='%UVDIR%'; irm https://astral.sh/uv/%UVVER%/install.ps1 | iex" > nul 2>&1
if not exist "%UV%" (
  echo uv를 받지 못해 예전 방식으로 설치합니다.
  goto :find_python
)

:uv_venv
echo 처음 실행: Python 3.12와 실행 환경을 만드는 중... 몇 분 걸릴 수 있어요.
"%UV%" venv .venv --python 3.12 --seed --quiet || goto :find_python
goto :install_packages

rem ---------------- 예전 방식 (uv를 쓸 수 없을 때만)
:find_python
rem 찾는 순서: 사용자 설치 위치 → 모든 사용자 설치 위치 → py 런처 → PATH의 python
rem (PATH의 python은 Microsoft Store로 연결되는 가짜일 수 있어 실제로 실행해 버전을 확인한다)
if exist "%PYHOME%\python.exe" set "PYEXE=%PYHOME%\python.exe"
if not defined PYEXE if exist "%ProgramFiles%\Python312\python.exe" set "PYEXE=%ProgramFiles%\Python312\python.exe"
if not defined PYEXE (
  py -3.12 -c "%CHECK%" > nul 2>&1 && for /f "delims=" %%i in ('py -3.12 -c "import sys; print(sys.executable)"') do set "PYEXE=%%i"
)
if not defined PYEXE (
  python -c "%CHECK%" > nul 2>&1 && for /f "delims=" %%i in ('python -c "import sys; print(sys.executable)"') do set "PYEXE=%%i"
)
if defined PYEXE goto :make_venv

echo Python 3.12가 없어 자동으로 설치합니다. 인터넷 연결이 필요하고 몇 분 걸립니다...
set "INSTALLER=%TEMP%\python-%PYVER%-amd64.exe"
set "URL=https://www.python.org/ftp/python/%PYVER%/python-%PYVER%-amd64.exe"
curl -L --fail -s -S -o "%INSTALLER%" "%URL%" || powershell -NoProfile -Command "Invoke-WebRequest -Uri '%URL%' -OutFile '%INSTALLER%'" || goto :python_fail
rem 화면 없이 설치, PATH 등록, 관리자 권한이 필요한 항목(모든 사용자용 런처)은 뺀다
"%INSTALLER%" /quiet InstallAllUsers=0 PrependPath=1 Include_launcher=0 Include_test=0 Shortcuts=0 || goto :python_fail
del "%INSTALLER%" > nul 2>&1
rem 방금 등록한 PATH는 이 창에 반영되지 않으므로 설치 위치를 직접 쓴다
if not exist "%PYHOME%\python.exe" goto :python_fail
set "PYEXE=%PYHOME%\python.exe"
echo Python %PYVER% 설치 완료.

:make_venv
echo 처음 실행: 실행 환경을 만드는 중...
"%PYEXE%" -m venv .venv || goto :fail

:install_packages
rem requirements.txt가 바뀌었을 때만 설치 (uv가 있으면 uv로, 없으면 pip으로)
fc /b requirements.txt ".venv\installed.txt" > nul 2>&1
if not errorlevel 1 goto :run
echo 필요한 프로그램을 설치하는 중... 이 창을 닫지 마세요.
rem 예전에 받은 xgboost(GPU 포함)가 있으면 지운다. Windows는 xgboost-cpu를 쓰는데 같은 파일을 덮어써 꼬인다
".venv\Scripts\python.exe" -m pip show xgboost > nul 2>&1 && ".venv\Scripts\python.exe" -m pip uninstall -y -q xgboost > nul 2>&1
if exist "%UV%" (
  "%UV%" pip install --quiet --python ".venv\Scripts\python.exe" -r requirements.txt || goto :fail
) else (
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || goto :fail
)
copy /y requirements.txt ".venv\installed.txt" > nul

:run
if /i "%~1"=="--setup-only" exit /b 0
echo 대시보드를 여는 중... 이 창을 닫으면 대시보드도 꺼집니다.
".venv\Scripts\python.exe" -m streamlit run app.py
pause
exit /b 0

:python_fail
echo [오류] Python 3.12를 자동으로 설치하지 못했습니다.
echo        https://www.python.org/downloads/release/python-31210/ 에서 "Windows installer (64-bit)"를 받아 설치한 뒤 다시 실행하세요.
echo        설치 화면에서 "Add python.exe to PATH"를 꼭 체크하세요.
pause
exit /b 1

:fail
echo [오류] 설치에 실패했습니다. 위 메시지를 Codex에 그대로 보여 주세요.
pause
exit /b 1
