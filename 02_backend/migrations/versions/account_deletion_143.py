"""Account deletion recovery journal and cross-process private-write fence (T-143).

Revision ID: account_deletion_143
Revises: 5ce196ed8993
"""

import sqlalchemy as sa
from alembic import op

revision = "account_deletion_143"
down_revision = "5ce196ed8993"
branch_labels = None
depends_on = None

# Paths to Clerk ownership for EVERY private table in this revision. JSON facts,
# source snapshots and labels are contained in these same roots/children.
GUARDED = {
    "users": "identity",
    "terms_acceptances": "local_user",
    "matters": "local_user",
    "matter_items": "matter",
    "matter_notes": "matter",
    "documents": "subject",
    "clauses": "document",
    "clause_explanations": "document",
    "clause_questions": "subject",
    "clause_classifications": "clause",
    "clause_risks": "clause",
    "research_queries": "subject",
    "retrievals": "subject",
    "answers": "subject",
    "operations": "subject",
}


def upgrade() -> None:
    op.create_table(
        "account_deletions",
        sa.Column("clerk_user_id", sa.String(255), primary_key=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "status IN ('prepared', 'provider_pending', 'completed')",
            name="account_deletion_valid_status",
        ),
        schema="app",
    )
    op.execute("""
        CREATE FUNCTION app.guard_account_write() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE owner_subject text;
        BEGIN
            CASE TG_ARGV[0]
            WHEN 'identity' THEN owner_subject := NEW.clerk_user_id;
            WHEN 'subject' THEN owner_subject := NEW.user_id;
            WHEN 'local_user' THEN
                SELECT clerk_user_id INTO owner_subject FROM app.users WHERE id = NEW.user_id;
            WHEN 'matter' THEN
                SELECT u.clerk_user_id INTO owner_subject FROM app.matters m
                JOIN app.users u ON u.id = m.user_id WHERE m.id = NEW.matter_id;
            WHEN 'document' THEN
                SELECT user_id INTO owner_subject FROM app.documents WHERE id = NEW.document_id;
            WHEN 'clause' THEN
                SELECT d.user_id INTO owner_subject FROM app.clauses c
                JOIN app.documents d ON d.id = c.document_id WHERE c.id = NEW.clause_id;
            ELSE RAISE EXCEPTION 'Unknown private ownership path';
            END CASE;
            IF owner_subject IS NOT NULL THEN
                PERFORM pg_advisory_xact_lock_shared(hashtextextended(owner_subject, 143));
                IF current_setting('jurix.deleting_subject', true) IS DISTINCT FROM owner_subject
                   AND EXISTS (SELECT 1 FROM app.account_deletions
                               WHERE clerk_user_id = owner_subject) THEN
                    RAISE EXCEPTION 'account_deletion_pending' USING ERRCODE = '55000';
                END IF;
            END IF;
            RETURN NEW;
        END $$
    """)
    for table, ownership in GUARDED.items():
        op.execute(
            f"CREATE TRIGGER account_write_fence BEFORE INSERT OR UPDATE ON app.{table} "
            f"FOR EACH ROW EXECUTE FUNCTION app.guard_account_write('{ownership}')"
        )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM app.account_deletions")):
        raise RuntimeError(
            "Deletion tombstones must be retained; downgrade would lose recovery state"
        )
    for table in GUARDED:
        op.execute(f"DROP TRIGGER account_write_fence ON app.{table}")
    op.execute("DROP FUNCTION app.guard_account_write()")
    op.drop_table("account_deletions", schema="app")