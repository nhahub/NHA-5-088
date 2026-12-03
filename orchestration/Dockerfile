# FlightLens pipeline image: Airflow 3.4 + Java 21 + PySpark 4.2 + Delta Lake 4.4 + papermill
FROM apache/airflow:3.4.0

USER root

# Java for Spark (Spark 4 runs on Java 17 or 21; JAVA_HOME below points to whichever is installed).
# The Java certificate store, needed to download the Delta Lake jars over HTTPS, is only filled
# when a `which` command exists, and this base image has none, so a small one is added first.
RUN printf '#!/bin/sh\nfor c in "$@"; do command -v "$c" || exit 1; done\n' > /usr/local/bin/which \
    && chmod +x /usr/local/bin/which \
    && apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && (apt-get install -y --no-install-recommends openjdk-21-jdk-headless \
        || apt-get install -y --no-install-recommends openjdk-17-jdk-headless) \
    && update-ca-certificates -f \
    && test -s /etc/ssl/certs/java/cacerts \
    && ln -sfn "$(dirname "$(dirname "$(readlink -f "$(command -v java)")")")" /usr/lib/jvm/default-java \
    && apt-get clean && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /opt/flightlens/run /data \
    && chown -R airflow:0 /opt/flightlens /data

ENV JAVA_HOME=/usr/lib/jvm/default-java

USER airflow

# Same versions as requirements.txt at the top of the repo
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" \
    pyspark==4.2.0 delta-spark==4.4.1 \
    papermill ipykernel psycopg2-binary pyarrow requests pandas

# Download the Delta Lake jars and the PostgreSQL JDBC driver (used by notebook 03) once at build time
RUN python -c "from delta import configure_spark_with_delta_pip; from pyspark.sql import SparkSession; \
s = configure_spark_with_delta_pip(SparkSession.builder.master('local[1]'), extra_packages=['org.postgresql:postgresql:42.7.14']).getOrCreate(); \
print('Spark', s.version); s.stop()"

COPY --chown=airflow:0 entrypoint.sh /opt/flightlens/entrypoint.sh
ENTRYPOINT ["/usr/bin/dumb-init", "--", "bash", "/opt/flightlens/entrypoint.sh"]
