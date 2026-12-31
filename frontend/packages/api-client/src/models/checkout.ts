// SPDX-License-Identifier: AGPL-3.0-or-later
import type { SupportPath } from "./billing";

export type CheckoutStatus = "open" | "processing" | "paid" | "failed" | "expired" | "refunded" | "disputed" | "ended";

export interface Checkout {
  id: string;
  path: SupportPath;
  status: CheckoutStatus;
  url: string | null;
}
