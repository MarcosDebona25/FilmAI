import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { toast } from "sonner";

import { ListSuggestions } from "@/components/features/lists/ListSuggestions";
import { apiFetch } from "@/lib/api";
import type { ItemLista, PaginaSugerencias, Sugerencia } from "@/lib/lists";
import { render, screen, waitFor, within } from "./render";

const estado = vi.hoisted(() => ({
  // Lo que responde cada página pedida; una función permite cambiarla entre pedidos.
  paginas: {} as Record<number, unknown>,
  fallar: null as "sugerencias" | "alta" | null,
  pedidos: [] as { path: string; method: string; body?: unknown }[],
}));

vi.mock("next/image", () => ({
  // eslint-disable-next-line @next/next/no-img-element
  default: ({ alt }: { alt: string }) => <img alt={alt} />,
}));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("@/lib/api", async (importOriginal) => {
  const real = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...real,
    apiFetch: vi.fn(async (path: string, opciones: { method?: string; body?: unknown } = {}) => {
      const method = opciones.method ?? "GET";
      estado.pedidos.push({ path, method, body: opciones.body });
      if (method === "GET") {
        if (estado.fallar === "sugerencias") throw new real.ApiError(500, { code: "server_error" });
        const numero = Number(new URL(path, "http://x").searchParams.get("pagina"));
        return structuredClone(estado.paginas[numero]);
      }
      if (estado.fallar === "alta") throw new real.ApiError(409, { code: "list_item_duplicated" });
      const cuerpo = opciones.body as { id_tmdb: number; tipo: "movie" | "tv" };
      return {
        item_id: 900 + cuerpo.id_tmdb,
        fecha_agregado: "2026-11-15T00:00:00Z",
        id_tmdb: cuerpo.id_tmdb,
        tipo: cuerpo.tipo,
        titulo: `Sugerida ${cuerpo.id_tmdb}`,
        poster: null,
        anio: 2020,
        calificacion_promedio: 7.6,
        disponible: true,
      } satisfies ItemLista;
    }),
  };
});

function sugerencia(n: number, extra: Partial<Sugerencia> = {}): Sugerencia {
  return {
    id_tmdb: n,
    tipo: "movie",
    titulo: `Sugerida ${n}`,
    poster: null,
    anio: 2020,
    calificacion_promedio: 7.6,
    origen: "catalogo",
    ...extra,
  };
}
function pagina(
  numeros: number[],
  extra: Partial<Omit<PaginaSugerencias, "results">> = {}
): PaginaSugerencias {
  return {
    results: numeros.map((n) => sugerencia(n)),
    pagina: 1,
    paginas: 1,
    nombre_usado: true,
    ...extra,
  };
}

const lecturas = () => estado.pedidos.filter((p) => p.method === "GET").map((p) => p.path);
const titulos = () =>
  within(screen.getByRole("region", { name: "Suggested for this list" }))
    .getAllByRole("listitem")
    .map((li) => within(li).getAllByRole("link")[1].textContent);
// El botón está dos veces en el DOM (arriba en escritorio, abajo en celular);
// el CSS muestra uno solo y jsdom no aplica CSS.
const verMas = () => screen.queryAllByRole("button", { name: "Show more suggestions" });
const sinMas = () => screen.queryAllByRole("button", { name: "No more suggestions" });
// La línea de tramos debajo del botón de arriba: cuántos hay y cuántos siguen encendidos.
function tramos() {
  const linea = document.querySelector("[data-tramos]");
  return {
    total: linea?.children.length ?? 0,
    encendidos: linea?.querySelectorAll("[data-encendido]").length ?? 0,
  };
}

// Deja la alta «en vuelo» hasta llamar a `terminar()`: así se ve qué pasa mientras tanto.
const implementacionReal = vi.mocked(apiFetch).getMockImplementation()!;
function retrasarLaAlta() {
  const espera = { terminar: () => {} };
  vi.mocked(apiFetch).mockImplementation(async (path, opciones) => {
    if (opciones?.method === "POST") await new Promise<void>((ok) => (espera.terminar = ok));
    return implementacionReal(path, opciones);
  });
  return espera;
}

