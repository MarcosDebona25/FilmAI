# tmdb-endpoints Specification

## Purpose

Read-only DRF REST layer exposing the catalog to the frontend via `/api/catalogo/*`. Each endpoint wraps one `TMDBClientCache` method and returns raw TMDB JSON unchanged (passthrough serialization). Public (no auth). Covers C-03 only; DTO mapping (C-04a) and mutations (C-08) are out of scope.

## Requirements

### Requirement: Endpoint surface

The system MUST expose read-only `GET` endpoints, each delegating to a `TMDBClientCache` method.

| Endpoint | Cache method |
|---|---|
| `GET /api/catalogo/trending/` | `get_trending` |
| `GET /api/catalogo/now-playing/` | `get_now_playing` |
| `GET /api/catalogo/discover/` | `discover` |
| `GET /api/catalogo/search/` | `search` |
| `GET /api/catalogo/movie/{id_tmdb}/` | `get_movie_detail` |
| `GET /api/catalogo/tv/{id_tmdb}/` | `get_tv_detail` |
| `GET /api/catalogo/keywords/` | `get_keywords` |
| `GET /api/catalogo/{movie,tv}/{id_tmdb}/credits/` | `get_credits` (and `get_tv_detail` for shows) |
| `GET /api/catalogo/{movie,tv}/{id_tmdb}/providers/` (session) | `get_watch_providers` |

The credits endpoint (C-07) is the only one that reshapes TMDB's JSON: `{"directores": [...], "reparto": [{"nombre", "personaje"}]}`, at most 50 cast members in TMDB's order. For movies the directors are the crew with `job == "Director"`; for shows, the detail's `created_by`, because TMDB has no series-level director.

