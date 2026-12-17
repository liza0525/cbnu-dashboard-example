"""결과물 묶음(형식 v2) 불러오기와 Bundle 객체.

페이지는 이 객체를 통해서만 데이터·모델·지표에 접근한다. 형식: docs/bundle-format.md
"""
from __future__ import annotations

import json
import os
import shutil
import zipfile
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import numpy as np
import pandas as pd

from . import metrics as _metrics
from . import predict as _predict

ROOT = Path(__file__).resolve().parent.parent
BUNDLE_DIR = ROOT / "bundle"
EXAMPLES_DIR = ROOT / "examples"
DEFAULT_EXAMPLE = "secom"
FORMAT_VERSION = 2


class BundleError(Exception):
    """묶음을 쓸 수 없을 때. 메시지는 화면에 그대로 보여 줄 수 있는 한국어 문장이다."""


@dataclass
class ModelInfo:
    name: str
    estimator: str
    file: str | None
    predictable: bool
    metrics_test: dict
    shap: dict | None = None
    native_file: str | None = None   # XGBoost 자체 형식(.ubj). 있으면 pkl 대신 이걸로 연다


@dataclass
class Check:
    name: str
    status: str          # "ok" | "warn" | "fail"
    message: str


# ------------------------------------------------------------------ 위치 찾기
ZIP_STAMP = ".zip_source"    # 풀어 둔 폴더에 어느 zip(이름·크기·수정 시각)에서 나왔는지 적어 둔다


