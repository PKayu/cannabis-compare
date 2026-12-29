"""Block Supabase's public API roles from reading or writing app tables

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
Create Date: 2026-12-29 00:00:01.000000

Supabase exposes the public schema over REST/GraphQL to the `anon` and
`authenticated` roles, and the anon key ships in the frontend bundle. The app
only uses Supabase for sign-in; all data goes through FastAPI, which connects
as the table owner and is unaffected by either change below.

- Enable row level security, with no policies, on every existing public table
- Revoke the public roles' grants on existing tables, sequences and functions,
  and on ones this role creates later (e.g. APScheduler's job table)
"""
from typing import Sequence, Union

from alembic import op


revision: str = 'b8c9d0e1f2a3'
down_revision: Union[str, None] = 'a7b8c9d0e1f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Enable RLS and revoke public-role grants (PostgreSQL only)."""
    if op.get_bind().dialect.name != "postgresql":
        return

    op.execute("""
        DO $$
        DECLARE
            tbl record;
            api_role text;
        BEGIN
            FOR tbl IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
                EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', tbl.tablename);
            END LOOP;

            -- These roles exist on Supabase but not on a plain PostgreSQL server
            FOR api_role IN SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated') LOOP
                EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA public FROM %I', api_role);
                EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM %I', api_role);
                EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM %I', api_role);
                EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM %I', api_role);
                EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM %I', api_role);
                EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM %I', api_role);
            END LOOP;
        END $$;
    """)


def downgrade() -> None:
    """Leave the lockdown in place: reverting would make the data public again."""
