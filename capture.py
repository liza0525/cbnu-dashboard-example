"""발표용 화면 캡처. 대시보드를 잠깐 따로 켜서 페이지(또는 그 안의 차트·표 하나)를 PNG로 저장한다.

실행 (프로젝트 폴더에서, Windows는 .venv\\Scripts\\python):
    .venv/bin/python capture.py pages/10_monitoring.py                    # 페이지 전체
    .venv/bin/python capture.py pages/10_monitoring.py --part proba_hist  # 차트 하나 (코드의 key)
    .venv/bin/python capture.py pages/10_monitoring.py --part "불량 확률 분포"  # 화면의 제목 글자로 (표는 이 방법으로)
옵션: --name 파일이름.png (기본: 페이지 파일 이름[_부분].png), --wait 초 (그림이 늦게 뜨면 늘림, 기본 4)
결과: presentation/images/에 저장하고 한 줄로 알려 준다. 처음 한 번은 캡처용 브라우저를 받는다(1~2분).
"""
from __future__ import annotations

import argparse
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "presentation" / "images"
TITLE_RE = re.compile(r"#\s*페이지 이름\s*:\s*(.+)")
# 찾은 요소(제목 등)부터 아래로 차트·표가 나올 때까지(최대 4개) 이어 붙인 영역
SPAN_JS = """el => {
  const els = [el];
  const isData = n => n.querySelector('.js-plotly-plot, [data-testid="stDataFrame"], [data-testid="stTable"]');
  let n = el;
  for (let i = 0; i < 4 && !isData(n); i++) { n = n.nextElementSibling; if (!n) break; els.push(n); }
  const rs = els.map(e => e.getBoundingClientRect()).filter(r => r.height > 0);
  return {left: Math.min(...rs.map(r => r.left)), top: Math.min(...rs.map(r => r.top)) - 4,
          right: Math.max(...rs.map(r => r.right)), bottom: Math.max(...rs.map(r => r.bottom)) + 4};
}"""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def page_title(path: Path) -> str | None:
    for line in path.read_text(encoding="utf-8").splitlines()[:5]:
        m = TITLE_RE.match(line.strip())
        if m:
            return m.group(1).strip()
    return None


def start_app(port: int) -> subprocess.Popen:
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app.py", "--server.port", str(port),
         "--server.headless", "true", "--browser.gatherUsageStats", "false", "--server.runOnSave", "false"],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/_stcore/health", timeout=1)
            return proc
        except Exception:
            if proc.poll() is not None:
                break
            time.sleep(0.5)
    proc.kill()
    sys.exit("[오류] 캡처용 대시보드가 켜지지 않았습니다. run.bat/run.command로 대시보드가 켜지는지 먼저 확인하세요.")


def launch(pw):
    """브라우저를 연다. 없으면 처음 한 번 받는다."""
    try:
        return pw.chromium.launch()
    except Exception as e:
        if "Executable doesn't exist" not in str(e) and "playwright install" not in str(e):
            raise
    print("처음 한 번 캡처용 브라우저를 받는 중입니다 (1~2분)...")
    subprocess.run([sys.executable, "-m", "playwright", "install", "--only-shell", "chromium"], check=True)
    return pw.chromium.launch()


