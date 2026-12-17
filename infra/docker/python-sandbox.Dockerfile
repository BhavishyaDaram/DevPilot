# Prebuilt, controlled test image. Built WITH network access once; runs WITHOUT any.
# Build: docker build -t devpilot-python-sandbox:3.11 -f infra/docker/python-sandbox.Dockerfile infra/docker
FROM python:3.11-slim
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin sandbox \
 && pip install --no-cache-dir pytest fastapi httpx flask requests pydantic
USER 10001:10001
WORKDIR /workspace
