// SPDX-License-Identifier: AGPL-3.0-or-later
import { ApiError, billingAPI, type Checkout, type CheckoutStatus } from "@pyxie/api-client";
import { useAuth, useLoading } from "@pyxie/providers";
import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import { useBillingReturnContext } from "./BillingReturnContext";

export function useWebCheckout() {
  const { withLoading } = useLoading();
  const { refreshUser } = useAuth();
  const { showOutcome } = useBillingReturnContext();
  const [searchParams, setSearchParams] = useSearchParams();
  const returningId = searchParams.get("checkout");
  const [checkoutId, setCheckoutId] = useState<string>(() => returningId ?? crypto.randomUUID());
  const [status, setStatus] = useState<Exclude<CheckoutStatus, "paid"> | "error" | null>(null);

  const settle = useCallback(
    async (request: Promise<Checkout>): Promise<Checkout | null> => {
      try {
        const checkout = await withLoading(request);
        if (checkout.status !== "open") {
          setCheckoutId(crypto.randomUUID());
          await refreshUser();
        }
        return checkout;
      } catch (error) {
        if (error instanceof ApiError && error.status === 409) await refreshUser();
        else setStatus("error");
        return null;
      }
    },
    [withLoading, refreshUser],
  );

  const report = useCallback(
    (checkout: Checkout) => {
      if (checkout.status === "paid") showOutcome("achieved");
      else setStatus(checkout.status);
    },
    [showOutcome],
  );

  useEffect(() => {
    if (!returningId) return;
    void settle(billingAPI.getCheckout(returningId)).then((checkout) => {
      if (!checkout) return;
      report(checkout);
      if (checkout.status === "paid") setSearchParams({}, { replace: true });
    });
  }, [returningId, settle, report, setSearchParams]);

  const purchase = async () => {
    setStatus(null);
    const checkout = await settle(billingAPI.startCheckout(checkoutId));
    if (checkout?.url) window.location.assign(checkout.url);
    else if (checkout) report(checkout);
  };

  return { status, purchase };
}
