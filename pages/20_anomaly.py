# 페이지 이름: 이상 위험도
"""평소와 다른 데이터를 두 가지로 본다: 이상 탐지 모델의 이상 점수, 감시 센서의 관리도(학습 양품 평균 ± 3σ)."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import ui
from core import control_limits, get_bundle, out_of_control

b = get_bundle()
bad, good = b.label_names[1], b.label_names[0]
ui.page_header("이상 위험도", "이상 점수와 센서 관리도로 평소와 다른 건이 어디에 있고, 실제 불량과 얼마나 겹치는지 봅니다.")

# 내가 고른 감시 센서. 결과물에 없는 컬럼이면 변수 중요도 상위 센서로 대신한다
MY_SENSORS = ["torque_nm", "rotational_speed_rpm", "tool_wear_min"]
sensor_options = b.cols("feature", in_data=True)
sensor_options = [c for c in sensor_options if pd.api.types.is_numeric_dtype(b.data[c])]
default_sensors = [c for c in MY_SENSORS if c in sensor_options] or \
    [c for c in b.importance().index if c in sensor_options][:3]

with ui.filter_bar():
    sensors = st.multiselect("감시 센서", sensor_options, default=default_sensors, format_func=b.label,
                             key="anom_sensors")

actual = b.actual("test")


def chart(fig, title, key="anom_dist", height=360):
    """범례가 제목과 겹치지 않게 제목 아래 가로로 둔다."""
    ui.style_fig(fig, height=height, title=title)
    fig.update_layout(margin=dict(t=88), title=dict(y=0.98, yanchor="top"),
                      legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0))
    st.plotly_chart(fig, key=key)

# ---------------- 1. 이상 점수
st.subheader("이상 점수 — 평소와 다른 정도")
if not b.has_anomaly:
    st.info("이 결과물에는 이상 탐지 모델이 없어 이상 점수를 볼 수 없습니다. 아래 관리도로 감시합니다.")
else:
    st.caption("이상 점수는 불량 확률이 아니라, 학습 데이터의 평소 운전 상태와 얼마나 다른지를 나타냅니다. "
               f"기준선({b.anomaly_threshold:.3f})보다 크면 '이상'으로 판정합니다.")
    score = b.anomaly_score("test")
    flagged = score > b.anomaly_threshold
    hit = int((flagged & (actual == 1)).sum())
    ui.metric_row({"이상 판정": f"{int(flagged.sum()):,}건", f"그중 실제 {bad}": f"{hit}건",
                   f"실제 {bad} 중 이상 판정 비율": ui.pct(hit / max(1, int((actual == 1).sum())))})
    left, right = st.columns([2, 1])
    with left:
        if b.time_column:
            ui.blocks.anomaly_trend(b, key="anom_trend")
        else:
            # 시간 정보가 없으면 행 순서를 선으로 잇는 게 의미가 없어서, 실제 결과별 분포로 본다
            fig = go.Figure()
            for value, color in ((0, ui.GOOD), (1, ui.BAD)):
                fig.add_histogram(x=score[actual == value], name=f"실제 {b.label_names[value]}",
                                  marker_color=color, opacity=0.7, nbinsx=60, histnorm="percent")
            fig.update_layout(barmode="overlay", xaxis_title="이상 점수 (클수록 평소와 다름)",
                              yaxis_title="비율 (각 그룹 안에서 %)")
            ui.ref_line(fig, x=b.anomaly_threshold, text="이상 판정 기준")
            chart(fig, "이상 점수 분포 — test 데이터")
            st.caption(f"{good}과 {bad}은 건수 차이가 커서 각 그룹 안의 비율(%)로 겹쳐 그렸습니다. "
                       f"빨간 분포가 기준선 오른쪽에 많을수록 이상 점수가 {bad}을 잘 잡아냅니다.")
    with right:
        cross = pd.crosstab(flagged.map({True: "이상 판정", False: "정상 판정"}), actual.map(b.label_names))
        cross = cross.reindex(index=["이상 판정", "정상 판정"], columns=[good, bad], fill_value=0)
        cross["합계"] = cross.sum(axis=1)
        st.markdown("**이상 판정 × 실제 결과 (test 건수)**")
        st.dataframe(cross, width="stretch", key="anom_cross")
        st.caption(f"네 칸 합계 = test {len(score):,}건")

    # ---------------- 1-2. 두 신호 함께 보기
    st.subheader("두 신호 함께 보기 — 이상 점수 × 불량 예측 확률")
    model = b.model().name
    proba = b.proba(model, "test").loc[score.index]
    by_model = proba >= b.threshold
    st.caption(f"가로는 이상 점수(평소와 다른 정도), 세로는 {model} 모델의 불량 예측 확률입니다. "
               f"두 기준선(이상 판정 기준 {b.anomaly_threshold:.3f}, 불량 판정 기준 {b.threshold:.2f})으로 네 구역이 나뉩니다.")

    left, right = st.columns([2, 1])
    with left:
        fig = go.Figure()
        for value, color, size in ((0, ui.GOOD, 5), (1, ui.BAD, 7)):   # 불량을 나중에 그려 위에 보이게
            m = actual == value
            fig.add_scattergl(x=score[m], y=proba[m], mode="markers", name=f"실제 {b.label_names[value]}",
                              marker=dict(color=color, size=size, opacity=0.6 if value == 0 else 0.9),
                              hovertemplate="이상 점수 %{x:.3f}<br>불량 확률 %{y:.2f}<extra></extra>")
        fig.update_layout(xaxis_title="이상 점수 (클수록 평소와 다름)", yaxis_title="불량 예측 확률(모델)",
                          yaxis_range=[-0.03, 1.03])
        ui.ref_line(fig, x=b.anomaly_threshold, text="이상 판정 기준")
        ui.ref_line(fig, y=b.threshold, text=f"불량 판정 기준 {b.threshold:.2f}")
        chart(fig, f"이상 점수 × 불량 예측 확률 — {model}, test 데이터", key="anom_scatter", height=420)
    with right:
        zone = pd.Series("둘 다 정상", index=score.index)
        zone[flagged & ~by_model] = "이상 점수만 경보"
        zone[~flagged & by_model] = "불량 확률만 경보"
        zone[flagged & by_model] = "두 신호 모두 경보"
        order = ["두 신호 모두 경보", "불량 확률만 경보", "이상 점수만 경보", "둘 다 정상"]
        quad = pd.DataFrame({"건수": zone.value_counts(), f"실제 {bad}": zone[actual == 1].value_counts()})
        quad = quad.reindex(order).fillna(0).astype(int)
        quad[f"{bad} 비율"] = (quad[f"실제 {bad}"] / quad["건수"].where(quad["건수"] > 0)).map(
            lambda v: "-" if pd.isna(v) else ui.pct(v))
        st.markdown("**구역별 건수 (test)**")
        st.dataframe(quad, width="stretch", key="anom_quad")
        st.caption(f"'이상 점수만 경보'에 있는 실제 {bad}은 모델이 놓쳤지만 평소와 달랐던 건입니다. "
                   "두 신호를 함께 보면 한쪽만 볼 때 놓치는 건을 줄일 수 있습니다.")

# ---------------- 2. 감시 센서 관리도
st.subheader("감시 센서 관리도")
st.caption("관리한계는 학습 데이터 양품 행의 평균 ± 3σ입니다. test 데이터에서 한계를 벗어난 점을 빨간 점으로 표시합니다.")
if not sensors:
    st.info("위쪽 '감시 센서'에서 센서를 하나 이상 고르세요.")
else:
    limits = control_limits(b, sensors)
    out = out_of_control(b, limits, "test")
    summary = pd.DataFrame({
        "센서": [b.label(c) for c in sensors],
        "평균(중심선)": limits["center"].values, "하한": limits["lcl"].values, "상한": limits["ucl"].values,
        "이탈 건수": [int(out[c].sum()) for c in sensors],
        f"그중 실제 {bad}": [int((out[c] & (actual == 1)).sum()) for c in sensors],
    })
    st.dataframe(summary, hide_index=True, width="stretch", key="anom_spc_table",
                 column_config={c: st.column_config.NumberColumn(format="%.2f") for c in ("평균(중심선)", "하한", "상한")})
    if not b.time_column:
        st.caption(f"시간 정보가 없어 순서대로 잇는 관리도 대신, 센서값 분포에 관리한계(하한·평균·상한)를 겹쳐 봅니다. "
                   f"{good}·{bad}은 각 그룹 안의 비율(%)이라, 빨간 분포가 한계선 밖에 많을수록 그 센서의 이탈이 {bad}과 관련 있습니다.")
    test_rows = b.rows("test")
    for i in range(0, len(sensors), 2):
        cols = st.columns(2)
        for col, sensor in zip(cols, sensors[i:i + 2]):
            with col:
                if b.time_column:
                    ui.blocks.control_chart(b, sensor, key=f"anom_control_{sensor}")
                    continue
                lim = limits.loc[sensor]
                fig = go.Figure()
                for value, color in ((0, ui.GOOD), (1, ui.BAD)):
                    fig.add_histogram(x=test_rows.loc[actual == value, sensor], name=f"실제 {b.label_names[value]}",
                                      marker_color=color, opacity=0.7, nbinsx=50, histnorm="percent")
                fig.update_layout(barmode="overlay", xaxis_title=b.label(sensor), yaxis_title="비율 (각 그룹 안에서 %)")
                ui.ref_line(fig, x=lim["lcl"], text="하한")
                ui.ref_line(fig, x=lim["center"], text="평균")
                ui.ref_line(fig, x=lim["ucl"], text="상한")
                chart(fig, f"관리한계와 분포 — {b.label(sensor)}", key=f"anom_control_{sensor}", height=340)
