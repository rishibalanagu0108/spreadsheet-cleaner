FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py memory.py ./
COPY static/ static/
ENV CLEANER_DB=/data/rules.db PYTHONDONTWRITEBYTECODE=1
USER 1000:1000
EXPOSE 8785
CMD ["python", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8785", "--no-access-log", "--no-proxy-headers", "--limit-concurrency", "8"]
