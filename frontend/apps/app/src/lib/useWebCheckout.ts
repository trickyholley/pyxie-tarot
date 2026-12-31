// SPDX-License-Identifier: AGPL-3.0-or-later
import { ApiError, billingAPI, type Checkout, type CheckoutStatus, type SupportPath } from "@pyxie/api-client";
import { useAuth, useLoading } from "@pyxie/providers";
import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import type { StripeProgress } from "@/components/StripeProgressDialog";
import { useBillingReturnContext } from "./BillingReturnContext";
import { useRedirecting } from "./useRedirecting";

export function useWebCheckout() {
  const { withLoading } = useLoading();
  const { refreshUser } = useAuth();
  const { showOutcome } = useBillingReturnContext();
  const [searchParams, setSearchParams] = useSearchParams();
  const managedId = searchParams.get("managed");
  const returningId = managedId ?? searchParams.get("checkout");
  const [unsettled, setUnsettled] = useState<Pick<Checkout, "id" | "path"> | null>(null);
  const [status, setStatus] = useState<Exclude<CheckoutStatus, "paid"> | "error" | null>(null);

  const [redirecting, setRedirecting] = useRedirecting();
  const [confirming, setConfirming] = useState(returningId !== null);

  const settle = useCallback(
    async (request: Promise<Checkout>, wasManaging = false): Promise<Checkout | null> => {
      try {
        const checkout = await withLoading(request);
        if (checkout.status === "open") {
          setUnsettled(checkout);
          return checkout;
        }
        setUnsettled(null);
        const user = await refreshUser();
        if (checkout.status !== "paid") setStatus(checkout.status);
        else if (!wasManaging) showOutcome(checkout.path === "monthly" ? "subscribed" : "achieved");
        else if (user?.licence_cancels_at_period_end) showOutcome("cancelled");
        return checkout;
      } catch (error) {
        if (error instanceof ApiError && error.status === 409) await refreshUser();
        else setStatus("error");
        return null;
      }
    },
    [withLoading, refreshUser, showOutcome],
  );

  useEffect(() => {
    if (!returningId) return;
    void settle(billingAPI.getCheckout(returningId), managedId !== null).then((checkout) => {
      setConfirming(false);
      if (checkout?.status === "open") setStatus("open");
      else if (checkout) setSearchParams({}, { replace: true });
    });
  }, [returningId, managedId, settle, setSearchParams]);

  const purchase = async (path: SupportPath) => {
    setStatus(null);
    setRedirecting(true);
    const id = unsettled?.path === path ? unsettled.id : crypto.randomUUID();
    setUnsettled({ id, path });
    const checkout = await settle(billingAPI.startCheckout(id, path));
    if (checkout?.url) window.location.assign(checkout.url);
    else setRedirecting(false);
  };

  let progress: StripeProgress | null = null;
  if (redirecting) progress = "redirecting";
  else if (confirming) progress = "confirming";

  return { status, progress, purchase };
}
