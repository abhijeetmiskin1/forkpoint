FROM python:3.11.18-slim-trixie@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34

# Git follows the package policy of the official starter image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 FORKPOINT_DATA_ROOT=/data
WORKDIR /app
COPY forkpoint/ /app/forkpoint/
USER 65534:65534
ENTRYPOINT ["python", "-m", "forkpoint"]
