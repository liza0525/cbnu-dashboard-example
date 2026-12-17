"""공통 모양: 데이터 색 규칙, 차트 도우미, 화면 조각. 차트 종류는 페이지가 정한다."""
from . import theme  # noqa: F401  (내 DESIGN.md를 적용하면 여기에 Plotly 꾸밈이 들어간다)
from .components import filter_bar, level_badge, level_color, load_css, metric_row, page_header, pct  # noqa: F401
from .theme import BAD, GOOD, LEVEL_COLORS, NEUTRAL, SERIES, WARN, ref_line, style_fig  # noqa: F401
from . import blocks  # noqa: E402,F401  (골라 쓰는 화면 블록: ui.blocks.proba_hist 등)
