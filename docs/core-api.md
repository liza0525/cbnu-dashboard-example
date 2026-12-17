# core 사용법

페이지는 데이터·모델·지표를 **반드시 `core`를 통해** 가져온다. 파일을 직접 읽거나 모델을 직접 열지 않는다.

```python
import streamlit as st
import ui
from core import get_bundle, alert_table, default_rules, control_limits, replay

b = get_bundle()          # 결과물 묶음 (한 번만 불러옴)
```

## 기본 정보

| 코드 | 돌려주는 것 |
|---|---|
| `b.name`, `b.description`, `b.target_description` | 데이터셋 이름·설명·불량 정의 |
| `b.label_names` | `{0: "양품", 1: "불량"}` — 데이터셋마다 이름이 다름 (예: 정상/고장) |
| `b.model_names` | 모델 이름 목록 (예: `["RF", "XGB"]`) |
| `b.model("RF")` | 모델 정보: `estimator`, `predictable`, `metrics_test`(Colab에서 계산한 test 성능) |
| `b.threshold` | 기본 불량 판정 기준. **0.5로 고정하지 말고 이 값에서 시작한다** |
| `b.time_column` | 시간·순서 컬럼 이름. 없으면 `None` |
| `b.has_anomaly` | 이상 탐지 모델이 있는지 |

## 데이터

| 코드 | 돌려주는 것 |
|---|---|
| `b.rows()` / `b.rows("train")` / `b.rows("test")` | 원본 데이터 표 (원래 단위). index = `_id` |
| `b.actual("test")` | 실제 정답 (불량 = 1) |
| `b.model_input` | 모델에 넣는 입력 (전처리 끝난 값). index = `_id` |
| `b.features` | 모델 입력 컬럼 목록 |
| `b.cols("feature")`, `b.cols("group")`, `b.cols("leak")` … | 역할별 컬럼 목록. 역할: id / time / group / feature / target / leak / other |
| `b.cols("feature", in_data=True)` | 원본 데이터에도 있는(원래 단위로 볼 수 있는) 입력 컬럼 |
| `b.name_of(col)`, `b.unit_of(col)`, `b.label(col)` | 화면용 이름, 단위, "이름 (단위)" |
| `b.ordered_ids("test")` | 시간 순서로 정렬한 `_id` 목록 |

- `leak` 컬럼(예: 고장 원인)은 화면 분석에는 써도 되지만, 예측 입력으로 쓰면 안 된다.

## 예측 (모델 파일로 실제 계산)

| 코드 | 돌려주는 것 |
|---|---|
| `b.proba("RF", "test")` | 불량 확률 (Series, index = `_id`) |
| `b.predict_rows(rows, "RF")` | 새 입력 표(`b.features` 컬럼)의 불량 확률 |
| `b.what_if(row_id, {"torque_nm": 60}, "RF")` | (바꾸기 전 확률, 바꾼 뒤 확률). 모델은 다시 학습하지 않는다 |
| `b.anomaly_score("test")` | 이상 점수 (클수록 이상, `b.anomaly_threshold`보다 크면 이상). 없으면 `None` |

## 성능 — 항상 test 행으로만 계산

| 코드 | 돌려주는 것 |
|---|---|
| `b.evaluate("RF", threshold)` | `precision`, `recall`, `f1`, `accuracy`, `roc_auc`, `tp`(찾은 불량), `fn`(놓친 불량), `fp`(오경보), `tn` |
| `b.threshold_curve("RF")` | 판정 기준 0.01~0.99별 정밀도·재현율·F1·오경보·놓친 불량 표 |
| `b.baseline()` | "모두 양품"이라고 답하는 기준모델의 성능 (비교용) |

## 설명 (SHAP)

| 코드 | 돌려주는 것 |
|---|---|
| `b.shap("RF")` | test 행의 SHAP 값 표 (index = `_id`, 컬럼 = 모델 입력). 없으면 `None` |
| `b.importance("RF")` | 변수 중요도 (큰 순서). SHAP 평균 크기, 없으면 모델 내장 중요도 |

- SHAP 값은 + 이면 불량 쪽으로, − 이면 양품 쪽으로 밀었다는 뜻이다. 크기 비교는 같은 모델 안에서만 한다.

## 모니터링 (관리도 · 알림 · 재생)

