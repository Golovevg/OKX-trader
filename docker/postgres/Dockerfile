FROM postgres:16@sha256:ce81150802644ddfac1db4da9e63be6f2a3818aa6ee98a7a28838aeea65dc37a
COPY docker/security/postgres.txt /tmp/os-security-packages.txt
RUN apt-get update \
 && xargs -r apt-get install -y --no-install-recommends < /tmp/os-security-packages.txt \
 && dpkg-query -W -f='${Package}=${Version}\n' | sort > /usr/local/share/okx-os-packages.txt \
 && rm -rf /var/lib/apt/lists/* /tmp/os-security-packages.txt
