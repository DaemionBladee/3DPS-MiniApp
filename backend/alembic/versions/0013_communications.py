"""communications

Revision ID: 0013_communications
Revises: 0012_production
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013_communications"
down_revision: str | None = "0012_production"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "notification_preferences",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("quotations", sa.Boolean(), nullable=False),
        sa.Column("orders", sa.Boolean(), nullable=False),
        sa.Column("production", sa.Boolean(), nullable=False),
        sa.Column("support", sa.Boolean(), nullable=False),
        sa.CheckConstraint("version>0 AND role IN ('customer','owner')"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("user_id", "role"),
    )
    op.create_table(
        "support_threads",
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version>0 AND state IN ('owner','customer','resolved')"),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["service_requests.id"],
        ),
        sa.PrimaryKeyConstraint("request_id"),
    )
    op.create_index(
        op.f("ix_support_threads_updated_at"), "support_threads", ["updated_at"], unique=False
    )
    op.create_table(
        "support_messages",
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column("author_role", sa.String(length=16), nullable=False),
        sa.Column("body", sa.String(length=1500), nullable=False),
        sa.Column("resolved", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "sequence>0 AND author_role IN ('owner','customer') AND (resolved OR length(trim(body))>0)"
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["support_threads.request_id"],
        ),
        sa.PrimaryKeyConstraint("request_id", "sequence"),
    )
    op.create_table(
        "notification_delivery_log",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("result", sa.String(length=16), nullable=False),
        sa.Column("error_code", sa.String(length=32), nullable=True),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "result IN ('sent','suppressed','retry','dead','requeued') AND attempt>=0"
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["notification_outbox.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_notification_delivery_log_event_id"),
        "notification_delivery_log",
        ["event_id"],
        unique=False,
    )
    op.add_column(
        "audit_logs",
        sa.Column(
            "correlation_id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
    )
    op.add_column(
        "notification_outbox", sa.Column("read_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "notification_outbox", sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "notification_outbox",
        sa.Column("failures", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "notification_outbox", sa.Column("last_error", sa.String(length=32), nullable=True)
    )
    op.drop_index(
        op.f("ix_quote_delivery"),
        table_name="notification_outbox",
        postgresql_where="(((status)::text = 'pending'::text) AND ((event_type)::text ~~ 'quotation.%'::text))",
    )
    op.create_index(
        "ix_outbox_due",
        "notification_outbox",
        ["next_attempt_at"],
        unique=False,
        postgresql_where=sa.text("status='pending'"),
    )

    op.execute("""ALTER TABLE notification_outbox DROP CONSTRAINT ck_outbox_delivery,
      ADD CONSTRAINT ck_outbox_delivery CHECK(status IN ('pending','sent','suppressed','dead') AND attempts>=0 AND failures BETWEEN 0 AND attempts)""")
    # These were journal-only before M13. Keep the inbox history but do not
    # send old scope/proof prompts when the new consumer first starts.
    op.execute("""UPDATE notification_outbox SET status='suppressed'
        WHERE status='pending' AND attempts=0 AND event_type IN ('design.scope','design.publish')""")
    for table in ("notification_delivery_log", "support_messages"):
        op.execute(f"""CREATE TRIGGER immutable_history BEFORE UPDATE OR DELETE ON {table}
        FOR EACH ROW EXECUTE FUNCTION reject_audit_mutation()""")
    op.execute("""CREATE TRIGGER immutable_destination BEFORE UPDATE OR DELETE ON notification_outbox
      FOR EACH ROW EXECUTE FUNCTION guard_stage_identity('read_at','delivered_at','failures','last_error','status','attempts','next_attempt_at')""")


def downgrade() -> None:
    op.execute("""DO $$ BEGIN
      IF EXISTS(SELECT FROM support_threads) OR EXISTS(SELECT FROM notification_preferences)
        OR EXISTS(SELECT FROM notification_delivery_log)
        OR EXISTS(SELECT FROM notification_outbox WHERE read_at IS NOT NULL
          OR (recipient_user_id IS NULL AND event_type NOT LIKE 'quotation.%'))
      THEN RAISE EXCEPTION 'Refusing to erase communication history'; END IF; END $$""")
    op.execute("DROP TRIGGER immutable_destination ON notification_outbox")
    op.execute("""UPDATE notification_outbox SET status='pending'
        WHERE status='suppressed' AND attempts=0 AND event_type IN ('design.scope','design.publish')""")
    op.execute("""ALTER TABLE notification_outbox DROP CONSTRAINT ck_outbox_delivery,
      ADD CONSTRAINT ck_outbox_delivery CHECK(status IN ('pending','sent') AND attempts>=0 AND (recipient_user_id IS NOT NULL OR event_type LIKE 'quotation.%'))""")
    op.drop_index(
        "ix_outbox_due",
        table_name="notification_outbox",
        postgresql_where=sa.text("status='pending'"),
    )
    op.create_index(
        op.f("ix_quote_delivery"),
        "notification_outbox",
        ["next_attempt_at"],
        unique=False,
        postgresql_where="(((status)::text = 'pending'::text) AND ((event_type)::text ~~ 'quotation.%'::text))",
    )
    op.drop_column("notification_outbox", "last_error")
    op.drop_column("notification_outbox", "failures")
    op.drop_column("notification_outbox", "delivered_at")
    op.drop_column("notification_outbox", "read_at")
    op.drop_column("audit_logs", "correlation_id")
    op.drop_index(
        op.f("ix_notification_delivery_log_event_id"), table_name="notification_delivery_log"
    )
    op.drop_table("notification_delivery_log")
    op.drop_table("support_messages")
    op.drop_index(op.f("ix_support_threads_updated_at"), table_name="support_threads")
    op.drop_table("support_threads")
    op.drop_table("notification_preferences")
