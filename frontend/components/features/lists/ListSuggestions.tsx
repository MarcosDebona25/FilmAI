"use client";

import { useEffect, useId, useRef, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { LoaderCircle, Plus, RefreshCw } from "lucide-react";
import { useTranslations } from "next-intl";
import { toast } from "sonner";

import { mensajeDeError } from "@/components/features/title/RatingDialog";
import { StarIcon } from "@/components/ui/StarIcon";
import { apiFetch } from "@/lib/api";
import { tmdbImage, tmdbLoader } from "@/lib/catalog";
import { useFormats } from "@/lib/format";
import {
  claveDeSugerencia,
  type ItemLista,
  type PaginaSugerencias,
  type Sugerencia,
} from "@/lib/lists";
import { routes } from "@/lib/routes";
import { cn } from "@/lib/utils";

type Datos = {
  entradas: Sugerencia[];
  pagina: number;
  paginas: number;
  nombreUsado: boolean;
  /** Cuántas veces se usó «Show more suggestions». */
  renovaciones: number;
};

/**
 * El pool tiene 60 títulos y la tanda inicial cuenta: 5 tandas de 12 son 4
 * renovaciones como mucho (issue #255). El backend corta de a 12.
 */
export const MAXIMO_RENOVACIONES = 4;

/** Renovaciones que quedan: las del tope y las que el pool todavía puede dar. */
function restantes(datos: Datos) {
  return Math.max(
    0,
    Math.min(MAXIMO_RENOVACIONES - datos.renovaciones, datos.paginas - datos.pagina)
  );
}

/**
 * «Suggested for this list» (canvas, sección 14): banda abierta al final del
 * detalle, sin caja, con una fila compacta por título y «+ Add».
 *
 * - No pide nada hasta ser `visible` por primera vez y después conserva lo que
 *   trajo: filtrar la grilla la oculta o la muestra, pero no la vuelve a pedir.
 * - «Show more suggestions» pide `?pagina=N+1` y REEMPLAZA la tanda entera
 *   (canvas, «List detail · suggestions that refresh»; issue #255). Lo hace
 *   hasta 4 veces; una línea fina en tramos debajo del botón dice cuántas
 *   quedan. Agotadas, el botón queda deshabilitado y dice «No more
 *   suggestions». Si el pool nunca dio para renovar, el botón no se dibuja.
 * - `revision` cambia cuando la lista cambia (alta, baja, renombre). El backend
 *   arma entonces otro pool, con otro orden: el próximo «Show more» vuelve a la
 *   página 1 de ese pool y saltea lo que la banda ya mostró.
 */
export function ListSuggestions({
  listaId,
  nombre,
  cantidad,
  revision,
  visible,
  basadaEnLoReciente = false,
  onAgregada,
  onAgotada,
}: {
  listaId: number;
  /** Nombre visible de la lista (el de Favorites y Watched ya viene traducido). */
  nombre: string;
  /** Títulos de la lista entera, para la frase «Based on its N titles». */
  cantidad: number;
  revision: number;
  visible: boolean;
  /**
   * La lista no usa todos sus títulos sino los últimos que agregó (Vistas): la
   * frase no cuenta títulos que no entraron y no repite lo que ya vio.
   */
  basadaEnLoReciente?: boolean;
  onAgregada: (item: ItemLista) => void;
  /**
   * Se agregó la última sugerencia y no hay más páginas: la banda deja de
   * dibujarse. El foco estaba en su «+ Add», así que lo reubica la pantalla.
   */
  onAgotada: () => void;
}) {
  const t = useTranslations();
  const formats = useFormats();
  const [datos, setDatos] = useState<Datos | null>(null);
  const [cargandoMas, setCargandoMas] = useState(false);
  const [agregando, setAgregando] = useState<string | null>(null);
  const [fallidos, setFallidos] = useState<string[]>([]);
  // Lo que anuncia la región `status` después de renovar (lectores de pantalla).
  // `n` cambia en cada renovación: dos tandas de 12 dan el mismo texto, y sin
  // un nodo nuevo la región no cambia y el lector no anuncia la segunda.
  const [anuncio, setAnuncio] = useState({ texto: "", n: 0 });
  // Lo último que se dibujó: después de un `await`, `datos` del cierre ya es viejo.
  const datosActuales = useRef<Datos | null>(null);
  useEffect(() => {
    datosActuales.current = datos;
  });
  const pedida = useRef(false);
  const mostradas = useRef(new Set<string>());
  const revisionDelPool = useRef(revision);
  const seccion = useRef<HTMLElement>(null);
  const tituloId = useId();
  const restantesId = useId();

  const pedir = (numero: number) =>
    apiFetch<PaginaSugerencias>(`/api/lists/${listaId}/suggestions/?pagina=${numero}`);

  useEffect(() => {
    if (!visible || pedida.current) return;
    pedida.current = true;
    revisionDelPool.current = revision;
    pedir(1).then(
      (pagina) => {
        for (const sugerencia of pagina.results)
          mostradas.current.add(claveDeSugerencia(sugerencia));
        setDatos({
          entradas: pagina.results,
          pagina: pagina.pagina,
          paginas: pagina.paginas,
          nombreUsado: pagina.nombre_usado,
          renovaciones: 0,
        });
      },
      // Es un agregado de la pantalla: si falla, la lista sigue igual y la
      // banda no se dibuja (el canvas no trae un estado de error).
      () => undefined
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps -- se pide una sola vez, al hacerse visible
  }, [visible]);

  /** Después de que React pinte: el foco va a lo que quedó en lugar de lo que se fue. */
  function enfocar(selector: string) {
    requestAnimationFrame(() => {
      const candidatos = [...(seccion.current?.querySelectorAll<HTMLElement>(selector) ?? [])];
      // «Show more» está dos veces (escritorio y celular): se elige el que se ve.
      (candidatos.find((nodo) => nodo.offsetParent !== null) ?? candidatos[0])?.focus();
    });
  }

  /**
   * Reemplaza la tanda. `alPie` es el botón de abajo (celular): la tanda nueva
   * empieza arriba, así que el foco vuelve al título de la banda y la página
   * sube con él. El de arriba (escritorio) conserva el foco.
   */
  async function verMas(alPie: boolean) {
    if (!datos || cargandoMas || restantes(datos) === 0) return;
    const revisionPedida = revision;
    let numero = revisionPedida === revisionDelPool.current ? datos.pagina + 1 : 1;
    setCargandoMas(true);
    try {
      let pagina = await pedir(numero);
      let nuevas = pagina.results.filter((s) => !mostradas.current.has(claveDeSugerencia(s)));
      // Con un pool nuevo, una página puede traer solo títulos ya mostrados:
      // se sigue hasta encontrar algo o llegar a la última.
      while (nuevas.length === 0 && pagina.pagina < pagina.paginas) {
        numero = pagina.pagina + 1;
        pagina = await pedir(numero);
        nuevas = pagina.results.filter((s) => !mostradas.current.has(claveDeSugerencia(s)));
      }
      revisionDelPool.current = revisionPedida;
      for (const sugerencia of nuevas) mostradas.current.add(claveDeSugerencia(sugerencia));
      setDatos((actual) =>
        actual
          ? {
              // Sin nada nuevo, la tanda que se ve se queda: mejor eso que una banda vacía.
              entradas: nuevas.length ? nuevas : actual.entradas,
              pagina: pagina.pagina,
              paginas: pagina.paginas,
              nombreUsado: pagina.nombre_usado,
              renovaciones: actual.renovaciones + (nuevas.length ? 1 : 0),
            }
          : actual
      );
      if (nuevas.length)
        setAnuncio((actual) => ({
          texto: t("lists.suggestions.refreshed", { count: nuevas.length }),
          n: actual.n + 1,
        }));
      // Sin renovaciones hechas ni posibles el botón se desmonta y se llevaría el
      // foco a <body>: va al título de la banda, como desde el botón de abajo.
      const renovacionesHechas = datos.renovaciones + (nuevas.length ? 1 : 0);
      const quedaBoton =
        renovacionesHechas +
          Math.min(MAXIMO_RENOVACIONES - renovacionesHechas, pagina.paginas - pagina.pagina) >
        0;
      if ((alPie && nuevas.length) || !quedaBoton) enfocar("h2");
    } catch (motivo) {
      toast.error(mensajeDeError(motivo));
    } finally {
      setCargandoMas(false);
    }
  }

  async function agregar(sugerencia: Sugerencia) {
    // Los otros «+ Add» llevan `aria-disabled` mientras tanto: aquí se ignora el clic.
    if (!datos || agregando) return;
    const clave = claveDeSugerencia(sugerencia);
    setAgregando(clave);
    try {
      const item = await apiFetch<ItemLista>(`/api/lists/${listaId}/items/`, {
        method: "POST",
        body: { id_tmdb: sugerencia.id_tmdb, tipo: sugerencia.tipo },
      });
      // El pedido tardó: un «Show more» pudo traer páginas o la lista pudo
      // cambiar. El vecino se elige con lo que hay ahora, no con `datos` de antes.
      const ahora = datosActuales.current ?? datos;
      const indice = ahora.entradas.findIndex((otra) => claveDeSugerencia(otra) === clave);
      const quedan = ahora.entradas.filter((otra) => claveDeSugerencia(otra) !== clave);
      // El título ya es de la lista: sale de las sugerencias (canvas).
      setDatos((actual) =>
        actual
          ? {
              ...actual,
              entradas: actual.entradas.filter((otra) => claveDeSugerencia(otra) !== clave),
            }
          : actual
      );
      onAgregada(item);
      const vecina = quedan[Math.min(Math.max(indice, 0), quedan.length - 1)];
      if (vecina) enfocar(`[data-sugerencia="${claveDeSugerencia(vecina)}"] [data-agregar]`);
      else if (restantes(ahora) > 0) enfocar("[data-ver-mas]");
      // Sin sugerencias ni «Show more» la banda desaparece entera: adentro no
      // queda dónde dejar el foco y, sin avisar, caería en <body>.
      else onAgotada();
    } catch (motivo) {
      toast.error(mensajeDeError(motivo));
    } finally {
      setAgregando(null);
    }
  }

  if (!visible || !datos) return null;
  const quedan = restantes(datos);
  const hayMas = quedan > 0;
  // Nada para sugerir: la banda no se dibuja.
  if (datos.entradas.length === 0 && !hayMas) return null;
  // Tramos de la línea: las renovaciones que este pool permitió desde el principio.
  const tramos = datos.renovaciones + quedan;
  const agotado = !hayMas;
  const textoRestantes = hayMas
    ? t("lists.suggestions.refreshesLeft", { count: quedan })
    : t("lists.suggestions.allSeen");

  const botonVerMas = (className: string, alPie: boolean) => (
    // El `title` da el número exacto a quien pasa el mouse; la línea es solo una pista.
    <span
      className={cn("relative flex-none", className)}
      title={hayMas ? textoRestantes : undefined}
    >
      <button
        type="button"
        data-ver-mas
        onClick={() => void verMas(alPie)}
        // `aria-disabled` y no `disabled`: el botón no pierde el foco al cargar
        // ni al agotarse, y el lector anuncia que ya no hace nada.
        aria-disabled={cargandoMas || agotado}
        aria-describedby={restantesId}
        className={cn(
          "inline-flex h-11 items-center gap-2 rounded-full px-4 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
          agotado
            ? "cursor-not-allowed bg-transparent text-fg-3 shadow-[inset_0_0_0_1px_var(--line)]"
            : "cursor-pointer bg-raised-2 text-foreground hover:bg-line aria-disabled:cursor-wait"
        )}
      >
        {cargandoMas ? (
          <LoaderCircle aria-hidden="true" className="size-4 motion-safe:animate-spin" />
        ) : (
          !agotado && <RefreshCw aria-hidden="true" className="size-4" />
        )}
        {t(agotado ? "lists.suggestions.noMore" : "lists.suggestions.showMore")}
      </button>
      {hayMas && (
        <span
          aria-hidden="true"
          data-tramos
          className="pointer-events-none absolute inset-x-[1.125rem] -bottom-[0.5625rem] flex gap-[3px]"
        >
          {Array.from({ length: tramos }, (_, indice) => (
            <span
              key={indice}
              data-encendido={indice < quedan || undefined}
              className={cn(
                "h-0.5 flex-1 rounded-full transition-colors duration-300",
                indice < quedan ? "bg-fg-3" : "bg-line"
              )}
            />
          ))}
        </span>
      )}
    </span>
  );

  return (
    <section
      ref={seccion}
      aria-labelledby={tituloId}
      aria-busy={cargandoMas}
      className="flex flex-col gap-3.5 border-t border-line pt-7 md:gap-7 md:pt-10"
    >
      <div className="flex items-end gap-4">
        <div className="flex flex-col gap-2">
          <h2
            id={tituloId}
            tabIndex={-1}
            className="font-display text-[2rem] leading-none focus-visible:outline-2 focus-visible:outline-ring md:text-[2.5rem]"
          >
            {t("lists.suggestions.title")}
          </h2>
          <p className="text-sm text-fg-2 md:text-[0.9375rem]">
            {basadaEnLoReciente
              ? t("lists.suggestions.basisRecent")
              : t(
                  datos.nombreUsado ? "lists.suggestions.basisWithName" : "lists.suggestions.basis",
                  {
                    count: cantidad,
                  }
                )}
          </p>
        </div>
        {tramos > 0 && botonVerMas("ml-auto hidden md:inline-flex", false)}
      </div>

      {datos.entradas.length > 0 && (
        <ul className="md:grid md:grid-cols-3 md:gap-x-[2.875rem] md:gap-y-8">
          {datos.entradas.map((sugerencia) => {
            const clave = claveDeSugerencia(sugerencia);
            const href = routes.title(sugerencia.tipo, sugerencia.id_tmdb, `list-${listaId}`);
            const src = fallidos.includes(clave) ? null : tmdbImage(sugerencia.poster, "w185");
            const tipo = t(
              sugerencia.tipo === "movie" ? "common.content.movie" : "common.content.tvShow"
            );
            return (
              <li
                key={clave}
                data-sugerencia={clave}
                className="flex min-w-0 items-center gap-3.5 border-b border-line py-3 md:gap-[1.125rem] md:border-b-0 md:py-0"
              >
                <Link
                  href={href}
                  className="relative block h-24 w-16 flex-none overflow-hidden rounded-md bg-raised-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring md:h-[6.9375rem] md:w-[4.625rem] md:rounded-[0.4375rem]"
                >
                  {src ? (
                    <Image
                      loader={tmdbLoader}
                      src={src}
                      alt={t("common.media.posterAlt", { title: sugerencia.titulo })}
                      fill
                      sizes="(min-width: 768px) 74px, 64px"
                      className="object-cover"
                      onError={() => setFallidos((anteriores) => [...anteriores, clave])}
                    />
                  ) : (
                    <span
                      role="img"
                      aria-label={t("common.media.noPoster")}
                      className="flex h-full items-center justify-center p-1 text-center text-[0.6875rem] text-fg-3 md:text-[0.8125rem]"
                    >
                      {t("common.media.noPoster")}
                    </span>
                  )}
                </Link>
                <span className="flex min-w-0 flex-col gap-1 md:gap-[0.3125rem]">
                  <Link
                    href={href}
                    data-titulo
                    lang={sugerencia.campos_en_ingles?.includes("titulo") ? "en" : undefined}
                    className="text-base leading-tight font-semibold break-words text-foreground no-underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring md:text-lg md:leading-tight"
                  >
                    {sugerencia.titulo}
                  </Link>
                  <span className="inline-flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[0.8125rem] text-fg-3 md:gap-x-[0.5625rem] md:text-[0.9375rem]">
                    <span className="whitespace-nowrap">
                      {tipo}
                      {sugerencia.anio !== null && ` · ${sugerencia.anio}`}
                    </span>
                    {sugerencia.calificacion_promedio !== null && (
                      <span className="inline-flex items-center gap-1 text-fg-2 md:gap-[0.3125rem]">
                        <span className="sr-only">
                          {t("common.media.tmdbRatingLabel", {
                            rating: formats.rating(sugerencia.calificacion_promedio),
                          })}
                        </span>
                        <StarIcon className="size-3 fill-primary md:size-3.5" />
                        <span aria-hidden="true">
                          {formats.rating(sugerencia.calificacion_promedio)}
                        </span>
                      </span>
                    )}
                  </span>
                  {/* `after`: el área táctil llega a 44 px sin agrandar el botón. */}
                  <button
                    type="button"
                    data-agregar
                    aria-label={t("lists.suggestions.addLabel", {
                      title: sugerencia.titulo,
                      listName: nombre,
                    })}
                    onClick={() => void agregar(sugerencia)}
                    // `aria-disabled` y no `disabled`: el botón que se está agregando
                    // no pierde el foco y el resto se anuncia como no disponible.
                    aria-disabled={agregando !== null}
                    className="relative mt-1 inline-flex h-[1.875rem] cursor-pointer items-center gap-[0.3125rem] self-start rounded-full bg-raised-2 pr-3 pl-2 text-xs font-semibold text-foreground after:absolute after:-inset-x-1 after:-inset-y-[0.4375rem] hover:bg-line focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring aria-disabled:cursor-wait aria-disabled:opacity-60 md:mt-[0.3125rem] md:h-[2.125rem] md:gap-1.5 md:pr-3.5 md:pl-[0.5625rem] md:text-sm md:after:-inset-y-[0.3125rem]"
                  >
                    <Plus aria-hidden="true" strokeWidth={2.2} className="size-3.5 md:size-4" />
                    {t("lists.suggestions.add")}
                  </button>
                </span>
              </li>
            );
          })}
        </ul>
      )}

      {tramos > 0 && (
        <>
          {botonVerMas("inline-flex self-start md:hidden", true)}
          <span id={restantesId} className="sr-only">
            {textoRestantes}
          </span>
        </>
      )}
      <p role="status" className="sr-only">
        <span key={anuncio.n}>{anuncio.texto}</span>
      </p>
    </section>
  );
}
