# Google Cloud Run 배포용. 대시보드만 실행한다 (수업 환경과 같은 Python 3.12, requirements.txt 그대로)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# xgboost가 쓰는 OpenMP
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# 결과 zip을 미리 풀어 두고 모델이 열리는지 확인 (실패하면 빌드가 멈춘다)
RUN python -c "from core.bundle import Bundle; b = Bundle.load(); print(b.name, [c.status for c in b.checks()])"

# Cloud Run은 PORT 환경변수(기본 8080)로 들어오는 요청을 받는다
CMD streamlit run app.py \
    --server.port=${PORT:-8080} \
    --server.address=0.0.0.0 \
    --server.headless=true \
    --server.runOnSave=false \
    --server.fileWatcherType=none \
    --browser.gatherUsageStats=false
