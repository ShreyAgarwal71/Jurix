"""T-149: history preferences, temporary requests, cleanup and write serialization."""

import sqlalchemy as sa
from alembic import op

revision = "history_controls_149"
down_revision = "bbd7acb44d84"
branch_labels = None
depends_on = None

SQL = r"""
CREATE FUNCTION app.lock_history_owner(subject text) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    -- Match account-deletion lock ordering: account lock first, history lock second.
    PERFORM pg_advisory_xact_lock_shared(hashtextextended(subject, 143));
    PERFORM pg_advisory_xact_lock(hashtextextended(subject, 149));
END $$;

CREATE FUNCTION app.history_is_saved(subject text, qid text) RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT EXISTS (
        SELECT 1 FROM app.matters m JOIN app.users u ON u.id = m.user_id
        WHERE u.clerk_user_id = subject AND (
            m.research_query_id = qid OR EXISTS (
                SELECT 1 FROM app.matter_items i JOIN app.answers a ON a.id = i.item_id
                WHERE i.matter_id = m.id AND i.item_type = 'answer'
                  AND a.user_id = subject AND a.query_id = qid
            )
        )
    )
$$;

CREATE FUNCTION app.history_is_busy(subject text, qids text[]) RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT EXISTS (
        SELECT 1 FROM app.operations j WHERE j.user_id = subject
          AND j.status IN ('queued', 'running') AND (
            (j.operation = 'extract_facts' AND j.resource_id = ANY(qids)) OR
            (j.operation = 'generate_answer' AND j.resource_id IN (
                SELECT r.id FROM app.retrievals r
                WHERE r.user_id = subject AND r.query_id = ANY(qids)
            ))
          )
    )
$$;

CREATE FUNCTION app.erase_history_queries(subject text, qids text[]) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE retids text[]; ansids text[]; removed integer;
BEGIN
    PERFORM app.lock_history_owner(subject);
    IF EXISTS (SELECT 1 FROM unnest(qids) requested(id) WHERE NOT EXISTS (
        SELECT 1 FROM app.research_queries q WHERE q.id = requested.id AND q.user_id = subject
    )) THEN
        RAISE EXCEPTION 'research_query_not_found' USING ERRCODE = '55000';
    END IF;
    IF app.history_is_busy(subject, qids) THEN
        RAISE EXCEPTION 'research_query_busy' USING ERRCODE = '55006';
    END IF;
    SELECT COALESCE(array_agg(id::text), ARRAY[]::text[]) INTO retids
      FROM app.retrievals WHERE user_id = subject AND query_id = ANY(qids);
    SELECT COALESCE(array_agg(id::text), ARRAY[]::text[]) INTO ansids
      FROM app.answers WHERE user_id = subject AND query_id = ANY(qids);
    INSERT INTO app.history_deletions(resource_kind, resource_id)
      SELECT 'query', unnest(qids) ON CONFLICT DO NOTHING;
    INSERT INTO app.history_deletions(resource_kind, resource_id)
      SELECT 'retrieval', unnest(retids) ON CONFLICT DO NOTHING;
    INSERT INTO app.history_deletions(resource_kind, resource_id)
      SELECT 'answer', unnest(ansids) ON CONFLICT DO NOTHING;
    -- Feedback is added by T-152. If present, its agreed target columns are mandatory;
    -- a schema mismatch fails and rolls back rather than silently leaking feedback.
    IF to_regclass('app.feedback') IS NOT NULL THEN
        EXECUTE 'DELETE FROM app.feedback WHERE target_type = ''answer'' AND target_id = ANY($1)'
          USING ansids;
    END IF;
    DELETE FROM app.matter_items WHERE item_type = 'answer' AND item_id = ANY(ansids);
    DELETE FROM app.operations WHERE user_id = subject AND (
        (operation = 'extract_facts' AND resource_id = ANY(qids)) OR
        (operation = 'generate_answer' AND resource_id = ANY(retids))
    );
    DELETE FROM app.answers WHERE user_id = subject AND query_id = ANY(qids);
    DELETE FROM app.retrievals WHERE user_id = subject AND query_id = ANY(qids);
    -- The existing SET NULL FKs detach matter origins and broadening references.
    DELETE FROM app.research_queries WHERE user_id = subject AND id = ANY(qids);
    GET DIAGNOSTICS removed = ROW_COUNT;
    RETURN removed;
END $$;

CREATE FUNCTION app.guard_history_query() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE subject text; temporary_ids text[];
BEGIN
    IF TG_OP = 'DELETE' THEN subject := OLD.user_id; ELSE subject := NEW.user_id; END IF;
    PERFORM app.lock_history_owner(subject);
    IF TG_OP = 'DELETE' THEN
        -- Account deletion is allowed to stop/remove all its own jobs.
        IF current_setting('jurix.deleting_subject', true) IS DISTINCT FROM subject
           AND app.history_is_busy(subject, ARRAY[OLD.id::text]) THEN
            RAISE EXCEPTION 'research_query_busy' USING ERRCODE = '55006';
        END IF;
        INSERT INTO app.history_deletions(resource_kind, resource_id)
          VALUES ('query', OLD.id) ON CONFLICT DO NOTHING;
        RETURN OLD;
    END IF;
    IF EXISTS (SELECT 1 FROM app.history_deletions
               WHERE resource_kind = 'query' AND resource_id = NEW.id) THEN
        RAISE EXCEPTION 'research_query_not_found' USING ERRCODE = '55000';
    END IF;
    IF TG_OP = 'INSERT' THEN
        -- Repair/promote saved temporary rows before selecting cleanup candidates.
        UPDATE app.research_queries q SET history_recorded = true
          WHERE q.user_id = subject AND NOT q.history_recorded
            AND app.history_is_saved(subject, q.id);
        SELECT COALESCE(array_agg(id::text), ARRAY[]::text[]) INTO temporary_ids
          FROM app.research_queries WHERE user_id = subject AND NOT history_recorded;
        PERFORM app.erase_history_queries(subject, temporary_ids);
        -- A broadened request may replace its temporary parent. Its copied facts
        -- remain in NEW, but the deleted parent cannot remain a foreign key.
        IF NEW.broadened_from_query_id = ANY(temporary_ids) THEN
            NEW.broadened_from_query_id := NULL;
        END IF;
        NEW.history_recorded := NOT COALESCE((
            SELECT history_paused FROM app.users WHERE clerk_user_id = subject
        ), false);
    END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION app.guard_history_resource() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE qid text; kind text; rid text;
BEGIN
    PERFORM app.lock_history_owner(NEW.user_id);
    IF TG_TABLE_NAME = 'retrievals' OR TG_TABLE_NAME = 'answers' THEN
        qid := NEW.query_id;
    ELSIF NEW.operation = 'extract_facts' THEN
        kind := 'query'; rid := NEW.resource_id;
    ELSIF NEW.operation = 'generate_answer' THEN
        kind := 'retrieval'; rid := NEW.resource_id;
    ELSE RETURN NEW;
    END IF;
    IF (qid IS NOT NULL AND EXISTS (
        SELECT 1 FROM app.history_deletions WHERE resource_kind = 'query' AND resource_id = qid
    )) OR (kind IS NOT NULL AND EXISTS (
        SELECT 1 FROM app.history_deletions WHERE resource_kind = kind AND resource_id = rid
    )) THEN
        RAISE EXCEPTION 'research_query_not_found' USING ERRCODE = '55000';
    END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION app.promote_saved_history() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE subject text; qid text;
BEGIN
    IF TG_TABLE_NAME = 'matters' THEN
        IF NEW.research_query_id IS NULL THEN RETURN NEW; END IF;
        SELECT clerk_user_id INTO subject FROM app.users WHERE id = NEW.user_id;
        qid := NEW.research_query_id;
    ELSE
        IF NEW.item_type <> 'answer' THEN RETURN NEW; END IF;
        SELECT u.clerk_user_id INTO subject FROM app.matters m
          JOIN app.users u ON u.id = m.user_id WHERE m.id = NEW.matter_id;
    END IF;
    PERFORM app.lock_history_owner(subject);
    IF TG_TABLE_NAME = 'matter_items' THEN
        IF EXISTS (SELECT 1 FROM app.history_deletions
                   WHERE resource_kind = 'answer' AND resource_id = NEW.item_id) THEN
            RAISE EXCEPTION 'research_query_not_found' USING ERRCODE = '55000';
        END IF;
        SELECT query_id INTO qid FROM app.answers WHERE id = NEW.item_id AND user_id = subject;
    END IF;
    IF EXISTS (SELECT 1 FROM app.history_deletions
               WHERE resource_kind = 'query' AND resource_id = qid) THEN
        RAISE EXCEPTION 'research_query_not_found' USING ERRCODE = '55000';
    END IF;
    UPDATE app.research_queries SET history_recorded = true
      WHERE id = qid AND user_id = subject AND NOT history_recorded;
    RETURN NEW;
END $$;

CREATE FUNCTION app.serialize_history_setting() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN PERFORM app.lock_history_owner(NEW.clerk_user_id); RETURN NEW; END $$;

CREATE TRIGGER history_query_guard BEFORE INSERT OR UPDATE OR DELETE ON app.research_queries
    FOR EACH ROW EXECUTE FUNCTION app.guard_history_query();
CREATE TRIGGER history_retrieval_guard BEFORE INSERT OR UPDATE ON app.retrievals
    FOR EACH ROW EXECUTE FUNCTION app.guard_history_resource();
CREATE TRIGGER history_answer_guard BEFORE INSERT OR UPDATE ON app.answers
    FOR EACH ROW EXECUTE FUNCTION app.guard_history_resource();
CREATE TRIGGER history_job_guard BEFORE INSERT OR UPDATE ON app.operations
    FOR EACH ROW EXECUTE FUNCTION app.guard_history_resource();
CREATE TRIGGER history_matter_saved BEFORE INSERT OR UPDATE ON app.matters
    FOR EACH ROW EXECUTE FUNCTION app.promote_saved_history();
CREATE TRIGGER history_answer_saved BEFORE INSERT OR UPDATE ON app.matter_items
    FOR EACH ROW EXECUTE FUNCTION app.promote_saved_history();
CREATE TRIGGER history_setting_guard BEFORE UPDATE OF history_paused ON app.users
    FOR EACH ROW EXECUTE FUNCTION app.serialize_history_setting();
"""


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("history_paused", sa.Boolean(), nullable=False, server_default=sa.false()),
        schema="app",
    )
    op.add_column(
        "research_queries",
        sa.Column("history_recorded", sa.Boolean(), nullable=False, server_default=sa.true()),
        schema="app",
    )
    op.create_table(
        "history_deletions",
        sa.Column("resource_kind", sa.String(16), primary_key=True),
        sa.Column("resource_id", sa.String(64), primary_key=True),
        schema="app",
    )
    op.execute(SQL)


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM app.history_deletions")):
        raise RuntimeError("History deletion fences must be retained; downgrade would lose them")
    for table, name in [
        ("users", "history_setting_guard"),
        ("matter_items", "history_answer_saved"),
        ("matters", "history_matter_saved"),
        ("operations", "history_job_guard"),
        ("answers", "history_answer_guard"),
        ("retrievals", "history_retrieval_guard"),
        ("research_queries", "history_query_guard"),
    ]:
        op.execute(f"DROP TRIGGER {name} ON app.{table}")
    for function in [
        "serialize_history_setting()",
        "promote_saved_history()",
        "guard_history_resource()",
        "guard_history_query()",
        "erase_history_queries(text, text[])",
        "history_is_busy(text, text[])",
        "history_is_saved(text, text)",
        "lock_history_owner(text)",
    ]:
        op.execute(f"DROP FUNCTION app.{function}")
    op.drop_table("history_deletions", schema="app")
    op.drop_column("research_queries", "history_recorded", schema="app")
    op.drop_column("users", "history_paused", schema="app")