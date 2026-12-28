FROM python:3.13-slim
COPY lib/*.deb /tmp/deb/
RUN for pkg in /tmp/deb/*.deb; do dpkg-deb -x "$pkg" /; done && redis-server --version && mkdir /data && chown nobody:nogroup /data
WORKDIR /data
USER nobody
CMD ["redis-server"]