def main() -> int:
    ap = argparse.ArgumentParser(description="대시보드 화면 캡처")
    ap.add_argument("page", help="페이지 파일 (예: pages/10_monitoring.py)")
    ap.add_argument("--part", help="차트·표의 key 또는 화면에 보이는 제목 글자")
    ap.add_argument("--name", help="저장할 파일 이름 (.png)")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--wait", type=float, default=4)
    a = ap.parse_args()

    page_file = (ROOT / a.page).resolve()
    pages = sorted((ROOT / "pages").glob("*.py"))
    if page_file not in [p.resolve() for p in pages]:
        print(f"[오류] pages/ 안의 페이지 파일이 아닙니다: {a.page}")
        return 2
    title = page_title(page_file)
    part_slug = re.sub(r"[^\w가-힣-]+", "_", a.part).strip("_") if a.part else ""
    name = a.name or f"{page_file.stem}{'_' + part_slug if part_slug else ''}.png"
    if not name.endswith(".png"):
        name += ".png"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / name

    from playwright.sync_api import sync_playwright

    port = free_port()
    app = start_app(port)
    try:
        with sync_playwright() as pw:
            browser = launch(pw)
            pg = browser.new_page(viewport={"width": a.width, "height": 900}, device_scale_factor=2)
            pg.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
            pg.wait_for_selector('[data-testid="stMain"]', timeout=60000)
            # 첫 페이지가 아니면 위쪽 메뉴에서 눌러 이동한다 (주소로 바로 들어가면 메뉴 모양이 달라질 수 있다)
            if page_file.resolve() != pages[0].resolve():
                label = title or re.sub(r"^\d+_", "", page_file.stem).replace("_", " ")
                pg.get_by_role("link", name=label, exact=True).first.click()
            pg.wait_for_timeout(a.wait * 1000)
            # 아직 실행 중(오른쪽 위 Stop 표시)이면 끝날 때까지 최대 60초 더 기다린다
            for _ in range(120):
                if not pg.locator('[data-testid="stStatusWidget"]').count():
                    break
                pg.wait_for_timeout(500)
            pg.wait_for_timeout(800)   # 차트가 다 그려질 시간
            exc =pg.locator('[data-testid="stException"]')
            if exc.count():
                print(f"[오류] 페이지에 오류가 떠 있습니다: {exc.first.inner_text()[:150]}")
                return 1
            if a.part:
                target = pg.locator(f".st-key-{a.part}")
                if not target.count():
                    # 제목 글자로 찾기: 본문 안에서 그 글자가 들어 있는 차트·표를 먼저, 없으면 아무 요소나
                    boxes = pg.locator('[data-testid="stMain"] [data-testid="stElementContainer"]').filter(has_text=a.part)
                    charts = boxes.filter(has=pg.locator('.js-plotly-plot, [data-testid="stDataFrame"], [data-testid="stTable"]'))
                    if charts.count():
                        target = charts
                    elif boxes.count():
                        # 표 안의 글자는 그림으로 그려져 찾을 수 없다 → 제목을 찾으면 바로 아래 차트·표까지 함께 찍는다
                        box = boxes.first.evaluate(SPAN_JS)
                        pg.set_viewport_size({"width": a.width, "height": max(900, int(box["bottom"]) + 40)})
                        pg.wait_for_timeout(800)
                        box = boxes.first.evaluate(SPAN_JS)
                        pg.screenshot(path=str(out), clip={"x": box["left"], "y": box["top"],
                                                          "width": box["right"] - box["left"],
                                                          "height": box["bottom"] - box["top"]})
                        target = None
                    else:
                        print(f"[오류] 찾지 못했습니다: '{a.part}'. 차트의 key나 화면에 보이는 제목 글자(표는 표 위의 제목)를 확인하세요.")
                        return 1
                if target is not None:
                    target.first.scroll_into_view_if_needed()
                    pg.wait_for_timeout(500)
                    target.first.screenshot(path=str(out))
            else:
                # 표(캔버스)는 화면에 보이는 부분만 그린다 → 창을 페이지 높이만큼 키우고, 높이가 멈출 때까지 기다린다
                main_el = pg.locator('[data-testid="stMainBlockContainer"]').first
                last = 0
                for _ in range(8):
                    h = int(main_el.evaluate("e => e.scrollHeight")) + 200
                    if abs(h - last) < 4:
                        break
                    pg.set_viewport_size({"width": a.width, "height": h})
                    pg.wait_for_timeout(1000)
                    last = h
                main_el.screenshot(path=str(out))
            browser.close()
    finally:
        app.terminate()
        try:
            app.wait(timeout=10)
        except subprocess.TimeoutExpired:
            app.kill()
    print(f"저장: {out.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