| 코드 | 돌려주는 것 |
|---|---|
| `control_limits(b, cols=None, k=3)` | 관리한계 표 (index = 컬럼, 열 = center, sigma, lcl, ucl). 학습 데이터의 양품 행 기준 |
| `out_of_control(b, limits, "test")` | 행 × 컬럼 이탈 여부 |
| `default_rules(b)` | 알림 기준 시작값 `AlertRules(proba_warn, proba_danger, anomaly_warn, anomaly_danger, spc_warn, spc_danger)` |
| `alert_table(b, rules, "RF", "test")` | 행마다 `proba`, `anomaly`, `spc_count`, `level`(0/1/2), `level_name`(정상/주의/위험), `reasons` |
| `replay(b, step, window=50)` | 시간 순서로 step번째까지 들어온 `_id` 목록 (최근 window건) |

- 알림 기준은 학생이 정한다. `AlertRules`의 값을 바꿔서 `alert_table`에 넣으면 된다.
- 재생은 `st.session_state`에 step을 두고 `@st.fragment(run_every=1)` 안에서 1씩 늘리는 방식으로 쓴다.

## 화면 모양 (ui)

| 코드 | 하는 일 |
|---|---|
| `ui.page_header(title, subtitle)` | 페이지 제목 영역 |
| `ui.metric_row({"제목": 값})` | 지표 카드 한 줄 |
| `with ui.filter_bar():` | 화면 위쪽 필터 줄 (기본 배치. 사이드바를 고르면 `st.sidebar`를 써도 된다) |
| `ui.style_fig(fig, height, title)`, `ui.ref_line(fig, y=...)` | Plotly 차트 높이·제목, 기준선 |
| `ui.GOOD`, `ui.BAD`, `ui.LEVEL_COLORS`, `ui.SERIES` | 데이터 색 규칙 (AGENTS.md 7장) |
| `ui.level_badge("위험")`, `ui.pct(0.123)` | 단계 배지, 백분율 글자 |

화면 모양은 처음에 Streamlit 기본이다. 내 DESIGN.md를 적용하면 `ui/theme.py`(Plotly 꾸밈)·`.streamlit/config.toml`·`styles.css`가 바뀐다(AGENTS.md 7장). 차트를 그릴 때는 `st.plotly_chart(fig, key="고정이름")`처럼 key를 준다(실시간 갱신 깜빡임 방지).

## ui 화면 블록 (골라 쓰기)

자주 쓰는 화면 조각이다. 페이지에서 필요한 것만 불러 조립한다. 모두 core 함수로 계산하고, 성능은 test 행으로만 계산한다. 시간 컬럼이나 이상 탐지 모델이 없는 데이터에서도 깨지지 않는다. 같은 블록을 한 페이지에서 두 번 쓰면 `key`를 다르게 준다. 주제별 조합은 `docs/screen-recipes.md`를 본다.

| 코드 | 보여 주는 것 | 돌려주는 것 |
|---|---|---|
| `ui.blocks.threshold_panel(b, model=None)` | 판정 기준 슬라이더(시작값 `b.threshold`) + 정밀도·재현율·F1·찾은/놓친 불량·오경보 + 혼동행렬 | 고른 판정 기준 |
| `ui.blocks.proba_hist(b, model=None, threshold=None)` | 불량 예측 확률(모델) 분포를 실제 양품·불량으로 나눠 겹침, 판정 기준 점선 | — |
| `ui.blocks.control_chart(b, col)` | 센서 하나의 관리도(학습 양품 평균 ± 3σ), 한계 밖은 빨간 점. 시간 컬럼이 없으면 순서 번호로 | — |
| `ui.blocks.alert_board(b, rules=None, model=None, only_alerts=True)` | 정상·주의·위험 건수 + 알림 목록 표(단계, 확률, 이상 점수, 이탈 센서 수, 이유, 실제) | `alert_table` 결과 표 |
| `ui.blocks.shap_bar(b, model=None, row_id=None, top=10)` | `row_id`가 없으면 변수 중요도, 있으면 그 건을 불량 쪽(빨강)·양품 쪽(청록)으로 민 변수 | — |
| `ui.blocks.anomaly_trend(b)` | 이상 점수 추이와 실제 불량 표시. 이상 탐지 모델이 없으면 안내 문구만 | — |

```python
thr = ui.blocks.threshold_panel(b)                  # 슬라이더로 고른 기준을
ui.blocks.proba_hist(b, threshold=thr)              # 다른 블록에 넘겨 같이 움직이게 한다
rules = default_rules(b); rules.proba_danger = thr
table = ui.blocks.alert_board(b, rules)
```
