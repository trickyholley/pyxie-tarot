// SPDX-License-Identifier: AGPL-3.0-or-later
import "@/i18n";
import { authAPI, getRefreshToken, getToken, userAPI } from "@pyxie/api-client";
import { AuthProvider } from "@pyxie/providers";
import { makeTestUser } from "@pyxie/providers/src/testUtils.ts";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import Login from "../src/Login";
import RedirectIfAuthed from "../src/RedirectIfAuthed";

vi.mock("@/lib/splashHold.ts", () => ({ useSplashPhase: () => "gone" }));

vi.mock("@pyxie/api-client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@pyxie/api-client")>();
  return { ...actual, authAPI: { login: vi.fn() }, userAPI: { createUser: vi.fn() } };
});

const testUser = makeTestUser({ username: "pyxie" });

function CurrentLocation() {
  const { pathname, state } = useLocation();
  return <output>{JSON.stringify({ pathname, state })}</output>;
}

function renderLogin() {
  return render(
    <AuthProvider>
      <MemoryRouter initialEntries={["/login"]}>
        <CurrentLocation />
        <Routes>
          <Route element={<RedirectIfAuthed />}>
            <Route path="/login" element={<Login />} />
          </Route>
          <Route path="*" element={null} />
        </Routes>
      </MemoryRouter>
    </AuthProvider>,
  );
}

const expectLocation = (pathname: string, state: unknown = null) =>
  waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(JSON.stringify({ pathname, state })));

describe("Login (app)", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("logs in with the app client and navigates to /home", async () => {
    const user = userEvent.setup();
    vi.mocked(authAPI.login).mockResolvedValue({
      access_token: "tok",
      refresh_token: "refresh-tok",
      token_type: "bearer",
      user: testUser,
    });

    renderLogin();
    await user.type(screen.getByLabelText("Username"), "pyxie");
    await user.type(screen.getByLabelText("Password"), "hunter2");
    await user.click(screen.getByRole("button", { name: "Login" }));

    expect(authAPI.login).toHaveBeenCalledWith({ username: "pyxie", password: "hunter2", client: "app" });
    expect(getToken()).toBe("tok");
    expect(getRefreshToken()).toBe("refresh-tok");
    await expectLocation("/home");
  });

  it("shows an inline error when login fails", async () => {
    const user = userEvent.setup();
    vi.mocked(authAPI.login).mockRejectedValue(new Error("bad credentials"));

    renderLogin();
    await user.type(screen.getByLabelText("Username"), "pyxie");
    await user.type(screen.getByLabelText("Password"), "wrong");
    await user.click(screen.getByRole("button", { name: "Login" }));

    expect(await screen.findByText("Invalid username or password")).toBeInTheDocument();
    await expectLocation("/login");
  });

  it("signs up, then logs in with the app client and navigates to /home with the welcome modal", async () => {
    const user = userEvent.setup();
    vi.mocked(userAPI.createUser).mockResolvedValue({ ok: true } as Response);
    vi.mocked(authAPI.login).mockResolvedValue({
      access_token: "tok",
      refresh_token: "refresh-tok",
      token_type: "bearer",
      user: testUser,
    });

    renderLogin();
    await user.click(screen.getByRole("button", { name: "Sign up" }));
    await user.type(screen.getByLabelText("Username"), "pyxie");
    await user.type(screen.getByLabelText("Email"), "pyxie@example.com");
    await user.type(screen.getByLabelText("Password"), "hunter2");
    await user.type(screen.getByLabelText("Confirm password"), "hunter2");
    await user.click(screen.getByRole("button", { name: "Sign up" }));

    expect(userAPI.createUser).toHaveBeenCalledWith(
      expect.objectContaining({
        username: "pyxie",
        password: "hunter2",
        email: "pyxie@example.com",
        client: "app",
      }),
    );
    expect(authAPI.login).toHaveBeenCalledWith({ username: "pyxie", password: "hunter2", client: "app" });
    expect(getToken()).toBe("tok");
    expect(getRefreshToken()).toBe("refresh-tok");
    await expectLocation("/home", { welcome: true });
  });

  it("navigates to /forgot-password when the forgot-password link is clicked", async () => {
    const user = userEvent.setup();

    renderLogin();
    await user.click(screen.getByRole("button", { name: "Forgot password?" }));

    await expectLocation("/forgot-password");
  });
});
