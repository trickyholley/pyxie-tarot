// SPDX-License-Identifier: AGPL-3.0-or-later
import { Button, Card, CardContent, Logo } from "@ui/components";
import { LogIn, MirrorRound } from "lucide-react";
import { Trans, useTranslation } from "react-i18next";
import { Link } from "react-router";
import screenshot from "@/assets/pyxie-screenshot.jpg";
import { AppRoute } from "@/lib/routes.ts";

export default function Landing() {
  const { t } = useTranslation("marketing");

  return (
    <div className="max-w-2xl mx-auto my-8 text-center">
      <Card className="m-4">
        <CardContent className="flex flex-col items-center gap-4 text-lg">
          <Logo className="size-20" />
          <div>
            <h1 className="text-3xl font-bold italic">{t("landing.title")}</h1>
            <h2 className="text-xl italic">{t("landing.subtitle")}</h2>
          </div>
          <hr className="w-full" />
          <p>
            <Trans i18nKey="landing.description" ns="marketing" components={{ i: <i /> }} />
          </p>
          <Button
            className="h-auto min-h-8 w-full flex-wrap"
            disabled
            variant="secondary"
            nativeButton={false}
            render={<Link to={AppRoute.Root} />}
          >
            <MirrorRound data-icon="inline-start" />
            <span className="line-through">{t("landing.tryQuickSpread")}</span> {t("landing.comingSoon")}
          </Button>
          <Button className="w-full" nativeButton={false} render={<Link to={AppRoute.Login} />}>
            <LogIn data-icon="inline-start" />
            {t("landing.loginOrSignup")}
          </Button>
          <hr className="w-full" />
          <img
            alt={t("landing.screenshotAlt")}
            className="rounded-lg h-110 w-54 border border-primary shadow-lg shadow-primary"
            src={screenshot}
          />
        </CardContent>
      </Card>
    </div>
  );
}
