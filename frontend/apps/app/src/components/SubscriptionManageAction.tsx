// SPDX-License-Identifier: AGPL-3.0-or-later
import { billingAPI, type LicenceSource } from "@pyxie/api-client";
import { useLoading } from "@pyxie/providers";
import { Button } from "@pyxie/ui";
import { ExternalLink } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { SubscriptionManager, subscriptionManager } from "@/lib/billingChannel";
import { STORE_SUBSCRIPTIONS_URLS } from "@/lib/storeBilling";
import { useRedirecting } from "@/lib/useRedirecting";
import { useSubscriptionPlatform } from "@/lib/useSubscriptionPlatform";
import StripeProgressDialog from "./StripeProgressDialog";

export interface SubscriptionManageActionProps {
  source: LicenceSource | null;
  onNavigate?: () => void;
}

export default function SubscriptionManageAction({ source, onNavigate }: SubscriptionManageActionProps) {
  const { t } = useTranslation("settings");
  const subscriptionPlatform = useSubscriptionPlatform();
  const { withLoading } = useLoading();
  const [redirecting, setRedirecting] = useRedirecting();
  const [portalFailed, setPortalFailed] = useState(false);
  const manager = subscriptionManager(source);
  if (!source || manager === SubscriptionManager.ELSEWHERE) return null;

  if (manager === SubscriptionManager.WEB) {
    const openPortal = async () => {
      setPortalFailed(false);
      setRedirecting(true);
      try {
        const { url } = await withLoading(billingAPI.openBillingPortal());
        window.location.assign(url);
      } catch {
        setRedirecting(false);
        setPortalFailed(true);
      }
    };

    return (
      <>
        <StripeProgressDialog progress={redirecting ? "redirecting" : null} />
        {portalFailed && <p className="text-xs font-bold text-destructive">{t("supporter.portalError")}</p>}
        <Button type="button" variant="outline" size="sm" onClick={() => void openPortal()}>
          {t("supporter.manageWeb")}
          <ExternalLink data-icon="inline-end" />
        </Button>
      </>
    );
  }

  const link = <a href={STORE_SUBSCRIPTIONS_URLS[source]} onClick={onNavigate} />;

  return (
    <Button type="button" variant="outline" size="sm" nativeButton={false} render={link}>
      {t("supporter.manage", subscriptionPlatform(source))}
      <ExternalLink data-icon="inline-end" />
    </Button>
  );
}
