"""골라 쓰는 화면 블록. 페이지에서 필요한 것만 불러 조립한다.

    import ui
    from core import get_bundle
    b = get_bundle()
    thr = ui.blocks.threshold_panel(b)          # 임곗값 슬라이더 + 성능 + 혼동행렬
    ui.blocks.proba_hist(b, threshold=thr)      # 불량 확률 분포

- 데이터·지표는 core 함수로만 계산한다. 성능은 test 행으로만 계산한다.
- 시간 컬럼이나 이상 탐지 모델이 없는 데이터에서도 깨지지 않는다(없으면 순서 번호를 쓰거나 안내만 보여 준다).
- 같은 블록을 한 페이지에 두 번 쓰면 key를 서로 다르게 준다.
목록과 설명: docs/core-api.md 'ui 화면 블록'
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import alert_table, control_limits, default_rules

from .components import metric_row, pct
from .theme import BAD, GOOD, LEVEL_COLORS, NEUTRAL, SERIES, ref_line, style_fig


# ------------------------------------------------------------------ 공통
def _x_axis(b, ids: list[str]) -> tuple[pd.Series | list[int], str]:
    """가로축: 시간 컬럼이 있으면 시간, 없으면 들어온 순서 번호."""
    if b.time_column:
        return b.rows("test").loc[ids, b.time_column], b.label(b.time_column)
    return list(range(1, len(ids) + 1)), "순서 (시간 정보 없음)"


def _model_name(b, model: str | None) -> str:
    return b.model(model).name


def _with_legend(fig: go.Figure, height: int = 360, title: str | None = None) -> go.Figure:
    """범례가 있는 차트: 제목은 맨 위, 범례는 그 아래(그림 바로 위)에 두어 겹치지 않게 한다."""
    style_fig(fig, height=height, title=title)
    fig.update_layout(margin=dict(t=88), title=dict(y=0.98, yanchor="top"),
                      legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0))
    return fig


# ------------------------------------------------------------------ 1. 불량 확률 분포
def proba_hist(b, model: str | None = None, threshold: float | None = None, key: str = "proba_hist") -> None:
    """test 행의 불량 예측 확률(모델) 분포를 실제 양품·불량으로 나눠 겹쳐 그린다. 임곗값을 점선으로 표시."""
    name = _model_name(b, model)
    threshold = b.threshold if threshold is None else threshold
    proba, actual = b.proba(name, "test"), b.actual("test")
    fig = go.Figure()
    for value, color in ((0, GOOD), (1, BAD)):
        fig.add_histogram(x=proba[actual == value], name=f"실제 {b.label_names[value]}", marker_color=color,
                          opacity=0.7, xbins=dict(start=0, end=1, size=0.02))
    fig.update_layout(barmode="overlay", xaxis_title="불량 예측 확률(모델)", yaxis_title="건수")
    ref_line(fig, x=threshold, text=f"임곗값 {threshold:.2f}")
    st.plotly_chart(_with_legend(fig, title=f"불량 예측 확률 분포 — {name}, test 데이터"), key=key)


# ------------------------------------------------------------------ 2. 임곗값 슬라이더 + 혼동행렬
def threshold_panel(b, model: str | None = None, key: str = "threshold") -> float:
    """임곗값을 바꿔 보며 test 성능과 혼동행렬을 본다. 고른 임곗값을 돌려준다."""
    name = _model_name(b, model)
    thr = st.slider("임곗값", 0.01, 0.99, float(round(b.threshold, 2)), 0.01, key=f"{key}_slider",
                    help=f"이 값 이상이면 '{b.label_names[1]}'으로 판정합니다. 시작값은 4일차에 정한 {b.threshold:.2f}")
    s = b.evaluate(name, thr)
    metric_row({"정밀도": f"{s['precision']:.3f}", "재현율": f"{s['recall']:.3f}", "F1": f"{s['f1']:.3f}",
                "찾은 불량": s["tp"], "놓친 불량": s["fn"], "헛경보": s["fp"]},
               help={"정밀도": "불량이라고 알린 것 중 실제 불량 비율", "재현율": "실제 불량 중 찾아낸 비율",
                     "헛경보": "양품인데 불량이라고 알린 건수"})
    bad, good = b.label_names[1], b.label_names[0]
    z = [[s["tp"], s["fn"]], [s["fp"], s["tn"]]]
    fig = go.Figure(go.Heatmap(
        z=z, x=[f"예측 {bad}", f"예측 {good}"], y=[f"실제 {bad}", f"실제 {good}"],
        text=[[f"찾은 불량<br>{z[0][0]}", f"놓친 불량<br>{z[0][1]}"], [f"헛경보<br>{z[1][0]}", f"맞힌 {good}<br>{z[1][1]}"]],
        texttemplate="%{text}", colorscale=[[0, "#F5F5F4"], [1, NEUTRAL]], showscale=False, hoverinfo="skip"))
    fig.update_yaxes(autorange="reversed")
    st.plotly_chart(style_fig(fig, height=300, title=f"혼동행렬 — 임곗값 {thr:.2f}, test 데이터"), key=f"{key}_cm")
    return thr


# ------------------------------------------------------------------ 3. 관리도
def control_chart(b, col: str, key: str | None = None) -> None:
    """센서 하나의 관리도: test 행을 시간 순서로 그리고 관리한계(학습 양품 평균 ± 3σ) 밖은 빨간 점으로."""
    key = key or f"control_{col}"
    if col not in b.cols("feature", in_data=True):
        st.info(f"'{col}'은 원래 단위로 볼 수 있는 센서가 아니라 관리도를 그릴 수 없습니다.")
        return
    lim = control_limits(b, [col]).loc[col]
    ids = b.ordered_ids("test")
    values = b.rows("test").loc[ids, col]
    x, x_title = _x_axis(b, ids)
    x = pd.Series(list(x), index=ids)
    out = (values < lim["lcl"]) | (values > lim["ucl"])
    fig = go.Figure()
    fig.add_scatter(x=x, y=values, mode="lines+markers", name="측정값", line=dict(color=SERIES[0], width=1),
                    marker=dict(size=4))
    fig.add_scatter(x=x[out], y=values[out], mode="markers",
                    name=f"관리한계 밖 {int(out.sum())}건", marker=dict(color=BAD, size=8))
    ref_line(fig, y=lim["ucl"], text="상한")
    ref_line(fig, y=lim["center"], text="평균")
    ref_line(fig, y=lim["lcl"], text="하한")
    fig.update_layout(xaxis_title=x_title, yaxis_title=b.label(col))
    st.plotly_chart(_with_legend(fig, title=f"관리도 — {b.label(col)}"), key=key)


# ------------------------------------------------------------------ 4. 알림 표
def alert_board(b, rules=None, model: str | None = None, only_alerts: bool = True, key: str = "alerts") -> pd.DataFrame:
    """세 신호(불량 확률·이상 점수·관리도 이탈)로 정한 정상/주의/위험 건수와 알림 목록. 알림 표를 돌려준다."""
    rules = rules or default_rules(b)
    table = alert_table(b, rules, _model_name(b, model), "test")
    counts = table["level_name"].value_counts()
    metric_row({lv: f"{int(counts.get(lv, 0)):,}건" for lv in ("정상", "주의", "위험")})
    view = table[table["level"] > 0] if only_alerts else table
    view = view.sort_values(["level", "proba"], ascending=False)
    shown = pd.DataFrame({
        "단계": view["level_name"], "불량 예측 확률": view["proba"],
        "이탈 센서 수": view["spc_count"], "이유": view["reasons"],
        "실제": b.actual("test").loc[view.index].map(b.label_names),
    }, index=view.index)
    if b.has_anomaly:
        shown.insert(2, "이상 점수", view["anomaly"])
    if b.time_column:
        shown.insert(0, b.label(b.time_column), b.rows("test").loc[view.index, b.time_column])
    st.dataframe(shown.style.map(lambda v: f"color: {LEVEL_COLORS.get(v, '')}" if v in LEVEL_COLORS else "",
                                 subset=["단계"]),
                 width="stretch", height=360, key=f"{key}_table",
                 column_config={"불량 예측 확률": st.column_config.NumberColumn(format="%.3f"),
                                "이상 점수": st.column_config.NumberColumn(format="%.3f")})
    return table


# ------------------------------------------------------------------ 5. SHAP 막대
def shap_bar(b, model: str | None = None, row_id: str | None = None, top: int = 10, key: str = "shap_bar") -> None:
    """row_id가 없으면 변수 중요도(전체), 있으면 그 건을 불량 쪽(빨강)·양품 쪽(청록)으로 민 변수."""
    name = _model_name(b, model)
    if row_id is None:
        imp = b.importance(name).head(top)[::-1]
        fig = go.Figure(go.Bar(x=imp.values, y=[b.label(c) for c in imp.index], orientation="h",
                               marker_color=SERIES[0]))
        fig.update_layout(xaxis_title="중요도 (클수록 판단에 많이 쓰임)")
        title = f"주요 영향 변수 상위 {len(imp)}개 — {name}"
    else:
        shap = b.shap(name)
        if shap is None or row_id not in shap.index:
            st.info("이 건의 SHAP 값이 없습니다. SHAP은 test 데이터에만 있습니다.")
            return
        row = shap.loc[row_id]
        row = row.reindex(row.abs().sort_values(ascending=False).index).head(top)[::-1]
        fig = go.Figure(go.Bar(x=row.values, y=[b.label(c) for c in row.index], orientation="h",
                               marker_color=[BAD if v > 0 else GOOD for v in row.values]))
        fig.update_layout(xaxis_title=f"+ {b.label_names[1]} 쪽으로 / − {b.label_names[0]} 쪽으로")
        title = f"이 건을 판단한 근거 — {row_id}, {name}"
    st.plotly_chart(style_fig(fig, height=max(260, 28 * top + 80), title=title), key=key)


# ------------------------------------------------------------------ 6. 이상 점수 추이
def anomaly_trend(b, key: str = "anomaly_trend") -> None:
    """test 행의 이상 점수를 시간 순서로. 실제 불량은 빨간 점. 이상 탐지 모델이 없으면 안내만 보여 준다."""
    if not b.has_anomaly:
        st.info("이 결과물에는 이상 탐지 모델이 없어 이상 점수를 볼 수 없습니다. 불량 확률과 관리도로 감시합니다.")
        return
    ids = b.ordered_ids("test")
    score = b.anomaly_score("test").loc[ids]
    actual = b.actual("test").loc[ids]
    x, x_title = _x_axis(b, ids)
    x = pd.Series(list(x), index=ids)
    fig = go.Figure()
    fig.add_scatter(x=x, y=score, mode="lines", name="이상 점수", line=dict(color=SERIES[0], width=1))
    fig.add_scatter(x=x[actual == 1], y=score[actual == 1], mode="markers", name=f"실제 {b.label_names[1]}",
                    marker=dict(color=BAD, size=7))
    ref_line(fig, y=b.anomaly_threshold, text="이상 판정 기준")
    fig.update_layout(xaxis_title=x_title, yaxis_title="이상 점수 (클수록 평소와 다름)")
    st.plotly_chart(_with_legend(fig, title="이상 점수 추이 — test 데이터"), key=key)


# ------------------------------------------------------------------ 점검용
def demo_all(b) -> None:
    """모든 블록을 한 번씩 그린다 (check_pages.py가 데이터마다 깨지지 않는지 확인할 때 쓴다)."""
    thr = threshold_panel(b, key="demo_thr")
    proba_hist(b, threshold=thr, key="demo_hist")
    sensors = [c for c in b.importance().index if c in b.cols("feature", in_data=True)]
    if sensors:
        control_chart(b, sensors[0], key="demo_control")
    alerts = alert_board(b, key="demo_alerts")
    shap_bar(b, key="demo_shap")
    risky = alerts.index[alerts["level"] == 2]
    if len(risky):
        shap_bar(b, row_id=risky[0], key="demo_shap_row")
    anomaly_trend(b, key="demo_anomaly")
