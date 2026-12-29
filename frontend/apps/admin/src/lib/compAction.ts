// SPDX-License-Identifier: AGPL-3.0-or-later
import { Licence, User } from "@pyxie/api-client";

export function compAction(user: User): "grant" | "revoke" {
  return user.licence === Licence.COMP ? "revoke" : "grant";
}
