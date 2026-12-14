import { Toaster } from "sonner";
import { describe, expect, it } from "vitest";

import { cerrarAvisoEstado, mostrarAvisoEstado } from "@/components/features/title/StatusToast";
import { act, render, screen } from "./render";

/**
 * El aviso de estado sobre el `<Toaster>` real de Sonner, con timers reales: el
 * borrado de Sonner va por `requestAnimationFrame` y una espera de 200 ms.
 */
const esperar = (ms: number) => act(() => new Promise<void>((listo) => setTimeout(listo, ms)));

describe("StatusToast", () => {
  it("un aviso que llega poco después de cerrar otro no se va al aparecer", async () => {
    // Sonner fundía el aviso nuevo con el cerrado (mismo id) y le heredaba el
    // borrado: tras un Undo, el siguiente «Moved to Watched» desaparecía (14/12/2026).
    render(<Toaster />, { locale: "en" });
    act(() => mostrarAvisoEstado({ texto: "Primero" }));
    await screen.findByText("Primero");

    act(() => cerrarAvisoEstado());
    await esperar(100);
    act(() => mostrarAvisoEstado({ texto: "Segundo", ms: 6000 }));
    await screen.findByText("Segundo");

    await esperar(700);
    expect(screen.getByText("Segundo")).toBeInTheDocument();
  });

  it("con el aviso a la vista, el siguiente lo reemplaza en el lugar", async () => {
    render(<Toaster />, { locale: "en" });
    act(() => mostrarAvisoEstado({ texto: "Saving…", cargando: true }));
    await screen.findByText("Saving…");

    act(() => mostrarAvisoEstado({ texto: "Listo", ms: 6000 }));

    await screen.findByText("Listo");
    expect(screen.queryByText("Saving…")).toBeNull();
  });
});
