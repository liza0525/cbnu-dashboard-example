#!/bin/bash
# 더블클릭으로 대시보드 실행 (Mac). 처음 한 번은 설치 때문에 몇 분 걸립니다.
# 설치 도구 uv를 이 폴더 안(.tools)에 받아 Python 3.12와 실행 환경(.venv)을 만든다 (Mac 비밀번호 불필요).
# uv를 받지 못하면 예전 방식(python.org 설치 파일 + pip)으로 설치한다. 이때는 Mac 로그인 비밀번호를 묻는다.
# 강사용: ./run.command --setup-only 는 설치만 하고 대시보드를 켜지 않는다 (설치 시간 측정용).
cd "$(dirname "$0")" || exit 1

UVVER="0.13.7"
UVDIR="$PWD/.tools"
UV="$UVDIR/uv"
PYVER="3.12.10"
FRAMEWORK_PY="/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12"

is_py312() {
  "$1" -c "import sys; assert sys.version_info[:2] == (3, 12)" > /dev/null 2>&1
}

pause_exit() {
  read -r -p "엔터를 누르면 창이 닫힙니다."
  exit 1
}

# 예전 방식: python.org 설치 파일로 Python 3.12를 설치하고 venv를 만든다 (uv를 쓸 수 없을 때만)
old_python_venv() {
  # 찾는 순서: python.org 설치 위치 → PATH의 python3.12 (Homebrew 등)
  # 그냥 python3는 부르지 않는다: 개발자 도구가 없는 Mac에서는 설치 창이 뜬다
  PY=""
  if is_py312 "$FRAMEWORK_PY"; then
    PY="$FRAMEWORK_PY"
  elif command -v python3.12 > /dev/null 2>&1 && is_py312 python3.12; then
    PY="python3.12"
  fi

  if [ -z "$PY" ]; then
    echo "Python 3.12가 없어 자동으로 설치합니다. 인터넷 연결이 필요하고 몇 분 걸립니다..."
    PKG="${TMPDIR:-/tmp}/python-$PYVER-macos11.pkg"
    curl -L --fail -s -S -o "$PKG" "https://www.python.org/ftp/python/$PYVER/python-$PYVER-macos11.pkg" || {
      echo "[오류] Python 설치 파일을 받지 못했습니다. 인터넷 연결을 확인하고 다시 실행하세요."; pause_exit; }
    echo ""
    echo "Mac 로그인 비밀번호를 입력하고 엔터를 누르세요. (입력해도 화면에는 보이지 않습니다)"
    sudo installer -pkg "$PKG" -target / || {
      echo "[오류] Python을 설치하지 못했습니다."
      echo "       https://www.python.org/downloads/release/python-31210/ 에서 \"macOS 64-bit universal2 installer\"를 받아 설치한 뒤 다시 실행하세요."
      pause_exit; }
    rm -f "$PKG"
    is_py312 "$FRAMEWORK_PY" || { echo "[오류] 설치 뒤에도 Python 3.12를 찾지 못했습니다."; pause_exit; }
    PY="$FRAMEWORK_PY"
    echo "Python $PYVER 설치 완료."
  fi

  echo "처음 실행: 실행 환경을 만드는 중..."
  "$PY" -m venv .venv || { echo "[오류] 실행 환경을 만들지 못했습니다."; pause_exit; }
}

# 이미 만든 실행 환경이 3.12가 아니면 지우고 다시 만든다
if [ -x ".venv/bin/python" ] && ! is_py312 ".venv/bin/python"; then
  echo "실행 환경을 Python 3.12로 다시 만듭니다..."
  rm -rf .venv
fi

if [ ! -x ".venv/bin/python" ]; then
  if [ ! -x "$UV" ]; then
    echo "처음 실행: 설치 도구(uv)를 받는 중... 이 창을 닫지 마세요."
    curl -LsSf "https://astral.sh/uv/$UVVER/install.sh" | env UV_UNMANAGED_INSTALL="$UVDIR" sh > /dev/null 2>&1
  fi
  if [ -x "$UV" ]; then
    echo "처음 실행: Python 3.12와 실행 환경을 만드는 중... 몇 분 걸릴 수 있어요."
    "$UV" venv .venv --python 3.12 --seed --quiet || old_python_venv
  else
    echo "uv를 받지 못해 예전 방식으로 설치합니다."
    old_python_venv
  fi
fi

# requirements.txt가 바뀌었을 때만 설치 (uv가 있으면 uv로, 없으면 pip으로)
if ! cmp -s requirements.txt .venv/installed.txt; then
  echo "필요한 프로그램을 설치하는 중... 이 창을 닫지 마세요."
  if [ -x "$UV" ]; then
    "$UV" pip install --quiet --python .venv/bin/python -r requirements.txt
  else
    .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt
  fi || { echo "[오류] 설치에 실패했습니다. 위 메시지를 Codex에 그대로 보여 주세요."; pause_exit; }
  cp requirements.txt .venv/installed.txt
fi

[ "$1" = "--setup-only" ] && exit 0
echo "대시보드를 여는 중... 이 창을 닫으면 대시보드도 꺼집니다."
.venv/bin/python -m streamlit run app.py
