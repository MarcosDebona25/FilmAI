import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Footer } from "@/components/Footer";
import { routes } from "@/lib/routes";
import en from "@/messages/en/common.json";
import es from "@/messages/es/common.json";
import { fireEvent, render, screen, within } from "./render";

const path = vi.hoisted(() => ({ current: "/terms" }));
const account = vi.hoisted(() => ({
  perfil: null as null | Record<string, unknown>,
  cargando: false,
  actualizarConfiguracion: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn(), replace: vi.fn() }),
  usePathname: () => path.current,
}));
vi.mock("@/components/AccountProvider", () => ({
  useAccount: () => account,
}));
const chat = vi.hoisted(() => ({ habilitado: false, abrir: vi.fn() }));
vi.mock("@/components/ChatProvider", () => ({ useChat: () => chat }));

beforeEach(() => {
  path.current = "/terms";
  account.perfil = null;
  account.cargando = false;
  chat.habilitado = false;
});
afterEach(() => vi.clearAllMocks());

const AVISO_EN = "This product uses the TMDB API but is not endorsed or certified by TMDB.";

const links = (container: HTMLElement) =>
  Object.fromEntries(
    within(container)
      .getAllByRole("link")
      .map((link) => [link.getAttribute("aria-label") ?? link.textContent, link])
  );

describe("footer del canvas", () => {
  it("con sesión: columnas, idioma hacia Configuración y avisos legales", () => {
    account.perfil = { nombre: "Juan" };
    chat.habilitado = true;
    render(<Footer />, { locale: "en" });
    const footer = screen.getByRole("contentinfo");
    const found = links(footer);

    expect(found[en.nav.main.brandHomeLabel]).toHaveAttribute("href", routes.explore);
    expect(found[en.nav.main.home]).toHaveAttribute("href", routes.explore);
    expect(found[en.nav.main.explore]).toHaveAttribute("href", routes.search);
    expect(found[en.footer.main.myLists]).toHaveAttribute("href", routes.lists);
    expect(found[en.nav.main.ratingsReviews]).toHaveAttribute("href", routes.myReviews);
    expect(found[en.nav.main.profile]).toHaveAttribute("href", routes.profile);
    expect(found[en.nav.main.settings]).toHaveAttribute("href", routes.settings);
    expect(found[en.nav.main.terms]).toHaveAttribute("href", routes.terms);
    // Con sesión «Ask FilmAI» es un botón que abre el panel, no un enlace.
    expect(screen.queryByRole("link", { name: en.footer.main.askFilmAI })).toBeNull();
    const botones = screen.getAllByRole("button", { name: en.footer.main.askFilmAI });
    expect(botones).toHaveLength(2);
    fireEvent.click(botones[0]);
    expect(chat.abrir).toHaveBeenCalledOnce();

    const language = en.footer.main.languageLink.replace("{language}", "English");
    expect(screen.getAllByRole("link", { name: language })).toHaveLength(2);
    for (const link of screen.getAllByRole("link", { name: language }))
      expect(link).toHaveAttribute("href", routes.language);

    expect(within(footer).queryByRole("radio")).toBeNull();
    expect(within(footer).queryByText(en.nav.account.signUp)).toBeNull();
    // Aviso exacto de TMDB, logo chico sin alterar y enlace «Credits» al ancla de /terms.
    expect(within(footer).getByText(AVISO_EN, { exact: false })).toBeVisible();
    expect(within(footer).getByRole("img", { name: "TMDB logo" })).toHaveAttribute(
      "src",
      "/tmdb/logo5.svg"
    );
    expect(found[en.footer.main.creditsLink]).toHaveAttribute("href", `${routes.terms}#credits`);
    expect(
      within(footer).getByText(
        en.footer.main.copyright.replace("{year}", String(new Date().getFullYear()))
      )
    ).toBeVisible();
  });

  it("sin sesión: ofrece registro, ingreso y el selector de idioma", () => {
    render(<Footer />, { locale: "es" });
    const footer = screen.getByRole("contentinfo");
    const found = links(footer);

    expect(found[es.nav.account.signUp]).toHaveAttribute("href", routes.register);
    expect(found[es.nav.account.logIn]).toHaveAttribute("href", routes.login);
    // Registro está en escritorio y en celular; Log in solo en la columna de
    // escritorio: en celular vive en la barra inferior (MobileTabs).
    expect(within(footer).getAllByRole("link", { name: es.nav.account.signUp })).toHaveLength(2);
    const logIn = within(footer).getAllByRole("link", { name: es.nav.account.logIn });
    expect(logIn).toHaveLength(1);
    expect(logIn[0].closest(".md\\:flex")).not.toBeNull();
    // Sin sesión lleva al login y vuelve a esta página.
    const askFilmAI = screen.getAllByRole("link", { name: es.footer.main.askFilmAI });
    expect(askFilmAI).toHaveLength(2);
    for (const link of askFilmAI)
      expect(link).toHaveAttribute("href", `${routes.login}?next=%2Fterms`);
    expect(screen.queryByRole("button", { name: es.footer.main.askFilmAI })).toBeNull();
    expect(within(footer).getAllByRole("radiogroup").length).toBeGreaterThan(0);
    expect(
      within(footer).getByText(
        "Este producto usa la API de TMDB, pero TMDB no lo respalda ni lo certifica.",
        {
          exact: false,
        }
      )
    ).toBeVisible();
    expect(found[es.footer.main.creditsLink]).toHaveAttribute("href", `${routes.terms}#credits`);
    expect(within(footer).queryByRole("link", { name: /Configuración\./ })).toBeNull();
  });

  it("la marca va a Home y la descripción cambia de escritorio a celular", () => {
    render(<Footer />, { locale: "en" });
    expect(screen.getByText(en.footer.main.descriptionDesktop)).toHaveClass("hidden", "md:block");
    expect(screen.getByText(en.footer.main.descriptionMobile)).toHaveClass("md:hidden");
  });

  it("no aparece en pantallas de acceso ni mientras carga la cuenta", () => {
    path.current = routes.login;
    const view = render(<Footer />, { locale: "en" });
    expect(view.container).toBeEmptyDOMElement();
    view.unmount();

    path.current = "/terms";
    account.cargando = true;
    const loading = render(<Footer />, { locale: "en" });
    expect(loading.container).toBeEmptyDOMElement();
  });
});
