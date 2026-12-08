"""Helpers for migrations: enable Row-Level Security on tenant tables (ADR-0004).

Usage inside a migration:
    from rls import enable_tenant_rls  # alembic/ is put on sys.path by env.py
    enable_tenant_rls(op, "compliance_items")
"""

TENANT_TABLES = (
    "memberships",
    "invitations",
    "locations",
    "membership_locations",
    "compliance_items",
    "item_cycles",
    "documents",
    "reminder_rules",
    "reminder_logs",
    "notifications",
    "audit_logs",
    "import_jobs",
)


def enable_tenant_rls(op, table: str) -> None:  # type: ignore[no-untyped-def]
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {table} "
        f"USING (organization_id = current_setting('app.current_org', true)::uuid) "
        f"WITH CHECK (organization_id = current_setting('app.current_org', true)::uuid)"
    )


def make_audit_append_only(op) -> None:  # type: ignore[no-untyped-def]
    op.execute("""
        CREATE OR REPLACE FUNCTION audit_logs_immutable() RETURNS trigger AS $$
        BEGIN RAISE EXCEPTION 'audit_logs is append-only'; END; $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER audit_logs_no_update BEFORE UPDATE OR DELETE ON audit_logs
        FOR EACH ROW EXECUTE FUNCTION audit_logs_immutable();
    """)
