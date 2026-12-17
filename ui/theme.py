"""데이터 색 규칙과 차트 도우미. 차트 꾸밈(글꼴·배경·격자)은 DESIGN.md(Evreghen Command Center)를 따른다 (AGENTS.md 7장).

아래 데이터 색의 의미는 디자인이 바뀌어도 그대로 둔다 (밝기만 조정 가능).
"""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio

# ---- 의미가 있는 데이터 색 (AGENTS.md 7장 표)
GOOD = "#0d8a7a"             # 양품·정상 (청록)
BAD = "#DC2626"              # 불량 (빨강)
WARN = "#D97706"             # 주의 (주황)
NEUTRAL = "#78716C"          # 기준선·보조선 (회색 점선)
LEVEL_COLORS = {"정상": GOOD, "주의": WARN, "위험": BAD}
SERIES = ["#0d8a7a", "#c026d3", "#a16207", "#2563eb", "#57534E"]   # 의미 없는 여러 계열


# ---- Plotly 차트 꾸밈 (DESIGN.md: 따뜻한 무채색, 시스템 글꼴, 얇은 격자). 모든 차트에 한 번에 적용한다
FONT = "ui-sans-serif, system-ui, -apple-system, 'Segoe UI', 'Noto Sans KR', 'Malgun Gothic', sans-serif"
TEXT, MUTED, GRID = "#423d38", "#797067", "#edebe9"

pio.templates["evreghen"] = go.layout.Template(layout=go.Layout(
    font=dict(family=FONT, size=13, color=TEXT),
    title=dict(font=dict(family=FONT, size=15, color=TEXT), x=0, xanchor="left"),
    paper_bgcolor="rgba(0,0,0,0)",          # 카드(흰 배경) 위에 그대로 얹힌다
    plot_bgcolor="#ffffff",
    colorway=SERIES,
    xaxis=dict(gridcolor=GRID, linecolor="#e3e0dd", zerolinecolor=GRID, tickfont=dict(color=MUTED),
               title=dict(font=dict(color=MUTED))),
    yaxis=dict(gridcolor=GRID, linecolor="#e3e0dd", zerolinecolor=GRID, tickfont=dict(color=MUTED),
               title=dict(font=dict(color=MUTED))),
    legend=dict(font=dict(color=MUTED)),
    hoverlabel=dict(font=dict(family=FONT), bgcolor="#ffffff", bordercolor="#e3e0dd"),
))
pio.templates.default = "plotly_white+evreghen"


def label_color(actual: int) -> str:
    """실제 정답(불량=1) → 색."""
    return BAD if actual == 1 else GOOD


def style_fig(fig: go.Figure, height: int = 340, title: str | None = None) -> go.Figure:
    """차트 높이·제목만 맞춘다."""
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=50 if title else 20, b=10))
    if title:
        fig.update_layout(title=dict(text=title))
    return fig


def ref_line(fig: go.Figure, y: float | None = None, x: float | None = None, text: str = "") -> go.Figure:
    """기준선(임곗값·관리한계 등). 회색 점선."""
    style = dict(line_dash="dash", line_width=1, line_color=NEUTRAL, annotation_text=text,
                 annotation_font_color=NEUTRAL)
    if y is not None:
        fig.add_hline(y=y, **style)
    if x is not None:
        fig.add_vline(x=x, **style)
    return fig
