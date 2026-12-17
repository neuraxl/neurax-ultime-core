FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UNX2_HOST=0.0.0.0 UNX2_PORT=8088
WORKDIR /app
COPY backend ./backend
COPY frontend ./frontend
RUN mkdir -p /app/data
EXPOSE 8088
CMD ["python","backend/main.py"]
