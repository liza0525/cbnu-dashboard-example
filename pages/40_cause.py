# 페이지 이름: 원인 설명
"""위험(없으면 주의)으로 뜬 건 하나를 골라, 모델이 불량 쪽으로 판단한 근거(SHAP)와 센서 값을 보고, 값을 바꿔 본다."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import ui
from core import alert_table, default_rules, get_bundle

b = get_bundle()
bad, good = b.label_names[1], b.label_names[0]
ui.page_header("원인 설명", f"위험으로 뜬 건이 왜 {bad} 쪽으로 판단됐는지 보고, 센서 값 하나를 바꾸면 확률이 어떻게 달라지는지 봅니다.")

# 실시간 감시 화면과 같은 알림 기준 (기본값)
rules = default_rules(b)

with ui.filter_bar():
    model = st.selectbox("모델", b.model_names, key="cause_model")
    table = alert_table(b, rules, model, "test")
    level = "위험" if (table["level_name"] == "위험").any() else "주의"
    cands = table[table["level_name"] == level].sort_values("proba", ascending=False)
    if cands.empty:
        cands = table.sort_values("proba", ascending=False).head(20)
    actual = b.actual("test")
    row_id = st.selectbox(f"{level} 건 고르기 ({len(cands)}건, 확률 높은 순)", list(cands.index), key="cause_row",
                          format_func=lambda i: f"{i} · 확률 {table.loc[i, 'proba']:.2f} · 실제 {b.label_names[int(actual.loc[i])]}")

row = table.loc[row_id]
ui.metric_row({"단계": row["level_name"], "불량 예측 확률(모델)": f"{row['proba']:.3f}",
               "이상 점수": f"{row['anomaly']:.3f}" if b.has_anomaly else "–",
               "관리도 이탈 센서 수": int(row["spc_count"]), "실제": b.label_names[int(actual.loc[row_id])]})
if row["reasons"]:
    st.caption(f"알림 이유: {row['reasons']}")

st.warning("SHAP은 모델이 왜 그렇게 판단했는지 보여 줄 뿐, 실제 원인이 확정된 것은 아닙니다. "
           "'모델이 불량 쪽으로 판단한 근거'로 읽고, 공정 지식으로 확인합니다.")

# ---------------- ② 이 건의 SHAP, ④ 전체 변수 중요도
left, right = st.columns(2)
with left:
    if b.shap(model) is None:
        st.info("이 모델은 SHAP 파일이 없어 건별 근거를 볼 수 없습니다. 오른쪽 전체 변수 중요도를 참고하세요.")
    else:
        ui.blocks.shap_bar(b, model=model, row_id=row_id, key="cause_shap_row")
with right:
    ui.blocks.shap_bar(b, model=model, key="cause_importance")

# ---------------- ③ 센서 값 vs 학습 데이터 양품 평균
st.subheader("이 건의 입력 값과 학습 데이터 양품 평균")
train_ids = b.rows("train").index
good_ids = train_ids[b.actual("train") == 0]
x_all = b.model_input
numeric = [c for c in b.features if pd.api.types.is_numeric_dtype(x_all[c])]
good_mean, good_std = x_all.loc[good_ids, numeric].mean(), x_all.loc[good_ids, numeric].std()
this = x_all.loc[row_id, numeric]
z = (this - good_mean) / good_std.replace(0, np.nan)
compare = pd.DataFrame({"변수": [b.label(c) for c in numeric], "이 건의 값": this.values,
                        f"양품 평균": good_mean.values, "평균과 차이(σ 배수)": z.values})
shap = b.shap(model)
if shap is not None and row_id in shap.index:
    compare["SHAP (+면 불량 쪽)"] = shap.loc[row_id, numeric].values
    compare = compare.reindex(compare["SHAP (+면 불량 쪽)"].abs().sort_values(ascending=False).index)
st.dataframe(compare, hide_index=True, width="stretch", key="cause_compare",
             column_config={c: st.column_config.NumberColumn(format="%.2f") for c in compare.columns[1:]})

# ---------------- 6-2 조건 바꿔 보기
st.subheader("조건 바꿔 보기")
st.caption("파생 변수(전처리에서 다른 센서로 계산한 값)가 있으면 같은 정보가 여러 입력에 겹쳐 들어가, "
           "변수 하나만 바꿔서는 확률이 잘 움직이지 않습니다. 아래 표로 이 건에서 확률을 움직이는 변수를 먼저 보고, "
           "연결된 변수를 최대 3개까지 함께 바꿔 봅니다.")
train_x = x_all.loc[train_ids]
derived_cols = [c for c in b.features if c not in b.data.columns]   # 원본 데이터에 없는 입력 = 파생 변수
GRID = 30


def sweep(base: pd.DataFrame, col: str) -> tuple[np.ndarray, np.ndarray]:
    """base 한 행에서 col만 학습 데이터 관측 범위 전체로 움직였을 때 (값들, 확률들)."""
    grid = np.linspace(float(train_x[col].min()), float(train_x[col].max()), GRID)
    rows = pd.concat([base] * GRID, ignore_index=True)
    rows[col] = grid
    return grid, b.predict_rows(rows[b.features], model)


# ① 민감도 표: 이 건에서 변수 하나만 범위 전체로 움직였을 때 확률이 얼마나 바뀌나
base_row = x_all.loc[[row_id]]
sens = []
for col in numeric:
    _, p = sweep(base_row, col)
    sens.append({"변수": b.label(col), "구분": "파생 변수" if col in derived_cols else "센서",
                 "이 건의 값": float(this[col]), "최저 확률": p.min(), "최고 확률": p.max(),
                 "변화 폭": p.max() - p.min(), "_col": col})
sens = pd.DataFrame(sens).sort_values("변화 폭", ascending=False)
st.markdown("**이 건에서 변수 하나만 움직였을 때 확률 변화 (학습 데이터 관측 범위 전체)**")
st.dataframe(sens.drop(columns="_col"), hide_index=True, width="stretch", key="cause_sensitivity",
             column_config={c: st.column_config.NumberColumn(format="%.3f")
                            for c in ("이 건의 값", "최저 확률", "최고 확률", "변화 폭")})

# ② 함께 바꿀 변수 고르기 (기본: 이 건을 불량 쪽으로 가장 크게 민 변수 2개)
if shap is not None and row_id in shap.index:
    start_vars = list(shap.loc[row_id, numeric].sort_values(ascending=False).index[:2])
else:
    start_vars = list(sens["_col"][:2])
chosen = st.multiselect("함께 바꿀 변수 (최대 3개)", numeric, default=start_vars, max_selections=3,
                        format_func=b.label, key=f"cause_vars_{row_id}")
if not chosen:
    st.info("바꿀 변수를 하나 이상 고르세요.")
else:
    changes = {}
    cols = st.columns(len(chosen))
    for col_ui, col in zip(cols, chosen):
        lo, hi = float(train_x[col].min()), float(train_x[col].max())
        with col_ui:
            changes[col] = st.slider(f"{b.label(col)}", lo, hi, min(max(float(this[col]), lo), hi),
                                     key=f"cause_value_{row_id}_{col}",
                                     help=f"학습 데이터 관측 범위 {lo:g} ~ {hi:g}, 원래 값 {float(this[col]):g}")
    before, after = b.what_if(row_id, changes, model)
    ui.metric_row({"바꾸기 전 확률": f"{before:.3f}", "바꾼 뒤 확률": f"{after:.3f}",
                   "변화": f"{after - before:+.3f}", "바꾼 뒤 판정": bad if after >= b.threshold else good},
                  help={"바꾸기 전 확률": "모델이 낸 불량 예측 확률", "바꾼 뒤 판정": f"임곗값 {b.threshold:.2f} 기준"})

    # ③ 첫 번째 변수를 범위 전체로 움직인 곡선 (나머지 고른 변수는 바꾼 값으로 고정)
    first = chosen[0]
    changed_row = base_row.copy()
    for col, value in changes.items():
        changed_row[col] = value
    grid, curve = sweep(changed_row, first)
    _, curve_orig = sweep(base_row, first)
    fig = go.Figure()
    fig.add_scatter(x=grid, y=curve_orig, mode="lines", name="다른 값은 원래대로",
                    line=dict(color=ui.NEUTRAL, dash="dot"))
    fig.add_scatter(x=grid, y=curve, mode="lines", name="고른 다른 변수도 바꾼 상태",
                    line=dict(color=ui.SERIES[0]))
    fig.add_scatter(x=[float(this[first])], y=[before], mode="markers", name="원래", marker=dict(color=ui.NEUTRAL, size=10))
    fig.add_scatter(x=[changes[first]], y=[after], mode="markers", name="바꾼 뒤", marker=dict(color=ui.BAD, size=10))
    ui.ref_line(fig, y=b.threshold, text=f"임곗값 {b.threshold:.2f}")
    fig.update_layout(xaxis_title=b.label(first), yaxis_title="불량 예측 확률(모델)", yaxis_range=[0, 1.05],
                      legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0))
    st.plotly_chart(ui.style_fig(fig, height=380, title=f"{b.label(first)}에 따른 확률 변화 — {row_id}"),
                    key="cause_whatif_curve")
    st.caption("모델을 다시 학습하지 않고 같은 모델로 다시 예측한 결과입니다. 고르지 않은 입력은 원래 값 그대로입니다. "
               "파생 변수는 화면이 자동으로 다시 계산하지 않으니, 연결된 센서와 파생 변수를 함께 골라 현실적인 값으로 맞춰 주세요. "
               "'이 값으로 바꾸면 불량이 줄어든다'는 뜻이 아니라, 모델이 이 값들에 얼마나 민감한지 보는 가설입니다.")