def _is_bundle_zip(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as zf:
            return any(Path(n).name == "bundle.json" for n in zf.namelist())
    except zipfile.BadZipFile:
        return False


def _unzip(zip_path: Path) -> Path:
    """zip을 같은 이름의 폴더에 푼다. 같은 이름으로 새 zip을 넣었으면 예전 폴더를 지우고 다시 푼다."""
    target = zip_path.parent / zip_path.stem
    st = zip_path.stat()
    stamp = f"{zip_path.name}|{st.st_size}|{st.st_mtime_ns}"
    mark = target / ZIP_STAMP
    if mark.exists() and mark.read_text(encoding="utf-8") == stamp:
        return target
    if target.exists():
        shutil.rmtree(target)
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(target)
    mark.write_text(stamp, encoding="utf-8")
    return target


def _find_bundle_root(folder: Path) -> Path | None:
    """bundle/ 안에서 bundle.json이 있는 폴더를 찾는다. zip이 있으면 풀어 준다."""
    if not folder.exists():
        return None
    if (folder / "bundle.json").exists():
        return folder
    # zip이 기준이다: 예전에 풀어 둔 폴더보다 zip을, 여러 개면 가장 최근 것을 쓴다
    zips = sorted(folder.glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    bundle_zips = [z for z in zips if _is_bundle_zip(z)]
    if bundle_zips:
        return _find_bundle_root(_unzip(bundle_zips[0]))
    for sub in sorted(p for p in folder.iterdir() if p.is_dir()):    # 직접 압축을 푼 경우
        if (sub / "bundle.json").exists():
            return sub
    if zips:
        raise BundleError(f"bundle 폴더의 zip({', '.join(z.name for z in zips)})에 결과물(bundle.json)이 없습니다. "
                          "4일차 마지막 셀에서 받은 R04_bundle.zip을 넣었는지 확인해 주세요.")
    return None


def locate() -> tuple[Path, bool]:
    """(묶음 폴더, 예시 여부). 순서: 환경변수 BUNDLE_DIR → bundle/ → examples/<기본 예시>."""
    env = os.environ.get("BUNDLE_DIR")
    if env:
        path = Path(env)
        if not path.is_absolute():
            path = ROOT / path
        found = _find_bundle_root(path)
        if found is None:
            raise BundleError(f"BUNDLE_DIR({env})에서 bundle.json을 찾지 못했습니다.")
        return found, found.is_relative_to(EXAMPLES_DIR)
    found = _find_bundle_root(BUNDLE_DIR)
    if found is not None:
        return found, False
    example = EXAMPLES_DIR / DEFAULT_EXAMPLE
    if (example / "bundle.json").exists():
        return example, True
    raise BundleError("bundle/ 폴더에 Colab에서 받은 결과물이 없고, 예시 데이터도 찾지 못했습니다.")


def list_examples() -> list[str]:
    return sorted(p.name for p in EXAMPLES_DIR.iterdir() if (p / "bundle.json").exists()) if EXAMPLES_DIR.exists() else []


# ------------------------------------------------------------------ Bundle
@dataclass
class Bundle:
    path: Path
    is_example: bool = False
    meta: dict = field(default_factory=dict)
    columns: dict = field(default_factory=dict)

    # ---------------- 불러오기
    @classmethod
    def load(cls, path: Path | str | None = None) -> "Bundle":
        if path is None:
            path, is_example = locate()
        else:
            path, is_example = Path(path), Path(path).resolve().is_relative_to(EXAMPLES_DIR)
        missing = [f for f in ("bundle.json", "columns.json", "data.csv", "model_input.csv") if not (path / f).exists()]
        if missing:
            raise BundleError(f"결과물에 꼭 필요한 파일이 없습니다: {', '.join(missing)}")
        meta = json.loads((path / "bundle.json").read_text(encoding="utf-8"))
        if meta.get("format_version") != FORMAT_VERSION:
            raise BundleError(f"결과물 형식 버전이 다릅니다 (필요: {FORMAT_VERSION}, 받은 것: {meta.get('format_version')}). "
                              "4일차 마지막 셀을 최신 버전으로 다시 실행해 주세요.")
        columns = json.loads((path / "columns.json").read_text(encoding="utf-8"))
        return cls(path=path, is_example=is_example, meta=meta, columns=columns)

    # ---------------- 기본 정보
    @property
    def name(self) -> str:
        return self.meta["dataset"]["name"]

    @property
    def description(self) -> str:
        return self.meta["dataset"].get("description", "")

    @property
    def source(self) -> str:
        return self.meta["dataset"].get("source", "")

    @property
    def target_description(self) -> str:
        return self.meta["dataset"].get("target_description", "")

    @property
    def label_names(self) -> dict[int, str]:
        """{0: "양품", 1: "불량"} — 데이터셋마다 이름이 다를 수 있다."""
        names = self.meta["target"].get("label_names", {})
        return {0: names.get("0", "양품"), 1: names.get("1", "불량")}

    @property
    def threshold(self) -> float:
        """기본 불량 판정 기준 (Colab에서 정한 값). 0.5로 고정하지 말고 이 값에서 시작한다."""
        return float(self.meta["threshold"])

    @property
    def time_column(self) -> str | None:
        return self.meta.get("time_column")

    @property
    def id_column(self) -> str | None:
        return self.meta.get("id_column")

    @cached_property
    def models(self) -> list[ModelInfo]:
        return [ModelInfo(**{k: m.get(k) for k in ModelInfo.__dataclass_fields__}) for m in self.meta["models"]]

    @property
    def model_names(self) -> list[str]:
        return [m.name for m in self.models]

    def model(self, name: str | None = None) -> ModelInfo:
        """이름으로 모델 정보 찾기. 이름이 없으면 첫 번째 모델."""
        if name is None:
            return self.models[0]
        for m in self.models:
            if m.name == name:
                return m
        raise KeyError(f"모델 '{name}'이 없습니다. 있는 모델: {self.model_names}")

    @property
    def has_anomaly(self) -> bool:
        return bool(self.meta.get("anomaly"))

    @property
    def anomaly_threshold(self) -> float:
        return float(self.meta["anomaly"]["threshold"]) if self.has_anomaly else 0.0

    # ---------------- 데이터
    @cached_property
    def data(self) -> pd.DataFrame:
        """원본 전체 행 + 예약 컬럼(_actual, _split, _proba__*, _anomaly). index = _id"""
        df = pd.read_csv(self.path / "data.csv", encoding="utf-8", dtype={"_id": str}, low_memory=False)
        if self.time_column and self.time_column in df.columns and not pd.api.types.is_numeric_dtype(df[self.time_column]):
            df[self.time_column] = pd.to_datetime(df[self.time_column], errors="coerce")
        return df.set_index("_id", drop=False)

    @cached_property
    def model_input(self) -> pd.DataFrame:
        """모델에 넣는 입력 전체 행 (전처리 끝난 값). index = _id"""
        df = pd.read_csv(self.path / "model_input.csv", encoding="utf-8", dtype={"_id": str})
        return df.set_index("_id")

    def rows(self, split: str | None = None) -> pd.DataFrame:
        """split=None이면 전체, "train" 또는 "test"면 그 행만."""
        if split is None:
            return self.data
        if split not in ("train", "test"):
            raise ValueError('split은 None, "train", "test" 중 하나입니다.')
        return self.data[self.data["_split"] == split]

    def actual(self, split: str | None = None) -> pd.Series:
        """실제 정답 (불량 = 1)."""
        return self.rows(split)["_actual"]

    def ordered_ids(self, split: str | None = "test") -> list[str]:
        """시간 순서(없으면 원래 행 순서)로 정렬한 _id 목록. 추이·재생에 쓴다."""
        df = self.rows(split)
        if self.time_column and self.time_column in df.columns:
            df = df.sort_values(self.time_column, kind="stable")
        return df.index.tolist()

    # ---------------- 컬럼 (데이터 사전)
    def cols(self, role: str, *, in_data: bool | None = None) -> list[str]:
        """역할별 컬럼 목록. role: id / time / group / feature / target / leak / other.
        in_data=True면 data.csv에 있는(원래 단위로 볼 수 있는) 컬럼만."""
        out = [c for c, info in self.columns.items() if info["role"] == role]
        if in_data is not None:
            out = [c for c in out if self.columns[c].get("in_data", True) == in_data]
        return out

    @property
    def features(self) -> list[str]:
        """모델 입력 컬럼 (model_input.csv 순서)."""
        return list(self.model_input.columns)

    def name_of(self, col: str) -> str:
        """화면에 보일 한국어 이름. 사전에 없으면 컬럼명 그대로."""
        return self.columns.get(col, {}).get("name") or col

    def unit_of(self, col: str) -> str | None:
        return self.columns.get(col, {}).get("unit")

    def label(self, col: str) -> str:
        """이름 + 단위. 예: "토크 (Nm)" """
        unit = self.unit_of(col)
        return f"{self.name_of(col)} ({unit})" if unit else self.name_of(col)

    # ---------------- 예측 (pkl로 계산)
    def proba(self, model: str | None = None, split: str | None = None) -> pd.Series:
        """불량 확률. pkl로 다시 계산한 값 (pkl이 없는 모델은 저장된 값). index = _id"""
        info = self.model(model)
        ids = self.rows(split).index
        if not info.predictable:
            return self.data.loc[ids, f"_proba__{info.name}"].rename(info.name)
        return self._proba_all(info.name).loc[ids]

    def _proba_all(self, name: str) -> pd.Series:
        cache = self.__dict__.setdefault("_proba_cache", {})
        if name not in cache:
            info = self.model(name)
            cache[name] = pd.Series(_predict.proba(self._estimator(info), self.model_input),
                                    index=self.model_input.index, name=name)
        return cache[name]

    def predict_rows(self, rows: pd.DataFrame, model: str | None = None) -> np.ndarray:
        """새 입력(model_input과 같은 컬럼)의 불량 확률. 값을 바꿔 보거나 새 데이터가 들어올 때 쓴다."""
        info = self.model(model)
        if not info.predictable:
            raise BundleError(f"{info.name} 모델은 결과 보기 전용이라 새로 예측할 수 없습니다.")
        return _predict.proba(self._estimator(info), rows[self.features])

    def what_if(self, row_id: str, changes: dict, model: str | None = None) -> tuple[float, float]:
        """한 행의 입력 값 일부를 바꿨을 때 (바꾸기 전 확률, 바꾼 뒤 확률). 모델은 다시 학습하지 않는다."""
        before = self.model_input.loc[[row_id]]
        unknown = [c for c in changes if c not in before.columns]
        if unknown:
            raise KeyError(f"모델 입력에 없는 컬럼입니다: {unknown}")
        after = before.copy()
        for col, value in changes.items():
            after[col] = value
        return float(self.predict_rows(before, model)[0]), float(self.predict_rows(after, model)[0])

    def anomaly_score(self, split: str | None = None) -> pd.Series | None:
        """이상 점수 (클수록 이상, anomaly_threshold보다 크면 이상). 이상 탐지 모델이 없으면 None."""
        if not self.has_anomaly:
            return None
        cache = self.__dict__.setdefault("_proba_cache", {})
        if "_anomaly" not in cache:
            est = _predict.load(self.path / self.meta["anomaly"]["file"])
            cache["_anomaly"] = pd.Series(_predict.anomaly_score(est, self.model_input),
                                          index=self.model_input.index, name="anomaly")
        return cache["_anomaly"].loc[self.rows(split).index]

    def _estimator(self, info: ModelInfo):
        # Linux(Colab)에서 저장한 XGBoost pkl은 Windows에서 열리지 않는다 → .ubj가 있으면 그걸로 연다
        if info.native_file and (self.path / info.native_file).exists():
            try:
                return _predict.load_native(self.path / info.native_file)
            except Exception:
                pass   # 열리지 않으면 예전처럼 pkl로
        return _predict.load(self.path / info.file)

    # ---------------- 성능 (test 행만)
    def evaluate(self, model: str | None = None, threshold: float | None = None) -> dict:
        """test 행의 성능. 학습(train) 행으로는 계산하지 않는다 (점수가 부풀려지므로)."""
        thr = self.threshold if threshold is None else threshold
        return _metrics.scores(self.actual("test"), self.proba(model, "test"), thr)

    def threshold_curve(self, model: str | None = None, steps: int = 99) -> pd.DataFrame:
        """판정 기준을 0.01~0.99로 바꿔 가며 test 성능을 계산한 표."""
        return _metrics.threshold_curve(self.actual("test"), self.proba(model, "test"), steps)

    def baseline(self) -> dict:
        """"모두 양품"이라고 답하는 기준모델의 test 성능. 내 모델과 비교용."""
        y = self.actual("test")
        return _metrics.scores(y, pd.Series(0.0, index=y.index), 0.5)

    # ---------------- 설명 (SHAP)
    def shap(self, model: str | None = None) -> pd.DataFrame | None:
        """test 행의 SHAP 값 (index = _id, 컬럼 = 모델 입력). Colab에서 계산해 온 값. 없으면 None."""
        info = self.model(model)
        if not info.shap:
            return None
        cache = self.__dict__.setdefault("_shap_cache", {})
        if info.name not in cache:
            cache[info.name] = pd.read_csv(self.path / info.shap["file"], dtype={"_id": str}).set_index("_id")
        return cache[info.name]

    def importance(self, model: str | None = None) -> pd.Series:
        """변수 중요도 (큰 순서). SHAP이 있으면 |SHAP| 평균, 없으면 모델의 feature_importances_."""
        values = self.shap(model)
        if values is not None:
            return values.abs().mean().sort_values(ascending=False).rename("importance")
        info = self.model(model)
        est = self._estimator(info) if info.predictable else None
        if est is not None and hasattr(est, "feature_importances_"):
            return pd.Series(est.feature_importances_, index=self.features, name="importance").sort_values(ascending=False)
        return pd.Series(dtype=float, name="importance")

    # ---------------- 상태 점검
    def checks(self) -> list[Check]:
        """버전·재현 점검. 첫 페이지에 보여 준다."""
        out = []
        local = _predict.local_versions()
        trained = self.meta.get("versions", {})
        for pkg in ("scikit-learn", "xgboost"):
            want, have = trained.get(pkg), local.get(pkg)
            if want is None:
                continue
            if have is None:
                out.append(Check(f"{pkg} 버전", "fail", f"Colab은 {want}인데 이 PC에 설치되어 있지 않습니다."))
            elif have != want:
                out.append(Check(f"{pkg} 버전", "warn", f"Colab {want} / 이 PC {have} — 예측이 달라질 수 있습니다."))
            else:
                out.append(Check(f"{pkg} 버전", "ok", f"{have} (Colab과 같음)"))
        for info in self.models:
            if not info.predictable:
                out.append(Check(f"{info.name} 예측", "warn", "모델 파일 없이 결과만 있음 (결과 보기 전용)"))
                continue
            try:
                gap = float((self._proba_all(info.name) - self.data[f"_proba__{info.name}"]).abs().max())
            except Exception as e:
                out.append(Check(f"{info.name} 예측", "fail", f"모델 파일을 열지 못했습니다: {type(e).__name__}: {e}"))
                continue
            if gap <= 1e-6:
                out.append(Check(f"{info.name} 예측", "ok", "Colab 결과와 같음"))
            else:
                out.append(Check(f"{info.name} 예측", "fail", f"Colab 결과와 다름 (최대 차이 {gap:.3g}) — 버전을 확인하세요."))
        if self.has_anomaly:
            try:
                gap = float((self.anomaly_score() - self.data["_anomaly"]).abs().max())
                status = "ok" if gap <= 1e-6 else "fail"
                out.append(Check("이상 점수", status, "Colab 결과와 같음" if status == "ok" else f"Colab 결과와 다름 (최대 차이 {gap:.3g})"))
            except Exception as e:
                out.append(Check("이상 점수", "fail", f"이상 탐지 모델을 열지 못했습니다: {type(e).__name__}"))
        return out
