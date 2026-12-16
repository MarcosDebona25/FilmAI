"use client";

import Image from "next/image";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { AccessLogo } from "@/components/access/Logo";

type Poster = "side" | "hero" | "band";

const SCRIM_LATERAL =
  "bg-linear-to-r from-[rgb(var(--scrim)/0.1)] via-[rgb(var(--scrim)/0.3)] to-[rgb(var(--scrim))]";

// El tope en `svh` achica el collage en pantallas bajas (celular chico o
// acostado) para que no empuje los botones fuera de la vista.
const ASIDE: Record<Poster, string> = {
  side: "hidden lg:block",
  hero: "h-[min(23.75rem,45svh)]",
  band: "h-[min(13.75rem,30svh)]",
};
const IMAGEN: Record<Poster, string> = {
  side: "",
  hero: "object-[50%_30%] lg:object-center",
  band: "object-[50%_20%] lg:object-center",
};
const MAIN: Record<Poster, string> = {
  side: "items-center px-5 pt-[6.5rem] pb-10",
  hero: "-mt-12 px-5 pb-8 lg:mt-0",
  band: "px-5 pt-6 pb-10",
};

/**
 * Marco de las pantallas de acceso (canvas «Access»): collage de pósters a la
 * izquierda, contenido a la derecha y el selector EN|ES sin sesión arriba a la
 * derecha. `poster` decide qué pasa con el collage por debajo de `lg`:
 *
 * - `side` (Sign up y alta con Google): no se muestra.
 * - `hero` (Landing): arriba, hasta 380 px, con el contenido montado sobre el
 *   degradado.
 * - `band` (Log in y confirmación del correo): franja de hasta 220 px con el
 *   logo encima. La pantalla oculta ahí su propio logo con `max-lg:hidden`.
 *
 * En escritorio el collage queda fijo (sticky, del alto de la ventana): si el
 * formulario cambia de alto, el fondo no se reescala ni se mueve (issue #175).
 */
export function AccessShell({
  children,
  poster = "side",
  weights = "grid-cols-1 lg:grid-cols-[5fr_6fr]",
}: {
  children: ReactNode;
  poster?: Poster;
  weights?: string;
}) {
  const t = useTranslations("auth.landing");
  const arriba = poster !== "side";
  return (
    <div className="relative min-h-screen bg-background tracking-normal text-foreground">
      {/* Landmarks: todo el contenido queda en `header`, `aside` o `main`. */}
      <header className="absolute top-4 right-4 z-20 lg:top-6 lg:right-8">
        <LanguageSwitcher />
      </header>
      <div
        className={`grid min-h-screen ${weights} ${arriba ? "grid-rows-[auto_1fr] lg:grid-rows-1" : ""}`}
      >
        <aside
          className={`relative overflow-hidden ${ASIDE[poster]} lg:sticky lg:top-0 lg:h-screen`}
        >
          <Image
            src="/collage-posters/Opcion 1.jpg"
            alt={t("posterCollageAlt")}
            fill
            priority
            fetchPriority="high"
            sizes="(max-width: 1023px) 100vw, 45vw"
            className={`object-cover ${IMAGEN[poster]}`}
          />
          {arriba && (
            <div
              aria-hidden="true"
              className="absolute inset-0 bg-linear-to-t from-[rgb(var(--scrim))] to-[rgb(var(--scrim)/0.2)] to-70% lg:hidden"
            />
          )}
          <div aria-hidden="true" className={`absolute inset-0 hidden lg:block ${SCRIM_LATERAL}`} />
          {poster === "band" && (
            <AccessLogo compact className="absolute bottom-4 left-5 lg:hidden" />
          )}
        </aside>
        <main
          className={`relative z-10 flex justify-center lg:items-center lg:p-12 ${MAIN[poster]}`}
        >
          {children}
        </main>
      </div>
    </div>
  );
}
