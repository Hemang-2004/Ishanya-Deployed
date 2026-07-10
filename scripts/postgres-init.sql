-- PostgreSQL init script — runs once on first container start
-- Creates any extensions we need

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";
