# Epic Collection Guide

Phase 0 of https://epiccollection.guide: a catalog of Marvel Epic Collection volumes, built with FastAPI and Jinja2 and backed by Postgres.

## The guide (source of truth, read-only)

`/Users/jaredaidenwolf/Obsidian/ai-engineering/curriculum/track-b-project-epic-guides/epic-collection-technical-setup.md`

- **Never edit it.** It lives in the user's Obsidian vault. If it's wrong or out of date, say so and let the user decide.
- It was last checked against live sources on 2026-12-13. Before following its commands, check the current docs for each tool or service (uv, Python, FastAPI, psycopg 3, SQLAlchemy/Alembic, Tailwind v4 standalone CLI, Alpine, Docker/Compose, Railway). Where they disagree, follow the docs and report the change.
- The Wikipedia scraper (§6) depends on the live page's structure. Check it against the page before trusting it.

## Ground rules

- Work **one guide section at a time**: say what you plan to do, make the changes, run the guide's checks or commands, summarise what changed and anything that differed from the guide, then **stop** so the user can review and commit.
- **Don't commit, push or open PRs** unless asked.
- Don't install tools without asking.
- This is a portfolio project the user will explain in interviews. When a choice isn't obvious, give the reason in a sentence.

## Stack decisions (keep these)

- **uv** for Python, the virtual env, dependencies and the lockfile (no venv or pip). Python 3.14.
- **FastAPI**, with pages **rendered on the server with Jinja2**. Alpine.js handles small client-side state (owned/read/want in `localStorage`).
- **PostgreSQL 18 in Docker Compose** locally (`pgvector/pgvector:pg18`, host port **5433**, because Homebrew Postgres already uses 5432), matching Railway Postgres 18 in production. Changed from 17 on 2026-12-24. The volume mounts at `/var/lib/postgresql`, not `.../data`, because the 18+ images changed it.
- Schema conventions: every `Mapped[datetime]` is `timestamptz` (via `Base.type_annotation_map`), constraints are named by `Base.metadata`'s naming convention, and every foreign-key column that doesn't lead a primary key gets `index=True`.
- **SQLAlchemy 2.x** (typed `Mapped[...]`, `select()` style) + **Alembic**; **psycopg 3** (`postgresql+psycopg://`).
- **Tailwind CSS v4 standalone CLI**, no Node or npm. The built CSS is committed.
- **Covers are downloaded and served from `/static/covers/`, never hot-linked.**
- **Marvel only.** DC Finest is deferred (guide §13), along with everything else on that list.
- One production **Dockerfile** (`backend/Dockerfile`) for local release checks and Railway.

## Naming

