// SPDX-License-Identifier: AGPL-3.0-or-later
import { useEffect, useState } from "react";

/** Tracks a redirect to another site. Going back can restore this page exactly as it was left, so that resets it. */
export function useRedirecting() {
  const [redirecting, setRedirecting] = useState(false);

  useEffect(() => {
    const onPageShow = (event: PageTransitionEvent) => event.persisted && setRedirecting(false);
    window.addEventListener("pageshow", onPageShow);
    return () => window.removeEventListener("pageshow", onPageShow);
  }, []);

  return [redirecting, setRedirecting] as const;
}