function banda(extra: Partial<Parameters<typeof ListSuggestions>[0]> = {}) {
  const onAgregada = vi.fn();
  const onAgotada = vi.fn();
  const props = {
    listaId: 7,
    nombre: "Sci Fi",
    cantidad: 12,
    revision: 0,
    visible: true,
    onAgregada,
    onAgotada,
    ...extra,
  };
  const vista = render(<ListSuggestions {...props} />, { locale: "en" });
  return {
    onAgregada,
    onAgotada,
    cambiar: (cambios: Partial<typeof props>) =>
      vista.rerender(<ListSuggestions {...props} {...cambios} />),
  };
}

beforeEach(() => {
  vi.mocked(apiFetch).mockImplementation(implementacionReal);
  estado.paginas = { 1: pagina([1, 2, 3]) };
  estado.fallar = null;
  estado.pedidos = [];
  vi.mocked(toast.success).mockClear();
  vi.mocked(toast.error).mockClear();
});

describe("Banda de sugerencias de una lista", () => {
  it("dibuja el título, la frase y cada sugerencia con su enlace, sus datos y «+ Add»", async () => {
    estado.paginas[1] = {
      ...pagina([1]),
      results: [sugerencia(1, { titulo: "Arrival", anio: 2016 }), sugerencia(2, { tipo: "tv" })],
    };
    banda();

    const region = await screen.findByRole("region", { name: "Suggested for this list" });
    expect(
      within(region).getByText(
        "Based on its 12 titles and its name, without what you already watched."
      )
    ).toBeInTheDocument();
    expect(lecturas()).toEqual(["/api/lists/7/suggestions/?pagina=1"]);
    const [primera, segunda] = within(region).getAllByRole("listitem");
    expect(within(primera).getByRole("link", { name: "Arrival" })).toHaveAttribute(
      "href",
      "/movie/1?from=list-7"
    );
    expect(within(primera).getByText(/Movie · 2016/)).toBeInTheDocument();
    expect(within(primera).getByText("TMDB rating: 7.6 out of 10")).toBeInTheDocument();
    expect(
      within(primera).getByRole("button", { name: "Add Arrival to Sci Fi" })
    ).toHaveTextContent("Add");
    expect(within(segunda).getByRole("link", { name: "Sugerida 2" })).toHaveAttribute(
      "href",
      "/tv/2?from=list-7"
    );
    expect(within(segunda).getByText(/TV show · 2020/)).toBeInTheDocument();
  });

  it("no nombra el nombre de la lista si no entró en el cálculo, y concuerda con un solo título", async () => {
    estado.paginas[1] = pagina([1], { nombre_usado: false });
    banda({ cantidad: 1 });

    expect(
      await screen.findByText("Based on its 1 title, without what you already watched.")
    ).toBeInTheDocument();
  });

  it("en Vistas la frase no repite «sin lo que ya viste» ni cuenta títulos que no usó", async () => {
    estado.paginas[1] = pagina([1], { nombre_usado: false });
    banda({ cantidad: 150, basadaEnLoReciente: true });

    const region = await screen.findByRole("region", { name: "Suggested for this list" });
    expect(
      within(region).getByText("Based on what you watched most recently.")
    ).toBeInTheDocument();
    expect(within(region).queryByText(/already watched/)).not.toBeInTheDocument();
  });

  it("no se dibuja si no hay nada para sugerir", async () => {
    estado.paginas[1] = pagina([], { paginas: 0 });
    banda();

    await waitFor(() => expect(lecturas()).toHaveLength(1));
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
  });

  it("no se dibuja si el pedido falla", async () => {
    estado.fallar = "sugerencias";
    banda();

    await waitFor(() => expect(lecturas()).toHaveLength(1));
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
    expect(toast.error).not.toHaveBeenCalled();
  });

  it("no pide nada hasta ser visible y después no vuelve a pedir", async () => {
    const { cambiar } = banda({ visible: false });

    expect(lecturas()).toEqual([]);
    expect(screen.queryByRole("region")).not.toBeInTheDocument();

    cambiar({ visible: true });
    expect(await screen.findByRole("region")).toBeInTheDocument();
    cambiar({ visible: false });
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
    cambiar({ visible: true });

    expect(screen.getByRole("region")).toBeInTheDocument();
    expect(lecturas()).toHaveLength(1);
  });
});

