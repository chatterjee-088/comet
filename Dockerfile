FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py comet.db.gz start.sh ./
RUN chmod +x /app/start.sh

ENV PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["/app/start.sh"]
