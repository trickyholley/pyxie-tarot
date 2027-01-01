// SPDX-License-Identifier: AGPL-3.0-or-later
// Replaces the offline service worker dropped in #320, which browsers keep running until this URL serves a
// valid script. Don't delete: anyone who hasn't visited since would be stuck on that old build (issue #462).

self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      const cacheNames = await caches.keys();
      await Promise.all(cacheNames.map((cacheName) => caches.delete(cacheName)));
      await self.registration.unregister();
      const windows = await self.clients.matchAll({ type: "window" });
      await Promise.all(windows.map((client) => client.navigate(client.url)));
    })(),
  );
});
