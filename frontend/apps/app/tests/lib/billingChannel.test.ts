// SPDX-License-Identifier: AGPL-3.0-or-later
import { Capacitor } from "@capacitor/core";
import { LicenceSource } from "@pyxie/api-client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SubscriptionManager, subscriptionManager } from "@/lib/billingChannel";
import { isInstalledFromPlay } from "@/lib/installSource";

vi.mock("@capacitor/core", () => ({
  Capacitor: { getPlatform: vi.fn(), isNativePlatform: vi.fn(), isPluginAvailable: vi.fn() },
}));
vi.mock("@/lib/installSource", () => ({ isInstalledFromPlay: vi.fn() }));
vi.mock("@revenuecat/purchases-capacitor", () => ({ Purchases: {}, PURCHASES_ERROR_CODE: {} }));

const usePlatform = (platform: "ios" | "android" | "web", fromPlay = false) => {
  vi.mocked(Capacitor.getPlatform).mockReturnValue(platform);
  vi.mocked(Capacitor.isNativePlatform).mockReturnValue(platform !== "web");
  vi.mocked(Capacitor.isPluginAvailable).mockReturnValue(platform !== "web");
  vi.mocked(isInstalledFromPlay).mockReturnValue(fromPlay);
};

describe("billingChannel", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_REVENUECAT_APPLE_API_KEY", "appl_test");
    vi.stubEnv("VITE_REVENUECAT_GOOGLE_API_KEY", "goog_test");
  });

  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it.each([
    { platform: "android", fromPlay: true, source: LicenceSource.PLAY_STORE, manager: SubscriptionManager.PLAY_STORE },
    { platform: "android", fromPlay: true, source: LicenceSource.APP_STORE, manager: SubscriptionManager.ELSEWHERE },
    { platform: "android", fromPlay: false, source: LicenceSource.PLAY_STORE, manager: SubscriptionManager.ELSEWHERE },
    { platform: "ios", fromPlay: false, source: LicenceSource.APP_STORE, manager: SubscriptionManager.APP_STORE },
    { platform: "ios", fromPlay: false, source: LicenceSource.PLAY_STORE, manager: SubscriptionManager.ELSEWHERE },
    { platform: "web", fromPlay: false, source: LicenceSource.PLAY_STORE, manager: SubscriptionManager.ELSEWHERE },
    { platform: "web", fromPlay: false, source: LicenceSource.STRIPE, manager: SubscriptionManager.WEB },
    { platform: "ios", fromPlay: false, source: LicenceSource.STRIPE, manager: SubscriptionManager.ELSEWHERE },
    { platform: "web", fromPlay: false, source: null, manager: SubscriptionManager.ELSEWHERE },
  ] as const)(
    "manages a $source subscription via $manager on $platform (from Play: $fromPlay)",
    ({ platform, fromPlay, source, manager }) => {
      usePlatform(platform, fromPlay);

      expect(subscriptionManager(source)).toBe(manager);
    },
  );
});
