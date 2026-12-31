// SPDX-License-Identifier: AGPL-3.0-or-later
import { Dialog, DialogContent, DialogHeader, DialogTitle, Logo } from "@pyxie/ui";
import { useTranslation } from "react-i18next";

export type StripeProgress = "redirecting" | "confirming";

/** Covers the wait on either side of a trip to Stripe. It can't be dismissed, since it closes itself. */
export default function StripeProgressDialog({ progress }: { progress: StripeProgress | null }) {
  const { t } = useTranslation("settings");
  if (progress === null) return null;

  return (
    <Dialog open>
      <DialogContent showCloseButton={false}>
        <DialogHeader className="items-center gap-4 py-4">
          <Logo spinning className="size-16" />
          <DialogTitle>{t(`supporter.progress.${progress}`)}</DialogTitle>
        </DialogHeader>
      </DialogContent>
    </Dialog>
  );
}
