// SPDX-License-Identifier: AGPL-3.0-or-later
import { Button, Card, CardContent } from "@pyxie/ui";
import { SquareArrowRightExit } from "lucide-react";
import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { useBlocker } from "react-router";
import { LOGO_FOCUS_TRANSITION_MS, useLogoFocus } from "@/lib/logoFocus.tsx";

interface ReadingCompleteProps {
  saveToDiary: boolean;
  onNewEntry: () => void;
}

/** Success screen after submit; delays route changes until the logo has flown back to its corner (see `useLogoFocus`). */
export default function ReadingComplete({ saveToDiary, onNewEntry }: ReadingCompleteProps) {
  const { t } = useTranslation("createEntry");
  const setLogoFocused = useLogoFocus(true);

  // Navigating away via the bottom nav should also give the logo
  // time to fly back to its corner before the page actually changes underneath it.
  const leavingRef = useRef(false);
  const blocker = useBlocker(() => !leavingRef.current);

  useEffect(() => {
    if (blocker.state !== "blocked") return;
    setLogoFocused?.(false);
    const timer = setTimeout(() => blocker.proceed(), LOGO_FOCUS_TRANSITION_MS);
    return () => clearTimeout(timer);
  }, [blocker, setLogoFocused]);

  const subline = saveToDiary ? t("readingComplete.sublineSaved") : t("readingComplete.sublineFree");

  const handleNewEntry = () => {
    leavingRef.current = true;
    setLogoFocused?.(false);
    setTimeout(onNewEntry, LOGO_FOCUS_TRANSITION_MS);
  };

  return (
    <Card className="w-full animate-fade-in-quick">
      <CardContent className="flex flex-col items-center gap-8 pt-28 pb-4 text-center">
        <div className="flex flex-col gap-2">
          <p className="animate-fade-in text-2xl font-medium tracking-wide">{t("readingComplete.title")}</p>
          <p className="animate-fade-in-delay-2 text-base text-muted-foreground italic">{subline}</p>
        </div>

        <Button type="button" className="w-full animate-fade-in-delay-3" onClick={handleNewEntry}>
          <SquareArrowRightExit data-icon="inline-start" />
          {t("readingComplete.leave")}
        </Button>
      </CardContent>
    </Card>
  );
}
