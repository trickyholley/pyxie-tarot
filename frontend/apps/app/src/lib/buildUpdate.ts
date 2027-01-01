// SPDX-License-Identifier: AGPL-3.0-or-later
import type { createBrowserRouter } from "react-router";
import { hasPendingRequests } from "@pyxie/api-client";

const ENTRY_SCRIPT_PATTERN = /<script[^>]+src="(\/assets\/[^"]+)"/;
const IDLE_CHECK_INTERVAL_MS = 100;
const IDLE_CHECKS_NEEDED = 3;
const MAX_IDLE_CHECKS = 30;

async function isBuildOutdated(runningEntry: string): Promise<boolean> {
  try {
    const response = await fetch("/", { cache: "no-cache" });
    const liveEntry = response.ok && ENTRY_SCRIPT_PATTERN.exec(await response.text())?.[1];
    return !!liveEntry && liveEntry !== runningEntry;
  } catch {
    return false;
  }
}

// Asks the page's own beforeunload guards, without triggering the browser's prompt
const hasUnsavedChanges = () => !window.dispatchEvent(new Event("beforeunload", { cancelable: true }));

/**
 * Reloads once API requests go quiet, since cutting one off can lose a save, or end the session if it was
 * redeeming the refresh token. Gives up if that takes too long, as the user may be busy on the page by then.
 */
function reloadWhenIdle(): ReturnType<typeof setInterval> {
  let checks = 0;
  let idleChecks = 0;
  const timer = setInterval(() => {
    checks++;
    idleChecks = hasPendingRequests() ? 0 : idleChecks + 1;
    if (idleChecks < IDLE_CHECKS_NEEDED && checks < MAX_IDLE_CHECKS) return;

    clearInterval(timer);
    if (idleChecks >= IDLE_CHECKS_NEEDED && !hasUnsavedChanges()) window.location.reload();
  }, IDLE_CHECK_INTERVAL_MS);
  return timer;
}

/**
 * Moves long-lived tabs and WebViews onto a new deploy: checks for one whenever the app regains focus, then
 * reloads after the next page change, so nothing on the current page is lost. No-ops in dev.
 */
export function installBuildUpdate(router: ReturnType<typeof createBrowserRouter>): void {
  const runningEntry = document.querySelector('script[type="module"][src^="/assets/"]')?.getAttribute("src");
  if (!runningEntry) return;

  let outdated = false;
  document.addEventListener("visibilitychange", async () => {
    if (document.visibilityState === "visible" && !outdated) outdated = await isBuildOutdated(runningEntry);
  });

  let currentPath = router.state.location.pathname;
  let reloadTimer: ReturnType<typeof setInterval> | undefined;
  router.subscribe(({ location }) => {
    if (location.pathname === currentPath) return;
    currentPath = location.pathname;
    clearInterval(reloadTimer);
    if (outdated) reloadTimer = reloadWhenIdle();
  });
}
