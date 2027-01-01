# SPDX-License-Identifier: AGPL-3.0-or-later
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

import stripe
from fastapi import HTTPException, status

from app.config import settings
from app.core.billing import require_configured
from app.schemas.checkout import SupportPath

AMOUNTS = {SupportPath.MONTHLY: 200, SupportPath.PERPETUAL: 2500}
CURRENCY = "usd"


@lru_cache
def stripe_client() -> stripe.StripeClient:
    require_configured(settings.STRIPE_SECRET_KEY)
    return stripe.StripeClient(
        settings.STRIPE_SECRET_KEY,
        max_network_retries=2,
        http_client=stripe.HTTPXClient(timeout=10),
    )


@contextmanager
def stripe_errors_as_bad_gateway() -> Iterator[None]:
    try:
        yield
    except stripe.StripeError as error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY) from error
