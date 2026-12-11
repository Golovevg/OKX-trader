FROM python:3.12-alpine@sha256:f78d4aeebc7903c6a445e7480e2d765dc0f67e6d235564e66f1f556172e60612
RUN apk info -vv | sort > /usr/local/share/okx-os-packages.txt
LABEL org.opencontainers.image.title="OKX-trader" \
      org.opencontainers.image.version="0.2.2"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app
RUN mkdir -p /work && chown 10001:10001 /work
COPY requirements-demo.txt /tmp/requirements-demo.txt
RUN pip install --require-hashes --only-binary=:all: --no-cache-dir -r /tmp/requirements-demo.txt
COPY --chown=10001:10001 . /app
USER 10001:10001
# Offline regression suite; build fails if any test fails.
RUN python -m unittest discover -v
WORKDIR /work
ENTRYPOINT ["python"]
CMD ["--version"]
