// SPDX-License-Identifier: AGPL-3.0-or-later
import "@/i18n";
import { ApiError, billingAPI, type Checkout, type CheckoutStatus, Licence, LicenceSource } from "@pyxie/api-client";
import { useAuth } from "@pyxie/providers";
import { makeTestUser } from "@pyxie/providers/src/testUtils.ts";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import BillingNotifications from "@/components/BillingNotifications";
import { renderSettings } from "./renderSupporterSettings";

vi.mock("@pyxie/api-client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@pyxie/api-client")>();
  const billingMocks = { startCheckout: vi.fn(), getCheckout: vi.fn(), openBillingPortal: vi.fn() };
  return { ...actual, billingAPI: { ...actual.billingAPI, ...billingMocks } };
});

vi.mock("@pyxie/providers", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@pyxie/providers")>();
  return { ...actual, useAuth: vi.fn() };
});

const checkout = (status: CheckoutStatus, url: string | null = null): Checkout => ({
  id: "checkout-1",
  path: "perpetual",
  status,
  url,
});
const stripeSubscriber = {
  licence: Licence.SUBSCRIPTION,
  licence_source: LicenceSource.STRIPE,
  licence_is_active: true,
};
const returnEntry = ["/settings/supporter?checkout=checkout-1"];
const buy = () => userEvent.click(screen.getByRole("button", { name: "Buy" }));

describe("SupporterSettings on web", () => {
  const assign = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    sessionStorage.clear();
    vi.stubGlobal("location", { ...window.location, assign });
  });

  afterEach(() => vi.unstubAllGlobals());

  it("sends the browser to Stripe when buying", async () => {
    vi.mocked(billingAPI.startCheckout).mockResolvedValue(checkout("open", "https://checkout.stripe.test/1"));
    renderSettings({});

    await buy();

    await waitFor(() => expect(assign).toHaveBeenCalledWith("https://checkout.stripe.test/1"));
  });

  it("subscribes separately from buying, even after an unfinished purchase", async () => {
    vi.mocked(billingAPI.startCheckout).mockRejectedValue(new Error());
    renderSettings({});
    await buy();
    await screen.findByRole("status");

    await userEvent.click(screen.getByRole("button", { name: "Subscribe" }));

    await waitFor(() => expect(billingAPI.startCheckout).toHaveBeenCalledTimes(2));
    const [bought, subscribed] = vi.mocked(billingAPI.startCheckout).mock.calls;
    expect([bought?.[1], subscribed?.[1]]).toEqual(["perpetual", "monthly"]);
    expect(subscribed?.[0]).not.toBe(bought?.[0]);
  });

  it("shows progress until the redirect, and clears it if the page is restored by going back", async () => {
    vi.mocked(billingAPI.startCheckout).mockResolvedValue(checkout("open", "https://checkout.stripe.test/1"));
    renderSettings({});

    await buy();

    await waitFor(() => expect(assign).toHaveBeenCalled());
    expect(screen.getByRole("dialog", { name: "Taking you to Stripe..." })).toBeInTheDocument();
    fireEvent(window, new PageTransitionEvent("pageshow", { persisted: true }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("shows progress while confirming a return, then only the outcome", async () => {
    let confirm: (result: Checkout) => void = () => undefined;
    vi.mocked(billingAPI.getCheckout).mockReturnValue(new Promise((resolve) => (confirm = resolve)));
    renderSettings({}, returnEntry, <BillingNotifications />);
    expect(screen.getByRole("dialog", { name: "Checking with Stripe..." })).toBeInTheDocument();

    confirm(checkout("paid"));

    expect(await screen.findByRole("dialog", { name: "Full access unlocked!" })).toBeInTheDocument();
    expect(screen.queryByText("Checking with Stripe...")).not.toBeInTheDocument();
  });

  it("celebrates a new subscription", async () => {
    vi.mocked(billingAPI.getCheckout).mockResolvedValue({ ...checkout("paid"), path: "monthly" });
    renderSettings({}, returnEntry, <BillingNotifications />);

    expect(await screen.findByRole("dialog", { name: "You're supporting Pyxie!" })).toBeInTheDocument();
  });

  it("opens Stripe to manage a web subscription, which buying the lifetime licence replaces", async () => {
    vi.mocked(billingAPI.openBillingPortal).mockResolvedValue({ url: "https://billing.stripe.test/1" });
    renderSettings(stripeSubscriber);
    expect(screen.getByText(/ends your monthly subscription/)).toBeInTheDocument();
    expect(screen.queryByText(/won't cancel it/)).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Manage subscription" }));

    await waitFor(() => expect(assign).toHaveBeenCalledWith("https://billing.stripe.test/1"));
  });

  it.each([true, false])("only confirms a cancellation after managing if there is one (%s)", async (cancels) => {
    vi.mocked(billingAPI.getCheckout).mockResolvedValue({ ...checkout("paid"), path: "monthly" });
    const refreshUser = vi.fn().mockResolvedValue(makeTestUser({ licence_cancels_at_period_end: cancels }));
    renderSettings(stripeSubscriber, ["/settings/supporter?managed=checkout-1"], <BillingNotifications />, {
      refreshUser,
    });

    await waitFor(() => expect(refreshUser).toHaveBeenCalled());

    if (cancels) expect(await screen.findByRole("dialog", { name: "Thank you for your time" })).toBeInTheDocument();
    else expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("retries an unknown outcome with the same id, and a failed one with a new id", async () => {
    vi.mocked(billingAPI.startCheckout).mockRejectedValueOnce(new Error()).mockResolvedValue(checkout("failed"));
    renderSettings({});

    for (let i = 1; i <= 3; i++) {
      await buy();
      await waitFor(() => expect(billingAPI.startCheckout).toHaveBeenCalledTimes(i));
      await screen.findByRole("status");
    }

    const [first, second, third] = vi.mocked(billingAPI.startCheckout).mock.calls.map(([id]) => id);
    expect(second).toBe(first);
    expect(third).not.toBe(first);
    expect(assign).not.toHaveBeenCalled();
  });

  it("refreshes the user instead of showing an error when they already own it", async () => {
    vi.mocked(billingAPI.startCheckout).mockRejectedValue(new ApiError(409, null));
    renderSettings({});

    await buy();

    await waitFor(() => expect(vi.mocked(useAuth).mock.results[0]?.value.refreshUser).toHaveBeenCalled());
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("celebrates a paid return and refreshes the user", async () => {
    vi.mocked(billingAPI.getCheckout).mockResolvedValue(checkout("paid"));
    renderSettings({ licence: Licence.NONE }, returnEntry, <BillingNotifications />);

    expect(await screen.findByRole("dialog", { name: "Full access unlocked!" })).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(vi.mocked(useAuth).mock.results[0]?.value.refreshUser).toHaveBeenCalled();
  });

  it("resumes the same checkout after an unpaid return", async () => {
    vi.mocked(billingAPI.getCheckout).mockResolvedValue(checkout("open", "https://checkout.stripe.test/1"));
    vi.mocked(billingAPI.startCheckout).mockResolvedValue(checkout("open", "https://checkout.stripe.test/1"));
    renderSettings({}, returnEntry, <BillingNotifications />);
    expect(await screen.findByRole("status")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await buy();

    expect(billingAPI.startCheckout).toHaveBeenCalledWith("checkout-1", "perpetual");
  });
});
