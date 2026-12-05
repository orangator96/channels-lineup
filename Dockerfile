FROM node:22-alpine
LABEL org.opencontainers.image.title="Channels Lineup" \
      org.opencontainers.image.description="Group, order and keep up to date your Channels DVR channel collections" \
      org.opencontainers.image.source="https://github.com/orangator96/channels-lineup"
# filled in by the GitHub build, shown in the app's About box
ARG LINEUP_BUILD_REF="" LINEUP_BUILD_COMMIT="" LINEUP_BUILD_BUILT=""
ENV LINEUP_BUILD_REF=$LINEUP_BUILD_REF LINEUP_BUILD_COMMIT=$LINEUP_BUILD_COMMIT LINEUP_BUILD_BUILT=$LINEUP_BUILD_BUILT
WORKDIR /app
# no packages to install: the app uses Node's built-ins only
COPY package.json server.js /app/
COPY src/engine.js src/dvr_io.js src/ui.html /app/src/
COPY docs/USER_GUIDE.md /app/docs/
ENV HOST=0.0.0.0 \
    PORT=8189 \
    NO_BROWSER=1 \
    DATA_DIR=/data \
    NODE_ENV=production
VOLUME ["/data"]
EXPOSE 8189
# Lets Portainer / docker ps show whether the app is answering (busybox wget is in the Alpine image)
HEALTHCHECK --interval=60s --timeout=5s --start-period=20s --retries=3 \
  CMD wget -q -O /dev/null "http://127.0.0.1:${PORT:-8189}/local/config" || exit 1
CMD ["node", "/app/server.js"]
