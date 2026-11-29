# Hello Auto Ontology

A hello world demo of [NVIDIA Auto Ontology](https://github.com/NVIDIA/auto-ontology),
built by GitHub Actions and published on GitHub Pages.

## What it does

On every push the workflow [`.github/workflows/pages.yml`](.github/workflows/pages.yml):

1. starts **Postgres + pgvector** as a service container (Auto Ontology's store);
2. checks out `NVIDIA/auto-ontology` at a pinned commit, installs it with `uv` and runs its Alembic migrations;
3. creates the tiny **Hello Shop** SQLite database from [`demo/hello_shop.sql`](demo/hello_shop.sql)
   (customers, products, orders, order lines);
4. runs [`demo/build_ontology.py`](demo/build_ontology.py), which uses the real `auto_ontology` library to
   - ingest the catalog (tables, columns, keys) through Auto Ontology's SQLite connector,
   - write a semantic layer: 4 **terms** with synonyms and certification, 11 **column attributes**,
     3 **semantic foreign keys** and 4 **SQL attributes** (metrics),
   - ask Auto Ontology for **join paths** between terms (`find_join_path`),
   - export the model as native YAML and as **Apache Ossie** (semantic model, ontology and mapping);
5. renders a static page with [`demo/render_site.py`](demo/render_site.py) and deploys it to **GitHub Pages**
   (default branch only; other branches and PRs only build).

## Two modes

| Mode | What builds the semantic layer | Needs |
| --- | --- | --- |
| `deterministic` (default) | Hand-authored terms written through Auto Ontology's DAL, the same approach upstream's CI fixture uses | nothing |
| `compile` | Auto Ontology's LLM-driven semantic compilation | repository secret `NVIDIA_API_KEY` (an `nvapi-...` key from [build.nvidia.com](https://build.nvidia.com)) |

Run `compile` via **Actions → Build ontology and deploy to Pages → Run workflow**.

The question-answering agent, web UI and MCP server need a model endpoint and a running server, so they are
not part of this static demo; see the upstream [Quickstart](https://github.com/NVIDIA/auto-ontology#quickstart).

## One-time setup

**Settings → Pages → Build and deployment → Source: GitHub Actions.**

## Run locally

Needs Postgres with pgvector and `uv`.

```bash
git clone https://github.com/NVIDIA/auto-ontology.git
(cd auto-ontology && uv sync --locked)
export POSTGRES_HOST=localhost POSTGRES_PORT=5432 POSTGRES_USER=auto_ontology \
       POSTGRES_PASSWORD=auto_ontology POSTGRES_DATABASE=auto_ontology
(cd auto-ontology && uv run --no-sync alembic upgrade head)
uv run --project auto-ontology --no-sync python demo/build_ontology.py --out build
python3 demo/render_site.py --build build --site site
```

Open `site/index.html`.

Auto Ontology is Apache-2.0 licensed by NVIDIA Corporation. This demo is not affiliated with NVIDIA.
