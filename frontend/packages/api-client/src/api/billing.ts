// SPDX-License-Identifier: AGPL-3.0-or-later
import { API } from "@api-client/constants";
import { type Checkout, User } from "@api-client/models";
import { getJson, postJson } from "@api-client/utils";

const baseUrl = `${API.BASE_URL}/billing`;

export function syncStoreLicence(): Promise<User> {
  return postJson(`${baseUrl}/revenuecat/sync`);
}

export function startCheckout(id: string): Promise<Checkout> {
  return postJson(`${baseUrl}/checkouts`, { id });
}

export function getCheckout(id: string): Promise<Checkout> {
  return getJson(`${baseUrl}/checkouts/${encodeURIComponent(id)}`);
}
