# Epic Collection Guide

A searchable catalog of Marvel's Epic Collection paperbacks, live at **[epiccollection.guide](https://epiccollection.guide)**.

Epic Collections reprint long runs of Marvel comics in numbered volumes, but the volumes come out of order, go out of print, and get reprinted under new ISBNs. This site puts them in one place: 595 volumes in 96 series, across the Epic, Modern Era, and Ultimate lines (as of December 2026).

- **Browse and search** by title, series, or collected issue, and filter by line, series, decade, or upcoming release.
- **See each volume's details:** collected issues, years covered, page count, writers and artists, and every printing with its ISBN and release date.
- **Track your collection** by marking volumes as owned, read, or wanted. This is saved in your browser, with no account needed.
- **Use the data** through a read-only [JSON API](#api).

## Built with

| Part | Choice |
| --- | --- |
| Web app | Python 3.14, FastAPI, pages rendered on the server with Jinja2 |
| Database | PostgreSQL 18, SQLAlchemy 2, Alembic, psycopg 3 |
| Front end | Tailwind CSS v4 (standalone CLI) and Alpine.js, with no Node or npm |
| Tooling | uv, pytest, Ruff |
| Hosting | Docker on Railway |

## Run it locally

You need [uv](https://docs.astral.sh/uv/) and Docker with Compose. The cleaned data and cover images are in the repo, so there's nothing to scrape.

```bash
git clone https://github.com/jaredaidenwolf/epic-collection-guide.git
cd epic-collection-guide
docker compose up -d --wait             # Postgres on port 5433

cd backend
cp .env.example .env
uv sync
uv run alembic upgrade head             # create the tables
uv run python -m scripts.seed_db        # load the catalog
uv run uvicorn app.main:app --reload    # http://localhost:8000
```

Run the checks from `backend/`. The tests need the database running, but they leave its data alone.

```bash
uv run pytest
uv run ruff check .
```

To try the production image instead, run this from the repo root, with port 8000 free. It uses the same database, so migrate and seed it first.

```bash
docker compose --profile app up --build -d --wait
```

<details>
<summary>Changing the styles</summary>

The built CSS is committed, so you only need Tailwind if you change the templates' classes. Download the [standalone CLI](https://github.com/tailwindlabs/tailwindcss/releases) (v4.3.5 is the version used here) to `backend/tailwindcss`, make it executable, then run this from `backend/`:

```bash
./tailwindcss -i styles/input.css -o app/static/css/styles.css --minify
```

</details>

## How the data gets in

The catalog comes from Wikipedia's [Marvel Epic Collection](https://en.wikipedia.org/wiki/Marvel_Epic_Collection) page, in four steps. Each is a script in `backend/scripts/`:

1. **`scrape_wikipedia`** reads the page's 102 tables into raw JSON. It refuses to save a result that has lost more than 10% of a line's rows, since that usually means the page's layout changed.
2. **`clean_volumes`** groups printings into volumes and applies the corrections in [`data/hand_fixes.json`](data/hand_fixes.json). Each text correction records the value it replaces, so the script stops if Wikipedia's text changes.
3. **`fetch_covers`** downloads covers from Penguin Random House and makes two WebP sizes, which the site serves itself.
4. **`seed_db`** loads everything into Postgres in one transaction. It's safe to run again, and it merges different spellings of a creator's name.

To refresh the data, run these from `backend/`, in this order:

```bash
uv run python -m scripts.scrape_wikipedia --refresh
uv run python -m scripts.clean_volumes
uv run python -m scripts.fetch_covers
uv run python -m scripts.seed_db
```

## API

All endpoints are `GET` and return JSON. The [interactive docs](https://epiccollection.guide/docs) list every parameter and field.

| Endpoint | Returns |
| --- | --- |
| `/api/v1/series` | Every series, with its line |
| `/api/v1/series/{slug}/volumes` | The volumes in a series |
| `/api/v1/volumes/search?q=` | Volumes matching a title, series, or collected issue |
| `/api/v1/volumes/{slug}` | One volume, with its printings and credits |

```bash
curl "https://epiccollection.guide/api/v1/volumes/search?q=spider&limit=5"
```

## Project layout

```text
backend/
  app/          FastAPI app: routes, models, templates, static files
  scripts/      data pipeline
  alembic/      database migrations
  tests/
data/           scraped and cleaned JSON, plus hand-made corrections
compose.yaml    local Postgres, and the production image for testing
```

[`CLAUDE.md`](CLAUDE.md) holds the detailed build notes, including the reasons behind most decisions. It also gives context to Claude Code, which I used to help build this project.

## Credits and rights

This is an unofficial fan project, not affiliated with or endorsed by Marvel.

- **Code** is available under the [MIT License](LICENSE), which doesn't cover the catalog data or cover images.
- **Catalog data** is adapted from [Wikipedia](https://en.wikipedia.org/wiki/Marvel_Epic_Collection) and available under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
- **Cover images** belong to their copyright holders and are shown only to identify the books.
