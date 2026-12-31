// SPDX-License-Identifier: AGPL-3.0-or-later
import "@/i18n";
import { ApiError, billingAPI, type Checkout, type CheckoutStatus, Licence } from "@pyxie/api-client";
import { useAuth } from "@pyxie/providers";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import BillingNotifications from "@/components/BillingNotifications";
import { renderSettings } from "./renderSupporterSettings";

vi.mock("@pyxie/api-client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@pyxie/api-client")>();
  return { ...actual, billingAPI: { ...actual.billingAPI, startCheckout: vi.fn(), getCheckout: vi.fn() } };
});

vi.mock("@pyxie/providers", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@pyxie/providers")>();
  return { ...actual, useAuth: vi.fn() };
});

const checkout = (status: CheckoutStatus, url: string | null = null): Checkout => ({ id: "checkout-1", status, url });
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
    expect(screen.queryByRole("button", { name: "Subscribe" })).not.toBeInTheDocument();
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

    expect(billingAPI.startCheckout).toHaveBeenCalledWith("checkout-1");
  });
});
