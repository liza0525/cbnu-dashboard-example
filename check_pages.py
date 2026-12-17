"""페이지 자동 점검. 화면을 실제로 한 번 실행해 오류가 나는지, 규칙을 어긴 코드가 있는지 본다.

실행 (프로젝트 폴더에서, Windows는 .venv\\Scripts\\python):
    .venv/bin/python check_pages.py pages/10_감시.py   # 방금 만든·고친 페이지 하나 (보통 이것만)
    .venv/bin/python check_pages.py                   # 모든 페이지
    .venv/bin/python check_pages.py --all             # 모든 페이지 × 예시 데이터 전부 (발표 전·템플릿 점검용)

점검하는 것
  1. 규칙: AGENTS.md에서 금지한 코드(파일 직접 읽기, 데이터셋 이름 분기, 재학습, 0.5 고정 등)가 있는지
  2. 실행: 내 결과물(bundle/, 비어 있으면 기본 예시)로 페이지를 실행해 오류(예외, st.error)가 나는지
     --all이면 예시 3종(시간 컬럼이 없는 것 포함) + 이상 탐지 모델이 없는 데이터 + 내 결과물로, ui 화면 블록까지.
     데이터가 여러 개면 컴퓨터 코어 수에 맞춰 동시에 돌린다.
한계: 기본 선택값으로 한 번만 실행한다. 버튼을 누른 뒤나 실시간 재생이 진행된 뒤의 화면은 보지 않는다.
"""
from __future__ import annotations

import json
import logging
from concurrent.futures import ProcessPoolExecutor
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
logging.disable(logging.CRITICAL)         # Streamlit 자체 로그는 숨기고 아래 표로만 보여 준다

import streamlit as st  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

from core.bundle import BUNDLE_DIR, EXAMPLES_DIR, BundleError, _find_bundle_root, list_examples, locate  # noqa: E402

TIMEOUT = 20                       # 페이지 하나를 한 번 실행하는 데 기다리는 최대 시간(초)
MAX_WORKERS = 4                    # 동시에 돌리는 최대 개수 (메모리를 생각해 4개까지)
NO_ANOMALY_FROM = "hydraulic-systems"   # 이 예시를 복사해 이상 탐지 모델만 뺀 데이터를 만든다


# ------------------------------------------------------------------ 점검에 쓰는 데이터
def no_anomaly_copy(tmp: Path) -> Path | None:
    """예시 하나를 임시 폴더에 복사하고 이상 탐지 모델만 뺀다 (이상 탐지가 없는 학생 결과물 흉내)."""
    import pandas as pd

    src = EXAMPLES_DIR / NO_ANOMALY_FROM
    if not (src / "bundle.json").exists():
        return None
    dst = tmp / f"{NO_ANOMALY_FROM}-이상탐지없음"
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("anomaly.pkl"))
    meta = json.loads((dst / "bundle.json").read_text(encoding="utf-8"))
    meta["anomaly"] = None
    (dst / "bundle.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    data = pd.read_csv(dst / "data.csv", low_memory=False)
    data.drop(columns=["_anomaly"], errors="ignore").to_csv(dst / "data.csv", index=False)
    return dst


def all_targets(tmp: Path) -> list[tuple[str, Path]]:
    out = [(f"예시 {name}", EXAMPLES_DIR / name) for name in list_examples()]
    extra = no_anomaly_copy(tmp)
    if extra is not None:
        out.append((f"예시 {extra.name}", extra))
    mine = _find_bundle_root(BUNDLE_DIR)
    if mine is not None:
        out.append(("내 결과물 bundle/", mine))
    return out


def my_target() -> tuple[str, Path]:
    """기본 점검 대상: 앱이 실제로 여는 결과물 (bundle/, 비어 있으면 기본 예시)."""
    path, is_example = locate()
    return (f"예시 {path.name} (bundle/이 비어 있음)" if is_example else "내 결과물 bundle/"), path


def use_bundle(path: Path) -> None:
    os.environ["BUNDLE_DIR"] = str(path)
    st.cache_resource.clear()
    st.cache_data.clear()


# ------------------------------------------------------------------ 1. 실행
def run_script(at: AppTest) -> str | None:
    """실행하고 문제가 있으면 첫 줄을 돌려준다. 문제 없으면 None."""
    try:
        at.run()
    except Exception as e:  # 시간 초과 등
        if "timeout" in type(e).__name__.lower() or "timed out" in str(e).lower():
            return f"{TIMEOUT}초 안에 끝나지 않음 — 실시간 재생 등으로 멈추지 않는 페이지일 수 있음"
        return f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}"
    if at.exception:
        return "오류: " + at.exception[0].value.strip().splitlines()[-1][:200]
    if at.error:
        return "화면 오류 메시지: " + str(at.error[0].value).splitlines()[0][:200]
    return None


