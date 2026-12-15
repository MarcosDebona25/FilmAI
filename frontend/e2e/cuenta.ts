import type { AppLocale } from "@/i18n/config";
import { ORIGIN } from "./origen";
import type { Page } from "@playwright/test";

const initialProfile = {
  pk: 1,
  idioma: null as AppLocale | null,
  nombre: "Juan",
  apellido: "Pérez",
  nombre_usuario: "juanperez",
  pais: "AR",
  correo: "juan@example.com",
  fecha_nacimiento: "1992-04-10",
  genero: "masculino",
  fecha_registro: "2026-09-01",
  avatar_id: 1,
  tiene_contrasena_local: true,
};

export async function prepararCuenta(page: Page, idioma: AppLocale | null = null) {
  let perfil = { ...initialProfile, idioma };
  let configuracion = {
    idioma,
    perfil_publico: true,
    notif_recomendaciones: true,
    notif_resenas: true,
    notif_novedades: true,
  };
  await page.context().addCookies([
    { name: "access", value: "test-session", url: ORIGIN },
    { name: "csrftoken", value: "test-csrf", url: ORIGIN },
  ]);
  await page.route("**/api/profile/", async (route) => {
    if (route.request().method() === "PUT")
      perfil = { ...perfil, ...route.request().postDataJSON() };
    await route.fulfill({ json: perfil });
  });
  await page.route("**/api/avatars/", (route) =>
    route.fulfill({
      json: Array.from({ length: 26 }, (_, index) => ({
        id: index + 1,
        src: `/avatars/recortados/avatar%20(${index + 1}).png`,
      })),
    })
  );
  await page.route("**/api/settings/", async (route) => {
    if (route.request().method() === "PUT") {
      configuracion = { ...configuracion, ...route.request().postDataJSON() };
      perfil = { ...perfil, idioma: configuracion.idioma };
    }
    await route.fulfill({ json: configuracion });
  });
  await page.route("**/api/auth/username-available/**", (route) =>
    route.fulfill({ json: { disponible: true } })
  );
  return { getPerfil: () => perfil, getConfiguracion: () => configuracion };
}
