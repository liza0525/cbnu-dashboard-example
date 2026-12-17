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
        ui.blocks.anomaly_trend(b, key="anom_trend")
    with right:
        cross = pd.crosstab(flagged.map({True: "이상 판정", False: "정상 판정"}), actual.map(b.label_names))
        cross = cross.reindex(index=["이상 판정", "정상 판정"], columns=[good, bad], fill_value=0)
        cross["합계"] = cross.sum(axis=1)
        st.markdown("**이상 판정 × 실제 결과 (test 건수)**")
        st.dataframe(cross, width="stretch", key="anom_cross")
        st.caption(f"네 칸 합계 = test {len(score):,}건")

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
    for i in range(0, len(sensors), 2):
        cols = st.columns(2)
        for col, sensor in zip(cols, sensors[i:i + 2]):
            with col:
                ui.blocks.control_chart(b, sensor, key=f"anom_control_{sensor}")
