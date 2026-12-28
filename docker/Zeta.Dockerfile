FROM python:3.13-slim
WORKDIR /opt
ADD lib/jre.tgz /opt/
ADD lib/zeta.tar.gz /opt/
ENV JAVA_HOME=/opt/zulu17.70.201-ca-jre17.0.21.1-linux_x64
ENV PATH=$JAVA_HOME/bin:$PATH
WORKDIR /opt/apache-seatunnel-3.0.0
COPY lib/connector-jdbc.jar connectors/connector-jdbc-3.0.0.jar
COPY lib/connector-file-local.jar connectors/connector-file-local-3.0.0.jar
COPY lib/postgresql.jar lib/postgresql.jar
RUN java -version && mkdir -p logs && chown -R nobody:nogroup logs
USER nobody
ENV JAVA_OPTS="-Xms256m -Xmx1100m -XX:ActiveProcessorCount=3"
CMD ["bash","bin/seatunnel-cluster.sh"]
