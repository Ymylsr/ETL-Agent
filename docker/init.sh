#!/bin/sh
set -eu
psql --username "$POSTGRES_USER" --dbname postgres -v ON_ERROR_STOP=1 -v cp="$CONTROL_PASSWORD" -v tp="$TARGET_PASSWORD" <<'SQL'
CREATE ROLE etl_app LOGIN PASSWORD :'cp';
CREATE ROLE etl_writer LOGIN PASSWORD :'tp';
CREATE DATABASE etl_control OWNER etl_app;
CREATE DATABASE etl_demo OWNER etl_writer;
REVOKE CONNECT ON DATABASE etl_control FROM PUBLIC;
REVOKE CONNECT ON DATABASE etl_demo FROM PUBLIC;
GRANT CONNECT ON DATABASE etl_control TO etl_app;
GRANT CONNECT ON DATABASE etl_demo TO etl_writer;
SQL
