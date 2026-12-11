FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
COPY docker/security/python.txt /tmp/os-security-packages.txt
RUN apt-get update \
 && xargs -r apt-get install -y --no-install-recommends < /tmp/os-security-packages.txt \
 && dpkg-query -W -f='${Package}=${Version}\n' | sort > /usr/local/share/okx-os-packages.txt \
 && rm -rf /var/lib/apt/lists/* /tmp/os-security-packages.txt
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
RUN python -m unittest discover -q
WORKDIR /work
ENTRYPOINT ["python"]
CMD ["--version"]