- The site's address is **`epiccollection.guide`** (chosen 2026-12-25: shorter, and it says what the site is). `epiccollectionguide.com` redirects to it.
- Everything is named `epic-collection-guide`: the GitHub repo (`jaredaidenwolf/epic-collection-guide`, renamed from `epic-collection` on 2026-12-24), the uv project and the Compose project. Where the guide writes `github.com/YOUR_USERNAME/epic-collection-guide` (for example, the scrapers' User-Agent), use `github.com/jaredaidenwolf/epic-collection-guide`.
- The local checkout folder is `~/Projects/epic-collection-guide` (renamed from `epic-collection`). The virtual env stores absolute paths, so after moving or renaming the folder, rebuild it from `backend/` with `rm -rf .venv && uv sync`. Otherwise `uv run pytest`, `uvicorn`, and `alembic` fail with "No such file or directory".

## Layout

- `backend/` is the uv project and the deployable app: `app/` (FastAPI, templates, static), `scripts/` (data pipeline), `alembic/`, `tests/`.
- `data/raw/` holds scraped output (cached HTML is git-ignored), `data/processed/` the cleaned JSON, and `data/covers/original/` the downloaded originals (git-ignored).
- `compose.yaml` sits at the repo root.

## How to run things

Commands only work once the section that adds them is done. Run these from `backend/`:

```bash
uv run uvicorn app.main:app --reload --port 8000   # dev server -> http://localhost:8000 (/docs for Swagger)
uv add <pkg>    /    uv sync                       # deps (updates pyproject.toml + uv.lock)
uv run alembic revision --autogenerate -m "..."    # read the generated file before applying
uv run alembic upgrade head
uv run python -m scripts.scrape_wikipedia          # --refresh to re-fetch the page, --allow-fewer if it really shrank
uv run python -m scripts.clean_volumes
uv run python -m scripts.fetch_covers [N]          # N = try N volumes, doesn't write JSON; --rebuild remakes every WebP
uv run python -m scripts.seed_db
./tailwindcss -i styles/input.css -o app/static/css/styles.css --watch   # --minify before committing
uv run pytest
uv run ruff check .
```

Run these from the repo root (start OrbStack first with `orbctl start`):

```bash
docker compose up -d --wait                        # database only
docker compose exec db psql -U epic epic_collection
docker compose down -v                             # wipe the database
docker compose --profile app up --build -d --wait  # app image + db (release check)
```

Production is on Railway (project `epic-collection-guide`, services `web` and `Postgres`). **Every push to `main` deploys.** To seed it, open a tunnel in one terminal (it prints the password), then seed from `backend/` in another:

```bash
railway connect Postgres --tunnel-only --port 6543
railway run -s Postgres sh -c 'DATABASE_URL="postgresql://$PGUSER:$PGPASSWORD@localhost:6543/$PGDATABASE" uv run python -m scripts.seed_db'
railway logs --service web                         # app log; add --build for the build log
```

## Progress and deviations from the guide

Record each section's differences from the guide here, since the guide itself can't be edited.

- **§1 Repository setup.** Done. The repo already existed, so the creation step was skipped. `.gitignore` is GitHub's current Python template plus the guide's lines and `.DS_Store`. Only `data/raw/`, `data/processed/` and `docs/` were created now, each with a `.gitkeep`. Each `backend/` file is created by the section that introduces it. The GitHub repo was renamed to `epic-collection-guide` to match.
- **§2 Python environment.** Done. Commands as in the guide, run with uv 0.14.0. The result is Python 3.14.11 and FastAPI 0.168.4, SQLAlchemy 2.1.10, Alembic 1.20.1, psycopg 3.3.11 (binary), pydantic-settings 2.16.4, Pillow 13.0.0, pytest 9.2, ruff 0.17. Differences from the guide:
  - `--vcs none` is redundant: uv's docs say `--bare` already skips git initialisation. It was kept anyway.
  - The guide says skipping `fastapi[standard]` avoids OpenTelemetry. Plain `fastapi` 0.168 now depends on `opentelemetry-api` itself (just the API package, no exporters), so it's installed regardless.
  - Python 3.15 is out, but the project stays on 3.14 by decision.
- **§3 Environment variables and settings.** Done, as in the guide. `app/__init__.py` was added so `app.config` imports. pydantic-settings' docs confirm that environment variables override `.env`. Catch: `.env` files are strict, so a key in `.env` with no matching `Settings` field fails at startup (`extra_forbidden`). When a later phase adds a key such as `OPENAI_API_KEY`, add the field to `Settings` in the same change.
- **§4 Database setup.** Done. Locally it runs PostgreSQL 18.7, with pgvector 1.0.0 available but not enabled. Migration `714de75f070f` (initial schema) is applied. Differences from the guide:
  - **Postgres 18, not 17.** Railway's standard Postgres now deploys 18 and includes pgvector (`postgres-ssl:18`, per Railway's docs on 2026-12-24), so local matches it. The guide's warning that pgvector works locally but fails on deploy no longer applies. Per the official image docs, Postgres 18+ keeps its data in `/var/lib/postgresql/18/docker`, so the volume mounts at `/var/lib/postgresql`. Persistence across container recreation was tested.
  - **Schema hardening, beyond the guide:** `created_at` and `updated_at` are `timestamptz`, via `type_annotation_map` on `Base`; `Base.metadata` uses SQLAlchemy's documented naming convention (`pk_`, `fk_`, `uq_`, `ix_`, `ck_`); foreign-key columns are indexed (`volume_creators.volume_id` leads the composite primary key, so it's covered already).
  - **SQLAlchemy 2.1 defaults `postgresql://` to psycopg 3.** The rewrite in `config.py` is kept, since the docs prefer naming the driver explicitly, and its comment was corrected.
  - **Forward references in the models are unquoted** (`Mapped[list[SeriesLine]]`). Ruff 0.17 flags the quotes (UP037), because Python 3.14 evaluates annotations lazily. Tested: SQLAlchemy 2.1 resolves them fine.
  - **Alembic runs ruff on new revisions.** A `post_write_hooks` entry in `alembic.ini` runs `ruff check --fix`, because ruff 0.17's default rules (import order, `X | Y` unions) fail on Alembic's template. `pyproject.toml` marks `alembic` as third-party for ruff's isort, since the local `alembic/` folder confuses it.
