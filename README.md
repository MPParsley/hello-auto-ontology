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
   (`main` only; other branches and PRs only build).

## Three tabs

The page has one tab per way of building the semantic layer, on the same database. Each is a job in
a build matrix; the site job combines them.

| Tab | What builds the semantic layer | Needs |
| --- | --- | --- |
| **Hand-authored** | Terms, attributes, relationships and metrics written in `build_ontology.py` through Auto Ontology's DAL (the approach upstream's own CI fixture takes) | nothing |
| **Ollama · open model** | Auto Ontology's own semantic compilation, with open models served by [Ollama](https://ollama.com) on the runner's CPU: `qwen2.5:3b` (chat) and `nomic-embed-text` (embeddings) | nothing |
| **NVIDIA API** | The same compilation with Auto Ontology's default NVIDIA-hosted Nemotron models | repository secret `NVIDIA_API_KEY` (an `nvapi-...` key from [build.nvidia.com](https://build.nvidia.com)) |

The LLM tabs are best effort: when one is not configured or fails, it shows a note and the rest
is still published. Change the open models with `OLLAMA_CHAT_MODEL` / `OLLAMA_EMBED_MODEL` at the
top of the workflow.

SQLite keeps no query log, so the demo hands Auto Ontology the analyst queries in
[`demo/query_history.sql`](demo/query_history.sql) as the connector's query history. Compilation mines
that history for SQL attributes (metrics) such as revenue and average order value. Each run also writes a
digest of every tab (terms, descriptions, synonyms, metrics) to the GitHub Actions job summary.

### Agent tab

The Ollama and NVIDIA jobs then ask Auto Ontology's question-answering agent (the ReAct loop behind
Chat and the MCP `ask_question` tool: `retrieve` → `run_sql` → `submit`) the questions in
[`demo/questions.json`](demo/questions.json), against the ontology that job just compiled. The
**Agent** tab shows each model's answer, SQL, result rows and steps next to the expected answer. The
last question (advertising spend) has no answer in this data; a trustworthy agent says so.

How Ollama is wired in, using only Auto Ontology's own configuration:

- `DEFAULT_MODELS_ENDPOINT=http://localhost:11434/v1` points every model role at Ollama's
  OpenAI-compatible API.
- The chat model is re-tagged as `openai/qwen2.5:3b`: the `openai/` prefix makes Auto Ontology use
  its OpenAI client, whose JSON-schema structured output Ollama supports.
- Auto Ontology's vector store is `vector(2048)` (NVIDIA's embedding width); `--pad-embeddings 2048`
  zero-pads the 768-dimensional open-model embeddings, which leaves cosine similarity unchanged.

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
uv run --project auto-ontology --no-sync python demo/build_ontology.py --out build/deterministic
# optional, needs DEFAULT_MODELS_API_KEY=nvapi-...:
# uv run --project auto-ontology --no-sync python demo/build_ontology.py --mode compile --out build/compile
python3 demo/render_site.py --build build --site site
```

Open `site/index.html`.

Auto Ontology is Apache-2.0 licensed by NVIDIA Corporation. This demo is not affiliated with NVIDIA.
