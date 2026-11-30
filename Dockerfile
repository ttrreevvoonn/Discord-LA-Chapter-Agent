FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bot ./bot
# Mount a persistent volume at /data or the activity history is lost on every redeploy
ENV DB_PATH=/data/agent.db
VOLUME /data
CMD ["python", "-m", "bot.main"]
