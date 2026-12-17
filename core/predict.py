"""모델 파일(pkl) 불러오기와 예측. Bundle이 내부에서 쓴다."""
from __future__ import annotations

import threading
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

# Streamlit은 탭·자동 갱신마다 따로 실행된다. 두 곳에서 같은 순간에 모델을 처음 열면
# scikit-learn을 동시에 불러오다 멈출 수 있어(_DeadlockError), 모델은 한 번에 하나씩 연다.
_LOAD_LOCK = threading.RLock()


@lru_cache(maxsize=16)
def _load(path: str, mtime: float):
    return joblib.load(path)


def load(path: Path):
    """pkl을 한 번만 연다 (파일이 바뀌면 다시 연다)."""
    with _LOAD_LOCK:
        return _load(str(path), path.stat().st_mtime)


@lru_cache(maxsize=16)
def _load_native(path: str, mtime: float):
    from xgboost import XGBClassifier
    model = XGBClassifier()
    model.load_model(path)
    return model


def load_native(path: Path):
    """XGBoost 자체 형식(.ubj)으로 저장한 분류 모델을 연다. 어느 OS에서 저장했든 열린다."""
    with _LOAD_LOCK:
        return _load_native(str(path), path.stat().st_mtime)


def proba(estimator, X: pd.DataFrame) -> np.ndarray:
    """불량(1) 확률. 묶음의 정답은 0/1로 통일되어 있으므로 classes_에서 1의 위치를 찾는다."""
    p = estimator.predict_proba(X)
    classes = list(getattr(estimator, "classes_", [0, 1]))
    return p[:, classes.index(1)]


def anomaly_score(estimator, X: pd.DataFrame) -> np.ndarray:
    """이상 점수 (클수록 이상). IsolationForest의 decision_function에 -를 붙인 값."""
    return -estimator.decision_function(X)


def local_versions() -> dict[str, str | None]:
    out = {}
    for pkg in ("scikit-learn", "xgboost", "numpy", "pandas"):
        # Windows는 같은 xgboost를 xgboost-cpu라는 이름으로 설치한다
        for name in (pkg, "xgboost-cpu") if pkg == "xgboost" else (pkg,):
            try:
                out[pkg] = version(name)
                break
            except PackageNotFoundError:
                out[pkg] = None
    return out
