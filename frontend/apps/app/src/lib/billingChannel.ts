// SPDX-License-Identifier: AGPL-3.0-or-later
import { LicenceSource } from "@pyxie/api-client";
import { isStoreBillingAvailable, storeLicenceSource } from "./storeBilling";

export const SubscriptionManager = {
  APP_STORE: "appStore",
  PLAY_STORE: "playStore",
  ELSEWHERE: "elsewhere",
} as const;

export type SubscriptionManager = (typeof SubscriptionManager)[keyof typeof SubscriptionManager];

const STORE_MANAGERS: Record<LicenceSource, SubscriptionManager> = {
  [LicenceSource.APP_STORE]: SubscriptionManager.APP_STORE,
  [LicenceSource.PLAY_STORE]: SubscriptionManager.PLAY_STORE,
  [LicenceSource.STRIPE]: SubscriptionManager.ELSEWHERE,
};

export function subscriptionPlatformKey(source: LicenceSource | null): SubscriptionManager {
  return source ? STORE_MANAGERS[source] : SubscriptionManager.ELSEWHERE;
}

export function subscriptionManager(source: LicenceSource | null): SubscriptionManager {
  const isReachableStore = source === storeLicenceSource() && isStoreBillingAvailable();
  return isReachableStore ? subscriptionPlatformKey(source) : SubscriptionManager.ELSEWHERE;
}
