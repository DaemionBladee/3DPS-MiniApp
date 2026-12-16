"""inventory

Revision ID: 0010_inventory
Revises: 0009_manual_transfers
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010_inventory"
down_revision: str | None = "0009_manual_transfers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:

    op.create_table(
        "materials",
        sa.Column("key", sa.String(length=32), nullable=False),
        sa.Column("type_name", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("key"),
        sa.UniqueConstraint("type_name"),
    )
    op.create_table(
        "suppliers",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("contact", sa.String(length=150), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "material_variants",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("material_key", sa.String(length=32), nullable=False),
        sa.Column("color_key", sa.String(length=32), nullable=False),
        sa.Column("brand", sa.String(length=80), nullable=False),
        sa.Column("grade", sa.String(length=60), nullable=False),
        sa.Column("diameter_mm", sa.Numeric(precision=4, scale=2), nullable=False),
        sa.Column("minimum_g", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint("minimum_g>=0 AND diameter_mm BETWEEN 1.5 AND 3 AND version>0"),
        sa.ForeignKeyConstraint(
            ["material_key"],
            ["materials.key"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("material_key", "color_key", "brand", "grade", "diameter_mm"),
    )
    op.create_table(
        "filament_spools",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("mode", sa.String(length=16), server_default="simulation", nullable=False),
        sa.Column("label", sa.String(length=48), nullable=False),
        sa.Column("variant_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=True),
        sa.Column("purchased_grams", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("tare_grams", sa.Numeric(precision=18, scale=3), nullable=True),
        sa.Column("cost_total", sa.Numeric(precision=18, scale=0), nullable=False),
        sa.Column(
            "purchased_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("location", sa.String(length=80), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint(
            "mode='simulation' AND purchased_grams>0 AND tare_grams>=0 AND cost_total>=0 AND version>0"
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
        ),
        sa.ForeignKeyConstraint(
            ["variant_id"],
            ["material_variants.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "variant_id"),
        sa.UniqueConstraint("label"),
    )
    op.create_index(
        "ix_spool_variant", "filament_spools", ["variant_id", "purchased_at"], unique=False
    )
    op.create_table(
        "material_reservations",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("order_item_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("variant_id", sa.Uuid(), nullable=False),
        sa.Column("spool_id", sa.Uuid(), nullable=False),
        sa.Column("grams", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("remaining_grams", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "grams>0 AND remaining_grams BETWEEN 0 AND grams AND ((status IN ('held','firm') AND remaining_grams>0) OR (status IN ('expired','released','consumed') AND remaining_grams=0)) AND (status<>'held' OR grams=remaining_grams)"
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
            ["spool_id", "variant_id"],
            ["filament_spools.id", "filament_spools.variant_id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "spool_id"),
    )
    op.create_index(
        "ix_material_active",
        "material_reservations",
        ["spool_id", "status", "expires_at"],
        unique=False,
    )
    op.create_index(
        "ix_material_expiry", "material_reservations", ["status", "expires_at"], unique=False
    )
    op.create_index(
        "ix_material_order", "material_reservations", ["order_id", "status"], unique=False
    )
    op.create_table(
        "inventory_events",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("variant_id", sa.Uuid(), nullable=False),
        sa.Column("spool_id", sa.Uuid(), nullable=True),
        sa.Column("reservation_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("grams", sa.Numeric(precision=18, scale=3), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint("actor_id IS NOT NULL OR kind='expired'"),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reservation_id"],
            ["material_reservations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["spool_id"],
            ["filament_spools.id"],
        ),
        sa.ForeignKeyConstraint(
            ["variant_id"],
            ["material_variants.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_inventory_history", "inventory_events", ["spool_id", "created_at"], unique=False
    )
    op.create_table(
        "material_consumptions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("reservation_id", sa.Uuid(), nullable=False),
        sa.Column("spool_id", sa.Uuid(), nullable=False),
        sa.Column("grams", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("wasted_grams", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("grams>=0 AND wasted_grams>=0 AND grams+wasted_grams>0"),
        sa.ForeignKeyConstraint(
            ["id"],
            ["inventory_events.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reservation_id", "spool_id"],
            ["material_reservations.id", "material_reservations.spool_id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "inventory_movements",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("spool_id", sa.Uuid(), nullable=False),
        sa.Column("consumption_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("delta_grams", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.CheckConstraint(
            "(kind IN ('opening_stock','purchase','return') AND delta_grams>0) OR (kind IN ('consume','waste') AND delta_grams<0) OR (kind='adjustment' AND delta_grams<>0)"
        ),
        sa.CheckConstraint(
            "(kind='consume' AND consumption_id IS NOT NULL) OR (kind='waste') OR (kind NOT IN ('consume','waste') AND consumption_id IS NULL)"
        ),
        sa.CheckConstraint("consumption_id IS NULL OR consumption_id=event_id"),
        sa.ForeignKeyConstraint(
            ["consumption_id"],
            ["material_consumptions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["inventory_events.id"],
        ),
        sa.ForeignKeyConstraint(
            ["spool_id"],
            ["filament_spools.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id", "kind"),
    )
    op.create_index("ix_variant_events", "inventory_events", ["variant_id", "created_at"])
    op.create_index("ix_consumption_reservation", "material_consumptions", ["reservation_id"])
    op.create_index("ix_consumption_spool", "material_consumptions", ["spool_id"])
    op.create_index("ix_usage_event", "inventory_movements", ["consumption_id"])
    op.create_index("ix_movement_spool", "inventory_movements", ["spool_id"], unique=False)
    op.create_index(
        "uq_spool_initial",
        "inventory_movements",
        ["spool_id"],
        unique=True,
        postgresql_where=sa.text("kind IN ('opening_stock','purchase')"),
    )

    op.execute("INSERT INTO materials VALUES ('dev-pla','PLA'), ('dev-petg','PETG')")
    for table in (
        "materials",
        "suppliers",
        "inventory_movements",
        "inventory_events",
        "material_consumptions",
    ):
        op.execute(f"""CREATE TRIGGER inventory_append_only BEFORE UPDATE OR DELETE ON {table}
          FOR EACH ROW EXECUTE FUNCTION reject_audit_mutation()""")
    for table, fields in {
        "filament_spools": "'version'",
        "material_variants": "'minimum_g','active','version'",
        "material_reservations": "'status','remaining_grams'",
    }.items():
        op.execute(f"""CREATE TRIGGER inventory_identity BEFORE UPDATE OR DELETE ON {table}
          FOR EACH ROW EXECUTE FUNCTION guard_stage_identity({fields})""")
    op.execute("""CREATE FUNCTION inventory_transition() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF OLD.status NOT IN ('held','firm') OR NEW.remaining_grams>OLD.remaining_grams
        OR (OLD.status='held' AND NEW.status NOT IN ('firm','expired','released'))
        OR (OLD.status='held' AND NEW.status='firm' AND NEW.remaining_grams<>OLD.grams)
        OR (OLD.status='firm' AND NEW.status NOT IN ('firm','released','consumed'))
      THEN RAISE EXCEPTION 'Invalid material transition' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$""")
    op.execute("""CREATE TRIGGER material_transition BEFORE UPDATE ON material_reservations
                  FOR EACH ROW EXECUTE FUNCTION inventory_transition()""")
    op.execute("""CREATE FUNCTION check_spool_balance() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE
      sid uuid := COALESCE(to_jsonb(NEW)->>'spool_id',to_jsonb(NEW)->>'id')::uuid;
      available numeric; reserved numeric; initial numeric;
    BEGIN
      SELECT purchased_grams INTO initial FROM filament_spools WHERE id=sid FOR UPDATE;
      IF TG_TABLE_NAME='inventory_movements' THEN
        IF NOT EXISTS (
          SELECT FROM inventory_events e JOIN filament_spools s ON s.id=e.spool_id
          WHERE e.id=NEW.event_id AND s.id=sid AND e.variant_id=s.variant_id AND (
            (NEW.consumption_id IS NOT NULL AND e.kind IN ('consumed','partial_use'))
            OR (NEW.consumption_id IS NULL AND (
              (NEW.kind=e.kind AND e.grams=abs(NEW.delta_grams))
              OR (NEW.kind='adjustment' AND e.kind IN ('count','remove','add'))
            ))
          )
        ) THEN RAISE EXCEPTION 'Movement does not match event' USING ERRCODE='23514'; END IF;
      END IF;
      SELECT sum(delta_grams) INTO available FROM inventory_movements WHERE spool_id=sid;
      SELECT coalesce(sum(remaining_grams),0) INTO reserved FROM material_reservations
        WHERE spool_id=sid AND status IN ('firm','held');
      IF available IS NULL OR available<reserved OR NOT EXISTS (
        SELECT FROM inventory_movements WHERE spool_id=sid AND kind IN ('purchase','opening_stock') AND delta_grams=initial
      ) THEN RAISE EXCEPTION 'Unbalanced spool' USING ERRCODE='23514'; END IF;
      IF EXISTS (
        SELECT FROM material_reservations r JOIN stage_orders o ON r.order_id=o.id
        WHERE r.spool_id=sid AND (o.stage<>'printing' OR o.customer_id<>r.customer_id
        OR (r.status='firm' AND o.status NOT IN ('confirmed','on_hold'))
        OR (r.status IN ('firm','consumed') AND r.grams-r.remaining_grams<>
          (SELECT coalesce(sum(grams+wasted_grams),0) FROM material_consumptions WHERE reservation_id=r.id)))
      ) THEN RAISE EXCEPTION 'Unbalanced allocation' USING ERRCODE='23514'; END IF;
      IF EXISTS (
        SELECT FROM material_consumptions c JOIN inventory_events e ON e.id=c.id WHERE c.spool_id=sid AND
        (e.spool_id IS DISTINCT FROM sid OR e.reservation_id IS DISTINCT FROM c.reservation_id
        OR e.grams IS DISTINCT FROM c.grams+c.wasted_grams OR c.grams<>(SELECT coalesce(-sum(delta_grams),0) FROM inventory_movements
          WHERE consumption_id=c.id AND spool_id=sid AND kind='consume')
        OR c.wasted_grams<>(SELECT coalesce(-sum(delta_grams),0) FROM inventory_movements
          WHERE consumption_id=c.id AND spool_id=sid AND kind='waste'))
      ) THEN RAISE EXCEPTION 'Unbalanced usage' USING ERRCODE='23514'; END IF;
      RETURN NULL;
    END $$""")
    for table in (
        "filament_spools",
        "inventory_movements",
        "material_reservations",
        "material_consumptions",
    ):
        op.execute(f"""CREATE CONSTRAINT TRIGGER reconcile_stock AFTER INSERT OR UPDATE ON {table}
                   DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_spool_balance()""")
    # A pre-M10 time fixture is not proof of ledger stock. Preserve verified credits.
    _audit_actor(True)
    op.execute("""WITH paused AS (
      UPDATE stage_orders SET status='on_hold', prior_status='confirmed', version=version+1,
      updated_at=now() WHERE stage='printing' AND status='confirmed' RETURNING id,version
    ), logged AS (
      INSERT INTO audit_logs(actor_kind,system_actor,entity_id,action,reason,metadata_snapshot)
      SELECT 'system','inventory-migration',id,'order.hold','Recheck spool stock after inventory upgrade',
        jsonb_build_object('version',version,'mode','simulation','stage','printing') FROM paused
      RETURNING id,entity_id
    ) INSERT INTO order_events(order_id,version,audit_id,action,status)
        SELECT p.id,p.version,l.id,'hold','on_hold' FROM paused p JOIN logged l ON l.entity_id=p.id""")
    op.execute("UPDATE simulation_holds SET status='released' WHERE status IN ('held','firm')")


def _audit_actor(up: bool) -> None:
    actors = "'analysis-orchestrator','quotation-clock'" + (",'inventory-migration'" if up else "")
    op.drop_constraint("ck_audit_actor", "audit_logs", type_="check")
    op.create_check_constraint(
        "ck_audit_actor",
        "audit_logs",
        "(actor_kind='user' AND actor_user_id IS NOT NULL AND system_actor IS NULL) OR "
        f"(actor_kind='system' AND actor_user_id IS NULL AND system_actor IN ({actors}))",
    )


def downgrade() -> None:
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT FROM inventory_events) OR
      EXISTS(SELECT FROM audit_logs WHERE system_actor='inventory-migration')
      THEN RAISE EXCEPTION 'Refusing to erase inventory history'; END IF; END $$""")
    _audit_actor(False)

    op.drop_index(
        "uq_spool_initial",
        table_name="inventory_movements",
        postgresql_where=sa.text("kind IN ('opening_stock','purchase')"),
    )
    op.drop_index("ix_variant_events", table_name="inventory_events")
    op.drop_index("ix_consumption_reservation", table_name="material_consumptions")
    op.drop_index("ix_consumption_spool", table_name="material_consumptions")
    op.drop_index("ix_usage_event", table_name="inventory_movements")
    op.drop_index("ix_movement_spool", table_name="inventory_movements")
    op.drop_table("inventory_movements")
    op.drop_table("material_consumptions")
    op.drop_index("ix_inventory_history", table_name="inventory_events")
    op.drop_table("inventory_events")
    op.drop_index("ix_material_order", table_name="material_reservations")
    op.drop_index("ix_material_expiry", table_name="material_reservations")
    op.drop_index("ix_material_active", table_name="material_reservations")
    op.drop_table("material_reservations")
    op.drop_index("ix_spool_variant", table_name="filament_spools")
    op.drop_table("filament_spools")
    op.drop_table("material_variants")
    op.drop_table("suppliers")
    op.drop_table("materials")

    op.execute("DROP FUNCTION check_spool_balance()")
    op.execute("DROP FUNCTION inventory_transition()")
