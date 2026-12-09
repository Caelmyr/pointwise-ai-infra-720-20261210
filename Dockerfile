FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY anchorlease ./anchorlease
RUN mkdir -p /state
EXPOSE 8080
CMD ["python3", "-m", "anchorlease.cli", "--db", "/state/anchor.sqlite", "serve", "--host", "0.0.0.0"]
