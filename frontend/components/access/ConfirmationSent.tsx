"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import { translateError } from "@/lib/errors";
import { formatCountdown, RESEND_COOLDOWN_SECONDS } from "@/lib/pending-email";
import { routes } from "@/lib/routes";

import { AccessLogo } from "./Logo";
import { FieldError } from "./fields";

/** Estado «Revisá tu correo»: reenvío con espera de 60 s entre pedidos. */
// El mensaje tipado solo admite texto: se marca la posición del correo para
// poder resaltarlo sin duplicar la clave del catálogo.
const EMAIL_MARKER = "\u0001";

export function ConfirmationSent({ email }: { email: string }) {
  const t = useTranslations("auth.confirmation");
  const [sentBefore, sentAfter = ""] = t("sentDescription", { email: EMAIL_MARKER }).split(
    EMAIL_MARKER
  );
  const common = useTranslations("common");
  const nav = useTranslations("nav.account");
  const [remaining, setRemaining] = useState(RESEND_COOLDOWN_SECONDS);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (remaining <= 0) return;
    const timer = setTimeout(() => setRemaining((value) => value - 1), 1000);
    return () => clearTimeout(timer);
  }, [remaining]);

  async function resend() {
    if (remaining > 0 || sending) return;
    setSending(true);
    setError(null);
    try {
      await apiFetch("/api/auth/registration/resend-email/", {
        method: "POST",
        body: { email },
      });
      setRemaining(RESEND_COOLDOWN_SECONDS);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : translateError({ code: "unknown" }));
    } finally {
      setSending(false);
    }
  }

  const waiting = remaining > 0;
  return (
    <div className="flex w-full max-w-[30rem] flex-col items-center gap-[1.375rem] text-center">
      <AccessLogo className="mb-6 self-start max-lg:hidden" />
      <h1 className="mb-[0.9375rem] font-display text-[2.75rem] leading-[0.95] sm:text-[3.25rem]">
        {t("inboxTitle")}
      </h1>
      <p className="text-balance text-muted-foreground">
        {sentBefore}
        <strong className="font-semibold text-foreground">{email}</strong>
        {sentAfter}
        <br />
        {t("spamHint")}
      </p>
      <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-3">
        <button
          type="button"
          aria-disabled={waiting || sending}
          onClick={() => void resend()}
          className={`h-12 rounded-[0.625rem] bg-secondary px-5 text-base font-semibold text-foreground ${waiting || sending ? "cursor-not-allowed opacity-[0.55]" : "hover:brightness-110"}`}
        >
          {common("email.resendLink")}
        </button>
        {/* Montado siempre: el texto aparece después y el lector de pantalla lo anuncia. */}
        <span aria-live="polite" className="text-sm text-fg-3 [font-variant-numeric:tabular-nums]">
          {waiting ? t("resendCountdown", { remainingTime: formatCountdown(remaining) }) : ""}
        </span>
      </div>
      {error && <FieldError>{error}</FieldError>}
      <p className="w-full border-t border-border pt-[1.375rem] text-muted-foreground">
        {t("alreadyConfirmedPrompt")}{" "}
        <Link href={routes.login} className="font-semibold text-foreground">
          {nav("logIn")}
        </Link>
      </p>
    </div>
  );
}
