"use client";

import { useEffect, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { toast } from "sonner";

import { useAccount } from "@/components/AccountProvider";
import { cargarGrilla, grillaCargada } from "@/components/features/lists/ListsGridPreload";
import { ListsGridSkeleton } from "@/components/features/lists/ListsGridSkeleton";
import type { AccionLista } from "@/components/features/lists/ListActionsMenu";
import { ListNameDialog } from "@/components/features/lists/ListNameDialog";
import { ConfirmDialog } from "@/components/features/title/ConfirmDialog";
import { mensajeDeError } from "@/components/features/title/RatingDialog";
import { ErrorRetry } from "@/components/ui/ErrorRetry";
import { apiFetch } from "@/lib/api";
import {
  aplicarOrden,
  esPredeterminada,
  personalizadas,
  reordenar,
  type ResumenLista,
} from "@/lib/lists";

type Dialogo =
  | { tipo: "crear" }
  | { tipo: "renombrar"; lista: ResumenLista }
  | { tipo: "eliminar"; lista: ResumenLista };

/**
 * «Lists» según el canvas (L-02). Las cuatro predeterminadas van fijas arriba;
 * las personalizadas se crean, renombran, eliminan y reordenan. Reordenar se
 * puede con la manija (escritorio), con pulsación larga (celular), con teclado
 * en la manija o con las acciones del menú ⋯ (Move left/right, Move up/down).
 */
export function ListsView() {
  const t = useTranslations();
  const { perfil, error: errorCuenta, recargar } = useAccount();
  const [listas, setListas] = useState<ResumenLista[] | null>(null);
  const [fallo, setFallo] = useState(false);
  const [intento, setIntento] = useState(0);
  const [dialogo, setDialogo] = useState<Dialogo | null>(null);
  // «Order saved.» al mover con el menú ⋯: solo para lectores de pantalla, sin
  // toast, porque la grilla ya muestra el nuevo orden (el arrastre se anuncia
  // con los avisos de dnd-kit).
  const [anuncioOrden, setAnuncioOrden] = useState("");
  const pedidoOrden = useRef(0);

  // El arrastre (dnd-kit) llega en un chunk aparte. `ListsGridPreload` suele
  // haberlo bajado ya; si no, se pide acá, en paralelo con `/api/lists/`, y
  // mientras falta se ve el mismo esqueleto que durante la carga.
  const [Grilla, setGrilla] = useState(grillaCargada);
  useEffect(() => {
    if (Grilla) return;
    let vigente = true;
    cargarGrilla()
      .then((componente) => vigente && setGrilla(() => componente))
      .catch(() => vigente && setFallo(true));
    return () => {
      vigente = false;
    };
  }, [Grilla, intento]);

  useEffect(() => {
    if (!perfil?.pk) return;
    let vigente = true;
    setFallo(false);
    apiFetch<ResumenLista[]>("/api/lists/").then(
      (datos) => vigente && setListas(datos),
      () => vigente && setFallo(true)
    );
    return () => {
      vigente = false;
    };
  }, [perfil?.pk, intento]);

  const propias = listas ? personalizadas(listas) : [];
  const fijas = listas ? listas.filter(esPredeterminada) : [];

  async function moverA(desde: number, hacia: number, anunciar = false) {
    if (!listas || desde === hacia) return;
    // Se vacía antes de pedir: si el texto no cambiara, el lector no lo repetiría.
    if (anunciar) setAnuncioOrden("");
    const ids = reordenar(listas, desde, hacia);
    const previas = listas;
    const id = ++pedidoOrden.current;
    setListas(aplicarOrden(listas, ids));
    try {
      const actualizadas = await apiFetch<ResumenLista[]>("/api/lists/order/", {
        method: "PUT",
        body: { ids },
      });
      if (id !== pedidoOrden.current) return;
      setListas(actualizadas);
      if (anunciar) setAnuncioOrden(t("lists.reorder.saved"));
    } catch (motivo) {
      if (id !== pedidoOrden.current) return;
      setListas(previas);
      toast.error(mensajeDeError(motivo));
    }
  }

  async function crear(nombre: string) {
    const nueva = await apiFetch<ResumenLista>("/api/lists/", {
      method: "POST",
      body: { nombre },
    });
    setListas((actual) => (actual ? [...actual, nueva] : [nueva]));
    setDialogo(null);
    toast.success(t("lists.feedback.created"));
  }

  async function renombrar(lista: ResumenLista, nombre: string) {
    const actualizada = await apiFetch<ResumenLista>(`/api/lists/${lista.id}/`, {
      method: "PUT",
      body: { nombre },
    });
    setListas(
      (actual) =>
        actual?.map((otra) => (otra.id === lista.id ? { ...otra, ...actualizada } : otra)) ?? actual
    );
    setDialogo(null);
    toast.success(t("lists.feedback.renamed"));
  }

  async function eliminar(lista: ResumenLista) {
    await apiFetch(`/api/lists/${lista.id}/`, { method: "DELETE" });
    setListas((actual) => actual?.filter((otra) => otra.id !== lista.id) ?? actual);
    setDialogo(null);
    toast.success(t("lists.feedback.deleted"));
  }

  function accionesDe(lista: ResumenLista, indice: number): AccionLista[] {
    const primera = indice === 0;
    const ultima = indice === propias.length - 1;
    return [
      {
        id: "rename",
        etiqueta: t("common.lists.rename"),
        onSelect: () => setDialogo({ tipo: "renombrar", lista }),
      },
      {
        id: "move-left",
        etiqueta: t("common.lists.moveLeft"),
        solo: "escritorio",
        deshabilitada: primera,
        onSelect: () => void moverA(indice, indice - 1, true),
      },
      {
        id: "move-right",
        etiqueta: t("common.lists.moveRight"),
        solo: "escritorio",
        deshabilitada: ultima,
        onSelect: () => void moverA(indice, indice + 1, true),
      },
      {
        id: "move-up",
        etiqueta: t("common.lists.moveUp"),
        solo: "celular",
        deshabilitada: primera,
        onSelect: () => void moverA(indice, indice - 1, true),
      },
      {
        id: "move-down",
        etiqueta: t("common.lists.moveDown"),
        solo: "celular",
        deshabilitada: ultima,
        onSelect: () => void moverA(indice, indice + 1, true),
      },
      {
        id: "delete",
        etiqueta: t("common.actions.delete"),
        destructiva: true,
        onSelect: () => setDialogo({ tipo: "eliminar", lista }),
      },
    ];
  }

  const cargando = listas === null && !fallo && !errorCuenta;

  return (
    <main
      id="contenido"
      className="page-container flex flex-col gap-6 pt-4 pb-[7.5rem] md:gap-10 md:pt-12 md:pb-24"
    >
      <div className="flex flex-col gap-2 md:gap-3">
        <h1 className="font-display text-[3rem] leading-none md:text-[4.5rem] md:leading-[0.95]">
          {t("nav.main.lists")}
        </h1>
        {listas && (
          <p className="text-fg-2">
            {t("lists.count.summary", { count: listas.length, defaultCount: fijas.length })}
          </p>
        )}
      </div>

      {errorCuenta ? (
        <ErrorRetry mensaje={errorCuenta} onReintentar={() => void recargar()} boton="pildora" />
      ) : fallo ? (
        <ErrorRetry
          mensaje={t("lists.overview.loadError")}
          onReintentar={() => setIntento((anterior) => anterior + 1)}
          boton="pildora"
        />
      ) : cargando || !Grilla ? (
        <ListsGridSkeleton etiqueta={t("lists.overview.loading")} />
      ) : (
        listas && (
          <Grilla
            fijas={fijas}
            propias={propias}
            accionesDe={accionesDe}
            onMover={(desde, hacia) => void moverA(desde, hacia)}
            onCrear={() => setDialogo({ tipo: "crear" })}
          />
        )
      )}

      <p role="status" className="sr-only">
        {anuncioOrden}
      </p>

      {dialogo?.tipo === "crear" && (
        <ListNameDialog modo="crear" onSubmit={crear} onClose={() => setDialogo(null)} />
      )}
      {dialogo?.tipo === "renombrar" && (
        <ListNameDialog
          modo="renombrar"
          inicial={dialogo.lista.nombre}
          onSubmit={(nombre) => renombrar(dialogo.lista, nombre)}
          onClose={() => setDialogo(null)}
        />
      )}
      {dialogo?.tipo === "eliminar" && (
        <ConfirmDialog
          titulo={t("lists.delete.confirmTitle", { listName: dialogo.lista.nombre })}
          descripcion={t("lists.delete.confirmDescription")}
          confirmar={t("common.actions.delete")}
          onConfirm={() => eliminar(dialogo.lista)}
          onCancel={() => setDialogo(null)}
        />
      )}
    </main>
  );
}
