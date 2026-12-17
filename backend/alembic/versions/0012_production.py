"""production

Revision ID: 0012_production
Revises: 0011_scheduling
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_production"
down_revision: str | None = "0011_scheduling"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "production_runs",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("mode", sa.String(length=16), server_default="simulation", nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("phase", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "mode='simulation' AND version>0 AND phase IN ('queued','paused','in_production','quality_control','review_required','ready_for_fulfillment','preparing','ready_for_pickup','shipped','fulfilled','completed')"
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["stage_orders.id"],
        ),
        sa.PrimaryKeyConstraint("order_id"),
    )
    op.create_table(
        "deliveries",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("method", sa.String(length=12), nullable=False),
        sa.Column("details", sa.String(length=500), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint("method IN ('pickup','delivery') AND length(details)>=4"),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["production_runs.order_id"],
        ),
        sa.PrimaryKeyConstraint("order_id"),
    )
    op.create_table(
        "design_deliveries",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["uploaded_files.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["production_runs.order_id"],
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["design_versions.id"],
        ),
        sa.PrimaryKeyConstraint("order_id"),
        sa.UniqueConstraint("version_id"),
    )
    op.create_table(
        "production_jobs",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("assignment_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("reprint_of_job_id", sa.Uuid(), nullable=True),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("completed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(status='completed' AND completed=quantity) OR (status='failed' AND completed<quantity) OR (status NOT IN ('completed','failed') AND completed=0)"
        ),
        sa.CheckConstraint(
            "status IN ('queued','running','paused','failed','completed','cancelled') AND (status IN ('completed','failed','cancelled'))=(ended_at IS NOT NULL) AND (status='cancelled' OR (status IN ('running','paused','completed','failed'))=(started_at IS NOT NULL))"
        ),
        sa.CheckConstraint("attempt_number>0 AND quantity>0 AND completed BETWEEN 0 AND quantity"),
        sa.ForeignKeyConstraint(
            ["assignment_id"],
            ["job_assignments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["request_items.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["production_runs.order_id"],
        ),
        sa.ForeignKeyConstraint(
            ["reprint_of_job_id"],
            ["production_jobs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("assignment_id"),
        sa.UniqueConstraint("item_id", "attempt_number"),
        sa.UniqueConstraint("reprint_of_job_id"),
    )
    op.create_index(
        op.f("ix_production_jobs_order_id"), "production_jobs", ["order_id"], unique=False
    )
    op.create_table(
        "job_usage",
        sa.Column("consumption_id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("cost_mmk", sa.Numeric(precision=22, scale=3), nullable=False),
        sa.ForeignKeyConstraint(
            ["consumption_id"],
            ["material_consumptions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["production_jobs.id"],
        ),
        sa.PrimaryKeyConstraint("consumption_id"),
    )
    op.create_index(op.f("ix_job_usage_job_id"), "job_usage", ["job_id"], unique=False)
    op.create_table(
        "production_events",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=True),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("downtime_minutes", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("phase", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "length(reason)>=4 AND version>0 AND (downtime_minutes IS NULL OR (action='fail' AND downtime_minutes BETWEEN 0 AND 10080))"
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["production_jobs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["production_runs.order_id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_id", "version"),
    )
    op.create_table(
        "quality_inspections",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("passed", sa.Integer(), nullable=False),
        sa.Column("rejected", sa.Integer(), nullable=False),
        sa.Column("rework", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint("passed>=0 AND rejected>=0 AND rework>=0 AND passed+rejected+rework>0"),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["production_jobs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("job_id"),
    )
    for table in (
        "production_events",
        "job_usage",
        "quality_inspections",
        "deliveries",
        "design_deliveries",
    ):
        op.execute(f"""CREATE TRIGGER production_history BEFORE UPDATE OR DELETE ON {table}
          FOR EACH ROW EXECUTE FUNCTION reject_audit_mutation()""")
    op.execute("""CREATE TRIGGER job_identity BEFORE UPDATE OR DELETE ON production_jobs
      FOR EACH ROW EXECUTE FUNCTION guard_stage_identity('status','started_at','ended_at','completed')""")
    op.execute("""CREATE TRIGGER run_identity BEFORE UPDATE OR DELETE ON production_runs
      FOR EACH ROW EXECUTE FUNCTION guard_stage_identity('version','phase')""")
    op.execute("""CREATE FUNCTION guard_production_job() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP='UPDATE' THEN
        IF NOT ((OLD.status='queued' AND NEW.status IN ('running','cancelled')) OR
          (OLD.status='running' AND NEW.status IN ('paused','completed','failed')) OR
          (OLD.status='paused' AND NEW.status IN ('running','cancelled')))
          OR (OLD.started_at IS NOT NULL AND OLD.started_at IS DISTINCT FROM NEW.started_at)
        THEN RAISE EXCEPTION 'Invalid job transition' USING ERRCODE='23514'; END IF;
      ELSE
        IF NEW.status<>'queued' OR NOT EXISTS (
          SELECT FROM job_assignments a JOIN capacity_holds h ON a.hold_id=h.id
          WHERE a.id=NEW.assignment_id AND a.order_id=NEW.order_id AND a.status='approved'
          AND a.mode='simulation' AND h.order_item_id=NEW.item_id AND h.quantity=NEW.quantity AND h.status='confirmed'
        ) OR (NEW.reprint_of_job_id IS NOT NULL AND NOT EXISTS (
          SELECT FROM production_jobs j LEFT JOIN quality_inspections q ON q.job_id=j.id
          WHERE j.id=NEW.reprint_of_job_id AND j.item_id=NEW.item_id AND j.order_id=NEW.order_id
          AND j.status IN ('completed','failed','cancelled') AND (j.completed=0 OR q.job_id IS NOT NULL)
          AND NEW.quantity=j.quantity-coalesce(q.passed,0) AND j.attempt_number<NEW.attempt_number
        )) THEN RAISE EXCEPTION 'Invalid attempt' USING ERRCODE='23514'; END IF;
      END IF;
      RETURN NEW;
    END $$""")
    op.execute("""CREATE TRIGGER production_job_guard BEFORE INSERT OR UPDATE ON production_jobs
      FOR EACH ROW EXECUTE FUNCTION guard_production_job()""")
    op.execute("""CREATE FUNCTION guard_production_record() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_TABLE_NAME='quality_inspections' THEN
        IF NOT EXISTS (SELECT FROM production_jobs j JOIN users u ON u.id=NEW.owner_id
          WHERE j.id=NEW.job_id AND u.role='owner' AND j.status IN ('completed','failed')
          AND j.completed=NEW.passed+NEW.rejected+NEW.rework)
        THEN RAISE EXCEPTION 'Invalid inspection' USING ERRCODE='23514'; END IF;
      ELSIF TG_TABLE_NAME='job_usage' THEN
        IF NOT EXISTS (SELECT FROM production_jobs j JOIN material_reservations r
          ON j.item_id=r.order_item_id AND r.order_id=j.order_id JOIN material_consumptions c ON c.reservation_id=r.id
          WHERE j.id=NEW.job_id AND c.id=NEW.consumption_id AND NEW.cost_mmk>=0)
        THEN RAISE EXCEPTION 'Invalid consumption' USING ERRCODE='23514'; END IF;
      ELSIF TG_TABLE_NAME='design_deliveries' THEN
        IF NOT EXISTS (
          SELECT FROM design_projects d JOIN design_versions v ON v.id=d.approved_version_id
          JOIN design_scopes s ON s.id=d.approved_scope_id JOIN design_reviews r ON r.design_version_id=v.id
          JOIN uploaded_files f ON f.id=v.manufacturing_file_id
          WHERE d.request_id=NEW.order_id AND d.state='approved' AND d.latest_version_id=NEW.version_id
          AND v.id=NEW.version_id AND v.scope_id=s.id AND s.agreed_by=d.customer_id
          AND s.specification->>'includes_digital_delivery'='true' AND r.decision='approved'
          AND f.request_id=NEW.order_id AND f.purpose='design_manufacturing' AND f.id=NEW.file_id
          AND f.sha256=NEW.sha256 AND f.storage_state='ready' AND f.validation_status='validated'
        ) THEN RAISE EXCEPTION 'Invalid design release' USING ERRCODE='23514'; END IF;
      ELSIF TG_TABLE_NAME='deliveries' THEN
        IF NOT EXISTS (SELECT FROM production_runs p JOIN service_requests r ON p.order_id=r.id
          WHERE p.order_id=NEW.order_id AND r.stage_kind='printing' AND r.fulfillment_method=NEW.method
          AND p.phase IN ('preparing','ready_for_pickup','shipped'))
        THEN RAISE EXCEPTION 'Invalid shipment' USING ERRCODE='23514'; END IF;
      END IF;
      RETURN NEW;
    END $$""")
    for table in ("quality_inspections", "job_usage", "design_deliveries", "deliveries"):
        op.execute(f"""CREATE TRIGGER production_record BEFORE INSERT ON {table}
            FOR EACH ROW EXECUTE FUNCTION guard_production_record()""")
    op.execute("""CREATE FUNCTION validate_production_run() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE stage_type text;
    BEGIN
      IF NOT EXISTS (SELECT FROM production_runs WHERE order_id=NEW.order_id AND version=NEW.version AND phase=NEW.phase)
        THEN RETURN NULL; END IF;
      SELECT o.stage INTO stage_type FROM stage_orders o JOIN payment_obligations p ON o.id=p.id
        JOIN payment_credits c ON c.obligation_id=o.id JOIN production_events e ON e.order_id=o.id
        JOIN users u ON e.actor_id=u.id WHERE o.id=NEW.order_id AND o.mode='simulation'
        AND o.status='confirmed' AND p.status='paid' AND u.role='owner' AND u.id<>o.customer_id
        AND e.version=NEW.version AND e.phase=NEW.phase;
      IF stage_type IS NULL THEN RAISE EXCEPTION 'Missing paid owner event' USING ERRCODE='23514'; END IF;
      IF stage_type='design' THEN
        IF NEW.phase<>'completed' OR NOT EXISTS (
          SELECT FROM design_projects d JOIN design_versions v ON v.id=d.approved_version_id
          JOIN design_scopes s ON s.id=d.approved_scope_id JOIN service_requests r ON r.id=d.request_id
          WHERE d.request_id=NEW.order_id AND d.state='approved' AND v.scope_id=s.id AND
          ((r.service_type='design_and_print' AND v.manufacturing_ready AND s.specification->>'includes_digital_delivery'='false')
          OR EXISTS (SELECT FROM design_deliveries x WHERE x.order_id=d.request_id AND x.version_id=v.id))
        ) THEN RAISE EXCEPTION 'Incomplete design' USING ERRCODE='23514'; END IF;
      ELSIF NEW.phase IN ('ready_for_fulfillment','preparing','ready_for_pickup','shipped','fulfilled','completed') THEN
        IF NOT EXISTS(SELECT FROM request_items WHERE request_id=NEW.order_id AND active) OR EXISTS (
          SELECT FROM request_items i WHERE i.request_id=NEW.order_id AND i.active AND i.quantity<>
            (SELECT coalesce(sum(q.passed),0) FROM production_jobs j JOIN quality_inspections q ON q.job_id=j.id
              WHERE j.order_id=NEW.order_id AND j.item_id=i.id))
          OR (NEW.phase IN ('ready_for_pickup','shipped','fulfilled','completed') AND NOT EXISTS
            (SELECT FROM deliveries WHERE order_id=NEW.order_id))
          OR (NEW.phase IN ('fulfilled','completed') AND NOT EXISTS
            (SELECT FROM production_events WHERE order_id=NEW.order_id AND action='handover'))
        THEN RAISE EXCEPTION 'Incomplete fulfillment' USING ERRCODE='23514'; END IF;
      END IF;
      RETURN NULL;
    END $$""")
    op.execute("""CREATE CONSTRAINT TRIGGER production_integrity AFTER INSERT OR UPDATE ON production_runs
      DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_production_run()""")


def downgrade() -> None:
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT FROM production_runs)
      THEN RAISE EXCEPTION 'Refusing to erase production history'; END IF; END $$""")
    op.drop_table("quality_inspections")
    op.drop_table("production_events")
    op.drop_index(op.f("ix_job_usage_job_id"), table_name="job_usage")
    op.drop_table("job_usage")
    op.drop_index(op.f("ix_production_jobs_order_id"), table_name="production_jobs")
    op.drop_table("production_jobs")
    op.drop_table("design_deliveries")
    op.drop_table("deliveries")
    op.drop_table("production_runs")
    for name in ("validate_production_run", "guard_production_job", "guard_production_record"):
        op.execute(f"DROP FUNCTION {name}()")
