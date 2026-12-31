"""Initial schema: executes the SQL files so Alembic and the Supabase SQL editor stay identical."""
from pathlib import Path
from alembic import op

revision, down_revision = "0001", None


def upgrade() -> None:
    conn = op.get_bind()
    has_supabase = conn.exec_driver_sql("select to_regclass('storage.buckets')").scalar() is not None
    for path in sorted((Path(__file__).parents[2] / "supabase" / "migrations").glob("*.sql")):
        if path.name.startswith("003") and not has_supabase:
            continue
        conn.connection.cursor().execute(path.read_text())


def downgrade() -> None:
    raise NotImplementedError("Restore from a backup; evidence tables are append-only")