def run_page(page: Path) -> str | None:
    return run_script(AppTest.from_file(str(page), default_timeout=TIMEOUT))


BLOCKS_SCRIPT = """
import ui
from ui import blocks
from core import get_bundle
b = get_bundle()
blocks.demo_all(b)
"""


def run_blocks() -> str | None:
    return run_script(AppTest.from_string(BLOCKS_SCRIPT, default_timeout=TIMEOUT))


# ------------------------------------------------------------------ 2. 규칙 (코드를 읽어서)
# (찾을 패턴, 설명, 실패 여부) — 실패는 꼭 고쳐야 하고, 경고는 확인해 보고 고친다
RULES = [
    (r"read_csv\s*\(|read_excel\s*\(|joblib\.load|pickle\.load|open\s*\([^)]*(bundle|examples)",
     "파일·모델을 직접 읽음 → core(get_bundle) 기능을 쓰세요", True),
    (r"(\"|')(SECOM|AI4I|Hydraulic|secom|ai4i|hydraulic)[^\"']*(\"|')\s*(in|==)|b\.name\s*==|in\s+b\.name",
     "데이터셋 이름으로 분기함 → b.cols(역할), b.time_column, b.has_anomaly로 확인하세요", True),
    (r"\w*(thr|threshold|기준)\w*\s*=\s*0\.5\b|>=?\s*0\.5\b",
     "판정 기준을 0.5로 고정한 것 같음 → b.threshold에서 시작하세요", False),
    (r"use_container_width", "use_container_width 대신 width=\"stretch\"를 쓰세요", False),
    (r"\.fit\s*\(", "모델을 다시 학습하는 것 같음 → 학습은 Colab에서만 합니다", True),
]
TITLE_RE = re.compile(r"#\s*페이지 이름\s*:\s*\S")


def code_lines(src: str) -> list[tuple[int, str]]:
    """주석과 독스트링 줄을 뺀 코드 줄 (줄 번호, 내용)."""
    out, in_doc = [], False
    for i, line in enumerate(src.splitlines(), 1):
        s = line.strip()
        if s.startswith(('"""', "'''")):
            if not (len(s) > 3 and s.endswith(s[:3])):
                in_doc = not in_doc
            continue
        if in_doc or s.startswith("#"):
            continue
        out.append((i, line.split("  #")[0]))
    return out


def lint(page: Path) -> list[tuple[bool, str]]:
    src = page.read_text(encoding="utf-8")
    found = []
    if not TITLE_RE.match(src.splitlines()[0] if src else ""):
        found.append((False, "첫 줄에 '# 페이지 이름: ○○'이 없음 → 메뉴에 파일 이름이 그대로 보입니다"))
    lines = code_lines(src)
    for pattern, msg, fatal in RULES:
        hits = [n for n, line in lines if re.search(pattern, line)]
        if hits:
            found.append((fatal, f"{msg} ({', '.join(map(str, hits[:5]))}번째 줄)"))
    charts = []
    for k, (n, line) in enumerate(lines):
        if re.search(r"st\.(plotly_chart|dataframe|data_editor)\s*\(", line):
            call, depth = "", 0
            for _, nxt in lines[k:]:          # 여러 줄에 걸친 호출은 괄호가 닫힐 때까지 모은다
                call += nxt
                depth += nxt.count("(") - nxt.count(")")
                if depth <= 0:
                    break
            if "key=" not in call:
                charts.append(n)
    if charts:
        found.append((False, f"차트·표에 key가 없음 → 고정 key를 주세요 ({', '.join(map(str, charts[:5]))}번째 줄)"))
    return found


