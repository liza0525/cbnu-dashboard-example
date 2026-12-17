# 페이지 이름: 불량 예측
"""모델이 test 데이터에 낸 불량 예측 확률과, 임곗값에 따라 찾은 불량·놓친 불량·헛경보가 어떻게 바뀌는지 본다."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import ui
from core import get_bundle

b = get_bundle()
bad, good = b.label_names[1], b.label_names[0]
ui.page_header("불량 예측", f"임곗값을 움직이며 찾은 {bad}, 놓친 {bad}, 헛경보가 어떻게 바뀌는지 test 데이터로 봅니다.",
               chips=[b.name, f"4일차 임곗값 {b.threshold:.2f}"])

with ui.filter_bar():
    model = st.selectbox("모델", b.model_names, key="pred_model")

# 슬라이더·지표·혼동행렬은 블록 하나로. 고른 임곗값을 나머지 그림에 넘긴다
thr = ui.blocks.threshold_panel(b, model=model, key="pred_thr")

left, right = st.columns(2)
with left:
    ui.blocks.proba_hist(b, model=model, threshold=thr, key="pred_hist")
with right:
    curve = b.threshold_curve(model)
    fig = go.Figure()
    for col, name, color in (("precision", "정밀도", ui.SERIES[1]), ("recall", "재현율", ui.SERIES[0]),
                             ("f1", "F1", ui.SERIES[2])):
        fig.add_scatter(x=curve["threshold"], y=curve[col], mode="lines", name=name, line=dict(color=color))
    ui.ref_line(fig, x=thr, text=f"지금 {thr:.2f}")
    fig.update_layout(xaxis_title="임곗값", yaxis_title="값 (0~1)", yaxis_range=[0, 1.02],
                      legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0))
    st.plotly_chart(ui.style_fig(fig, height=360, title="임곗값별 정밀도, 재현율, F1 — test 데이터"),
                    key="pred_curve")

st.subheader("'모두 양품' 기준모델과 비교")
st.caption(f"기준모델은 모든 건을 '{good}'이라고 답합니다. 정확도는 높아 보여도 {bad}을 하나도 찾지 못합니다.")
s, base = b.evaluate(model, thr), b.baseline()
rows = {"정확도": "accuracy", "정밀도 (알린 것 중 실제 불량)": "precision", "재현율 (실제 불량 중 찾은 비율)": "recall",
        "F1": "f1", f"찾은 {bad}": "tp", f"놓친 {bad}": "fn", "헛경보": "fp"}
compare = pd.DataFrame({
    "항목": list(rows),
    f"내 모델 ({model}, 임곗값 {thr:.2f})": [s[k] for k in rows.values()],
    f"모두 {good}": [base[k] for k in rows.values()],
})
st.dataframe(compare, hide_index=True, width="stretch", key="pred_compare",
             column_config={c: st.column_config.NumberColumn(format="%.3f") for c in compare.columns[1:]})
st.caption(f"test {s['n']:,}건 중 실제 {bad} {s['tp'] + s['fn']}건 (실제 {bad} 비율 {ui.pct((s['tp'] + s['fn']) / s['n'])}). "
           "막대와 곡선의 확률은 모델이 낸 '불량 예측 확률'이며 실제 불량률이 아닙니다.")
