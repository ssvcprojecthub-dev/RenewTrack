-- Two roles (ADR-0004):
--  renewtrack_app    : used by API/worker HTTP paths. Subject to RLS. No BYPASSRLS.
--  renewtrack_system : migrations, seeds, reminder planner. Owns the schema.
-- Local-only passwords; staging/pilot roles are created by the ops runbook with secrets.
CREATE ROLE renewtrack_system LOGIN PASSWORD 'renewtrack' BYPASSRLS;
CREATE ROLE renewtrack_app    LOGIN PASSWORD 'renewtrack' NOBYPASSRLS;

GRANT ALL ON DATABASE renewtrack TO renewtrack_system;
\connect renewtrack
CREATE EXTENSION IF NOT EXISTS citext;
GRANT ALL ON SCHEMA public TO renewtrack_system;
GRANT USAGE ON SCHEMA public TO renewtrack_app;

-- Tables created later by renewtrack_system are readable/writable by the app role ...
ALTER DEFAULT PRIVILEGES FOR ROLE renewtrack_system IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO renewtrack_app;
ALTER DEFAULT PRIVILEGES FOR ROLE renewtrack_system IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO renewtrack_app;
-- ... except audit_logs, which the initial migration restricts to INSERT, SELECT.
