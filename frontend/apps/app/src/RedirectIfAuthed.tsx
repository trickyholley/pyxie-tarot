// SPDX-License-Identifier: AGPL-3.0-or-later
import { useAuth } from "@pyxie/providers";
import { SplashScreen } from "@pyxie/ui";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Navigate, Outlet } from "react-router";
import type { WelcomeState } from "@/components/WelcomeModal.tsx";
import { AppRoute } from "@/lib/routes.ts";
import { useSplashPhase } from "@/lib/splashHold.ts";

export interface LoginContext {
  setIsNewAccount: (isNewAccount: boolean) => void;
}

export default function RedirectIfAuthed() {
  const { t } = useTranslation("common");
  const { user, loading } = useAuth();
  const [isNewAccount, setIsNewAccount] = useState(false);
  const splash = useSplashPhase(loading);

  if (splash !== "gone") {
    return <SplashScreen message={t("splash.welcome")} leaving={splash === "leaving"} />;
  }
  if (user) {
    const state: WelcomeState | null = isNewAccount ? { welcome: true } : null;
    return <Navigate to={AppRoute.Home} replace state={state} />;
  }

  return <Outlet context={{ setIsNewAccount } satisfies LoginContext} />;
}
