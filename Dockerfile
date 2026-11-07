FROM python:3.12-slim

# Install system dependencies for Playwright / Chromium
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    git \
    sqlite3 \
    libnss3 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxcomposite1 \
    libxdamage1 \
    libxrandr2 \
    libgbm1 \
    libpango-1.0-0 \
    libasound2 \
    cron \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN pip install --no-cache-dir playwright httpx
RUN playwright install chromium

COPY . /app/

# Setup cron entry for Sunday at 09:00 AM
RUN echo "0 9 * * 0 root python3 /app/auto_batch_applier.py >> /app/reports/cron.log 2>&1" > /etc/cron.d/job-hunter-cron \
    && chmod 0644 /etc/cron.d/job-hunter-cron \
    && crontab /etc/cron.d/job-hunter-cron

CMD ["cron", "-f"]
