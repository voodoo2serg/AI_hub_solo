#!/bin/sh
set -eu
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set=ON_ERROR_STOP=1 --set=migrator="$(cat /run/secrets/migrator_password)" --set=runtime="$(cat /run/secrets/runtime_password)" <<'SQL'
CREATE ROLE hub_migrator LOGIN PASSWORD :'migrator';
CREATE ROLE hub_runtime LOGIN PASSWORD :'runtime';
GRANT CONNECT ON DATABASE ai_hub TO hub_migrator, hub_runtime;
ALTER SCHEMA public OWNER TO hub_migrator;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
SQL
