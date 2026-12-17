# 결과물 묶음 형식 (v2)

4일차 Colab의 마지막 제공 코드 셀이 만들고, 이 대시보드가 읽는 파일 묶음이다.
대시보드는 **이 형식만 보고** 동작한다. 데이터셋 이름으로 분기하지 않는다.

## 파일 구성

```
bundle/
├─ bundle.json          # 필수 — 묶음 정보 (아래)
├─ columns.json         # 필수 — 데이터 사전
├─ data.csv             # 필수 — 원본 전체 행 + 예약 컬럼
├─ model_input.csv      # 필수 — 모델에 실제로 넣은 입력 전체 행
├─ models/
│  ├─ <모델이름>.pkl    # 분류 모델 (1개 이상)
│  ├─ <모델이름>.ubj    # XGBoost 모델만: 자체 형식 사본 (선택, 있으면 이걸로 연다)
│  └─ anomaly.pkl       # 이상 탐지 모델 (선택)
└─ shap__<모델이름>.csv # 확인(test) 행의 SHAP 값 (선택)
```

## data.csv

원본 컬럼(전처리 전, 원래 단위)에 아래 예약 컬럼이 붙는다. 예약 컬럼은 모두 `_`로 시작한다.

| 컬럼 | 뜻 |
|---|---|
| `_id` | 행 ID (문자열). 모든 파일이 이 값으로 연결된다 |
| `_actual` | 실제 정답. **불량 = 1, 양품 = 0** 으로 통일 (원래 값은 `bundle.json`의 `target`) |
| `_split` | `train` 또는 `test`. **성능은 test 행으로만 계산한다** |
| `_proba__<모델>` | Colab에서 계산한 불량 확률. 대시보드가 다시 계산한 값과 비교하는 기준 |
| `_anomaly` | Colab에서 계산한 이상 점수 (클수록 이상, 0보다 크면 이상). 이상 탐지 모델이 있을 때만 |

## model_input.csv

`_id` + 모델 입력 컬럼. 결측 채우기, 특징 만들기 등 전처리가 끝난 값이다.
`models/*.pkl`은 이 컬럼을 그대로 받아 예측한다. 대시보드는 전처리를 다시 하지 않는다.

## columns.json

```json
{"torque_nm": {"name": "토크", "unit": "Nm", "role": "feature", "in_data": true, "in_model_input": true}}
```

| 역할(`role`) | 뜻 |
|---|---|
| `id` | 행 번호·제품 번호 |
| `time` | 시각 또는 순서 (관리도·추이·재생에 사용) |
| `group` | 제품 등급·라인처럼 묶어 볼 컬럼 |
| `feature` | 모델 입력 |
| `target` | 정답 |
| `leak` | 정답을 미리 알려 주는 컬럼 (예: 고장 원인). 화면 분석에는 써도 되지만 모델 입력에는 쓰지 않는다 |
| `other` | 그 밖의 컬럼 |

## bundle.json

| 항목 | 뜻 |
|---|---|
| `format_version` | `2` |
| `dataset` | `name`, `description`, `source`, `target_description` |
| `target` | `column`(원래 정답 컬럼), `positive_value`(원래 불량 값), `label_names`(`{"0": "양품", "1": "불량"}` 등) |
| `id_column`, `time_column` | 없으면 `null` |
| `split` | train·test 행 수 |
| `threshold`, `threshold_note` | 기본 불량 판정 기준과 정한 방법 |
| `models[]` | `name`, `estimator`, `file`, `predictable`(pkl로 예측 가능 여부), `metrics_test`(test 성능), `shap`(파일·값 단위), `native_file`(XGBoost 모델만, `models/<이름>.ubj`. 없으면 키 없음) |
| `anomaly` | `estimator`, `file`, `threshold`(이상 판정 기준, 기본 0), `anomaly_rate_test`. 없으면 `null` |
| `versions` | Colab의 Python·scikit-learn·xgboost·numpy·pandas 버전. 대시보드가 내 PC 버전과 비교한다 |

- `predictable: false`인 모델(예: LSTM)은 pkl 없이 `_proba__<모델>` 열만 있다. 결과 보기 전용이다.
- `native_file`이 있으면 대시보드는 그 `.ubj`로 모델을 연다(XGBoost 자체 형식이라 Linux(Colab)에서 저장해도 Windows에서 열린다). 없거나 열리지 않으면 `file`(pkl)로 연다. 예전 묶음(키 없음)도 그대로 열린다.
- SHAP 값의 단위(`shap.space`): RF는 `probability`(확률), XGBoost는 `log_odds`. 크기 비교는 같은 모델 안에서만 한다.