describe("«Show more suggestions»", () => {
  it("no aparece cuando hay una sola página", async () => {
    banda();

    await screen.findByRole("region");
    expect(verMas()).toEqual([]);
    expect(sinMas()).toEqual([]);
  });

  it("reemplaza la tanda entera por la siguiente en lugar de agregarla debajo", async () => {
    const usuario = userEvent.setup();
    estado.paginas = {
      1: pagina([1, 2], { paginas: 3 }),
      2: pagina([3, 4], { pagina: 2, paginas: 3 }),
      3: pagina([5], { pagina: 3, paginas: 3 }),
    };
    banda();
    await screen.findByRole("region");
    expect(tramos()).toEqual({ total: 2, encendidos: 2 });

    await usuario.click(verMas()[0]);
    await waitFor(() => expect(titulos()).toEqual(["Sugerida 3", "Sugerida 4"]));
    expect(tramos()).toEqual({ total: 2, encendidos: 1 });

    await usuario.click(verMas()[0]);
    await waitFor(() => expect(titulos()).toEqual(["Sugerida 5"]));
    expect(lecturas()).toEqual([
      "/api/lists/7/suggestions/?pagina=1",
      "/api/lists/7/suggestions/?pagina=2",
      "/api/lists/7/suggestions/?pagina=3",
    ]);
  });

  it("agotado, el botón queda deshabilitado, cambia de texto y conserva el foco", async () => {
    const usuario = userEvent.setup();
    estado.paginas = {
      1: pagina([1], { paginas: 2 }),
      2: pagina([2], { pagina: 2, paginas: 2 }),
    };
    banda();
    await screen.findByRole("region");

    await usuario.click(verMas()[0]);

    await waitFor(() => expect(sinMas()).toHaveLength(2));
    expect(verMas()).toEqual([]);
    const [arriba] = sinMas();
    expect(arriba).toHaveAttribute("aria-disabled", "true");
    expect(arriba).toHaveAccessibleDescription("You’ve seen every suggestion for this list.");
    // `aria-disabled` y no `disabled`: el foco no se pierde en <body>.
    expect(arriba).toHaveFocus();
    // Sin renovaciones no queda línea que mostrar.
    expect(tramos()).toEqual({ total: 0, encendidos: 0 });

    await usuario.click(arriba);
    expect(lecturas()).toHaveLength(2);
  });

  it("como mucho renueva 4 veces aunque el pool tenga más páginas", async () => {
    const usuario = userEvent.setup();
    estado.paginas = Object.fromEntries(
      [1, 2, 3, 4, 5, 6, 7].map((n) => [n, pagina([n], { pagina: n, paginas: 7 })])
    );
    banda();
    await screen.findByRole("region");
    expect(tramos()).toEqual({ total: 4, encendidos: 4 });

    for (const siguiente of [2, 3, 4, 5]) {
      await usuario.click(verMas()[0]);
      await waitFor(() => expect(titulos()).toEqual([`Sugerida ${siguiente}`]));
    }

    expect(sinMas()[0]).toHaveAttribute("aria-disabled", "true");
    expect(lecturas()).toHaveLength(5);
  });

  it("las renovaciones que quedan se leen en el tooltip y en la descripción del botón", async () => {
    estado.paginas = { 1: pagina([1], { paginas: 3 }) };
    banda();
    await screen.findByRole("region");

    const [arriba] = verMas();
    expect(arriba).toHaveAccessibleDescription("2 refreshes left");
    expect(arriba.parentElement).toHaveAttribute("title", "2 refreshes left");
  });

  it("anuncia la tanda nueva a los lectores de pantalla", async () => {
    const usuario = userEvent.setup();
    estado.paginas = {
      1: pagina([1], { paginas: 2 }),
      2: pagina([2, 3], { pagina: 2, paginas: 2 }),
    };
    banda();
    await screen.findByRole("region");

    await usuario.click(verMas()[0]);

    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("2 new suggestions"));
  });

  it("anuncia cada tanda aunque tenga la misma cantidad que la anterior", async () => {
    const usuario = userEvent.setup();
    estado.paginas = {
      1: pagina([1], { paginas: 3 }),
      2: pagina([2], { pagina: 2, paginas: 3 }),
      3: pagina([3], { pagina: 3, paginas: 3 }),
    };
    banda();
    await screen.findByRole("region");

    await usuario.click(verMas()[0]);
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("1 new suggestion"));
    const primero = screen.getByRole("status").firstElementChild;

    await usuario.click(verMas()[0]);
    await waitFor(() => expect(titulos()).toEqual(["Sugerida 3"]));
    // Mismo texto, pero en un nodo nuevo: la región cambia y el lector lo lee.
    expect(screen.getByRole("status").firstElementChild).not.toBe(primero);
    expect(screen.getByRole("status")).toHaveTextContent("1 new suggestion");
  });

  it("si la renovación no trae nada y el botón se va, el foco pasa al título", async () => {
    const usuario = userEvent.setup();
    estado.paginas = { 1: pagina([1, 2], { paginas: 2 }) };
    const { cambiar } = banda();
    await screen.findByRole("region");

    // El pool nuevo es más chico y solo trae lo que ya se mostró.
    cambiar({ revision: 1, cantidad: 11 });
    estado.paginas = { 1: pagina([2, 1], { paginas: 1 }) };
    verMas()[0].focus();
    await usuario.keyboard("{Enter}");

    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "Suggested for this list" })).toHaveFocus()
    );
    expect(verMas()).toEqual([]);
    expect(titulos()).toEqual(["Sugerida 1", "Sugerida 2"]);
  });

  it("con el botón de abajo (celular), el foco vuelve al título de la banda", async () => {
    const usuario = userEvent.setup();
    estado.paginas = {
      1: pagina([1], { paginas: 3 }),
      2: pagina([2], { pagina: 2, paginas: 3 }),
    };
    banda();
    await screen.findByRole("region");

    await usuario.click(verMas()[1]);

    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "Suggested for this list" })).toHaveFocus()
    );
  });

  it("no repite un título que ya mostró", async () => {
    const usuario = userEvent.setup();
    estado.paginas = {
      1: pagina([1, 2], { paginas: 2 }),
      2: pagina([2, 3], { pagina: 2, paginas: 2 }),
    };
    banda();
    await screen.findByRole("region");

    await usuario.click(verMas()[0]);

    await waitFor(() => expect(titulos()).toEqual(["Sugerida 3"]));
  });

  it("si falla, avisa, deja la tanda y el botón para reintentar", async () => {
    const usuario = userEvent.setup();
    estado.paginas = { 1: pagina([1], { paginas: 2 }) };
    banda();
    await screen.findByRole("region");
    estado.fallar = "sugerencias";

    await usuario.click(verMas()[0]);

    await waitFor(() => expect(toast.error).toHaveBeenCalledTimes(1));
    expect(titulos()).toEqual(["Sugerida 1"]);
    expect(verMas()[0]).toHaveAttribute("aria-disabled", "false");
  });

  it("si la lista cambió, vuelve a la página 1 del pool nuevo y saltea lo ya mostrado", async () => {
    const usuario = userEvent.setup();
    estado.paginas = { 1: pagina([1, 2], { paginas: 2 }) };
    const { cambiar } = banda();
    await screen.findByRole("region");

    // Agregar o quitar un título cambia la firma del pool en el backend: otro orden.
    cambiar({ revision: 1, cantidad: 13 });
    estado.paginas = {
      1: pagina([2, 1], { paginas: 2 }),
      2: pagina([8, 9], { pagina: 2, paginas: 2 }),
    };
    await usuario.click(verMas()[0]);

    await waitFor(() => expect(titulos()).toEqual(["Sugerida 8", "Sugerida 9"]));
    // La página 1 no traía nada nuevo: se pidió la 2 sin otro clic.
    expect(lecturas().slice(1)).toEqual([
      "/api/lists/7/suggestions/?pagina=1",
      "/api/lists/7/suggestions/?pagina=2",
    ]);
    expect(sinMas()).toHaveLength(2);
  });
});

