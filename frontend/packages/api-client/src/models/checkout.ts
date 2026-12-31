// SPDX-License-Identifier: AGPL-3.0-or-later
export type CheckoutStatus = "open" | "processing" | "paid" | "failed" | "expired" | "refunded" | "disputed";

export interface Checkout {
  id: string;
  status: CheckoutStatus;
  url: string | null;
}
