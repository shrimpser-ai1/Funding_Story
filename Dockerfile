FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y cron && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY funding_collector/ ./funding_collector/
COPY main.py .
COPY update_funding.py .
COPY api.py .

RUN mkdir -p /app/data /app/logs

# Cron: every hour at XX:00:10
RUN echo "0 * * * * sleep 10 && cd /app && /usr/local/bin/python update_funding.py >> /app/logs/cron.log 2>&1" > /etc/cron.d/funding-cron \
    && chmod 0644 /etc/cron.d/funding-cron \
    && crontab /etc/cron.d/funding-cron

COPY docker-entrypoint.sh .
RUN chmod +x docker-entrypoint.sh

ENV DB_PATH=/app/data/funding.db
ENV PYTHONUNBUFFERED=1

VOLUME ["/app/data", "/app/logs"]

EXPOSE 12006

ENTRYPOINT ["./docker-entrypoint.sh"]
