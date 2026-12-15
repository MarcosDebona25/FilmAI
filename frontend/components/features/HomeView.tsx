"use client";

import { useEffect, useId, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { toast } from "sonner";

import { useAccount } from "@/components/AccountProvider";
import { HomeHero } from "@/components/features/HomeHero";
import { MediaRow } from "@/components/features/MediaRow";
import { TypeSelector, type ContentType } from "@/components/features/TypeSelector";
import { ApiError } from "@/lib/api";
import { normalizeTitles, type TmdbItem } from "@/lib/catalog";
import { translateError } from "@/lib/errors";
import { useFormats } from "@/lib/format";
import { alternar, elegirHero, rutasDelHero, tipoDesdeUrl, type DatosDelHero } from "@/lib/home";
import { itemATitulo, type PaginaItems, type ResumenLista } from "@/lib/lists";
import { routes } from "@/lib/routes";
import { useCatalog, type Pedido } from "@/lib/use-catalog";

type Lista = { results: TmdbItem[] };
type Recomendado = { generos: string[]; results: TmdbItem[] };
type Generos = { genres: { id: number; name: string }[] };

/** Una página de TMDB por fila (spec `home-ui`, 13/10/2026); Recomendado trae hasta 15. */
const POR_FILA = 20;
/** Series del año con al menos 50 votos (verificado contra TMDB el 13/10/2026). */
const MIN_VOTOS_SERIES = 50;

function mensaje(error: unknown) {
  return error instanceof ApiError ? error.message : translateError({ code: "unknown" });
}

/**
 * Home de descubrimiento (C-05). Cada fila pide sus datos por separado: si una
 * falla, se oculta y un único aviso lo cuenta; si fallan todas, hay un mensaje
 * con «Reintentar». El selector vive en la URL (`?type=movie|tv`).
 *
 * `inicial` trae lo que el Hero necesita, ya pedido por el servidor de Next
 * (`app/home/page.tsx`): así el Hero llega en el HTML y no espera a que el
 * navegador pida tendencias. Si es de otro idioma, o no vino, se pide acá.
 */
export function HomeView({ inicial }: { inicial?: DatosDelHero }) {
  const t = useTranslations("home");
  const tc = useTranslations("common");
  const tn = useTranslations("nav.account");
  const tl = useTranslations("enums.defaultList");
  const tipo = tipoDesdeUrl(useSearchParams().get("type"));
  const { perfil, cargando, sesionPosible } = useAccount();
  const conSesion = !cargando && perfil !== null;
  // Con cookies de sesión, la fila de Recomendado se reserva (en esqueleto)
  // mientras llega la cuenta: si apareciera después, empujaría hacia abajo las
  // filas ya dibujadas (CLS de ~0,07 en el Inicio, medido el 22/10/2026).
  const filaRecomendado = conSesion || (cargando && sesionPosible);
  const formats = useFormats();
  const [intento, setIntento] = useState(0);
  const anio = new Date().getFullYear();
  const invitacionId = useId();
  const locale = useLocale();
  const delServidor = <T,>(path: string | null) =>
    path !== null && inicial?.idioma === locale
      ? (inicial.datos[path] as T | undefined)
      : undefined;

  const rutaTendenciasAll = rutasDelHero.tendencias("all");
  const rutaTendenciasTipo = tipo === "all" ? null : rutasDelHero.tendencias(tipo);
  const tendenciasAll = useCatalog<Lista>(
    rutaTendenciasAll,
    intento,
    true,
    delServidor<Lista>(rutaTendenciasAll)
  );
  const tendenciasTipo = useCatalog<Lista>(
    rutaTendenciasTipo,
    intento,
    true,
    delServidor<Lista>(rutaTendenciasTipo)
  );
  const enCines = useCatalog<Lista>(tipo === "tv" ? null : "/api/catalogo/now-playing/", intento);
  const seriesDelAnio = useCatalog<Lista>(
    tipo === "movie"
      ? null
      : `/api/catalogo/discover/?tipo=tv&anio=${anio}&min_votes=${MIN_VOTOS_SERIES}`,
    intento
  );
  const recomendado = useCatalog<Recomendado>(
    conSesion ? `/api/catalogo/recommended/?tipo=${tipo}` : null,
    intento,
    false
  );
  // Pendientes (13/11/2026): primero las listas, para saber el id de la
  // predeterminada y si tiene algo (con la lista vacía no se piden los ítems);
  // después sus ítems, filtrados por el tipo del selector. La API los devuelve
  // con lo último agregado primero. Dependen de la cuenta, así que no se cachean.
  const listas = useCatalog<ResumenLista[]>(conSesion ? "/api/lists/" : null, intento, false);
  const listaPendientes = listas.data?.find((lista) => lista.clave === "pendientes");
  const pendientes = useCatalog<PaginaItems>(
    listaPendientes && listaPendientes.cantidad_items > 0
      ? `/api/lists/${listaPendientes.id}/items/${tipo === "all" ? "" : `?clase=${tipo}`}`
      : null,
    intento,
    false
  );
  const generosPeliculas = useCatalog<Generos>(
    rutasDelHero.generos("movie"),
    intento,
    true,
    delServidor<Generos>(rutasDelHero.generos("movie"))
  );
  const generosSeries = useCatalog<Generos>(
    rutasDelHero.generos("tv"),
    intento,
    true,
    delServidor<Generos>(rutasDelHero.generos("tv"))
  );

  const tendencias = tipo === "all" ? tendenciasAll : tendenciasTipo;
  const titulosTendencia = normalizeTitles(
    tendencias.data?.results ?? [],
    tipo === "all" ? undefined : tipo
  );
  const heroAll = elegirHero(normalizeTitles(tendenciasAll.data?.results ?? []));
  const hero = tipo === "all" ? heroAll : elegirHero(titulosTendencia, heroAll?.titulo);
  const nombres = new Map(
    (hero?.titulo.tipo === "tv" ? generosSeries : generosPeliculas).data?.genres.map((g) => [
      g.id,
      g.name,
    ]) ?? []
  );
  const generosHero = (hero?.titulo.generoIds ?? []).flatMap((id) => nombres.get(id) ?? []);

  const peliculasNuevas = normalizeTitles(enCines.data?.results ?? [], "movie");
  const seriesNuevas = normalizeTitles(seriesDelAnio.data?.results ?? [], "tv");
  const novedades =
    tipo === "all"
      ? alternar(peliculasNuevas, seriesNuevas, POR_FILA)
      : tipo === "movie"
        ? peliculasNuevas
        : seriesNuevas;
  const titulosPendientes = (pendientes.data?.results ?? []).slice(0, POR_FILA).map(itemATitulo);
  const recomendados = normalizeTitles(recomendado.data?.results ?? []);
  const generosRecomendados = recomendado.data?.generos ?? [];

  // Una fila cuenta como pedida si no está apagada (`idle`). Pendientes queda
  // afuera a propósito: son listas propias (no TMDB), así que si fallan la fila
  // se oculta en silencio, sin aviso ni cuenta para el estado «fallaron todas».
  const pedidos: Pedido<unknown>[] = [tendencias, enCines, seriesDelAnio, recomendado].filter(
    (pedido) => pedido.status !== "idle"
  );
  const fallidos = pedidos.filter((pedido) => pedido.status === "error");
  const todoFalla = pedidos.length > 0 && fallidos.length === pedidos.length;
  // El aviso de «algo no cargó» espera a que terminen todos los pedidos: si no,
  // cuando fallan todos salía primero el toast y después el mismo error en la
  // página (Q-03, 16/10/2026).
  const terminados = pedidos.every((pedido) => pedido.status !== "loading");
  const avisoParcial =
    terminados && fallidos.length > 0 && !todoFalla ? mensaje(fallidos[0].error) : null;
  // Todas las filas llegaron bien pero sin títulos: sin esto la página quedaba
  // en blanco, sin explicación ni salida.
  const todoVacio =
    terminados &&
    fallidos.length === 0 &&
    pedidos.length > 0 &&
    titulosTendencia.length === 0 &&
    novedades.length === 0 &&
    recomendados.length === 0;

  useEffect(() => {
    if (avisoParcial) toast.error(avisoParcial, { id: "home-carga" });
  }, [avisoParcial]);

  function elegirTipo(nuevo: ContentType) {
    // History API del navegador y no `router.replace`: Next.js lo sincroniza con
    // `useSearchParams` sin volver a pedir la página al servidor, así el cambio
    // es inmediato.
    window.history.replaceState(
      null,
      "",
      nuevo === "all" ? routes.appHome : `${routes.appHome}?type=${nuevo}`
    );
  }

  const razon =
    tipo === "all"
      ? "rows.recommendationReasonCombined"
      : tipo === "movie"
        ? "rows.recommendationReasonMovies"
        : "rows.recommendationReasonTv";
  const descripcionNovedades =
    tipo === "all"
      ? t("rows.newReleasesDescription")
      : tipo === "movie"
        ? t("rows.inCinemasTitle")
        : t("rows.tvPremieresTitle", { year: String(anio) });

  return (
    <main id="contenido" className="pb-6 md:pb-0">
      <HomeHero
        hero={hero}
        cargando={tendencias.status === "loading" || tendenciasAll.status === "loading"}
        tipo={tipo}
        generos={generosHero}
        selector={
          <TypeSelector
            value={tipo}
            onChange={elegirTipo}
            className="md:bg-[rgb(var(--scrim)/0.72)]"
          />
        }
      />
      {todoFalla ? (
        <div className="page-container flex flex-col items-start gap-4 py-16">
          <p role="alert" className="text-fg-2">
            {mensaje(fallidos[0].error)}
          </p>
          <button
            type="button"
            onClick={() => setIntento((anterior) => anterior + 1)}
            className="inline-flex h-12 cursor-pointer items-center rounded-lg bg-raised-2 px-[1.375rem] font-semibold focus-visible:outline-2 focus-visible:outline-ring"
          >
            {tc("actions.retry")}
          </button>
        </div>
      ) : todoVacio ? (
        <div className="page-container flex flex-col items-start gap-4 py-16">
          <p className="max-w-[60ch] text-fg-2">{t("rows.emptyDescription")}</p>
          <Link
            href={routes.search}
            className="inline-flex h-12 items-center rounded-lg bg-raised-2 px-[1.375rem] font-semibold text-foreground no-underline focus-visible:outline-2 focus-visible:outline-ring"
          >
            {tc("actions.explore")}
          </Link>
        </div>
      ) : (
        <div className="page-container max-md:px-0 flex flex-col gap-11 pt-7 pb-12 md:gap-20 md:pt-10 md:pb-20">
          {filaRecomendado && (
            <MediaRow
              title={t("rows.recommendedTitle")}
              description={
                generosRecomendados.length > 0
                  ? t(razon, { genres: formats.list(generosRecomendados) })
                  : undefined
              }
              items={recomendados}
              showType={tipo === "all"}
              from="home"
              loading={!conSesion || recomendado.status === "loading"}
            />
          )}
          <MediaRow
            title={t("rows.trendingTitle")}
            description={t("rows.trendingDescription")}
            items={titulosTendencia.slice(0, POR_FILA)}
            showType={tipo === "all"}
            from="home"
            loading={tendencias.status === "loading"}
          />
          <MediaRow
            title={t("rows.newReleasesTitle")}
            description={descripcionNovedades}
            items={novedades}
            showType={tipo === "all"}
            from="home"
            loading={enCines.status === "loading" || seriesDelAnio.status === "loading"}
          />
          {/* Pendientes va última: es la lista propia, no descubrimiento. */}
          {listaPendientes && (
            <MediaRow
              title={tl("pendientes")}
              items={titulosPendientes}
              showType={tipo === "all"}
              from={`list-${listaPendientes.id}`}
              seeAll={{ href: routes.list(listaPendientes.id), label: t("rows.seeAll") }}
            />
          )}
          {!cargando && !perfil && (
            <section
              aria-labelledby={invitacionId}
              className="mx-5 flex flex-wrap items-center gap-x-12 gap-y-6 border-y border-line py-10 md:mx-0"
            >
              <div className="flex flex-[1_1_30rem] flex-col gap-1.5">
                <h2 id={invitacionId} className="font-display text-[2.5rem] leading-none">
                  {t("guest.title")}
                </h2>
                <p className="max-w-[35rem] text-pretty text-fg-2">{t("guest.description")}</p>
              </div>
              <div className="flex gap-3">
                <Link
                  href={routes.register}
                  className="inline-flex h-12 items-center rounded-lg bg-raised-2 px-[1.375rem] font-semibold text-foreground no-underline focus-visible:outline-2 focus-visible:outline-ring"
                >
                  {tn("signUp")}
                </Link>
                <Link
                  href={routes.login}
                  className="inline-flex h-12 items-center px-3 font-medium text-fg-2 no-underline hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring"
                >
                  {t("guest.loginAction")}
                </Link>
              </div>
            </section>
          )}
        </div>
      )}
    </main>
  );
}
