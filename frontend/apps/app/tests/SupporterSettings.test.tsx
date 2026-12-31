// SPDX-License-Identifier: AGPL-3.0-or-later
import "@/i18n";
import { Capacitor } from "@capacitor/core";
import { Licence, LicenceSource } from "@pyxie/api-client";
import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderSettings } from "./renderSupporterSettings";

vi.mock("@pyxie/api-client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@pyxie/api-client")>();
  return { ...actual, decksAPI: { ...actual.decksAPI, listDecks: vi.fn().mockResolvedValue([]) } };
});

vi.mock("@pyxie/providers", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@pyxie/providers")>();
  return { ...actual, useAuth: vi.fn() };
});

vi.mock("@capacitor/core", () => ({
  Capacitor: { isNativePlatform: vi.fn(), getPlatform: vi.fn(), isPluginAvailable: vi.fn() },
  registerPlugin: vi.fn(),
}));
vi.mock("@revenuecat/purchases-capacitor", () => ({
  Purchases: {
    configure: vi.fn(),
    logIn: vi.fn(),
    getOfferings: vi.fn(),
    purchasePackage: vi.fn(),
    restorePurchases: vi.fn(),
  },
  PURCHASES_ERROR_CODE: { PURCHASE_CANCELLED_ERROR: "1", PAYMENT_PENDING_ERROR: "20" },
}));

describe("SupporterSettings", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(false);
    vi.mocked(Capacitor.getPlatform).mockReturnValue("web");
    vi.mocked(Capacitor.isPluginAvailable).mockReturnValue(false);
    sessionStorage.clear();
  });

  it("offers no checkout on web, where store billing is unavailable", () => {
    renderSettings({});

    expect(screen.queryByRole("button", { name: "Subscribe" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Buy" })).not.toBeInTheDocument();
    expect(document.querySelector('[data-slot="card-footer"]')).toBeNull();
  });

  it("points the back arrow at Settings by default", () => {
    const { lastHeader } = renderSettings({});

    expect(lastHeader()?.backTo).toBe("/settings");
  });

  it("points the back arrow at wherever it was opened from, when given a returnTo state", () => {
    const { lastHeader } = renderSettings({}, [{ pathname: "/settings/supporter", state: { returnTo: "/reading" } }]);

    expect(lastHeader()?.backTo).toBe("/reading");
  });

  it.each([
    { cancelsAtPeriodEnd: false, dateLabel: /^Renews /, description: "renews" },
    { cancelsAtPeriodEnd: true, dateLabel: /^Ends /, description: "is set to cancel" },
  ])("marks Monthly active and shows a date once a subscription $description", ({ cancelsAtPeriodEnd, dateLabel }) => {
    renderSettings({
      licence: Licence.SUBSCRIPTION,
      licence_is_active: true,
      licence_expires_at: "2026-12-01T00:00:00Z",
      licence_cancels_at_period_end: cancelsAtPeriodEnd,
    });

    expect(screen.getByText("Active")).toBeInTheDocument();
    expect(screen.getByText(dateLabel)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Subscribe" })).not.toBeInTheDocument();
  });

  it.each([
    { licence: Licence.PERPETUAL, description: "a purchased perpetual licence" },
    { licence: Licence.COMP, description: "a comped grant" },
  ])("disables both cards for $description, marked complete", ({ licence }) => {
    renderSettings({ licence, arcana_step: 21 });

    expect(screen.getByText("Complete")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Subscribe" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Buy" })).not.toBeInTheDocument();
  });

  it("disables both cards once the walk completes on its own, without a stale renewal date", () => {
    renderSettings({
      licence: Licence.SUBSCRIPTION,
      licence_source: LicenceSource.APP_STORE,
      arcana_step: 21,
      licence_expires_at: "2020-01-01T00:00:00Z",
      licence_cancels_at_period_end: false,
    });

    expect(screen.queryByText(/Renews|Ends/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Subscribe" })).not.toBeInTheDocument();
    expect(screen.getByText(/purchased on the App Store/)).toBeInTheDocument();
  });

  it("warns about a redundant subscription on the disabled Monthly card", () => {
    renderSettings({ licence: Licence.PERPETUAL, redundant_subscription_sources: [LicenceSource.APP_STORE] });

    expect(screen.getByText(/Cancel it from the App Store/)).toBeInTheDocument();
  });

  it("names the App Store for an App Store subscription seen outside iOS, without a manage link", () => {
    renderSettings({ licence: Licence.SUBSCRIPTION, licence_source: LicenceSource.APP_STORE, licence_is_active: true });

    expect(screen.getByText(/purchased on the App Store/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Manage on the App Store" })).not.toBeInTheDocument();
  });
});
