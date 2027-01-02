// SPDX-License-Identifier: AGPL-3.0-or-later
import { DEFAULT_THEME } from "@pyxie/api-client";
import { LoadingContext, ThemeContext } from "@pyxie/providers";
import { cn } from "@ui/lib/utils";
import { useContext, useEffect, useRef, useState } from "react";
import logo from "../assets/logo.svg";
import missingno from "../assets/missingno.svg";

interface LogoProps {
  className?: string;
  size?: "small" | "large";
  // Opt-in per render site (see issue #112) - only Settings' theme picker passes this.
  themeEasterEgg?: boolean;
  /** Forces the spin on regardless of `LoadingContext` - for `LoadingScreen`, which stands in for a
   * screen that hasn't mounted a `LoadingProvider` yet. */
  spinning?: boolean;
}

const CINNABAR = "Cinnabar";

const OUTER_RING = { radius: 994, width: 47 };

/** The header/loading logo; spins while `isLoading` and swaps to the MissingNo. easter egg on the Cinnabar theme. */
export default function Logo({ className, size = "large", themeEasterEgg = false, spinning }: LogoProps) {
  // Rendered in trees with no LoadingProvider/ThemeProvider (tests, apps/admin) - read contexts
  // directly instead of a "must be wrapped" hook.
  const contextLoading = useContext(LoadingContext)?.isLoading ?? false;
  const isLoading = spinning ?? contextLoading;
  const theme = useContext(ThemeContext)?.theme ?? DEFAULT_THEME;
  const isCinnabar = themeEasterEgg && theme.name === CINNABAR;
  const isLoadingRef = useRef(isLoading);
  useEffect(() => {
    isLoadingRef.current = isLoading;
  });

  // Interrupting the spin mid-rotation would snap (a CSS transition can't pick up an @keyframes
  // animation's current frame) - instead let it finish its lap; the lap boundary (360deg) already
  // matches idle's rest angle, so the swap is seamless.
  const [isSpinning, setIsSpinning] = useState(isLoading);
  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- starts the spin on isLoading, not a one-time derivation
    if (isLoading) setIsSpinning(true);
  }, [isLoading]);

  return (
    <span
      className={cn(
        "relative inline-block size-10 opacity-100",
        isSpinning ? "animate-logo-active" : "logo-idle",
        className,
      )}
      onAnimationIteration={() => {
        if (!isLoadingRef.current) setIsSpinning(false);
      }}
    >
      <img
        src={isCinnabar ? missingno : logo}
        alt={isCinnabar ? "MissingNo." : "Pyxie Tarot"}
        className="size-full object-contain"
      />
      {!isCinnabar && (
        <svg
          viewBox="0 0 2048 2048"
          aria-hidden="true"
          data-testid="logo-solid-ring"
          className={cn(
            "absolute inset-0 size-full transition-opacity duration-700 ease-in-out",
            size === "small" ? "opacity-100" : "opacity-0",
          )}
        >
          <circle
            cx={1024}
            cy={1024}
            r={OUTER_RING.radius}
            strokeWidth={OUTER_RING.width}
            stroke="#050404"
            fill="none"
          />
        </svg>
      )}
    </span>
  );
}