describe("«+ Add»", () => {
  it("agrega el título a la lista, lo saca de la banda y avisa a la pantalla", async () => {
    const usuario = userEvent.setup();
    const { onAgregada, onAgotada } = banda();
    await screen.findByRole("region");

    await usuario.click(screen.getByRole("button", { name: "Add Sugerida 2 to Sci Fi" }));

    await waitFor(() => expect(titulos()).toEqual(["Sugerida 1", "Sugerida 3"]));
    expect(estado.pedidos.at(-1)).toEqual({
      path: "/api/lists/7/items/",
      method: "POST",
      body: { id_tmdb: 2, tipo: "movie" },
    });
    expect(onAgregada).toHaveBeenCalledWith(expect.objectContaining({ item_id: 902, id_tmdb: 2 }));
    // El botón desapareció: el foco pasa al «+ Add» que quedó en su lugar.
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Add Sugerida 3 to Sci Fi" })).toHaveFocus()
    );
    // Quedan sugerencias: la banda sigue y el foco no sale de ella.
    expect(onAgotada).not.toHaveBeenCalled();
  });

  it("al agregar la última sugerencia, la banda desaparece y avisa para que el foco no se pierda", async () => {
    const usuario = userEvent.setup();
    estado.paginas[1] = pagina([1]);
    const { onAgregada, onAgotada } = banda();
    await screen.findByRole("region");

    await usuario.click(screen.getByRole("button", { name: "Add Sugerida 1 to Sci Fi" }));

    await waitFor(() => expect(screen.queryByRole("region")).not.toBeInTheDocument());
    // Sin banda no queda nada adentro que pueda recibir el foco: lo ubica la pantalla.
    expect(onAgotada).toHaveBeenCalledTimes(1);
    expect(onAgregada).toHaveBeenCalledTimes(1);
  });

  it("al agregar la última de la página, si hay más páginas el foco va a «Show more»", async () => {
    const usuario = userEvent.setup();
    estado.paginas[1] = pagina([1], { paginas: 2 });
    const { onAgotada } = banda();
    await screen.findByRole("region");

    await usuario.click(screen.getByRole("button", { name: "Add Sugerida 1 to Sci Fi" }));

    // La banda sigue (queda «Show more»): no hay que sacar el foco de ella.
    await waitFor(() => expect(verMas()[0]).toHaveFocus());
    expect(onAgotada).not.toHaveBeenCalled();
  });

  it("si la API rechaza el alta, muestra el error por código y la sugerencia queda", async () => {
    const usuario = userEvent.setup();
    estado.fallar = null;
    const { onAgregada } = banda();
    await screen.findByRole("region");
    estado.fallar = "alta";

    await usuario.click(screen.getByRole("button", { name: "Add Sugerida 1 to Sci Fi" }));

    await waitFor(() =>
      expect(toast.error).toHaveBeenCalledWith("This movie or TV show is already in the list.")
    );
    expect(titulos()).toEqual(["Sugerida 1", "Sugerida 2", "Sugerida 3"]);
    expect(onAgregada).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Add Sugerida 1 to Sci Fi" })).toBeEnabled();
  });

  it("mientras se agrega un título, los otros «+ Add» avisan que están deshabilitados y no hacen nada", async () => {
    const usuario = userEvent.setup();
    const alta = retrasarLaAlta();
    banda();
    await screen.findByRole("region");

    await usuario.click(screen.getByRole("button", { name: "Add Sugerida 1 to Sci Fi" }));

    const otro = screen.getByRole("button", { name: "Add Sugerida 2 to Sci Fi" });
    expect(otro).toHaveAttribute("aria-disabled", "true");
    await usuario.click(otro);

    alta.terminar();
    await waitFor(() => expect(titulos()).toEqual(["Sugerida 2", "Sugerida 3"]));
    // El clic en el otro botón no mandó una segunda alta.
    expect(estado.pedidos.filter((p) => p.method === "POST")).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Add Sugerida 2 to Sci Fi" })).toHaveAttribute(
      "aria-disabled",
      "false"
    );
  });

  it("el foco va a la vecina según lo que hay al terminar, aunque un «Show more» haya llegado en el medio", async () => {
    const usuario = userEvent.setup();
    estado.paginas = {
      1: pagina([1, 2], { paginas: 2 }),
      2: pagina([3, 4], { pagina: 2, paginas: 2 }),
    };
    const alta = retrasarLaAlta();
    banda();
    await screen.findByRole("region");

    // Se agrega la 2 (la última de la tanda 1) y, antes de que termine, llega la tanda 2.
    await usuario.click(screen.getByRole("button", { name: "Add Sugerida 2 to Sci Fi" }));
    await usuario.click(verMas()[0]);
    await waitFor(() => expect(titulos()).toEqual(["Sugerida 3", "Sugerida 4"]));
    alta.terminar();

    // Con los datos de antes del `await` no había vecina siguiente y el foco iba a
    // «Show more», ya agotado; con los de ahora es la 3, la primera de la tanda nueva.
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Add Sugerida 3 to Sci Fi" })).toHaveFocus()
    );
  });
});
