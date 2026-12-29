// SPDX-License-Identifier: AGPL-3.0-or-later
import "@/i18n";
import { adminAPI } from "@pyxie/api-client";
import { makeTestUser } from "@pyxie/providers/src/testUtils.ts";
import { toast } from "@pyxie/ui";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import CompDialog from "../../src/components/CompDialog";
import usersLocale from "../../src/locales/en/users.json";

vi.mock("@pyxie/api-client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@pyxie/api-client")>();
  return { ...actual, adminAPI: { ...actual.adminAPI, grantUserComp: vi.fn(), revokeUserComp: vi.fn() } };
});

vi.mock("@pyxie/ui", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@pyxie/ui")>();
  return { ...actual, toast: { ...actual.toast, error: vi.fn() } };
});

const FREE_USER = makeTestUser({ licence: "none" });
const COMP_USER = makeTestUser({ licence: "comp" });

describe("CompDialog", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it.each([
    { before: FREE_USER, after: COMP_USER, called: "grantUserComp", notCalled: "revokeUserComp" },
    { before: COMP_USER, after: FREE_USER, called: "revokeUserComp", notCalled: "grantUserComp" },
  ] as const)(
    "calls $called and reports the saved user when confirmed",
    async ({ before, after, called, notCalled }) => {
      vi.mocked(adminAPI[called]).mockResolvedValue(after);
      const user = userEvent.setup();
      const onSaved = vi.fn();
      render(<CompDialog user={before} onOpenChange={vi.fn()} onSaved={onSaved} />);

      await user.click(screen.getByRole("button", { name: "Confirm" }));

      expect(adminAPI[called]).toHaveBeenCalledWith(before.id);
      expect(adminAPI[notCalled]).not.toHaveBeenCalled();
      await vi.waitFor(() => expect(onSaved).toHaveBeenCalledWith(after));
    },
  );

  it("shows an error and does not call onSaved when the API call rejects", async () => {
    vi.mocked(adminAPI.grantUserComp).mockRejectedValue(new Error("boom"));
    const user = userEvent.setup();
    const onSaved = vi.fn();
    render(<CompDialog user={FREE_USER} onOpenChange={vi.fn()} onSaved={onSaved} />);

    await user.click(screen.getByRole("button", { name: "Confirm" }));

    await vi.waitFor(() => expect(toast.error).toHaveBeenCalledWith(usersLocale.compDialog.grant.error));
    expect(onSaved).not.toHaveBeenCalled();
  });
});
