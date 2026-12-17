"""데이터·모델·지표 계층. 페이지는 여기서 get_bundle()만 불러 쓰면 된다.

    from core import get_bundle
    b = get_bundle()
    b.proba("RF", "test")      # 불량 확률
    b.evaluate("RF", 0.4)      # test 성능

전체 기능 목록: docs/core-api.md
"""
from .bundle import Bundle, BundleError, Check, ModelInfo, list_examples  # noqa: F401
from .monitor import LEVELS, AlertRules, alert_table, control_limits, default_rules, out_of_control, replay  # noqa: F401


def get_bundle() -> Bundle:
    """결과물 묶음을 한 번만 불러온다 (Streamlit 캐시)."""
    import streamlit as st

    @st.cache_resource(show_spinner="결과물을 불러오는 중…")
    def _cached() -> Bundle:
        return Bundle.load()

    return _cached()
