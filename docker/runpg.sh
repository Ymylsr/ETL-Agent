#!/bin/bash
set -eu
export PGDATA=/var/lib/postgresql/data
if [ ! -s "$PGDATA/PG_VERSION" ]; then
  umask 077
  printf '%s' "$POSTGRES_PASSWORD" >/tmp/initpw
  initdb -U postgres -E UTF8 --locale=C --auth-host=scram-sha-256 --auth-local=peer --pwfile=/tmp/initpw
  rm /tmp/initpw
  echo 'host all all all scram-sha-256' >> "$PGDATA/pg_hba.conf"
fi
exec postgres -k /tmp -c listen_addresses='*'
