FROM python:3.13-slim
COPY lib/vault.zip /tmp/vault.zip
RUN python -m zipfile -e /tmp/vault.zip /usr/local/bin && chmod +x /usr/local/bin/vault && vault version
USER nobody
CMD ["vault","server","-dev"]
