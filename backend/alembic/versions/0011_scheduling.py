"""scheduling

Revision ID: 0011_scheduling
Revises: 0010_inventory
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011_scheduling"
down_revision: str | None = "0010_inventory"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "physical_printers",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("printer_model_id", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.String(length=64), nullable=False),
        sa.Column("serial_number", sa.String(length=100), nullable=True),
        sa.Column("nozzle_mm", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("installed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("calibrated", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="offline", nullable=False),
        sa.CheckConstraint(
            "status IN ('offline','maintenance','ready') AND nozzle_mm>0 AND (status<>'ready' OR (calibrated AND installed_at IS NOT NULL))"
        ),
        sa.ForeignKeyConstraint(
            ["printer_model_id"],
            ["virtual_printer_models.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("display_name"),
        sa.UniqueConstraint("serial_number"),
    )
    op.create_table(
        "virtual_printers",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("printer_model_id", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.String(length=64), nullable=False),
        sa.Column("material", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint("material IN ('dev-pla','dev-petg','both')"),
        sa.CheckConstraint(
            "status IN ('ready','maintenance') AND version>0 AND window_end>window_start AND window_end-window_start<=interval '7 days'"
        ),
        sa.ForeignKeyConstraint(
            ["printer_model_id"],
            ["virtual_printer_models.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("display_name"),
        sa.UniqueConstraint("id", "printer_model_id"),
    )
    op.create_table(
        "capacity_holds",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("order_item_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("printer_model_id", sa.Uuid(), nullable=False),
        sa.Column("lane_id", sa.Uuid(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("estimated_seconds", sa.Integer(), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "quantity>0 AND estimated_seconds>0 AND window_end=window_start+estimated_seconds*interval '1 second'"
        ),
        sa.CheckConstraint(
            "status IN ('held','confirmed','expired','invalidated','released') AND expires_at<=window_start"
        ),
        sa.ForeignKeyConstraint(
            ["lane_id", "printer_model_id"],
            ["virtual_printers.id", "virtual_printers.printer_model_id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["stage_orders.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_item_id", "order_id", "customer_id"],
            ["request_items.id", "request_items.request_id", "request_items.customer_id"],
        ),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["slicer_profiles.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_capacity_expiry", "capacity_holds", ["status", "expires_at"], unique=False)
    op.create_index("ix_capacity_order", "capacity_holds", ["order_id", "status"], unique=False)
    op.create_table(
        "schedule_events",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("printer_id", sa.Uuid(), nullable=True),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint("actor_id IS NOT NULL OR kind IN ('expired','invalidated')"),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["stage_orders.id"],
        ),
        sa.ForeignKeyConstraint(
            ["printer_id"],
            ["virtual_printers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_schedule_history", "schedule_events", ["order_id", "created_at"], unique=False
    )
    op.create_table(
        "job_assignments",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("hold_id", sa.Uuid(), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("virtual_printer_id", sa.Uuid(), nullable=True),
        sa.Column("physical_printer_id", sa.Uuid(), nullable=True),
        sa.Column("slicer_profile_id", sa.Uuid(), nullable=False),
        sa.Column("planned_start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("planned_end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("assigned_by_owner_id", sa.Uuid(), nullable=False),
        sa.Column(
            "approved_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.CheckConstraint(
            "(mode='simulation' AND virtual_printer_id IS NOT NULL AND physical_printer_id IS NULL) OR (mode='live' AND physical_printer_id IS NOT NULL AND virtual_printer_id IS NULL)"
        ),
        sa.CheckConstraint(
            "planned_end_at>planned_start_at AND revision>0 AND status IN ('approved','superseded','released')"
        ),
        sa.ForeignKeyConstraint(
            ["assigned_by_owner_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["hold_id"],
            ["capacity_holds.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["stage_orders.id"],
        ),
        sa.ForeignKeyConstraint(
            ["physical_printer_id"],
            ["physical_printers.id"],
        ),
        sa.ForeignKeyConstraint(
            ["slicer_profile_id"],
            ["slicer_profiles.id"],
        ),
        sa.ForeignKeyConstraint(
            ["virtual_printer_id"],
            ["virtual_printers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("hold_id"),
    )
    op.create_index(
        "ix_assignment_order", "job_assignments", ["order_id", "revision"], unique=False
    )
    op.alter_column("simulation_holds", "fixture_id", existing_type=sa.UUID(), nullable=True)
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    for table, column, start, end, where in (
        (
            "capacity_holds",
            "lane_id",
            "window_start",
            "window_end",
            "status IN ('held','confirmed')",
        ),
        (
            "job_assignments",
            "virtual_printer_id",
            "planned_start_at",
            "planned_end_at",
            "status='approved' AND virtual_printer_id IS NOT NULL",
        ),
        (
            "job_assignments",
            "physical_printer_id",
            "planned_start_at",
            "planned_end_at",
            "status='approved' AND physical_printer_id IS NOT NULL",
        ),
    ):
        op.execute(f"""ALTER TABLE {table} ADD CONSTRAINT no_overlap_{column}
          EXCLUDE USING gist ({column} WITH =, tstzrange({start},{end},'[)') WITH &&)
          WHERE ({where})""")
    op.execute("""CREATE TRIGGER schedule_journal BEFORE UPDATE OR DELETE ON schedule_events
        FOR EACH ROW EXECUTE FUNCTION reject_audit_mutation()""")
    for table, fields in {
        "virtual_printers": "'status','window_start','window_end','version'",
        "capacity_holds": "'status'",
        "job_assignments": "'status'",
    }.items():
        op.execute(f"""CREATE TRIGGER schedule_identity BEFORE UPDATE OR DELETE ON {table}
          FOR EACH ROW EXECUTE FUNCTION guard_stage_identity({fields})""")
    op.execute("""CREATE FUNCTION guard_capacity() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP='UPDATE' AND NOT (
        (OLD.status='held' AND NEW.status IN ('confirmed','expired','invalidated','released')) OR
        (OLD.status='confirmed' AND NEW.status IN ('invalidated','released')))
      THEN RAISE EXCEPTION 'Invalid capacity transition' USING ERRCODE='23514'; END IF;
      IF NEW.status IN ('confirmed','held') AND NOT EXISTS (
        SELECT FROM virtual_printers v JOIN slicer_profiles p ON p.virtual_printer_model_id=v.printer_model_id
        JOIN stage_orders o ON o.id=NEW.order_id
        WHERE v.id=NEW.lane_id AND p.id=NEW.profile_id AND p.active AND p.simulation_only
          AND v.status='ready' AND v.material IN ('both',p.material_key)
          AND o.stage='printing' AND o.mode='simulation' AND o.customer_id=NEW.customer_id
          AND v.window_start<=NEW.window_start AND v.window_end>=NEW.window_end
      ) THEN RAISE EXCEPTION 'Incompatible capacity' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$""")
    op.execute("""CREATE TRIGGER validate_capacity BEFORE INSERT OR UPDATE ON capacity_holds
      FOR EACH ROW EXECUTE FUNCTION guard_capacity()""")
    op.execute("""CREATE FUNCTION guard_assignment() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP='UPDATE' THEN
        IF OLD.status<>'approved' OR NEW.status NOT IN ('released','superseded')
          THEN RAISE EXCEPTION 'Assignment is historical' USING ERRCODE='23514'; END IF;
      ELSIF NEW.status<>'approved' OR NOT EXISTS (
        SELECT FROM capacity_holds h JOIN stage_orders o ON h.order_id=o.id
        JOIN payment_obligations p ON p.id=o.id JOIN payment_credits c ON c.obligation_id=p.id
        JOIN users u ON u.id=NEW.assigned_by_owner_id
        JOIN virtual_printers v ON v.id=h.lane_id JOIN slicer_profiles s ON s.id=h.profile_id
        WHERE h.id=NEW.hold_id AND o.id=NEW.order_id AND o.stage='printing' AND o.status='confirmed'
          AND o.mode=NEW.mode AND p.status='paid' AND u.role='owner' AND u.id<>o.customer_id
          AND h.status='confirmed' AND v.status='ready' AND s.active AND s.simulation_only
          AND h.lane_id=NEW.virtual_printer_id AND h.profile_id=NEW.slicer_profile_id
          AND h.window_start=NEW.planned_start_at AND h.window_end=NEW.planned_end_at
          AND h.window_start>clock_timestamp()
          AND EXISTS (SELECT FROM material_reservations r WHERE r.order_id=o.id
             AND r.order_item_id=h.order_item_id AND r.status='firm')
      ) THEN RAISE EXCEPTION 'Unapproved schedule' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$""")
    op.execute("""CREATE TRIGGER validate_assignment BEFORE INSERT OR UPDATE ON job_assignments
        FOR EACH ROW EXECUTE FUNCTION guard_assignment()""")
    _actor(True)
    # A fixture budget cannot establish a calendar window. Preserve all paid stock.
    op.execute("""WITH paused AS (
        UPDATE stage_orders SET status='on_hold', prior_status='confirmed',version=version+1,updated_at=now()
        WHERE stage='printing' AND status='confirmed' RETURNING id,version
      ), logged AS (
        INSERT INTO audit_logs(actor_kind,system_actor,entity_id,action,reason,metadata_snapshot)
        SELECT 'system','capacity-clock',id,'order.hold','Reserve a printer window after scheduling upgrade',
          jsonb_build_object('version',version,'mode','simulation','stage','printing') FROM paused
        RETURNING id,entity_id
      ) INSERT INTO order_events(order_id,version,audit_id,action,status)
        SELECT p.id,p.version,l.id,'hold','on_hold' FROM paused p JOIN logged l ON l.entity_id=p.id""")
    op.execute("""INSERT INTO inventory_events(kind,variant_id,spool_id,reservation_id,grams,reason)
        SELECT 'expired',variant_id,spool_id,id,remaining_grams,'Checkout calendar upgraded'
        FROM material_reservations WHERE status='held'""")
    op.execute(
        "UPDATE material_reservations SET status='expired',remaining_grams=0 WHERE status='held'"
    )
    op.execute("UPDATE simulation_holds SET status='released' WHERE status='held'")


def _actor(up: bool) -> None:
    allowed = "'analysis-orchestrator','quotation-clock','inventory-migration'" + (
        ",'capacity-clock'" if up else ""
    )
    op.drop_constraint("ck_audit_actor", "audit_logs", type_="check")
    op.create_check_constraint(
        "ck_audit_actor",
        "audit_logs",
        "(actor_kind='user' AND actor_user_id IS NOT NULL AND system_actor IS NULL) OR "
        f"(actor_kind='system' AND actor_user_id IS NULL AND system_actor IN ({allowed}))",
    )


def downgrade() -> None:
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT FROM schedule_events) OR EXISTS(SELECT FROM virtual_printers)
      OR EXISTS(SELECT FROM physical_printers) OR EXISTS(SELECT FROM audit_logs WHERE system_actor='capacity-clock')
      THEN RAISE EXCEPTION 'Refusing to erase scheduling history'; END IF; END $$""")
    _actor(False)
    op.alter_column("simulation_holds", "fixture_id", existing_type=sa.UUID(), nullable=False)
    op.drop_index("ix_assignment_order", table_name="job_assignments")
    op.drop_table("job_assignments")
    op.drop_index("ix_schedule_history", table_name="schedule_events")
    op.drop_table("schedule_events")
    op.drop_index("ix_capacity_order", table_name="capacity_holds")
    op.drop_index("ix_capacity_expiry", table_name="capacity_holds")
    op.drop_table("capacity_holds")
    op.drop_table("virtual_printers")
    op.drop_table("physical_printers")
    op.execute("DROP FUNCTION guard_capacity()")
    op.execute("DROP FUNCTION guard_assignment()")
