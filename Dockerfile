FROM python:3.12-slim
LABEL org.opencontainers.image.title="Channels Lineup" \
      org.opencontainers.image.description="Group, order and keep up to date your Channels DVR channel collections" \
      org.opencontainers.image.source="https://github.com/orangator96/channels-lineup"
# filled in by the GitHub build, shown in the app's About box
ARG LINEUP_BUILD_REF="" LINEUP_BUILD_COMMIT="" LINEUP_BUILD_BUILT=""
ENV LINEUP_BUILD_REF=$LINEUP_BUILD_REF LINEUP_BUILD_COMMIT=$LINEUP_BUILD_COMMIT LINEUP_BUILD_BUILT=$LINEUP_BUILD_BUILT
WORKDIR /app
COPY channels_lineup.py /app/channels_lineup.py
ENV LINEUP_HOST=0.0.0.0 \
    LINEUP_PORT=8090 \
    LINEUP_NO_BROWSER=1 \
    LINEUP_DATA_DIR=/data \
    PYTHONUNBUFFERED=1
VOLUME ["/data"]
EXPOSE 8090
CMD ["python", "/app/channels_lineup.py"]
