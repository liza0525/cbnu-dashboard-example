"""대시보드 진입점. 실행: streamlit run app.py

pages/ 폴더의 .py 파일이 이름 순서대로 메뉴가 된다.
메뉴에 보일 이름은 각 페이지 파일 첫 줄의 `# 페이지 이름: ○○` 로 정한다.
"""
import re
from pathlib import Path

import streamlit as st

import ui
from core import BundleError, get_bundle

ROOT = Path(__file__).parent
TITLE_RE = re.compile(r"#\s*페이지 이름\s*:\s*(.+)")

st.set_page_config(page_title="설비 고장 조기 경보 대시보드", page_icon="🏭", layout="wide")
ui.load_css()


def page_title(path: Path) -> str | None:
    for line in path.read_text(encoding="utf-8").splitlines()[:5]:
        m = TITLE_RE.match(line.strip())
        if m:
            return m.group(1).strip()
    return None


# 결과물을 먼저 확인: 못 쓰면 이유를 보여 주고 멈춘다
try:
    get_bundle()
except BundleError as e:
    st.error(f"결과물을 불러오지 못했습니다. {e}")
    st.stop()

pages = []
for path in sorted((ROOT / "pages").glob("*.py")):
    title = page_title(path)
    pages.append(st.Page(path, title=title) if title else st.Page(path))

st.navigation(pages, position="top").run()
