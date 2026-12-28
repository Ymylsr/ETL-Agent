FROM python:3.13-slim
ADD lib/pg.tgz /opt/
ENV LD_LIBRARY_PATH=/opt/package/native/lib
ENV PATH=/opt/package/native/bin:$PATH
RUN cd /opt/package/native/lib && for f in libicu*.60.2; do ln -s "$f" "${f%.2}"; done && ln -s libpq.so.5.16 libpq.so.5 && chmod +x ../bin/* && mkdir -p /var/lib/postgresql/data && chown nobody:nogroup /var/lib/postgresql/data && postgres -V
USER nobody
COPY runpg.sh /opt/runpg.sh
CMD ["bash","/opt/runpg.sh"]

