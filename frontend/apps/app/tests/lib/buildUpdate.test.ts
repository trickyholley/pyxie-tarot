// SPDX-License-Identifier: AGPL-3.0-or-later
import { apiFetch } from "@pyxie/api-client";
import { createMemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { installBuildUpdate } from "@/lib/buildUpdate.ts";
import { AppRoute } from "@/lib/routes.ts";

const RUNNING_ENTRY = "/assets/index-running.js";
const NEW_ENTRY = "/assets/index-new.js";
const API_PATH = "/api/v1/decks";
const originalLocation = window.location;
const reload = vi.fn();
const fetchLivePage = vi.fn();
let finishRequest: () => void;

const pageHtml = (entry: string) => `<head><script type="module" crossorigin="" src="${entry}"></script></head>`;

async function returnToApp() {
  document.dispatchEvent(new Event("visibilitychange"));
  await vi.advanceTimersByTimeAsync(0);
}

function installAtHome() {
  const router = createMemoryRouter([{ path: "*", element: null }], { initialEntries: [AppRoute.Home] });
  installBuildUpdate(router);
  return router;
}

describe("installBuildUpdate", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
    vi.stubGlobal("fetch", (path: string) =>
      path === API_PATH
        ? new Promise<Response>((resolve) => (finishRequest = () => resolve(new Response())))
        : fetchLivePage(),
    );
    Object.defineProperty(window, "location", { writable: true, value: { ...originalLocation, reload } });
    document.head.innerHTML = pageHtml(RUNNING_ENTRY);
    fetchLivePage.mockImplementation(async () => new Response(pageHtml(NEW_ENTRY)));
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    Object.defineProperty(window, "location", { writable: true, value: originalLocation });
    document.head.innerHTML = "";
  });

  it("reloads after the next page change once a new build is live", async () => {
    const router = installAtHome();
    await returnToApp();
    await router.navigate(`${AppRoute.Home}?same-page`);
    await vi.advanceTimersByTimeAsync(5000);
    expect(reload).not.toHaveBeenCalled();

    await router.navigate(AppRoute.Diary);
    await vi.advanceTimersByTimeAsync(5000);
    expect(reload).toHaveBeenCalledOnce();
  });

  it("waits for a pending API request before reloading", async () => {
    const router = installAtHome();
    await returnToApp();
    const request = apiFetch(API_PATH);
    await router.navigate(AppRoute.Diary);
    await vi.advanceTimersByTimeAsync(2000);
    expect(reload).not.toHaveBeenCalled();

    finishRequest();
    await request;
    await vi.advanceTimersByTimeAsync(500);
    expect(reload).toHaveBeenCalledOnce();
  });

  it("leaves a slow page alone until the next page change", async () => {
    const router = installAtHome();
    await returnToApp();
    const request = apiFetch(API_PATH);
    await router.navigate(AppRoute.Diary);
    await vi.advanceTimersByTimeAsync(5000);
    finishRequest();
    await request;
    await vi.advanceTimersByTimeAsync(5000);
    expect(reload).not.toHaveBeenCalled();

    await router.navigate(AppRoute.Decks);
    await vi.advanceTimersByTimeAsync(500);
    expect(reload).toHaveBeenCalledOnce();
  });

  it("doesn't reload a page that guards unsaved changes", async () => {
    const guard = (event: Event) => event.preventDefault();
    window.addEventListener("beforeunload", guard);
    const router = installAtHome();
    await returnToApp();
    await router.navigate(AppRoute.Reading);
    await vi.advanceTimersByTimeAsync(5000);
    window.removeEventListener("beforeunload", guard);
    expect(reload).not.toHaveBeenCalled();
  });

  it.each([
    { reason: "the same build", response: () => new Response(pageHtml(RUNNING_ENTRY)) },
    { reason: "a page without an entry script", response: () => new Response("<html></html>") },
    { reason: "an error response", response: () => new Response(pageHtml(NEW_ENTRY), { status: 503 }) },
    { reason: "a failed request", response: () => Promise.reject(new TypeError()) },
  ])("doesn't reload for $reason", async ({ response }) => {
    fetchLivePage.mockImplementation(async () => response());
    const router = installAtHome();
    await returnToApp();
    await router.navigate(AppRoute.Diary);
    await vi.advanceTimersByTimeAsync(5000);
    expect(reload).not.toHaveBeenCalled();
  });
});
