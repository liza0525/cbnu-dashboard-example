# 페이지 이름: 실시간 감시
"""test 데이터를 한 건씩 흘려보내며 세 신호(불량 예측 확률, 이상 점수, 관리도 이탈)로 정상·주의·위험을 판정한다."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import ui
from core import alert_table, default_rules, get_bundle, replay

b = get_bundle()
bad = b.label_names[1]
ui.page_header("실시간 감시", "test 데이터를 들어온 순서대로 한 건씩 재생하며, 지금 확인해야 할 건을 고릅니다.")

SPEEDS = {"느리게 (1건/초)": 1, "보통 (5건/초)": 5, "빠르게 (20건/초)": 20}
WINDOW = 60                       # 추이 그림에 보여 줄 최근 건수
ids_all = b.ordered_ids("test")
st.session_state.setdefault("mon_step", 0)
st.session_state.setdefault("mon_playing", False)

# ---------------- 위쪽: 재생 조작
with ui.filter_bar():
    model = st.selectbox("모델", b.model_names, key="mon_model")
    speed = st.selectbox("속도", list(SPEEDS), index=1, key="mon_speed")
    if st.button("▶ 재생 시작", key="mon_play", type="primary"):
        st.session_state.mon_playing = True
    if st.button("⏸ 멈춤", key="mon_pause"):
        st.session_state.mon_playing = False
    if st.button("⏮ 처음으로", key="mon_reset"):
        st.session_state.mon_playing = False
        st.session_state.mon_step = 0

# ---------------- 알림 기준 (시작값 = core의 default_rules)
start = default_rules(b)
with st.expander("알림 기준 바꾸기 (시작값은 학습 양품 데이터로 정한 기본값)", expanded=False):
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("**불량 예측 확률(모델)**")
        p_warn = st.number_input("주의 ≥", 0.0, 1.0, float(start.proba_warn), 0.01, key="mon_p_warn")
        p_danger = st.number_input("위험 ≥", 0.0, 1.0, float(start.proba_danger), 0.01, key="mon_p_danger")
    with c2:
        st.markdown("**이상 점수**")
        if b.has_anomaly:
            a_warn = st.number_input("주의 ≥", value=float(start.anomaly_warn), step=0.005, format="%.3f",
                                     key="mon_a_warn")
            a_danger = st.number_input("위험 ≥", value=float(start.anomaly_danger), step=0.005, format="%.3f",
                                       key="mon_a_danger")
        else:
            a_warn = a_danger = None
            st.caption("이상 탐지 모델이 없어 이 신호는 쓰지 않습니다.")
    with c3:
        st.markdown("**관리도 이탈 센서 수**")
        s_warn = st.number_input("주의 ≥", 1, 50, int(start.spc_warn), 1, key="mon_s_warn")
        s_danger = st.number_input("위험 ≥", 1, 50, int(start.spc_danger), 1, key="mon_s_danger")

rules = default_rules(b)
rules.proba_warn, rules.proba_danger = p_warn, p_danger
rules.anomaly_warn, rules.anomaly_danger = a_warn, a_danger
rules.spc_warn, rules.spc_danger = s_warn, s_danger
table = alert_table(b, rules, model, "test")      # test 전체를 한 번에 판정해 두고, 재생은 들어온 건만 보여 준다
actual = b.actual("test")
st.caption(f"알림 기준: 불량 예측 확률 주의 ≥ {p_warn:.2f}, 위험 ≥ {p_danger:.2f}"
           + (f" / 이상 점수 주의 ≥ {a_warn:.3f}, 위험 ≥ {a_danger:.3f}" if b.has_anomaly else "")
           + f" / 이탈 센서 수 주의 ≥ {s_warn}, 위험 ≥ {s_danger}. 세 신호 중 가장 높은 단계로 판정합니다.")

playing = st.session_state.mon_playing


@st.fragment(run_every=1 if playing else None)
def live_view() -> None:
    if st.session_state.mon_playing:
        st.session_state.mon_step = min(len(ids_all), st.session_state.mon_step + SPEEDS[speed])
        if st.session_state.mon_step >= len(ids_all):
            st.session_state.mon_playing = False
    step = st.session_state.mon_step
    arrived = replay(b, step)
    recent = replay(b, step, window=WINDOW)

    # ② 지금 들어온 건
    if arrived:
        now_id = arrived[-1]
        now = table.loc[now_id]
        st.markdown(f"**지금 들어온 건: {now_id}** ({step:,} / {len(ids_all):,}번째) — 단계 {ui.level_badge(now['level_name'])}"
                    + (f" · 이유: {now['reasons']}" if now["reasons"] else ""))
        ui.metric_row({"불량 예측 확률(모델)": f"{now['proba']:.3f}",
                       "이상 점수": f"{now['anomaly']:.3f}" if b.has_anomaly else "–",
                       "관리도 이탈 센서 수": int(now["spc_count"]),
                       "실제": b.label_names[int(actual.loc[now_id])]})
    else:
        st.info("'▶ 재생 시작'을 누르면 test 데이터가 한 건씩 들어옵니다.")
        ui.metric_row({"불량 예측 확률(모델)": "–", "이상 점수": "–", "관리도 이탈 센서 수": "–", "실제": "–"})

    # ⑤ 지금까지 단계별 건수
    seen = table.loc[arrived]
    counts = seen["level_name"].value_counts()
    missed = int(((seen["level"] == 0) & (actual.loc[arrived] == 1)).sum()) if arrived else 0
    ui.metric_row({"들어온 건수": f"{len(arrived):,}", "정상": int(counts.get("정상", 0)),
                   "주의": int(counts.get("주의", 0)), "위험": int(counts.get("위험", 0)),
                   f"놓친 {bad} (정상 판정)": missed})

    # ③ 최근 건의 단계 흐름
    fig = go.Figure()
    part = table.loc[recent]
    order = list(range(max(1, step - len(recent) + 1), step + 1))
    fig.add_scatter(x=order, y=part["proba"], mode="lines", name="불량 예측 확률(모델)",
                    line=dict(color=ui.NEUTRAL, width=1))
    for level in ("정상", "주의", "위험"):
        mask = (part["level_name"] == level).to_numpy()
        fig.add_scatter(x=[o for o, m in zip(order, mask) if m], y=part["proba"][mask], mode="markers",
                        name=level, marker=dict(color=ui.LEVEL_COLORS[level], size=9))
    ui.ref_line(fig, y=p_danger, text="위험 기준(확률)")
    fig.update_layout(xaxis_title="들어온 순서", yaxis_title="불량 예측 확률(모델)", yaxis_range=[0, 1.05],
                      legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0))
    st.plotly_chart(ui.style_fig(fig, height=340, title=f"최근 {WINDOW}건의 단계 흐름"), key="mon_flow")

    # ④ 주의·위험 기록 표 (최근 것이 위)
    alerts = seen[seen["level"] > 0].iloc[::-1]
    record = pd.DataFrame({
        "번호": alerts.index, "단계": alerts["level_name"], "이유": alerts["reasons"],
        "불량 예측 확률(모델)": alerts["proba"],
        f"실제 {bad} 여부": actual.loc[alerts.index].map(b.label_names).values,
    })
    st.markdown("**주의·위험 기록**")
    st.dataframe(record.style.map(lambda v: f"color: {ui.LEVEL_COLORS.get(v, '')}" if v in ui.LEVEL_COLORS else "",
                                  subset=["단계"]),
                 hide_index=True, width="stretch", height=300, key="mon_record",
                 column_config={"불량 예측 확률(모델)": st.column_config.NumberColumn(format="%.3f")})


live_view()
