FROM python:3.12-slim
WORKDIR /app
COPY channels_sorter.py /app/channels_sorter.py
ENV SORTER_HOST=0.0.0.0 \
    SORTER_PORT=8090 \
    SORTER_NO_BROWSER=1 \
    SORTER_DATA_DIR=/data \
    PYTHONUNBUFFERED=1
VOLUME ["/data"]
EXPOSE 8090
CMD ["python", "/app/channels_sorter.py"]
