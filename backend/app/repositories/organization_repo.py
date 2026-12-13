import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import set_tenant_context
from app.models.membership import Membership
from app.models.organization import Organization


class OrganizationRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, organization_id: uuid.UUID) -> Organization | None:
        result = await self.session.execute(
            select(Organization).where(Organization.id == organization_id)
        )
        return result.scalar_one_or_none()

    async def get_by_slug(self, slug: str) -> Organization | None:
        result = await self.session.execute(
            select(Organization).where(Organization.slug == slug)
        )
        return result.scalar_one_or_none()

    async def create(
        self, name: str, slug: str, status: str = "active"
    ) -> Organization:
        organization = Organization(name=name, slug=slug, status=status)
        self.session.add(organization)
        await self.session.flush()
        return organization

    async def get_user_organizations(self, user_id: uuid.UUID) -> list[Organization]:
        stmt = (
            select(Organization)
            .join(Membership, Membership.organization_id == Organization.id)
            .where(
                Membership.user_id == user_id,
                Membership.status == "active",
                Organization.status == "active",
            )
        )
        stmt = stmt.order_by(Organization.created_at, Organization.id)
        if self.session.get_bind().dialect.name == "postgresql":
            # Membership RLS requires a tenant even before the first selection.
            # Probe only active IDs and return only the caller's memberships.
            ids = await self.session.scalars(
                select(Organization.id)
                .where(Organization.status == "active")
                .order_by(Organization.created_at, Organization.id)
            )
            found = []
            previous = self.session.info.copy()
            savepoint = await self.session.begin_nested()
            try:
                for org_id in ids:
                    await set_tenant_context(self.session, org_id)
                    org = await self.session.scalar(
                        stmt.where(Organization.id == org_id)
                    )
                    if org:
                        found.append(org)
            finally:
                # Roll back SET LOCAL as well as restoring diagnostic state.
                await savepoint.rollback()
                for key in ("current_org", "current_user"):
                    self.session.info.pop(key, None)
                    if key in previous:
                        self.session.info[key] = previous[key]
            return found
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
