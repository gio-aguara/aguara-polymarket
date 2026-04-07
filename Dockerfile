# Aguara — production image
# Builds a single image used by all 3 services (api, trader, observer)
# via different command overrides in docker-compose.yml.

FROM python:3.13-slim

# Build dependencies for some Python packages (xgboost, lightgbm, web3 etc.)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps first (better layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Copy source
COPY src/ ./src/
COPY backtest_standalone/ ./backtest_standalone/
COPY .agents/ ./.agents/
COPY *.md ./

# Runtime data lives in a mounted volume; create the dir as a fallback
RUN mkdir -p /app/data /app/data/models /app/reports

# Logs to stdout (Docker captures them)
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

EXPOSE 8501

# Default: run the API + dashboard. Other services override CMD in compose.
CMD ["python", "-m", "src.api.server"]
