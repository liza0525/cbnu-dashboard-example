"""공정 모니터링 재료: 관리도, 세 신호(불량 확률·이상 점수·관리도 이탈) → 정상/주의/위험, 재생.

화면을 어떻게 그릴지는 정하지 않는다. 숫자와 표만 돌려준다.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

LEVELS = ["정상", "주의", "위험"]


# ------------------------------------------------------------------ 관리도 (SPC)
def control_limits(bundle, cols: list[str] | None = None, k: float = 3.0) -> pd.DataFrame:
    """관리한계 = 학습(train) 양품 행의 평균 ± k·표준편차.
    cols를 안 주면 원래 단위로 볼 수 있는 숫자 입력 컬럼 전부. index = 컬럼, 열 = center, sigma, lcl, ucl."""
    base = bundle.rows("train")
    base = base[base["_actual"] == 0]
    if cols is None:
        cols = [c for c in bundle.cols("feature", in_data=True) if pd.api.types.is_numeric_dtype(bundle.data[c])]
    center, sigma = base[cols].mean(), base[cols].std()
    return pd.DataFrame({"center": center, "sigma": sigma, "lcl": center - k * sigma, "ucl": center + k * sigma})


def out_of_control(bundle, limits: pd.DataFrame, split: str | None = "test") -> pd.DataFrame:
    """행 × 컬럼 이탈 여부(True = 관리한계 밖). index = _id"""
    values = bundle.rows(split)[limits.index]
    return (values.lt(limits["lcl"], axis=1) | values.gt(limits["ucl"], axis=1))


# ------------------------------------------------------------------ 알림 기준
@dataclass
class AlertRules:
    """세 신호의 주의/위험 기준. None이면 그 신호는 판정에 쓰지 않는다."""
    proba_warn: float | None = 0.3
    proba_danger: float | None = 0.5
    anomaly_warn: float | None = 0.0
    anomaly_danger: float | None = 0.1
    spc_warn: int | None = 1          # 관리한계를 벗어난 센서 수
    spc_danger: int | None = 3


def default_rules(bundle) -> AlertRules:
    """묶음에 맞춘 시작값 (학생이 바꿔 가며 설계하는 출발점).
    - 불량 확률: 위험 = 기본 판정 기준, 주의 = 그 절반
    - 이상 점수·관리도 이탈 수: 학습(train) 양품 행에서 상위 5%가 주의, 상위 1%가 위험이 되는 값
      (센서 수·데이터마다 정상 범위가 달라서 고정값 대신 데이터로 정한다)"""
    thr = bundle.threshold
    good = bundle.rows("train")
    good_ids = good.index[good["_actual"] == 0]
    rules = AlertRules(proba_warn=round(thr / 2, 2), proba_danger=thr, anomaly_warn=None, anomaly_danger=None)
    if bundle.has_anomaly:
        score = bundle.anomaly_score("train").loc[good_ids]
        rules.anomaly_warn, rules.anomaly_danger = (round(float(score.quantile(q)), 3) for q in (0.95, 0.99))
    limits = control_limits(bundle)
    if len(limits):
        count = out_of_control(bundle, limits, "train").loc[good_ids].sum(axis=1)
        rules.spc_warn = max(1, int(np.ceil(count.quantile(0.95))))
        rules.spc_danger = max(rules.spc_warn + 1, int(np.ceil(count.quantile(0.99))))
    return rules


def _level(value, warn, danger) -> np.ndarray:
    v = np.asarray(value, dtype=float)
    out = np.zeros(len(v), dtype=int)
    if warn is not None:
        out[v >= warn] = 1
    if danger is not None:
        out[v >= danger] = 2
    return out


def alert_table(bundle, rules: AlertRules | None = None, model: str | None = None,
                split: str | None = "test", limits: pd.DataFrame | None = None) -> pd.DataFrame:
    """행마다 세 신호와 최종 단계. 열: proba, anomaly, spc_count, level(0/1/2), level_name, reasons.
    최종 단계 = 세 신호 중 가장 높은 단계. index = _id"""
    rules = rules or default_rules(bundle)
    ids = bundle.rows(split).index
    out = pd.DataFrame(index=ids)
    out["proba"] = bundle.proba(model, split)
    levels = {"불량 확률": _level(out["proba"], rules.proba_warn, rules.proba_danger)}

    anomaly = bundle.anomaly_score(split)
    out["anomaly"] = anomaly if anomaly is not None else np.nan
    if anomaly is not None:
        levels["이상 점수"] = _level(out["anomaly"], rules.anomaly_warn, rules.anomaly_danger)

    limits = control_limits(bundle) if limits is None else limits
    out["spc_count"] = out_of_control(bundle, limits, split).sum(axis=1) if len(limits) else 0
    levels["관리도 이탈"] = _level(out["spc_count"], rules.spc_warn, rules.spc_danger)

    stacked = np.vstack(list(levels.values()))
    out["level"] = stacked.max(axis=0)
    out["level_name"] = [LEVELS[i] for i in out["level"]]
    names = list(levels)
    out["reasons"] = [", ".join(n for n, lv in zip(names, col) if lv > 0) for col in stacked.T]
    return out


# ------------------------------------------------------------------ 재생 (한 건씩 흘려보내기)
def replay(bundle, step: int, window: int | None = None, split: str | None = "test") -> list[str]:
    """시간 순서로 처음부터 step번째까지 들어온 _id 목록. window를 주면 최근 window건만.
    페이지에서 step을 1씩 늘리며 다시 그리면 데이터가 들어오는 것처럼 보인다."""
    ids = bundle.ordered_ids(split)
    step = max(0, min(step, len(ids)))
    start = 0 if window is None else max(0, step - window)
    return ids[start:step]