The providers endpoint requires a session (since 27/10/2026, issue #124: without one there was no reliable country) and reshapes TMDB's `watch/providers` into `{"pais", "enlace", "suscripcion", "gratis", "alquiler", "compra"}`. Each group is a list of `{"id", "nombre", "logo"}` (`logo` is TMDB's `logo_path`), sorted by `display_priority` and without repeats; `gratis` joins TMDB's `free` and `ads`. `enlace` is TMDB's `link` for the country, or `null` when the country has no providers or the link is not an `https://` URL (it ends up in an `href`; 28/10/2026). The country MUST be the signed-in user's `pais`; a `?pais=` in the URL MUST be ignored. Without a session the endpoint MUST answer 401 (Unauthorized) and not call TMDB. If the profile's `pais` is not in `paisCodes` (`contracts/enums.json`) it MUST answer 400 (Bad Request) with the code `country_invalid` and not call TMDB.

#### Scenario: Providers for a country

- GIVEN TMDB lists Netflix as `flatrate` and Tubi as `free` and `ads` for AR
- WHEN a user whose `pais` is `AR` calls `GET /api/catalogo/movie/157336/providers/`
- THEN `suscripcion` has Netflix and `gratis` has Tubi once

#### Scenario: Country without data

- GIVEN TMDB has no entry for the user's country
- WHEN the providers endpoint is called
- THEN the four groups are empty and `enlace` is `null`

#### Scenario: Invalid profile country

- WHEN the user's `pais` is not in `paisCodes`
- THEN the response is 400 (Bad Request) with `country_invalid` on `pais`

#### Scenario: Without a session

- WHEN the providers endpoint is called without a session
- THEN the response is 401 (Unauthorized) and TMDB is not called

#### Scenario: Raw JSON passthrough

- GIVEN a cache method returns TMDB JSON
- WHEN its endpoint is called
- THEN the response body is that JSON unchanged
- AND only `GET` is accepted on these routes

### Requirement: Parameter pass-through

The system MUST forward each query/path parameter to the matching cache-method argument, coercing `id_tmdb` to an integer and validating `tipo` (if present) is 'movie' or 'tv'.

#### Scenario: Discover filters

- GIVEN `/api/catalogo/discover/` with `tipo=movie&genero=28&anio=2024&min_rating=7.5`
- WHEN the endpoint handles it
- THEN `discover("movie", genero=28, anio=2024, min_rating=7.5, page=...)` is invoked

#### Scenario: Discover with a minimum of votes (C-05)

- GIVEN `/api/catalogo/discover/` with `tipo=tv&min_votes=50`
- WHEN the endpoint handles it
- THEN `discover` is invoked with `min_votos=50`, sent to TMDB as `vote_count.gte=50`
- AND the cache key includes it, so the same query without the minimum is a different entry
- AND `min_votes=0` or a non-integer answers 400 (Bad Request) without calling the service

#### Scenario: Search params

- GIVEN `/api/catalogo/search/` with `query=Inception&tipo=movie`
- WHEN the endpoint handles it
- THEN `search("Inception", "movie", page=...)` is invoked

#### Scenario: Trending params

- GIVEN `/api/catalogo/trending/` with `media_type=tv&time_window=day`
- WHEN the endpoint handles it
- THEN `get_trending("tv", "day", page=...)` is invoked

#### Scenario: Trending params are closed lists (security audit F6, 24/10/2026)

- GIVEN `media_type` outside `all`, `movie`, `tv` (for example `person` or `../movie/550`) or `time_window` outside `day`, `week`
- WHEN the endpoint handles it
- THEN HTTP 400 (Bad Request) with `invalid_choice` and `allowedValues` is returned without calling TMDB
- AND the reason: both values go into TMDB's path (`/trending/{media_type}/{time_window}`), so free text could reach other TMDB endpoints

#### Scenario: Detail path params

- GIVEN `/api/catalogo/movie/550/`, `/api/catalogo/tv/550/`, or `/api/catalogo/keywords/` with `id_tmdb=550&tipo=movie`
- WHEN the endpoint handles it
- THEN the matching detail/keywords method is invoked with `id_tmdb=550`
- THEN the matching detail/keywords method is invoked with the provided path and query parameters
#### Scenario: Invalid params rejected

- GIVEN a non-integer `id_tmdb` or an unsupported `tipo`
- WHEN the endpoint handles it
- THEN HTTP 400 (Bad Request) is returned without calling TMDB

### Requirement: Error mapping

The system MUST map `TMDBError` subclasses to HTTP statuses via a DRF exception handler.

| Exception | HTTP |
|---|---|
| `TMDBNotFound` | 404 (Not Found) |
| `TMDBBadRequest` | 400 (Bad Request) |
| `TMDBRateLimited` | 429 (Too Many Requests) |
| `TMDBServerError` | 502 (Bad Gateway) or 503 (Service Unavailable) |
| `TMDBTransportError` | 502 (Bad Gateway) or 503 (Service Unavailable) |
| `TMDBPresupuestoAgotado` | 503 (Service Unavailable, `upstream_unavailable`) |

#### Scenario: Not found

- GIVEN the cache method raises `TMDBNotFound`
- WHEN the endpoint handles it
- THEN the status is 404 (Not Found)

#### Scenario: Rate limited

- GIVEN the cache method raises `TMDBRateLimited`
- WHEN the endpoint handles it
- THEN the status is 429 (Too Many Requests)

#### Scenario: Bad request

- GIVEN the cache method raises `TMDBBadRequest`
- WHEN the endpoint handles it
- THEN the status is 400 (Bad Request)

#### Scenario: Server or transport error

- GIVEN the cache method raises `TMDBServerError` or `TMDBTransportError`
- WHEN the endpoint handles it
- THEN the status is 502 (Bad Gateway) or 503 (Service Unavailable) (exact split resolved in design)

### Requirement: TMDB call caps (security audit F6, 24/10/2026)

Every catalog view (and «Recomendado») MUST count the HTTP calls it makes to TMDB, retries and calls from Buscar's worker threads included. Answers served from the Redis cache cost nothing. Outside an HTTP request (Celery, the daily sync, the seed) there is no cap.

- **Per request**: past 30 calls (`MAX_LLAMADAS_POR_PEDIDO`), the client raises `TMDBPresupuestoAgotado`. The cache treats it as «TMDB unavailable» and serves the backup copy when it has one; otherwise the answer is 503 (Service Unavailable) with `upstream_unavailable`. The legitimate maximum is Buscar with text in «Todo» in Spanish: 20 calls.
- **Per IP**: each call increments, at the moment it is made, an atomic counter per IP and per clock minute (`TMDB_LLAMADAS_POR_IP_POR_MINUTO`, 300), so parallel requests cannot slip past it. The call that exceeds it answers 429 (Too Many Requests) with `throttled` and `Retry-After` (seconds until the minute ends). The existing limit of 60 requests per minute (`catalogo`) stays.

#### Scenario: A request that exceeds the per-request cap

- GIVEN a view whose calls to TMDB exceed 30 in one request
- WHEN the 31st call is about to go out
- THEN it is not sent and the answer is 503 (Service Unavailable) with `upstream_unavailable`

#### Scenario: The per-IP limit counts calls, not requests

- GIVEN a limit of 10 calls per minute and requests that make 4 calls each
- WHEN the same IP sends four requests
- THEN the first two are answered and the third stops at its 11th call with 429 (Too Many Requests) and `Retry-After`

#### Scenario: Parallel requests do not slip past the per-IP limit

- GIVEN a limit of 10 calls per minute
- WHEN ten requests of 4 calls each run at the same time from one IP
- THEN exactly 10 calls reach TMDB

#### Scenario: Cached answers are free

- GIVEN the same listing requested 15 times
- WHEN only the first one reaches TMDB
- THEN only one call is charged and none of the requests is throttled

### Requirement: Public access

The system MUST allow unauthenticated access to all catalog endpoints; no permission beyond `AllowAny` SHALL be required.

#### Scenario: Anonymous request

- GIVEN an unauthenticated client
- WHEN any catalog endpoint is called
- THEN the request is processed without an auth challenge

### Requirement: Pagination passthrough

The system MUST forward the `page` query parameter to the cache method and return TMDB's own pagination shape without applying DRF pagination.

#### Scenario: Page forwarded

- GIVEN a list request with `page=3`
- WHEN the endpoint handles it
- THEN `page=3` is passed to the cache method
- AND TMDB's own `page`, `total_pages`, `results` fields are returned unchanged

### Requirement: Detail views materialize as a side effect

Added by C-04a (2026-09-15). The detail endpoints MUST materialize the production they serve, by calling `catalogo.services.materialization.materializar(id_tmdb, tipo_tmdb)` after resolving the response.

This MUST NOT alter the response contract defined above: the body stays the raw TMDB passthrough. A materialization failure MUST be logged and swallowed, never surfaced to the client — the catalog remains readable even when local persistence is degraded.

#### Scenario: Row exists after a detail request

- GIVEN `GET /api/catalogo/movie/550/` or `GET /api/catalogo/tv/1396/`
- WHEN the request succeeds
- THEN the response body is unchanged TMDB JSON
- AND a `ProduccionAudiovisual` row exists for that `(id_tmdb, tipo)`
- AND a `ProduccionEmbedding` exists for it in state `pending`

#### Scenario: Materialization failure is invisible to the client

- GIVEN materialization raises
- WHEN the detail endpoint handles the request
- THEN the client still receives 200 (OK) with the unchanged TMDB body

### Requirement: Idioma en vistas públicas (OT-60)

Tendencias, estrenos, descubrimiento, búsqueda y detalles MUST resolver
`Accept-Language` con el núcleo de idioma y seleccionar `en-US`/`es-MX`.
Estas vistas públicas mantienen autenticación deshabilitada y por tanto usan
encabezado/default, sin consultar una cuenta. Keywords MUST conservar su
contrato global. La materialización MUST seguir usando el servicio canónico
inglés. El fallback de campos vacíos se entrega en OT-61.

#### Scenario: Caché separada desde HTTP

- GIVEN la misma URL de detalle consultada en EN y ES
- WHEN cada consulta se repite
- THEN cada respuesta respeta su idioma y reutiliza su propia entrada Redis
- AND la materialización recibe solamente identificador y tipo

### Requirement: Respaldo en inglés y géneros por idioma (OT-61, OT-63)

Fuera del inglés, los detalles y cada ítem de tendencias, estrenos,
descubrimiento y búsqueda MUST incluir `campos_en_ingles`: la lista de campos
(`title`, `name`, `overview`) que llegaron vacíos y se completaron con la
versión inglesa. El respaldo MUST pedirse solo si falta algún campo, pasar por
la misma caché y no pisar valores no vacíos; en listados se pide la misma
página en inglés y se combina por (`media_type`, `id`). En inglés el cuerpo de
TMDB MUST quedar sin esa clave. `GET /api/catalogo/genres/?tipo=movie|tv` MUST
devolver `{"genres": [{id, name}]}` en el idioma efectivo, completando con
inglés los nombres vacíos.

#### Scenario: Sinopsis ausente en español

- GIVEN TMDB devuelve `overview` vacío con `es-MX` y no vacío con `en-US`
- WHEN se pide el detalle con `Accept-Language: es`
- THEN `overview` trae el texto inglés y `campos_en_ingles` es `["overview"]`
- AND una segunda solicitud no vuelve a llamar a TMDB

### Requirement: Suggestions (13/11/2026)

`GET /api/catalogo/suggest/` MUST be public, take `q` (trimmed, 2 to 50 characters; otherwise 400 (Bad Request) with `min_length` or `max_length`) and `tipo` (`all` by default, or `person`; otherwise 400 (Bad Request) `invalid_choice`), and answer `{results}` with at most 5 items, each with `media_type`. It MUST make one TMDB call, `search/multi` page 1 without adult content, cached for 1 hour like `search`, and MUST keep TMDB's order for titles:

- movies and shows that pass the relevance rule of Buscar (5 votes or more, popularity 5 or more, or a title equal to the text); if none of them passes, the titles as received;
- at most 2 people whose `known_for_department` is `Acting` or `Directing` and whose popularity is 1 or more, each with `rol` (`actor` or `director`), `gender` and `profile_path`. People MUST be ordered by popularity times the sum of `vote_count` of their `known_for` titles, highest first, keeping TMDB's order on a tie or without `known_for`; the chosen people MUST take the places that the first 2 eligible people had in TMDB's order (15/12/2026).

With `tipo=person` it MUST return only people, up to 5, in that same order. In Spanish it MUST fill only empty titles and names from English. It MUST NOT enqueue the materialization of its results. It MUST use its own throttle scope `sugerencias` (120 requests per minute per IP) and count its TMDB calls in the existing caps.

#### Scenario: Track record over today's popularity

- GIVEN TMDB's `search/multi` for «stallone» returns Scarlet Rose Stallone (popularity 25.4, 901 votes in `known_for`) before Sylvester Stallone (9.3, 25 365)
- THEN Sylvester Stallone comes first, in Scarlet's place, and Scarlet second

#### Scenario: A person query

- GIVEN TMDB's `search/multi` for «nolan» puts Christopher Nolan (Directing, popularity 9.2) first and «Nolan Yee» (Crew, 0.1) later
- WHEN `suggest/?q=nolan` is requested
- THEN the first result is Christopher Nolan with `rol: "director"`
- AND «Nolan Yee» is not in the results

#### Scenario: Too short

- GIVEN `suggest/?q=a`
- THEN the answer is 400 (Bad Request) with `min_length`

#### Scenario: Cached

- GIVEN `suggest/?q=dune` was answered a minute ago
- WHEN it is requested again
- THEN no call reaches TMDB

### Requirement: Person filter in Buscar (13/11/2026)

`GET /api/catalogo/explore/` MUST accept `persona` (a positive TMDB person id; otherwise 400 (Bad Request) with `invalid`, `min_value` or `max_value`) and `rol` (`director` or `actor`; absent means both; otherwise 400 (Bad Request) `invalid_choice`). With `persona` it MUST read the person's `combined_credits` (cached 24 h) and keep, for `actor`, the cast without shows in News or Talk (10763, 10767), and for `director`, the crew with `job` «Director» in movies and «Creator» in shows. It MUST drop duplicates by type and id, apply type, genre, year, `a_estrenar`, `decada` and rating in memory as with text, keep only titles whose `title`, `name`, `original_title` or `original_name` contains `q` (normalized: lowercase, without accents, spaces collapsed) when there is text, and sort and paginate like a text search. The answer MUST add `persona: {id, name, rol, gender, profile_path}` read from TMDB's `person/{id}` (cached 24 h). An id TMDB does not know MUST answer 404 (Not Found) with `person_not_found`. TMDB's `discover` with `with_people` MUST NOT be used (TMDB ignores it for shows).

#### Scenario: Directed by Vince Gilligan

- GIVEN Gilligan's credits list Breaking Bad as `Creator` and «The X-Files» only as an episode `Director`
- WHEN `explore/?persona=66633&rol=director&tipo=tv` is requested
- THEN Breaking Bad is in the results and «The X-Files» is not

#### Scenario: Cheap after the first time

- GIVEN `explore/?persona=525` was requested once
- WHEN `explore/?persona=525&genero=878&page=2` is requested
- THEN no call reaches TMDB

### Requirement: Buscar combina discover y search (C-06)

`GET /api/catalogo/explore/` MUST accept `q` (any text, trimmed; empty means no text; longer than 50 → 400 (Bad Request) `max_length`), `tipo` (`all` by default, `movie`, `tv`), `genero`, `anio`, `nota` (`9+`, `8+`, `7+`, `6+`, `5+`, `m5`), `a_estrenar` (`true`: only what premieres after today, replacing `anio`), `decada` (1900, 1910… up to the current decade: from January 1st of its first year to December 31st of its last, replacing `anio`; anything else → 400 (Bad Request) `invalid_choice`), `persona` and `rol` («Person filter in Buscar») and `orden` (`popular` by default, `fecha-desc`, `fecha-asc`, `nota-desc`, `nota-asc`, `votos-desc`; anything else → 400 (Bad Request) `invalid_choice` with `allowedValues`) and `page` (1–500). It MUST answer `{page, total_pages, total_results, results}` with `media_type` on every item, and `total_pages` capped at 500.

- Without text it MUST use `discover` sorted by popularity, with at least 50 votes, except for a future year or `a_estrenar` without a rating filter (announced titles have no votes); `a_estrenar` sends `primary_release_date.gte` / `first_air_date.gte` with tomorrow's date; shows MUST exclude News and Talk unless a genre is chosen.
- `orden` MUST pick the sort: with one type and no text or person, `discover` MUST receive the matching `sort_by` (`popularity.desc`, `primary_release_date`/`first_air_date` `.desc`/`.asc`, `vote_average.desc`/`.asc`, `vote_count.desc`). Ordering by rating MUST ask for at least 200 votes (not 50), except for a future year or `a_estrenar` without a rating filter. `fecha-desc` without `a_estrenar`, a future year or a `decada` MUST add `hasta = today`. With text or a person the order MUST be applied in memory with the popularity score as tiebreaker: no date last for the date orders, fewer than 200 votes last for the rating orders, and titles premiering after today last for `fecha-desc`. «Todo» without text or person and with an `orden` other than `popular` MUST read pages 1 to 5 of `discover` per type (at most 10 calls), drop repeated titles, sort them together and paginate 40 at a time (at most 200 results, `total_pages` at most 5).
- With text it MUST read up to the first 5 TMDB `search` pages per type (sending the year as `primary_release_year` or `first_air_date_year`), keep the items that pass the filters, and sort all of them — movies and shows together in `all` — by `max(vote_count, popularity × 100)`, descending, keeping TMDB's order on ties; pages hold 20 per type (40 in `all`). TMDB's relevance order puts titles with no votes first, and an upcoming title with high popularity must not sink (decided 14/10/2026).
- Genre, rating, `a_estrenar` and `decada` MUST be filtered on those items (by release date for `a_estrenar` and `decada`, without a date out; rating with at least 50 votes). A TMDB error in any page MUST fail the request, never return a partial count.
- **Relevance cut (13/11/2026)**: with text or `persona`, after the filters and before paginating, it MUST leave out the items with fewer than 5 votes and popularity under 5, unless their `title`, `name`, `original_title` or `original_name`, normalized (lowercase, without accents, spaces collapsed), equals the normalized text. If no item passes, all of them MUST be kept. `total_results` and `total_pages` MUST count only what is kept; there is no way to ask for what was left out. `video`, the synopsis and `adult` MUST NOT be used as signals. It makes no extra TMDB call.
- Without text, `all` MUST alternate movies and shows and add their totals. A genre MUST be mapped to its show id when TMDB uses another one (28 and 12 → 10759, 878 and 14 → 10765, 10752 → 10768); a genre with no counterpart MUST leave that side empty without calling TMDB for it.

`GET /api/catalogo/genres/?tipo=all` MUST return the movie genres followed by the show-only ones with no movie counterpart (10762, 10763, 10764, 10766, 10767).

#### Scenario: Text and genre on «All»

- GIVEN «dune» with genre 878
- WHEN `explore/?q=dune&genero=878` is requested
- THEN movies are filtered by 878 and shows by 10765 within the first 5 pages of each
- AND the results alternate movie and show

#### Scenario: Default grid

- GIVEN no text and no filters
- WHEN `explore/?tipo=tv` is requested
- THEN `discover/tv` is called with `vote_count.gte=50` and `without_genres=10763,10767`

#### Scenario: Irrelevant titles are left out

- GIVEN «chihiro» matches 13 titles and only 3 have 5 votes or popularity 5
- WHEN `explore/?q=chihiro` is requested
- THEN `total_results` is 3
- AND «La arquitectura de El Viaje de Chihiro» (1 vote, popularity 0.2) is not in any page

#### Scenario: The exact title is kept

- GIVEN a film titled «Sato no Chihiro» with 1 vote and popularity 0.1
- WHEN `explore/?q=sato no chihiro` is requested
- THEN it is in the results

#### Scenario: Nothing passes the cut

- GIVEN every match of a text has fewer than 5 votes and popularity under 5 and none is named as the text
- WHEN it is searched
- THEN all matches are returned

### Requirement: Titles without a poster stay out of discovery (21/11/2026)

Discovery lists MUST leave out the titles whose `poster_path` is `null` or empty: `trending/` and `now-playing/` (people in `trending/` with `media_type` `person` are not titles and stay), `discover/`, `explore/` without `q`, and the «Recomendado» row. The rule lives in one place (`tiene_poster` and `con_poster` in `services/explore.py`). It MUST NOT apply to `search/` or to `explore/` with `q` (or with `persona`): a title without a poster is still found by name. It MUST NOT change what is materialized or stored: those titles stay in the database and their title page opens. The «More like» and list suggestions already required a poster (D-5).

The filter MUST NOT refill the page and MUST NOT change `total_pages` or `total_results`: TMDB does not say how many of the rest lack a poster, so a page may have a few items fewer than 20 (17 of 948 titles in the catalog measured on 21/11/2026) and the next page is requested as usual.

#### Scenario: Discovery without text

- GIVEN TMDB returns a title with a poster and another without
- WHEN `explore/?tipo=movie` is requested
- THEN only the one with a poster is in `results`

#### Scenario: Search by name

- GIVEN the same two titles
- WHEN `explore/?q=...` or `search/?query=...` is requested
- THEN both are in `results`

### Requirement: Browser caching and compression (22/10/2026)

Every `200` (OK) response of a public catalog view (`CatalogoBaseView`) MUST carry `Cache-Control: public, max-age=300` and MUST vary on `Accept-Language` (the only input besides the URL). Error responses MUST NOT carry `Cache-Control`. These views MUST compress the body with gzip when the client accepts it; compression stays scoped to them (no global `GZipMiddleware`) because they hold no cookies or CSRF tokens. `recommended/` is per user and is not covered.

#### Scenario: A listing can be reused by the browser

- GIVEN a `200` (OK) from `discover/` requested with `Accept-Language: es` and `Accept-Encoding: gzip`
- THEN the response has `Cache-Control: public, max-age=300`, `Vary` includes `Accept-Language`
- AND the body is gzip-compressed

#### Scenario: An error is not cached

- GIVEN `discover/?tipo=book`
- THEN the response is `400` (Bad Request) without `Cache-Control`
