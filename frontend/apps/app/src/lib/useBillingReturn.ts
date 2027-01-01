// SPDX-License-Identifier: AGPL-3.0-or-later
import { User } from "@api-client/models";
import { useAuth } from "@pyxie/providers";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  ActiveBillingDialog,
  type BillingOutcome,
  billingOutcome,
  clearBillingSnapshot,
  readBillingSnapshot,
  takeBillingSnapshot,
} from "./billingReturn";

// The billing webhook is what actually moves the licence, and it races the customer returning
// Polling for webhook response
const RETURN_POLL_ATTEMPTS = 2;
const RETURN_POLL_DELAY = 5000;
// How long to poll
const SNAPSHOT_MAX_AGE = 15 * 60 * 1000;
// Poll every 30 seconds until snapshot expires
const BACKGROUND_POLL_INTERVAL = 30 * 1000;

/**
 * Handles state related to checkout, via an app store
 */
export function useBillingReturn(): {
  activeDialog: ActiveBillingDialog | null;
  outcome: BillingOutcome | null;
  showOutcome: (outcome: BillingOutcome) => void;
  dismissOutcome: () => void;
  dismissPending: () => void;
  dismissRedundant: () => void;
  beginCheckout: (user: User) => void;
  awaitPurchase: (user: User) => void;
} {
  const { refreshUser, user } = useAuth();
  const [outcome, setOutcome] = useState<BillingOutcome | null>(null);
  const [awaitingWebhook, setAwaitingWebhook] = useState(() => readBillingSnapshot() !== null);
  const [pendingDialogOpen, setPendingDialogOpen] = useState(awaitingWebhook);
  const [redundantNoticeDismissed, setRedundantNoticeDismissed] = useState(false);

  // Prevents resubmission while leaving/returning to the app during checkout
  const settling = useRef(false);

  const settle = useCallback(async () => {
    const snapshot = readBillingSnapshot();
    if (snapshot === null || settling.current) return;
    settling.current = true;

    try {
      for (let attempt = 0; attempt < RETURN_POLL_ATTEMPTS; attempt++) {
        const fresh = await refreshUser();
        const settled = fresh && billingOutcome(snapshot, fresh);
        if (settled) {
          clearBillingSnapshot();
          setAwaitingWebhook(false);
          setOutcome(settled);
          return;
        }
        // Retry if needed
        if (attempt < RETURN_POLL_ATTEMPTS - 1) {
          await new Promise((resolve) => setTimeout(resolve, RETURN_POLL_DELAY));
        }
      }
      // Nothing changed - either they only updated a payment method, or the webhook never arrived.
      if (Date.now() - snapshot.takenAt > SNAPSHOT_MAX_AGE) {
        clearBillingSnapshot();
        setAwaitingWebhook(false);
      }
    } finally {
      settling.current = false;
    }
  }, [refreshUser]);

  useEffect(() => {
    void settle();
    const onVisible = () => document.visibilityState === "visible" && void settle();
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [settle]);

  useEffect(() => {
    if (!awaitingWebhook) return;
    const interval = setInterval(() => void settle(), BACKGROUND_POLL_INTERVAL);
    return () => clearInterval(interval);
  }, [awaitingWebhook, settle]);

  const beginCheckout = useCallback((user: User) => {
    takeBillingSnapshot(user);
    setAwaitingWebhook(true);
    setPendingDialogOpen(true);
  }, []);

  const awaitPurchase = useCallback(
    (user: User) => {
      beginCheckout(user);
      void settle();
    },
    [beginCheckout, settle],
  );

  // Only one dialog at a time
  let activeDialog: ActiveBillingDialog | null = null;
  if (pendingDialogOpen && awaitingWebhook) activeDialog = ActiveBillingDialog.PENDING;
  else if (outcome !== null) activeDialog = ActiveBillingDialog.OUTCOME;
  else if (user && user.redundant_subscription_sources.length > 0 && !redundantNoticeDismissed)
    activeDialog = ActiveBillingDialog.REDUNDANT;

  return {
    activeDialog,
    outcome,
    showOutcome: setOutcome,
    dismissOutcome: useCallback(() => setOutcome(null), []),
    dismissPending: useCallback(() => setPendingDialogOpen(false), []),
    dismissRedundant: useCallback(() => setRedundantNoticeDismissed(true), []),
    beginCheckout,
    awaitPurchase,
  };
}
