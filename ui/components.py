"""여러 페이지에서 같이 쓰는 화면 조각."""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from .theme import LEVEL_COLORS

ROOT = Path(__file__).resolve().parent.parent


def load_css() -> None:
    """styles.css 적용. app.py에서 한 번 부른다. 파일이 비었거나 없으면 아무것도 하지 않는다."""
    path = ROOT / "styles.css"
    css = path.read_text(encoding="utf-8") if path.exists() else ""
    if css.strip():
        st.html(f"<style>{css}</style>")


def page_header(title: str, subtitle: str = "", overline: str = "", chips: list[str] | None = None) -> None:
    """페이지 맨 위 제목 영역 (Streamlit 기본 요소만 사용 — 모양은 테마·styles.css가 정한다)."""
    with st.container(key="page-header"):
        if overline:
            st.caption(overline)
        st.title(title)
        if subtitle:
            st.markdown(subtitle)
        if chips:
            st.markdown(" ".join(f":gray-badge[{c.replace(']', ')')}]" for c in chips))


def metric_row(items: dict[str, str | int | float], help: dict[str, str] | None = None) -> None:
    """지표 카드 한 줄. items = {"제목": 값}."""
    cols = st.columns(len(items))
    for col, (label, value) in zip(cols, items.items()):
        col.metric(label, value, help=(help or {}).get(label))


def filter_bar():
    """화면 위쪽 필터 줄 (사이드바 대신). with ui.filter_bar(): 안에 선택 상자 등을 넣는다."""
    return st.container(key="filter-bar", horizontal=True, vertical_alignment="bottom")


def level_badge(level: str) -> str:
    """정상/주의/위험 → 색 배지 (st.markdown에 넣는 문자열)."""
    color = {"정상": "green", "주의": "orange", "위험": "red"}.get(level, "gray")
    return f":{color}-badge[{level}]"


def level_color(level: str) -> str:
    return LEVEL_COLORS.get(level, "#78716C")


def pct(x: float | None, digits: int = 1) -> str:
    """0.1234 → "12.3%" (없으면 "–")."""
    return "–" if x is None else f"{x * 100:.{digits}f}%"