- **§5 FastAPI application.** Done. `main.py` follows the guide. Differences from the guide:
  - **Router stubs and `static/` were created early.** `app/routers/api.py` and `pages.py` hold empty routers, and `app/static/` has a `.gitkeep`, so the app starts before §7 and §9 fill them in.
  - **Search escapes `%` and `_`.** `list_volumes` uses `icontains(q, autoescape=True)` instead of `ilike(f"%{q}%")`, so a search for "100%" or "X_Men" treats those characters as text rather than wildcards.
  - **`get_volume` loads more up front:** each credit's creator and the series' line, which the §7.4 detail page shows. Tested: 7 queries to load a volume and none while the page reads it.
- **§6 Data ingestion.** Done, merged in PR #1. The live page was checked on 2026-12-24: the same `h2` ids, 102 tables, the three column layouts, about 670 rowspans. Result: 704 rows, 96 series, 595 volumes after cleaning (597 before cancelled ones are dropped); the guide had 690 rows and 583 volumes because the page has grown. Scraper changes:
  - **Colour captions are worded per line:** Epic "Spine lettering", Modern Era "Title lettering", Ultimate "Spine color". All three are read into `spine_lettering`. The guide read only the first, losing 28 tables' colours.
  - **Tables with `ISBN` + `Subtitle` but no `#` are kept** (Star Wars: Kanan, a single unnumbered book). The guide dropped it. Its slug uses the subtitle.
  - **Rows with a missing or extra cell are flagged, and the cleaner refuses them until checked.** Iron Man (Modern Era) #7 and Venom (Modern Era) #3 are missing a cell in the page's own HTML, so the release month "Jul 2027" lands under Pages (writers and artists are blank on the page itself). The scraper marks such rows `cells_off` (-1 or +1), and `clean()` raises unless `hand_fixes.json` has the same `_cells_off` for that volume. Any other fix for the volume doesn't count.
  - **A scrape that lost rows is refused before writing:** every line needs rows, and none may lose more than 10% since the last scrape (`--allow-fewer` overrides that part). Otherwise a renamed heading would look like a smaller page, and later steps would delete covers and creators to match. The cleaner, cover script and seed also refuse empty input.
  - **Odd tables warn instead of crashing or losing data:** a colour caption without a colon leaves the colour empty, and repeated column names get a suffix (`ISBN (2)`), which the cleaner reads as another printing.
  - Extra tests: rowspan expansion, footnote removal, caption wordings, unnumbered tables, printing order.

  Cleaning changes:
  - **Hand fixes live in `data/hand_fixes.json`**, not in `volumes_clean.json` (the guide's suggestion), because every run overwrites the output. Shape: `{slug: {field: {"from": source value, "to": value}, "_note": why}}`. `clean()` applies them last and raises on an unknown slug or field, or when the source no longer matches `from`, so a fix can't be silently dropped or hide a later correction on Wikipedia. Current fixes: the missing commas in `daredevil-epic-14` and `x-men-epic-5` artists, and the misspelt "Dennis O’Neill" (`punisher-epic-1`) and "Jim Mccann" (`black-widow-modern-era-2`) writers.
  - **Keys and ISBNs are checked:** a row with no `#` or subtitle raises, and so do two rows that share a slug but differ in subtitle or issues (e.g. both `#` = "TBA"), rather than merging two books. `ISBN_RE` matches exactly 13 digits, so "978-1302900001 2nd printing" no longer runs on into the next number.
  - **Cancelled printings are skipped** (`Released == "Cancelled"`), and a volume with no other rows disappears: Conan: King Conan Chronicles #2 and Master of Kung Fu #3. The script prints what it dropped.
  - **Creator cells also split on "with"** ("Roy Thomas with Archie Goodwin", six cells). `split_names` lives in `scripts/names.py` for §6.5's seed script to import, instead of inside `seed_db.py` as in the guide. Tested against names like "Jose Kleber de Moura Jr." and "Roberto De La Torre".
  - **The 14 announced volumes without an ISBN are kept**, but their month-only dates ("Sep 2027") have nowhere to go: release dates live on printings, and these have none. §7's "upcoming" filter shows them as "Announced", without a date. A volume-level `expected_release` field could add one later.
  - Not fixed: `miles-morales-spider-man-modern-era-5` credits an artist only as "Ramón" (as on the page). It will seed as a one-word creator.

  Covers (§6.4), run 2026-12-24: 576 of 595 volumes have a cover. 431 originals are hi-res (700 px tall) and 145 standard; 138 small originals use one file for card and detail. That's 1,014 WebP files, 57 MB in `app/static/covers/` (the guide estimated 55–60 MB), plus 65 MB of git-ignored originals. Script as in the guide, except:
  - **Checked live first:** both PRH URLs answer 200 with no redirects, both placeholder hashes still match, and PRH's image hosts have no `robots.txt`.
  - **A failed request never changes the JSON or deletes covers.** The run carries on past it (originals stay cached), then exits with an error so you re-run. Only a 404 or a known placeholder counts as "no cover"; a timeout, 5xx, HTML page or cut-off image is a failure. A hi-res failure doesn't fall back to the standard size, which would cache the small file for good.
  - **Existing WebP files are reused before anything is downloaded**, so a fresh clone (no originals) only asks PRH about volumes without a cover. After changing `SIZES` or the quality, run with `--rebuild`.
  - **Downloads are checked before they're cached:** Pillow must decode the whole image (`load()`). `verify()` isn't enough, because it accepts a JPEG cut off partway through. An unreadable cached original is deleted and downloaded again on the next run. All 576 cached originals were re-checked this way on 2026-12-24, and the 145 standard-size ones have no larger version at the hi-res URL.
  - **WebP files are named by ISBN** (`{isbn}-card.webp`), not slug, so when a volume's newest printing gets a cover later, the volume switches to it instead of keeping a stale file. A full run deletes files no volume uses.
  - **Missing:** the 14 volumes without an ISBN, plus 5 out-of-print 2016–2020 books where PRH only has a placeholder (`conan-conan-chronicles-epic-3`, `-5`, `defenders-epic-6`, `thor-epic-2`, `thor-epic-12`).
  - **Order matters:** `fetch_covers` adds a `cover` key to `volumes_clean.json`, and `clean_volumes` rewrites that file without it. After re-cleaning, re-run `fetch_covers` before seeding. That's quick, because originals and WebP files are reused, but each volume without a cover costs up to two PRH requests again.

  Seeding (§6.5): two runs in a row, and a run into empty tables, each leave 3 lines, 96 series, 595 volumes, 688 editions, 719 creators and 2,657 credits (the guide had 583 volumes and 758 creators). It runs in one transaction, so a failure writes nothing. Differences from the guide:
  - **`split_names` comes from `scripts/names.py`** (with the "with" split), and the line and series slugs reuse `clean_volumes.slugify`, instead of the guide's own copies.
  - **Creator slugs fold accents** (`creator_slug` in `names.py`), so "George Pérez" and "George Perez" are one person; the guide's slug would make `george-p-rez`. Only accent marks are stripped: dropping every non-ASCII character also dropped the curly apostrophe and split "Dennis O’Neil" from "Dennis O'Neil" (caught while testing).
  - **Each creator gets one display name, whatever the seeding order.** An accented spelling wins first, because accents get dropped in typing far more often than added: "George Pérez" (1 cell) beats "George Perez" (13). Otherwise the most common spelling wins ("John Romita Jr." 24 cells, "John Romita Jr" 3), with ties going to the first seen. A rule handles accents because the alternative was overriding 13 whole cells.
  - **Different names for one person are merged by `ALIASES` in `names.py`** (30 entries: "Gill Kane" → "Gil Kane", "Walter Simonson" → "Walt Simonson"). An alias, not a hand fix, because it covers every cell and doesn't restate the whole list of names. Each pair was checked first. Three are left alone because nothing settled them: "Tom Smith" (`x-factor-epic-4`), "John Romita" without Sr. or Jr. (`spider-girl-modern-era-7`) and "Haim Kano" (`amazing-spider-man-modern-era-16`).
  - **Creators are synced as a set before volumes:** slugs no longer in the JSON are deleted with their credits, then names are updated and new creators added. Doing it per volume, as the guide does, failed on the unique `name` once a slug changed.
  - **Re-runs also follow moves and removals:** series names, groups and lines, a volume's `series_id` and an edition's `volume_id` are updated, and editions no longer in a volume's JSON are deleted. Volumes no longer in the JSON, and series or lines left empty, are only reported, not deleted, because later phases add hand-entered data to volumes (synopses, affiliate links).
  - **The seed refuses an empty JSON, or one where no volume has a cover** (such as `clean_volumes` output), instead of setting every cover to NULL.
- **§7 Frontend.** Done, merged in PR #2. Built with Tailwind CLI v4.3.5 (SHA-256 checked against the GitHub release) and Alpine 3.17.6. The docs still agree with the guide on `TemplateResponse(request, name, context)` and the CLI flags. Checked on 2026-12-24 against the seeded data: the 13 grid pages list all 595 volumes once, every detail page and cover loads, and 19 volumes show the fallback cover. Differences from the guide:
  - **`static/js/app.js` was written now, not in §8**, because §7.4 asks for the toggles and every card calls `volumeStatus()`. Beyond §8's version, it survives blocked or corrupt `localStorage` and re-reads the status on `pageshow` and `storage`, so going back to the grid shows what was changed on the detail page.
  - **Sort orders end in `Volume.id`, with the line name before the number.** 11 series names exist in two lines, so the guide's order had ties, and tied rows can move between queries: paging could repeat or skip a volume. "Title" now sorts across all series (untitled volumes last) instead of within each one.
  - **Templates use `path_for`, not `url_for`** (`app/templating.py`): the same links without scheme and host. `url_for` can build `http://` links behind Railway's HTTPS proxy, and browsers block those stylesheets and scripts.
  - **Extra filters:** decade (any overlap, from the first and last year in the `years_covered` text) and upcoming, which also includes the 14 announced volumes with no printings (48 in total: 34 dated, 14 announced). `count_volumes` shares the filters with `list_volumes`, for "Page 2 of 13".
  - **Blank or senseless query values fall back to the default** (`?page=abc`, `?decade=1995`) instead of showing FastAPI's JSON 422. Forms submit their untouched fields as `""`, so blanks are normal. A decade must be one from the menu, and a page number past the end shows the last page.
  - **Unknown URLs get an HTML 404**; `/api/` and `/static/` keep the JSON one.
  - **`input.css` uses `@import "tailwindcss" source("../app/templates")`** instead of a separate `@source`. `@source` only adds a path; Tailwind would still scan the whole `backend/` folder, so words in Python files could end up as CSS.
  - **Alpine is pinned with an integrity hash.** Its docs recommend a fixed version in production. To upgrade, change the version and the hash together.
  - **Buying links show only when `amazon_url` or `bookshop_url` is set**, with an affiliate notice and `rel="sponsored"`. All are empty now, so the page says "Buying links coming soon". Before adding Amazon links, check the wording its Associates programme requires.
  - **Phones show each card as a row** (small cover on the left) rather than one full-width cover per volume. The footer credits Wikipedia (CC BY-SA 4.0) and says the site is unofficial.
  - **`tests/test_pages.py` needs the Compose database running.** It uses a throwaway schema in a transaction that is rolled back, so the seeded data isn't touched. Real Postgres, because the decade filter uses its regex `substring`.
  - **`httpx2` replaces `httpx`** in the scraper, the cover script and the tests (the guide uses `httpx`). It is Pydantic's maintained continuation of HTTPX with the same API for what we use, and Starlette's `TestClient` now asks for it and deprecates `httpx`. It checks HTTPS certificates against the operating system's trust store (`truststore`) instead of `certifi`, so a slim Docker image that runs the scripts needs `ca-certificates`. Checked live on 2026-12-24 against Wikipedia and PRH.
- **§8 Personal tracking.** Done, merged in PR #3. Most of it was written in §7, with the guide's `vol_{slug}` key and `{owned, read, want}` shape. There are no automated tests for `app.js` (no Node in the project), so it was checked in a browser on 2026-12-24: keyboard use, two open tabs in both directions, corrupt stored values, and blocked storage (a sandboxed iframe, where `localStorage` throws `SecurityError`). User accounts and a `user_volumes` table stay out of Phase 0, as the guide says. Differences from the guide, beyond those listed under §7:
  - **A toggle that couldn't be saved stays on screen until the page closes.** The re-read on `pageshow` and `storage` used to switch it back off. `volumeStatus()` now skips the re-read while its last save has failed.
  - **The buttons' screen-reader label includes the line and volume number** ("Your status for Aliens, Epic Collection Vol. 1: The Original Years"). Without them, 10 volumes shared 2 labels, because some series use one subtitle for every volume. All 595 labels are now different.
- **§9 JSON API.** Done, merged in PR #4. The guide's four GET endpoints; `POST /volumes/{slug}/status` waits for user accounts. The FastAPI and Pydantic docs were checked on 2026-12-24, and parameters use the `Annotated` style FastAPI recommends. Run against the seeded data on 2026-12-24, the guide's code returned a 500 for a null character in `q` or a slug, a negative `limit` or `offset`, and an `offset` too big for Postgres. Differences from the guide:
  - **Bad values get a 422**: those above, an unknown `sort`, and a search of fewer than 2 or more than 100 characters once trimmed. The HTML pages fall back to defaults instead, because a person mistyped a URL; a program should be told about its mistake.
  - **An unknown series is a 404**, not an empty list.
  - **Search takes `limit` and `offset`** (default 50, as in the guide). It was cut off at 50 with no way to get the rest, and "spider" matches 101 volumes.
  - **A series includes its `line`, and a volume its `series`.** 11 series names exist in two lines, and a search result didn't say which series it came from. `/series` is ordered by name, then line.
  - **`/volumes/{slug}` also returns** `cover_detail`, `issues_collected`, `synopsis`, `editions` and `credits`, so the data can be checked in Swagger. `get_volume` loaded the editions and credits already. Lists and search keep the guide's shorter shape. Credits are sorted by role, then name, because the database keeps no order for them.
  - **Cover fields are paths under `/static/`**, as stored; the schema says so.
  - **The database fixtures moved to `tests/conftest.py`**, shared by `test_pages.py` and `test_api.py`.
- **§10 Containerize and deploy.** Done; live at https://epiccollection.guide since 2026-12-25. **§10.1, the image,** was merged in PR #5. Release check run on 2026-12-25 through the Compose `app` profile: pages, API, all 1,014 cover files, `alembic current` in the image, uid 1000 with no write access to `/app`. Migrating and seeding an empty database, a different `$PORT` and an x86 build were tried too. Docker reports the image as 560 MB, including 161 MB of compressed layers (the guide had about 490 MB). Differences from the guide:
  - **uv is pinned to `0.14.0`**, the version used locally, instead of `0.13`. Update the pin when the local uv is upgraded.
  - **`CMD` uses `exec uvicorn`.** With the guide's version, `sh` stayed PID 1 and ignored the stop signal, so `docker stop` took 10 seconds and killed the app (exit 137). Now it finishes open requests and exits 0 in under a second.
  - **The `app` service in `compose.yaml` has a health check** on `/health`, in Python because the slim image has no `curl`. Without it, `--wait` returned as soon as the container started: with a startup slowed by 4 seconds, the next request failed.
  - **`.dockerignore` also skips** `.env.example`, `.DS_Store` and the Docker files themselves.
  - `python:3.14-slim` already contains `ca-certificates`, so `httpx2` needs nothing extra. `data/` is outside the build context, so the data scripts, including the seed, can't run from the image as it is.

  **§10.2, Railway** (Hobby plan), PR #6. Checked live on 2026-12-25: the 13 grid pages list all 595 volumes once, and every detail page and all 576 covers they show load. Settings live in Railway, not in the repo: `web` has root directory `backend`, the Dockerfile builder, pre-deploy command `alembic upgrade head`, health check `/health` (120 s) and 10 s of draining; its variables are `DATABASE_URL=${{Postgres.DATABASE_URL}}`, `APP_ENV=production` and `FORWARDED_ALLOW_IPS=*`. Railway created Postgres 18, as expected. Differences from the guide:
  - **Railway settings, not `railway.toml`:** Railway stops reading that file on 2027-01-01, and its replacement needs npm or a beta Python version.
  - **The repo was connected last**, because connecting it starts a deploy and the app can't start without `DATABASE_URL`.
  - **Draining is 10 seconds.** Railway's default is 0, which would kill the old version without letting it finish open requests.
  - **`FORWARDED_ALLOW_IPS=*`** makes uvicorn trust the proxy's `X-Forwarded-Proto`. Without it, trailing-slash redirects pointed at `http://`. It's safe while the app is public only through Railway's proxy.
  - **Seeded through an SSH tunnel**, so the database never needed a public address (the guide uses the public URL). It took 7m 45s against 2 seconds locally, because the script makes thousands of small queries over the network.
  - **Custom domain, not in the guide.** DNS is at Namecheap: `epiccollection.guide` has an ALIAS at `@` and a `_railway-verify` TXT record. Its `www` and all of `epiccollectionguide.com` use Namecheap's 301 redirects, which keep the path but don't answer `https://`, so `https://epiccollectionguide.com` doesn't load.
  - **`railway environment edit` ignores `--service-config` outside a terminal** ("No changes to apply"). Pipe the settings to it as JSON instead.
