# SPDX-License-Identifier: AGPL-3.0-or-later
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.billing.revenuecat import sync, webhook
from app.core.billing.web import checkout as web_checkout
from app.core.billing.web import webhook as web_webhook
from app.core.billing.web.subscription import create_portal_url
from app.core.rate_limit import check_rate_limit
from app.core.security import get_current_user
from app.database import get_db_session
from app.models.user import User
from app.schemas.checkout import CheckoutCreate, CheckoutRead, PortalRead
from app.schemas.user import UserRead

router = APIRouter(prefix="/billing", tags=["billing"])


# RevenueCat resends an event unless the reply is exactly 200.
@router.post("/revenuecat/webhook", status_code=status.HTTP_200_OK)
async def revenuecat_webhook(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    body = await request.body()
    payload = webhook.verify_webhook_payload(authorization, body)
    await webhook.sync_from_webhook(db, payload)


@router.post("/revenuecat/sync", response_model=UserRead)
async def revenuecat_sync_licence(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> User:
    await check_rate_limit("revenuecat-sync", str(current_user.id), limit=10, window_seconds=3600)
    await sync.sync_from_revenuecat(db, current_user)
    await db.refresh(current_user)
    return current_user


@router.post("/checkouts")
async def start_checkout(
    body: CheckoutCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> CheckoutRead:
    await check_rate_limit("checkout-start", str(current_user.id), limit=20, window_seconds=3600)
    return await web_checkout.start_checkout(db, current_user, body.id, body.path)


@router.get("/checkouts/{checkout_id}")
async def read_checkout(
    checkout_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> CheckoutRead:
    await check_rate_limit("checkout-read", str(current_user.id), limit=60, window_seconds=3600)
    return await web_checkout.read_checkout(db, current_user, checkout_id)


@router.post("/portal")
async def open_billing_portal(current_user: Annotated[User, Depends(get_current_user)]) -> PortalRead:
    await check_rate_limit("billing-portal", str(current_user.id), limit=20, window_seconds=3600)
    return PortalRead(url=await create_portal_url(current_user))


@router.post("/stripe/webhook", status_code=status.HTTP_204_NO_CONTENT)
async def stripe_webhook(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    stripe_signature: Annotated[str | None, Header()] = None,
) -> None:
    event = web_webhook.verify_webhook_payload(stripe_signature, await request.body())
    await web_webhook.sync_from_webhook(db, event)