# ------------------------------------------------------------------ 실행
def run_target(path: str, pages: list[str], with_blocks: bool) -> list[tuple[str, float, str | None]]:
    """결과물 하나로 페이지들을 차례로 실행한다 (따로 띄운 프로세스에서도 불린다)."""
    use_bundle(Path(path))
    out = []
    jobs = [(Path(p).name, lambda p=p: run_page(Path(p))) for p in pages]
    if with_blocks:
        jobs.append(("ui 화면 블록", run_blocks))
    for name, job in jobs:
        t0 = time.time()
        problem = job()
        out.append((name, time.time() - t0, problem))
    return out


def worker_count(n_jobs: int) -> int:
    """코어 수 - 1개, 최대 MAX_WORKERS개. 할 일이 하나면 따로 띄우지 않는다."""
    return max(1, min(n_jobs, (os.cpu_count() or 2) - 1, MAX_WORKERS))


def main(argv: list[str]) -> int:
    full = "--all" in argv
    args = [a for a in argv if a != "--all"]
    pages = [ROOT / a for a in args] if args else sorted((ROOT / "pages").glob("*.py"))
    missing = [p for p in pages if not p.exists()]
    if missing:
        print("[오류] 파일이 없습니다:", ", ".join(str(p) for p in missing))
        return 2
    t_start = time.time()
    failed = warned = 0
    print(f"페이지 점검: {len(pages)}개 페이지{' · 전체 데이터' if full else ''}\n")

    print("■ 규칙 점검 (코드 읽기)")
    for page in pages:
        problems = lint(page)
        if not problems:
            print(f"  ✅ {page.name}")
        for fatal, msg in problems:
            print(f"  {'❌' if fatal else '⚠️ '} {page.name}: {msg}")
            failed += fatal
            warned += not fatal
    print()

    with tempfile.TemporaryDirectory() as tmp:
        try:
            targets = all_targets(Path(tmp)) if full else [my_target()]
        except BundleError as e:
            print(f"[오류] 결과물을 찾지 못했습니다: {e}")
            return 2
        with_blocks = full and (ROOT / "ui" / "blocks.py").exists()
        page_args = [str(p) for p in pages]
        n = worker_count(len(targets))
        if n == 1:
            results = [run_target(str(path), page_args, with_blocks) for _, path in targets]
        else:
            # 페이지를 실행하면 그 프로세스의 __main__이 바뀌어 다음 작업을 못 받는다 → 프로세스마다 작업 하나
            with ProcessPoolExecutor(max_workers=n, max_tasks_per_child=1) as pool:
                futures = [pool.submit(run_target, str(path), page_args, with_blocks) for _, path in targets]
                results = [f.result() for f in futures]
        for (label, _), rows in zip(targets, results):
            print(f"■ {label}")
            for name, sec, problem in rows:
                if problem:
                    failed += 1
                    print(f"  ❌ {name} ({sec:.1f}초) — {problem}")
                else:
                    print(f"  ✅ {name} ({sec:.1f}초)")
            print()

    took = f"{time.time() - t_start:.0f}초"
    if failed:
        print(f"결과: ❌ {failed}건, ⚠️ {warned}건 ({took}). ❌를 고치고 이 페이지만 다시 점검하세요. "
              "같은 ❌가 두 번 넘게 반복되면 멈추고 사용자에게 알리세요.")
        return 1
    print(f"결과: 통과, ⚠️ {warned}건 ({took}).{' ⚠️는 확인해 보고 필요하면 고칩니다.' if warned else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
