"""Only the exact paid, agreed and customer-approved model may be released."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.business_models import ServiceRequest
from app.database.design_models import DesignProject, DesignReview, DesignScope, DesignVersion
from app.database.intake_models import UploadedFile
from app.database.payment_models import Credit, Obligation, StageOrder
from app.database.pricing_models import PricingEstimate
from app.database.production_models import DesignDelivery, Run
from app.database.quotation_models import Quotation
from app.intake.storage import PrivateStorage
from app.services.order_records import conflict


async def approved(
    db: AsyncSession, rid: UUID
) -> tuple[DesignProject, DesignScope, DesignVersion, UploadedFile] | None:
    row = (
        await db.execute(
            select(DesignProject, DesignScope, DesignVersion, UploadedFile, PricingEstimate)
            .join(DesignScope, DesignScope.id == DesignProject.approved_scope_id)
            .join(DesignVersion, DesignVersion.id == DesignProject.approved_version_id)
            .join(DesignReview, DesignReview.design_version_id == DesignVersion.id)
            .join(UploadedFile, UploadedFile.id == DesignVersion.manufacturing_file_id)
            .join(StageOrder, StageOrder.id == DesignProject.request_id)
            .join(Obligation, Obligation.id == StageOrder.id)
            .join(Credit, Credit.obligation_id == StageOrder.id)
            .join(Quotation, Quotation.id == StageOrder.quotation_id)
            .join(PricingEstimate, PricingEstimate.id == Quotation.estimate_id)
            .where(
                DesignProject.request_id == rid,
                DesignProject.state == "approved",
                DesignProject.latest_version_id == DesignVersion.id,
                DesignVersion.scope_id == DesignScope.id,
                DesignProject.fixture_scope_id == DesignScope.id,
                DesignScope.agreed_by == DesignProject.customer_id,
                DesignReview.customer_id == DesignProject.customer_id,
                DesignReview.decision == "approved",
                DesignVersion.manufacturing_ready,
                UploadedFile.request_id == rid,
                UploadedFile.owner_id == DesignProject.customer_id,
                UploadedFile.purpose == "design_manufacturing",
                UploadedFile.storage_state == "ready",
                UploadedFile.validation_status == "validated",
                UploadedFile.sha256.is_not(None),
                StageOrder.customer_id == DesignProject.customer_id,
                StageOrder.stage == "design",
                StageOrder.status == "confirmed",
                StageOrder.mode == "simulation",
                Obligation.status == "paid",
            )
        )
    ).one_or_none()
    if not row:
        return None
    project, scope, version, file, estimate = row
    if estimate.source_snapshot["scope"]["id"] != str(scope.id):
        return None
    return project, scope, version, file


async def release(
    db: AsyncSession, row: ServiceRequest, version_id: UUID, storage: PrivateStorage
) -> None:
    from app.services.design import required_file

    data = await approved(db, row.id)
    if not data or data[2].id != version_id:
        raise conflict("design_changed", "Check the paid scope and exact approved model.")
    _, scope, version, file = data
    await required_file(db, storage, row, file.id, "design_manufacturing")
    if scope.specification["includes_digital_delivery"] is True:
        db.add(
            DesignDelivery(
                order_id=row.id, version_id=version.id, file_id=file.id, sha256=file.sha256
            )
        )
    elif row.service_type != "design_and_print":
        raise conflict()


async def released(db: AsyncSession, file: UploadedFile, customer: UUID) -> bool:
    record = await db.get(DesignDelivery, file.request_id)
    if not record or record.file_id != file.id or record.sha256 != file.sha256:
        return False
    run = await db.get(Run, file.request_id)
    data = await approved(db, file.request_id)
    return bool(
        run
        and run.phase == "completed"
        and data
        and data[0].customer_id == customer
        and data[1].specification["includes_digital_delivery"] is True
        and data[2].id == record.version_id
    )
