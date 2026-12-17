"""판정과 성능 지표. 불량 = 1 기준."""
from __future__ import annotations

import numpy as np
import pandas as pd


def classify(proba, threshold: float) -> np.ndarray:
    """확률이 기준 이상이면 불량(1)."""
    return (np.asarray(proba) >= threshold).astype(int)


def confusion(y_true, pred) -> dict:
    """혼동행렬 네 칸. tp 찾은 불량 · fn 놓친 불량 · fp 오경보 · tn 맞힌 양품."""
    y, p = np.asarray(y_true), np.asarray(pred)
    return {"tn": int(((p == 0) & (y == 0)).sum()), "fp": int(((p == 1) & (y == 0)).sum()),
            "fn": int(((p == 0) & (y == 1)).sum()), "tp": int(((p == 1) & (y == 1)).sum())}


def scores(y_true, proba, threshold: float) -> dict:
    """정확도·정밀도·재현율·F1·ROC-AUC와 혼동행렬. 분모가 0이면 0으로 둔다."""
    y = np.asarray(y_true)
    c = confusion(y, classify(proba, threshold))
    tp, fp, fn, tn = c["tp"], c["fp"], c["fn"], c["tn"]
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    auc = None
    if len(np.unique(y)) == 2 and len(np.unique(np.asarray(proba))) > 1:
        from sklearn.metrics import roc_auc_score
        auc = float(roc_auc_score(y, proba))
    return {"threshold": float(threshold), "n": int(len(y)), "accuracy": (tp + tn) / len(y) if len(y) else 0.0,
            "precision": precision, "recall": recall, "f1": f1, "roc_auc": auc,
            "predicted_positive": tp + fp, **c}


def threshold_curve(y_true, proba, steps: int = 99) -> pd.DataFrame:
    """판정 기준별 정밀도·재현율·F1·오경보·놓친 불량 표."""
    rows = [scores(y_true, proba, t) for t in np.linspace(0.01, 0.99, steps)]
    return pd.DataFrame(rows)[["threshold", "precision", "recall", "f1", "fp", "fn", "tp", "predicted_positive"]]
