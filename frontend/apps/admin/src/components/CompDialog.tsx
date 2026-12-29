// SPDX-License-Identifier: AGPL-3.0-or-later
import { User, adminAPI, errorMessage } from "@pyxie/api-client";
import { ConfirmDialog, toast } from "@pyxie/ui";
import { Gift, Undo2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { compAction } from "@/lib/compAction";

interface CompDialogProps {
  user: User | null;
  onOpenChange: (open: boolean) => void;
  onSaved: (user: User) => void;
}

export default function CompDialog({ user, onOpenChange, onSaved }: CompDialogProps) {
  const { t } = useTranslation(["users", "common"]);
  const [saving, setSaving] = useState(false);
  const action = user ? compAction(user) : "grant";

  const handleConfirm = async () => {
    if (!user) return;
    setSaving(true);
    try {
      onSaved(await (action === "grant" ? adminAPI.grantUserComp(user.id) : adminAPI.revokeUserComp(user.id)));
    } catch (err) {
      toast.error(errorMessage(err, t(`compDialog.${action}.error`)));
    } finally {
      setSaving(false);
    }
  };

  return (
    <ConfirmDialog
      open={user !== null}
      title={t(`compDialog.${action}.title`)}
      description={t(`compDialog.${action}.description`, { username: user?.username })}
      cancelLabel={t("common:cancel")}
      confirmLabel={t("common:confirm")}
      variant={action === "grant" ? "default" : "destructive"}
      confirmIcon={action === "grant" ? Gift : Undo2}
      pending={saving}
      onOpenChange={onOpenChange}
      onConfirm={() => void handleConfirm()}
    />
  );
}
