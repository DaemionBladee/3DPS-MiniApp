"""Cash basis, by ledger currency and occurrence time. No customer data in aggregates."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.communication_schemas import MoneyRow, Summary, UsageRow
from app.database.models import User
from app.services.auth import require_owner
from app.services.quotations import clock

Mode = Literal["live", "simulation"]

# Union independent facts before aggregating. A rejected proof followed by an accepted
# proof must never multiply the immutable credit. Pending review is a current snapshot.
CASH = text("""
WITH facts AS (
  SELECT p.currency, 'payment' kind, 0 amount FROM payment_attempts a
  JOIN payment_obligations p ON p.id=a.obligation_id
  WHERE p.mode=:mode AND a.submitted_at >= :start AND a.submitted_at < :stop
  UNION ALL
  SELECT currency,'credit',amount FROM payment_credits
  WHERE mode=:mode AND recorded_at >= :start AND recorded_at < :stop
  UNION ALL
  SELECT r.currency,'refund',r.amount FROM payment_refunds r
  JOIN payment_credits c ON c.obligation_id=r.obligation_id AND c.currency=r.currency
  WHERE c.mode=:mode AND r.processed_at >= :start AND r.processed_at < :stop
  UNION ALL
  SELECT currency,'review',0 FROM payment_obligations WHERE mode=:mode AND status='under_review'
)
SELECT currency, count(*) FILTER (WHERE kind='payment') payments,
  count(*) FILTER (WHERE kind='credit') credits,
  sum(CASE WHEN kind='credit' THEN amount ELSE 0 END) received,
  count(*) FILTER (WHERE kind='refund') refunds,
  sum(CASE WHEN kind='refund' THEN amount ELSE 0 END) returned,
  sum(CASE WHEN kind='refund' THEN -amount ELSE amount END) net,
  count(*) FILTER (WHERE kind='review') awaiting_review
FROM facts GROUP BY currency ORDER BY currency
""")

# Use job-cost snapshots when present. Pre-production consumption is valued once
# against its immutable spool receipt and never added again via stock movements.
MATERIAL = text("""
WITH usage AS (
 SELECT id,spool_id,grams,wasted_grams FROM material_consumptions
 WHERE recorded_at >= :start AND recorded_at < :stop
 UNION ALL
 SELECT NULL, m.spool_id, 0, -m.delta_grams
 FROM inventory_movements m JOIN inventory_events e ON e.id=m.event_id
 WHERE m.kind='waste' AND m.consumption_id IS NULL
   AND e.created_at >= :start AND e.created_at < :stop
)
SELECT v.material_key material, sum(c.grams) parts_g, sum(c.wasted_grams) waste_g,
  sum(coalesce(j.cost_mmk,round((c.grams+c.wasted_grams)*s.cost_total/s.purchased_grams,3))) cost_mmk
FROM usage c JOIN filament_spools s ON s.id=c.spool_id
JOIN material_variants v ON v.id=s.variant_id
LEFT JOIN job_usage j ON j.consumption_id=c.id
WHERE s.mode=:mode
GROUP BY v.material_key ORDER BY v.material_key
""")


async def summary(db: AsyncSession, user: User, mode: Mode, days: int) -> Summary:
    require_owner(user)
    await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
    until = await clock(db)
    since = until - timedelta(days=days) if days else None
    params = {
        "mode": mode,
        "start": since or datetime.min.replace(tzinfo=UTC),
        "stop": until,
    }
    balances = [MoneyRow.model_validate(r) for r in (await db.execute(CASH, params)).mappings()]
    usage = [UsageRow.model_validate(r) for r in (await db.execute(MATERIAL, params)).mappings()]
    return Summary(
        mode=mode,
        since=since,
        until=until,
        balances=balances,
        usage=usage,
        total_cost_mmk=sum((u.cost_mmk for u in usage), Decimal(0)),
        total_grams=sum((u.parts_g + u.waste_g for u in usage), Decimal(0)),
        waste_grams=sum((u.waste_g for u in usage), Decimal(0)),
    )
