"""M08 immutable simulation offers, review journal and private alerts."""

from alembic import op

revision = "0007_quotations"
down_revision = "0006_pricing_eligibility"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE quotations (
	id UUID DEFAULT gen_random_uuid() NOT NULL,
	request_id UUID NOT NULL,
	customer_id UUID NOT NULL,
	version INTEGER NOT NULL,
	mode VARCHAR(20) DEFAULT 'simulation_offer' NOT NULL,
	estimate_id UUID NOT NULL,
	status VARCHAR(20) NOT NULL,
	currency_code VARCHAR(3) NOT NULL,
	total NUMERIC(28, 8) NOT NULL,
	lines JSONB NOT NULL,
	notes VARCHAR(1500) NOT NULL,
	internal_notes VARCHAR(1500) NOT NULL,
	validity_minutes INTEGER NOT NULL,
	approved_by UUID,
	issued_at TIMESTAMP WITH TIME ZONE,
	expires_at TIMESTAMP WITH TIME ZONE,
	accepted_at TIMESTAMP WITH TIME ZONE,
	rejected_at TIMESTAMP WITH TIME ZONE,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(estimate_id, request_id, customer_id) REFERENCES pricing_estimates (id, request_id, customer_id) ON DELETE RESTRICT,
	UNIQUE (request_id, version),
	UNIQUE (request_id, id),
	CONSTRAINT ck_quotation_terms CHECK (mode='simulation_offer' AND version>0 AND currency_code IN ('MMK','XTR') AND total>0 AND total<=1000000000000000 AND total=trunc(total) AND validity_minutes BETWEEN 1 AND 1440),
	CONSTRAINT ck_quotation_status CHECK ((status='draft' AND issued_at IS NULL AND expires_at IS NULL AND approved_by IS NULL)
        OR (status IN ('test_issued','test_accepted','test_declined','test_expired','test_superseded') AND approved_by IS NOT NULL AND approved_by<>customer_id AND issued_at IS NOT NULL AND expires_at IS NOT NULL AND expires_at>issued_at)),
	CONSTRAINT ck_quotation_response CHECK ((status='test_accepted')=(accepted_at IS NOT NULL) AND (status='test_declined')=(rejected_at IS NOT NULL)),
	FOREIGN KEY(approved_by) REFERENCES users (id) ON DELETE RESTRICT
)""")
    op.execute(
        """CREATE INDEX ix_quotation_due ON quotations (expires_at) WHERE status='test_issued'"""
    )
    op.execute(
        """CREATE UNIQUE INDEX uq_quotation_active ON quotations (request_id) WHERE status IN ('draft','test_issued','test_accepted')"""
    )
    op.execute("""CREATE TABLE quotation_reviews (
	request_id UUID NOT NULL,
	sequence INTEGER NOT NULL,
	status VARCHAR(32) NOT NULL,
	quotation_id UUID,
	audit_id UUID NOT NULL,
	PRIMARY KEY (request_id, sequence),
	FOREIGN KEY(request_id, quotation_id) REFERENCES quotations (request_id, id) ON DELETE RESTRICT,
	CONSTRAINT ck_review_state CHECK (sequence>0 AND status IN ('pending_review','clarification_requested','changes_requested','draft','issued','accepted','rejected','expired')),
	FOREIGN KEY(request_id) REFERENCES service_requests (id) ON DELETE RESTRICT,
	UNIQUE (audit_id),
	FOREIGN KEY(audit_id) REFERENCES audit_logs (id) ON DELETE RESTRICT
)""")
    op.execute("""ALTER TABLE notification_outbox DROP CONSTRAINT ck_outbox_pending,
      ALTER COLUMN recipient_user_id DROP NOT NULL,
      ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0,
      ADD COLUMN next_attempt_at timestamptz NOT NULL DEFAULT now(),
      ADD CONSTRAINT ck_outbox_delivery CHECK(status IN ('pending','sent') AND attempts>=0 AND (recipient_user_id IS NOT NULL OR event_type LIKE 'quotation.%'))""")
    op.execute(
        "CREATE INDEX ix_quote_delivery ON notification_outbox(next_attempt_at) WHERE status='pending' AND event_type LIKE 'quotation.%'"
    )
    op.execute("""ALTER TABLE audit_logs DROP CONSTRAINT ck_audit_actor, ADD CONSTRAINT ck_audit_actor CHECK
        ((actor_kind='user' AND actor_user_id IS NOT NULL AND system_actor IS NULL) OR
         (actor_kind='system' AND actor_user_id IS NULL AND system_actor IN ('analysis-orchestrator','quotation-clock')))""")
    op.execute("""CREATE TRIGGER review_history BEFORE UPDATE OR DELETE ON quotation_reviews
        FOR EACH ROW EXECUTE FUNCTION reject_audit_mutation()""")
    op.execute("""CREATE FUNCTION guard_quotation() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE e pricing_estimates; item jsonb; amount numeric := 0;
    BEGIN
      IF TG_OP='DELETE' OR (TG_OP='INSERT' AND NEW.status<>'draft') THEN
        RAISE EXCEPTION 'Quotations start as drafts and cannot be removed' USING ERRCODE='23514';
      END IF;
      IF TG_OP='UPDATE' THEN
        IF (NEW.id,NEW.version,NEW.customer_id,NEW.request_id,NEW.created_at) IS DISTINCT FROM
           (OLD.id,OLD.version,OLD.customer_id,OLD.request_id,OLD.created_at)
          OR (OLD.status='draft' AND NEW.status NOT IN ('draft','test_issued'))
          OR OLD.status NOT IN ('draft','test_issued') THEN
          RAISE EXCEPTION 'Invalid quotation transition' USING ERRCODE='23514';
        END IF;
        IF OLD.status='test_issued' THEN
          IF (to_jsonb(NEW)-ARRAY['status','updated_at','accepted_at','rejected_at']) IS DISTINCT FROM
             (to_jsonb(OLD)-ARRAY['status','updated_at','accepted_at','rejected_at'])
            OR NEW.status NOT IN ('test_accepted','test_declined','test_expired','test_superseded')
            OR (NEW.status='test_expired')<>(OLD.expires_at<=clock_timestamp())
            OR COALESCE(NEW.accepted_at,NEW.rejected_at,OLD.issued_at) NOT BETWEEN OLD.issued_at AND OLD.expires_at THEN
             RAISE EXCEPTION 'Issued quotation is immutable or expired' USING ERRCODE='23514';
          END IF;
          RETURN NEW;
        END IF;
        IF NEW.status='test_issued' AND
          ((NEW.lines,NEW.total,NEW.notes,NEW.internal_notes,NEW.validity_minutes,NEW.estimate_id)
            IS DISTINCT FROM (OLD.lines,OLD.total,OLD.notes,OLD.internal_notes,OLD.validity_minutes,OLD.estimate_id)
           OR NOT EXISTS(SELECT FROM users WHERE id=NEW.approved_by AND active AND role='owner')) THEN
           RAISE EXCEPTION 'Approve exactly the reviewed draft' USING ERRCODE='23514';
        END IF;
      END IF;
      SELECT * INTO e FROM pricing_estimates WHERE id=NEW.estimate_id;
      IF NOT FOUND OR e.currency_code<>NEW.currency_code OR e.total IS NULL OR e.total<=0
        OR e.eligibility_decision='error' OR e.expires_at<=clock_timestamp()
        OR NEW.expires_at>least(e.expires_at,NEW.issued_at+make_interval(mins=>NEW.validity_minutes))
        OR NEW.expires_at<=clock_timestamp()
        OR jsonb_typeof(NEW.lines)<>'array' OR jsonb_array_length(NEW.lines) NOT BETWEEN 1 AND 30 THEN
        RAISE EXCEPTION 'Invalid quotation basis' USING ERRCODE='23514';
      END IF;
      FOR item IN SELECT * FROM jsonb_array_elements(NEW.lines) LOOP
        IF NOT (item ?& ARRAY['description','quantity','unit_price','subtotal'])
          OR COALESCE(length(trim(item->>'description')),0)=0
          OR COALESCE(item->>'quantity','') !~ '^[1-9][0-9]{0,4}$'
          OR COALESCE(item->>'unit_price','') !~ '^[0-9]{1,16}([.][0-9]{1,8})?$'
          OR (item->>'unit_price')::numeric<=0
          OR (NEW.currency_code='XTR' AND trunc((item->>'unit_price')::numeric)<>(item->>'unit_price')::numeric)
          OR (item->>'subtotal')::numeric IS DISTINCT FROM (item->>'unit_price')::numeric*(item->>'quantity')::numeric THEN
          RAISE EXCEPTION 'Invalid quotation line' USING ERRCODE='23514';
        END IF;
        amount := amount+(item->>'subtotal')::numeric;
      END LOOP;
      IF amount<>NEW.total THEN RAISE EXCEPTION 'Unbalanced quotation' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END; $$""")
    op.execute("""CREATE TRIGGER quotation_guard BEFORE INSERT OR UPDATE OR DELETE ON quotations
      FOR EACH ROW EXECUTE FUNCTION guard_quotation()""")
    op.execute("""CREATE FUNCTION check_review() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE previous quotation_reviews; prior text; doc text;
    BEGIN
      PERFORM 1 FROM service_requests WHERE id=NEW.request_id AND submitted_at IS NOT NULL FOR UPDATE;
      IF NOT FOUND THEN RAISE EXCEPTION 'Missing submission' USING ERRCODE='23514'; END IF;
      SELECT * INTO previous FROM quotation_reviews WHERE request_id=NEW.request_id ORDER BY sequence DESC LIMIT 1;
      prior := COALESCE(previous.status,'pending_review');
      SELECT status INTO doc FROM quotations WHERE id=NEW.quotation_id;
      IF NEW.sequence<>COALESCE(previous.sequence,0)+1 OR NOT EXISTS
        (SELECT FROM audit_logs WHERE id=NEW.audit_id AND entity_id=NEW.request_id AND action LIKE 'quotation.%')
        OR NOT (CASE
          WHEN NEW.status='clarification_requested' THEN prior IN ('pending_review','changes_requested','expired') AND doc IS NULL
          WHEN NEW.status='pending_review' THEN prior='clarification_requested' AND doc IS NULL
          WHEN NEW.status='changes_requested' THEN prior='issued' AND doc='test_superseded'
          WHEN NEW.status='draft' THEN prior IN ('pending_review','changes_requested','draft','issued','expired') AND doc='draft'
          WHEN NEW.status='issued' THEN prior='draft' AND doc='test_issued'
          WHEN NEW.status='expired' THEN prior='issued' AND doc='test_expired'
          WHEN NEW.status='accepted' THEN prior='issued' AND doc='test_accepted'
          WHEN NEW.status='rejected' THEN (prior='issued' AND doc='test_declined') OR (prior IN ('pending_review','changes_requested','expired') AND doc IS NULL)
          ELSE false END IS TRUE) THEN
        RAISE EXCEPTION 'Invalid review transition' USING ERRCODE='23514';
      END IF;
      RETURN NEW;
    END; $$""")
    op.execute(
        "CREATE TRIGGER validate_review BEFORE INSERT ON quotation_reviews FOR EACH ROW EXECUTE FUNCTION check_review()"
    )

    # Do not permit standalone writes to bypass the audited workflow.
    op.execute("""CREATE FUNCTION quotation_requires_event() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE required text[];
    BEGIN
      required := CASE NEW.status
        WHEN 'draft' THEN ARRAY['quotation.created','quotation.updated']
        WHEN 'test_issued' THEN ARRAY['quotation.published','quotation.reissued']
        WHEN 'test_accepted' THEN ARRAY['quotation.accepted']
        WHEN 'test_declined' THEN ARRAY['quotation.declined']
        WHEN 'test_expired' THEN ARRAY['quotation.expired']
        WHEN 'test_superseded' THEN ARRAY['quotation.superseded'] END;
      IF NOT EXISTS (SELECT FROM audit_logs a WHERE a.entity_id=NEW.request_id
          AND a.xmin=pg_current_xact_id()::xid AND a.action=ANY(required)
          AND a.metadata_snapshot->>'quotation_id'=NEW.id::text
          AND (NEW.status='test_superseded' OR EXISTS(SELECT FROM quotation_reviews WHERE audit_id=a.id))
          AND (NEW.status NOT IN ('test_accepted','test_declined') OR a.actor_user_id=NEW.customer_id)
          AND (NEW.status<>'test_issued' OR a.actor_user_id=NEW.approved_by)) THEN
        RAISE EXCEPTION 'Missing quotation audit' USING ERRCODE='23514';
      END IF;
      RETURN NULL;
    END; $$""")
    op.execute("""CREATE CONSTRAINT TRIGGER quotation_requires_event AFTER INSERT OR UPDATE ON quotations
        DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION quotation_requires_event()""")


def downgrade() -> None:
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT FROM quotations) OR EXISTS(SELECT FROM quotation_reviews)
      OR EXISTS(SELECT FROM notification_outbox WHERE event_type LIKE 'quotation.%') THEN
      RAISE EXCEPTION 'Preserve quotation history before downgrade'; END IF; END; $$""")
    op.execute("DROP TABLE quotation_reviews, quotations")
    op.execute("DROP FUNCTION guard_quotation(), check_review(), quotation_requires_event()")
    op.execute("""ALTER TABLE audit_logs DROP CONSTRAINT ck_audit_actor, ADD CONSTRAINT ck_audit_actor CHECK
        ((actor_kind='user' AND actor_user_id IS NOT NULL AND system_actor IS NULL) OR
         (actor_kind='system' AND actor_user_id IS NULL AND system_actor='analysis-orchestrator'))""")
    op.execute("DROP INDEX ix_quote_delivery")
    op.execute("""ALTER TABLE notification_outbox DROP CONSTRAINT ck_outbox_delivery,
       ALTER COLUMN recipient_user_id SET NOT NULL, DROP COLUMN attempts, DROP COLUMN next_attempt_at,
       ADD CONSTRAINT ck_outbox_pending CHECK(status='pending')""")
