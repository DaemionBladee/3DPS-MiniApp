"""stage payments

Revision ID: 0008_stage_payments
Revises: 0007_quotations
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0008_stage_payments"
down_revision: str | None = "0007_quotations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "stage_orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("stage", sa.String(length=16), nullable=False),
        sa.Column("quotation_id", sa.Uuid(), nullable=False),
        sa.Column("mode", sa.String(length=16), server_default="simulation", nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("prior_status", sa.String(length=24), nullable=True),
        sa.Column("released_by", sa.Uuid(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("(status='on_hold') = (prior_status IS NOT NULL)"),
        sa.CheckConstraint("mode='simulation' AND version>=1"),
        sa.CheckConstraint(
            "status IN ('awaiting_payment','payment_under_review','confirmed','on_hold','refund_pending','refunded','cancelled')"
        ),
        sa.CheckConstraint("status<>'confirmed' OR released_by IS NOT NULL"),
        sa.ForeignKeyConstraint(
            ["id", "customer_id", "stage"],
            ["service_requests.id", "service_requests.customer_id", "service_requests.stage_kind"],
        ),
        sa.ForeignKeyConstraint(
            ["id", "quotation_id"],
            ["quotations.request_id", "quotations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["service_projects.id"],
        ),
        sa.ForeignKeyConstraint(
            ["released_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "stage"),
        sa.UniqueConstraint("quotation_id"),
    )
    op.create_index(
        "ix_customer_orders", "stage_orders", ["customer_id", "updated_at"], unique=False
    )
    op.create_index("ix_stage_queue", "stage_orders", ["status", "updated_at"], unique=False)
    op.create_table(
        "payment_obligations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("mode", sa.String(length=16), server_default="simulation", nullable=False),
        sa.Column("category", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Numeric(precision=28, scale=8), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(category='digital_goods' AND currency='XTR') OR (category='physical_goods' AND currency='MMK')"
        ),
        sa.CheckConstraint("mode='simulation' AND amount>0 AND amount=trunc(amount)"),
        sa.CheckConstraint(
            "status IN ('unpaid','under_review','paid','refunded','disputed','cancelled')"
        ),
        sa.ForeignKeyConstraint(
            ["id"],
            ["stage_orders.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "amount", "currency"),
    )
    op.create_table(
        "simulation_holds",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("fixture_id", sa.Uuid(), nullable=False),
        sa.Column("demand", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.CheckConstraint(
            "status IN ('held','firm','released') AND jsonb_typeof(demand)='object' AND demand<>'{}'::jsonb"
        ),
        sa.ForeignKeyConstraint(
            ["fixture_id"],
            ["pricing_availability_fixtures.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["stage_orders.id"],
        ),
        sa.PrimaryKeyConstraint("order_id"),
    )
    op.create_table(
        "payment_attempts",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("obligation_id", sa.Uuid(), nullable=False),
        sa.Column("method", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("reference", sa.String(length=64), nullable=True),
        sa.Column("receipt", sa.LargeBinary(), nullable=True),
        sa.Column("receipt_hash", sa.String(length=64), nullable=True),
        sa.CheckConstraint("method IN ('sandbox_stars','mock_transfer')"),
        sa.CheckConstraint(
            "receipt IS NULL OR (method='mock_transfer' AND octet_length(receipt)<=524288)"
        ),
        sa.CheckConstraint(
            "status IN ('initiated','pending_verification','verified','rejected','failed')"
        ),
        sa.ForeignKeyConstraint(
            ["obligation_id"],
            ["payment_obligations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "obligation_id"),
        sa.UniqueConstraint("receipt_hash"),
    )
    op.create_index(
        "uq_payment_attempt_open",
        "payment_attempts",
        ["obligation_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('initiated','pending_verification')"),
    )
    op.create_table(
        "order_events",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("audit_id", sa.Uuid(), nullable=False),
        sa.Column("attempt_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["attempt_id"],
            ["payment_attempts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["audit_id"],
            ["audit_logs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["stage_orders.id"],
        ),
        sa.PrimaryKeyConstraint("order_id", "version"),
        sa.UniqueConstraint("audit_id"),
    )
    op.create_table(
        "sandbox_stars_events",
        sa.Column("event_id", sa.String(length=100), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=28, scale=8), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("category", sa.String(length=20), nullable=False),
        sa.Column("buyer_id", sa.Uuid(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "kind IN ('pre_checkout_query','successful_payment') AND amount>0 AND currency='XTR' AND category='digital_goods'"
        ),
        sa.ForeignKeyConstraint(
            ["attempt_id"],
            ["payment_attempts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["buyer_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("event_id"),
        sa.UniqueConstraint("attempt_id", "kind"),
    )
    op.create_table(
        "payment_credits",
        sa.Column("obligation_id", sa.Uuid(), nullable=False),
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("mode", sa.String(length=16), server_default="simulation", nullable=False),
        sa.Column("amount", sa.Numeric(precision=28, scale=8), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("merchant", sa.String(length=24), server_default="3dps-sandbox", nullable=False),
        sa.Column("transaction_key", sa.String(length=100), nullable=False),
        sa.Column("provider_event_id", sa.String(length=100), nullable=True),
        sa.Column("verified_by", sa.Uuid(), nullable=True),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(provider='sandbox_stars' AND currency='XTR' AND provider_event_id IS NOT NULL AND verified_by IS NULL) OR (provider='mock_transfer' AND currency='MMK' AND provider_event_id IS NULL AND verified_by IS NOT NULL)"
        ),
        sa.CheckConstraint(
            "mode='simulation' AND merchant='3dps-sandbox' AND length(transaction_key)>0"
        ),
        sa.ForeignKeyConstraint(
            ["attempt_id", "obligation_id"],
            ["payment_attempts.id", "payment_attempts.obligation_id"],
        ),
        sa.ForeignKeyConstraint(
            ["obligation_id", "amount", "currency"],
            [
                "payment_obligations.id",
                "payment_obligations.amount",
                "payment_obligations.currency",
            ],
        ),
        sa.ForeignKeyConstraint(
            ["provider_event_id"],
            ["sandbox_stars_events.event_id"],
        ),
        sa.ForeignKeyConstraint(
            ["verified_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("obligation_id"),
        sa.UniqueConstraint("attempt_id"),
        sa.UniqueConstraint("provider", "merchant", "transaction_key", name="uq_settlement"),
        sa.UniqueConstraint("provider_event_id"),
    )
    op.create_table(
        "payment_refunds",
        sa.Column("obligation_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=28, scale=8), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("reference", sa.String(length=128), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column(
            "processed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["obligation_id", "amount", "currency"],
            [
                "payment_obligations.id",
                "payment_obligations.amount",
                "payment_obligations.currency",
            ],
        ),
        sa.ForeignKeyConstraint(
            ["obligation_id"],
            ["payment_credits.obligation_id"],
        ),
        sa.PrimaryKeyConstraint("obligation_id"),
        sa.UniqueConstraint("reference"),
    )

    for table in ("payment_credits", "payment_refunds", "order_events", "sandbox_stars_events"):
        op.execute(f"""CREATE TRIGGER immutable_events BEFORE UPDATE OR DELETE ON {table}
                     FOR EACH ROW EXECUTE FUNCTION reject_audit_mutation()""")
    op.execute("""CREATE FUNCTION guard_stage_identity() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Retain stage history' USING ERRCODE='23514'; END IF;
      IF TG_OP='UPDATE' AND (to_jsonb(NEW)-TG_ARGV) IS DISTINCT FROM (to_jsonb(OLD)-TG_ARGV)
      THEN RAISE EXCEPTION 'Immutable payment identity' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$""")
    for table, fields in {
        "stage_orders": "'status','version','updated_at','prior_status','released_by'",
        "payment_obligations": "'status'",
        "payment_attempts": "'status'",
        "simulation_holds": "'status','expires_at','fixture_id'",
    }.items():
        op.execute(f"""CREATE TRIGGER immutable_identity BEFORE UPDATE OR DELETE ON {table}
                    FOR EACH ROW EXECUTE FUNCTION guard_stage_identity({fields})""")
    op.execute("""CREATE FUNCTION check_stage_balance() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE
      rid uuid := COALESCE(to_jsonb(NEW)->>'obligation_id',to_jsonb(NEW)->>'order_id',to_jsonb(NEW)->>'id')::uuid;
      o stage_orders; p payment_obligations; c payment_credits;
    BEGIN
      SELECT * INTO o FROM stage_orders WHERE id=rid;
      SELECT * INTO p FROM payment_obligations WHERE id=rid;
      SELECT * INTO c FROM payment_credits WHERE obligation_id=rid;
      IF p.id IS NULL OR NOT EXISTS (
        SELECT FROM quotations q JOIN service_requests r ON r.id=q.request_id
        WHERE q.id=o.quotation_id AND q.status='test_accepted' AND q.customer_id=o.customer_id
          AND q.total=p.amount AND q.currency_code=p.currency AND q.expires_at=p.due_at
          AND (o.stage='design')=(p.currency='XTR') AND r.service_project_id=o.project_id
      ) OR NOT EXISTS (
        SELECT FROM order_events e JOIN audit_logs a ON a.id=e.audit_id
        WHERE e.order_id=rid AND e.version=o.version AND e.status=o.status AND a.entity_id=rid
          AND a.action='order.'||e.action
      ) THEN RAISE EXCEPTION 'Missing stage lineage' USING ERRCODE='23514'; END IF;
      IF (p.status IN ('paid','refunded','disputed'))<>(c.obligation_id IS NOT NULL)
        OR (p.status='refunded')<>EXISTS(SELECT FROM payment_refunds WHERE obligation_id=rid)
        OR (o.status='refunded')<>(p.status='refunded')
        OR (o.status='cancelled')<>(p.status='cancelled')
        OR (o.status='awaiting_payment' AND p.status<>'unpaid')
        OR (o.status='refund_pending' AND p.status NOT IN ('paid','disputed'))
        OR (o.stage='design' AND EXISTS(SELECT FROM simulation_holds WHERE order_id=rid))
        OR (o.status='confirmed' AND (p.status<>'paid' OR o.released_by=o.customer_id OR
            NOT EXISTS (SELECT FROM order_events e JOIN audit_logs a ON a.id=e.audit_id
              WHERE e.order_id=rid AND e.version=o.version AND a.actor_user_id=o.released_by
              AND e.action IN ('verify','release','resume')) OR
            (o.stage='printing' AND NOT EXISTS(SELECT FROM simulation_holds WHERE order_id=rid AND status='firm'))))
        THEN RAISE EXCEPTION 'Unbalanced stage' USING ERRCODE='23514'; END IF;
      IF c.obligation_id IS NOT NULL AND (
         NOT EXISTS(SELECT FROM payment_attempts WHERE id=c.attempt_id AND method=c.provider AND status='verified')
         OR (c.provider='mock_transfer' AND (c.verified_by=o.customer_id OR c.transaction_key !~ '^[A-Z0-9]{6,64}$'))
         OR (c.provider='sandbox_stars' AND NOT EXISTS(SELECT FROM sandbox_stars_events s
             WHERE s.event_id=c.provider_event_id AND s.kind='successful_payment' AND s.attempt_id=c.attempt_id
             AND s.buyer_id=o.customer_id AND s.amount=p.amount AND s.event_id=c.transaction_key
             AND EXISTS(SELECT FROM sandbox_stars_events WHERE kind='pre_checkout_query' AND attempt_id=s.attempt_id)))
      ) THEN RAISE EXCEPTION 'Invalid settlement' USING ERRCODE='23514'; END IF;
      RETURN NULL;
    END $$""")
    for table in (
        "stage_orders",
        "payment_obligations",
        "payment_attempts",
        "simulation_holds",
        "payment_credits",
        "payment_refunds",
    ):
        op.execute(f"""CREATE CONSTRAINT TRIGGER balanced_order AFTER INSERT OR UPDATE ON {table}
                    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_stage_balance()""")


def downgrade() -> None:
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT FROM stage_orders)
      THEN RAISE EXCEPTION 'Refusing to erase payment history'; END IF; END $$""")
    op.drop_table("payment_refunds")
    op.drop_table("payment_credits")
    op.drop_table("sandbox_stars_events")
    op.drop_table("order_events")
    op.drop_index(
        "uq_payment_attempt_open",
        table_name="payment_attempts",
        postgresql_where=sa.text("status IN ('initiated','pending_verification')"),
    )
    op.drop_table("payment_attempts")
    op.drop_table("simulation_holds")
    op.drop_table("payment_obligations")
    op.drop_index("ix_stage_queue", table_name="stage_orders")
    op.drop_index("ix_customer_orders", table_name="stage_orders")
    op.drop_table("stage_orders")
    op.execute("DROP FUNCTION check_stage_balance()")
    op.execute("DROP FUNCTION guard_stage_identity()")
