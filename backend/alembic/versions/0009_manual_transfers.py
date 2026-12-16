"""Switch simulated checkout to screenshot-backed manual MMK transfers."""

from alembic import op

revision = "0009_manual_transfers"
down_revision = "0008_stage_payments"
branch_labels = None
depends_on = None


def currency_rules(upgrade: bool) -> None:
    design = "IN ('MMK','XTR')" if upgrade else "='XTR'"
    for table, name, rule in [
        (
            "pricing_policies",
            "ck_pricing_policy_currency",
            f"(stage_kind='printing' AND currency_code='MMK') OR (stage_kind='design' AND currency_code {design})",
        ),
        (
            "pricing_estimates",
            "ck_estimate_currency_category",
            f"(stage_kind='printing' AND currency_code='MMK' AND payment_category='physical_goods') OR (stage_kind='design' AND currency_code {design} AND payment_category='digital_goods')",
        ),
        (
            "payment_obligations",
            "payment_obligations_check",
            f"(category='digital_goods' AND currency {design}) OR (category='physical_goods' AND currency='MMK')",
        ),
    ]:
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, rule)
    # Preserve all previous deferred balance checks and historical XTR records.
    old, new = "(p.currency='XTR')", "(p.category='digital_goods')"
    if not upgrade:
        old, new = new, old
    op.execute(
        """DO $$
        DECLARE original text := pg_get_functiondef('check_stage_balance()'::regprocedure);
        BEGIN
          IF strpos(original, $old$OLD_TEST$old$) = 0 THEN
            RAISE EXCEPTION 'Unexpected stage balance definition';
          END IF;
          EXECUTE replace(original, $old$OLD_TEST$old$, $new$NEW_TEST$new$);
        END $$""".replace("OLD_TEST", old).replace("NEW_TEST", new)
    )


def upgrade() -> None:
    currency_rules(True)
    op.execute("""CREATE TABLE bank_accounts (
        version integer PRIMARY KEY CHECK (version>0),
        bank_name varchar(80) NOT NULL,
        account_name varchar(100) NOT NULL,
        account_number varchar(34) NOT NULL CHECK (account_number ~ '^[0-9]{6,34}$'),
        created_by uuid NOT NULL REFERENCES users(id),
        created_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("""CREATE TABLE order_bank_accounts (
        order_id uuid PRIMARY KEY REFERENCES stage_orders(id),
        account_version integer NOT NULL REFERENCES bank_accounts(version)
    )""")
    for table in ("bank_accounts", "order_bank_accounts"):
        op.execute(f"""CREATE TRIGGER immutable_account BEFORE UPDATE OR DELETE ON {table}
          FOR EACH ROW EXECUTE FUNCTION reject_audit_mutation()""")
    op.execute("""CREATE FUNCTION require_manual_transfer() RETURNS trigger LANGUAGE plpgsql AS $$
      BEGIN
        IF TG_TABLE_NAME='payment_attempts' THEN
          IF NEW.method<>'mock_transfer' OR NEW.receipt IS NULL OR NEW.receipt_hash IS NULL
             OR NEW.status<>'pending_verification' OR NOT EXISTS (
               SELECT FROM order_bank_accounts b JOIN payment_obligations p ON p.id=b.order_id
               WHERE b.order_id=NEW.obligation_id AND p.currency='MMK' AND p.mode='simulation'
             ) THEN RAISE EXCEPTION 'Manual transfer proof required' USING ERRCODE='23514'; END IF;
        ELSIF TG_TABLE_NAME='payment_credits' THEN
          IF NEW.provider<>'mock_transfer' OR NEW.verified_by IS NULL OR NOT EXISTS (
            SELECT FROM payment_attempts a JOIN order_bank_accounts b ON b.order_id=a.obligation_id
            WHERE a.id=NEW.attempt_id AND a.receipt IS NOT NULL AND a.receipt_hash IS NOT NULL
          ) THEN RAISE EXCEPTION 'Manual review required' USING ERRCODE='23514'; END IF;
        ELSE RAISE EXCEPTION 'Provider events disabled' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
      END $$""")
    for table in ("payment_attempts", "payment_credits", "sandbox_stars_events"):
        op.execute(f"""CREATE TRIGGER manual_only BEFORE INSERT ON {table}
          FOR EACH ROW EXECUTE FUNCTION require_manual_transfer()""")


def downgrade() -> None:
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT FROM bank_accounts)
      THEN RAISE EXCEPTION 'Refusing to erase bank account history'; END IF; END $$""")
    for table in ("payment_attempts", "payment_credits", "sandbox_stars_events"):
        op.execute(f"DROP TRIGGER manual_only ON {table}")
    op.execute("DROP FUNCTION require_manual_transfer()")
    op.drop_table("order_bank_accounts")
    op.drop_table("bank_accounts")
    currency_rules(False)
