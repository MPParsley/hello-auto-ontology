"""Hello World for NVIDIA Auto Ontology.

Builds an ontology for the tiny ``hello_shop`` SQLite database with the real
``auto_ontology`` library (catalog ingest, DAL writes, Apache Ossie export) and
writes everything the static site needs to ``--out``.

Two modes:

* ``deterministic`` (default): the catalog is ingested by Auto Ontology, the
  semantic layer (terms, column attributes, semantic FKs, SQL attributes) is
  authored here through the same DAL write paths that compilation uses. Needs
  no model endpoint or API key -- the same approach upstream's own CI fixture
  (``dev_tools/fixtures/seed_graph_fixture.py``) takes.
* ``compile``: runs Auto Ontology's LLM-driven semantic compilation instead.
  Needs ``DEFAULT_MODELS_API_KEY`` (an ``nvapi-...`` key from build.nvidia.com).

Run it inside the upstream project's environment, e.g.::

    uv run --project auto-ontology --no-sync python demo/build_ontology.py --out build
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger("hello_auto_ontology")

HERE = Path(__file__).resolve().parent
DATABASE = "hello_shop"
SCHEMA = "main"

# ---------------------------------------------------------------------------
# The hand-authored semantic layer (deterministic mode)
# ---------------------------------------------------------------------------

# (term, description, owning table, synonyms)
TERMS = (
    ("Customer", "A person who buys from the Hello Shop.", "customers",
     ["client", "buyer", "shopper"]),
    ("Product", "An item the shop sells.", "products",
     ["item", "article", "SKU"]),
    ("Order", "A purchase placed by a customer on a given day.", "orders",
     ["purchase", "sale"]),
    ("Order Line", "One product and quantity within an order.", "order_lines",
     ["line item", "basket line"]),
)

# (term, table, column, attribute name, datatype, description)
COLUMN_ATTRIBUTES = (
    ("Customer", "customers", "customer_id", "customer id", "INTEGER",
     "Primary key of a customer."),
    ("Customer", "customers", "full_name", "customer name", "TEXT",
     "The customer's full name."),
    ("Customer", "customers", "country", "customer country", "TEXT",
     "Country the customer lives in."),
    ("Product", "products", "product_id", "product id", "INTEGER",
     "Primary key of a product."),
    ("Product", "products", "name", "product name", "TEXT",
     "Display name of the product."),
    ("Product", "products", "category", "product category", "TEXT",
     "Merchandise, Books or Accessories."),
    ("Order", "orders", "order_id", "order id", "INTEGER",
     "Primary key of an order."),
    ("Order", "orders", "order_date", "order date", "DATE",
     "Day the order was placed."),
    ("Order", "orders", "status", "order status", "TEXT",
     "shipped, pending or cancelled."),
    ("Order Line", "order_lines", "quantity", "quantity", "INTEGER",
     "Number of units of the product."),
    ("Order Line", "order_lines", "unit_price", "line unit price", "NUMERIC",
     "Price per unit at the moment of ordering."),
)

# FK column -> the attribute it semantically references.
SEMANTIC_FKS = (
    (("orders", "customer_id"), ("Customer", "customer id")),
    (("order_lines", "order_id"), ("Order", "order id")),
    (("order_lines", "product_id"), ("Product", "product id")),
)

# (name, description, SQL, term, source)
SQL_ATTRIBUTES = (
    ("revenue",
     "Revenue = quantity x unit price over the lines of shipped orders.",
     "SELECT sum(ol.quantity * ol.unit_price) AS revenue FROM order_lines ol "
     "JOIN orders o ON o.order_id = ol.order_id WHERE o.status = 'shipped'",
     "Order Line", "manual"),
    ("revenue per country",
     "Revenue of shipped orders grouped by customer country.",
     "SELECT c.country, sum(ol.quantity * ol.unit_price) AS revenue "
     "FROM order_lines ol JOIN orders o ON o.order_id = ol.order_id "
     "JOIN customers c ON c.customer_id = o.customer_id "
     "WHERE o.status = 'shipped' GROUP BY c.country ORDER BY revenue DESC",
     "Customer", "manual"),
    ("best selling products",
     "Units sold per product on shipped orders.",
     "SELECT p.name, sum(ol.quantity) AS units FROM order_lines ol "
     "JOIN orders o ON o.order_id = ol.order_id "
     "JOIN products p ON p.product_id = ol.product_id "
     "WHERE o.status = 'shipped' GROUP BY p.name ORDER BY units DESC",
     "Product", "manual"),
    ("order count",
     "Number of orders, by status.",
     "SELECT status, count(order_id) AS orders FROM orders GROUP BY status "
     "ORDER BY orders DESC",
     "Order", "manual"),
)

# Certification is how experts mark reviewed elements.
CERTIFIED = {"Customer": dict(name_certified=True, description_certified=True),
             "Order": dict(name_certified=True)}


# ---------------------------------------------------------------------------
# Steps
# ---------------------------------------------------------------------------


def build_sqlite(path: Path) -> None:
    path.unlink(missing_ok=True)
    with sqlite3.connect(path) as conn:
        conn.executescript((HERE / "hello_shop.sql").read_text())
    logger.info("built %s", path)


def stub_embeddings() -> None:
    """No embedding endpoint in deterministic mode: make embed calls no-ops."""
    from auto_ontology.server.sql_attributes import service as sa_service

    sa_service._embed_sql_attribute = lambda *a, **k: None
    sa_service._reembed_sql_attribute = lambda *a, **k: None


def query_history() -> "pd.DataFrame":
    """The analyst queries in query_history.sql, shaped like a connector's log."""
    import pandas as pd

    text = "\n".join(line for line in (HERE / "query_history.sql").read_text().splitlines()
                     if not line.lstrip().startswith("--"))
    queries = [q.strip() for q in text.split(";") if q.strip()]
    now = datetime.now(timezone.utc)
    return pd.DataFrame({"end_time": [now - timedelta(minutes=i) for i in range(len(queries))],
                         "query_text": queries})


def reset_and_ingest(db_path: Path) -> None:
    from auto_ontology.catalog import ingest_catalog
    from auto_ontology.connectors.registry import create_connector
    from auto_ontology.dal.reset import delete_all_data

    delete_all_data(None)
    connector = create_connector(f"sqlite:///{db_path}")
    # SQLite has no query log; hand Auto Ontology the demo's analyst queries.
    history = query_history()
    connector.get_queries = lambda hours=24: history
    logger.info("query history: %d queries", len(history))
    try:
        logger.info("ingesting catalog of %s (%s)", connector.database_name,
                    connector.dialect)
        ingest_catalog(connector)
    finally:
        connector.close()


def catalog_ids() -> tuple[dict[str, str], dict[tuple[str, str], str]]:
    from auto_ontology.dal.datasources import fetch_schemas_by_ids

    tables: dict[str, str] = {}
    columns: dict[tuple[str, str], str] = {}
    for row in fetch_schemas_by_ids():
        if row["database_name"] != DATABASE:
            continue
        tables[row["table_name"]] = row["table_id"]
        columns[(row["table_name"], row["column_name"])] = row["column_id"]
    return tables, columns


def seed_semantic_layer() -> None:
    from auto_ontology.dal.attributes import merge_column_attribute, merge_semantic_fk
    from auto_ontology.dal.terms import update_term, upsert_table_term
    from auto_ontology.server.sql_attributes import service as sa_service

    tables, columns = catalog_ids()

    term_ids: dict[str, str] = {}
    for name, description, table, synonyms in TERMS:
        term_id, _ = upsert_table_term(name=name, description=description,
                                       table_id=tables[table], synonyms=synonyms)
        term_ids[name] = term_id
    for name, flags in CERTIFIED.items():
        update_term(term_ids[name], **flags)

    attr_ids: dict[tuple[str, str], str] = {}
    for term, table, column, attr, datatype, desc in COLUMN_ATTRIBUTES:
        attr_ids[(term, attr)] = merge_column_attribute(
            term_name=term, table_id=tables[table], source_column=column,
            attr_name=attr, datatype=datatype, description=desc)

    for (table, column), key in SEMANTIC_FKS:
        if not merge_semantic_fk(columns[(table, column)], attr_ids[key]):
            raise RuntimeError(f"semantic FK refused: {table}.{column}")

    for name, description, sql, term, source in SQL_ATTRIBUTES:
        sa_service.create_sql_attribute(name=name, description=description,
                                        expression=sql, term_id=term_ids[term],
                                        source=source)
    logger.info("seeded %d terms, %d column attributes, %d semantic FKs, "
                "%d SQL attributes", len(TERMS), len(COLUMN_ATTRIBUTES),
                len(SEMANTIC_FKS), len(SQL_ATTRIBUTES))


def pad_embeddings(size: int) -> None:
    """Zero-pad every embedding to *size* dimensions.

    Auto Ontology's pgvector collections are ``vector(2048)``, the width of
    NVIDIA's embedding model. Open models served by Ollama are smaller (e.g.
    768 for nomic-embed-text). Appending zeros leaves dot products and norms,
    and so cosine similarity, exactly unchanged.
    """
    import auto_ontology.utils.embedding as embedding

    original = embedding.embed_texts

    def padded(*args, **kwargs):
        vectors = original(*args, **kwargs)
        return [v if v is None or len(v) >= size else v + [0.0] * (size - len(v))
                for v in vectors]

    embedding.embed_texts = padded
    try:  # bound by name at import time
        import auto_ontology.utils.retriever as retriever

        retriever.embed_texts = padded
    except ImportError:
        pass
    logger.info("padding embeddings to %d dimensions", size)


def model_info(mode: str) -> dict[str, str]:
    if mode == "deterministic":
        return {}
    from auto_ontology.utils.model_config import resolve

    return {
        "endpoint": resolve("REASONING", "ENDPOINT"),
        "chat_model": resolve("REASONING", "MODEL"),
        "embed_model": resolve("EMBED", "MODEL"),
    }


def ask_agent(questions_file: Path, budget_s: float) -> list[dict[str, Any]]:
    """Ask Auto Ontology's question-answering agent each demo question.

    The same ReAct loop the Chat UI and the MCP ``ask_question`` tool use
    (retrieve -> run_sql -> submit), called in-process against the ontology
    this run just compiled.
    """
    import time

    from auto_ontology.connectors import get_connectors
    from auto_ontology.retrieval.text_to_sql.main import stream_agent_response

    connectors = get_connectors()
    started = time.monotonic()
    answers = []
    for item in json.loads(questions_file.read_text()):
        entry: dict[str, Any] = {"question": item["question"],
                                 "expected": item.get("expected", ""), "steps": []}
        if time.monotonic() - started > budget_s:
            entry["error"] = "skipped: the run's time budget for the agent was used up"
            answers.append(entry)
            continue
        logger.info("asking the agent: %s", item["question"])
        t0 = time.monotonic()
        try:
            for event in stream_agent_response({"question": item["question"],
                                                "connectors": connectors}):
                if event["type"] == "step" and event.get("thought"):
                    entry["steps"].append(str(event["thought"]))
                elif event["type"] == "sql":
                    entry["sql"] = event["sql"]
                elif event["type"] == "result":
                    answer = event["answer"] or {}
                    entry["answer"] = str(answer.get("response") or "")
                    entry["sql"] = answer.get("sql_code") or entry.get("sql", "")
                    entry["columns"] = list(answer.get("sql_columns") or [])
                    rows = answer.get("sql_response_from_db")
                    entry["rows"] = json.loads(json.dumps(rows, default=str))[:20] \
                        if isinstance(rows, list) else rows
                elif event["type"] == "error":
                    entry["error"] = str(event.get("message"))
        except Exception as exc:  # one bad question must not lose the others
            logger.exception("agent failed")
            entry["error"] = f"{type(exc).__name__}: {exc}"
        entry["seconds"] = round(time.monotonic() - t0, 1)
        logger.info("agent answered in %.1fs: %s", entry["seconds"],
                    (entry.get("answer") or entry.get("error") or "")[:200])
        answers.append(entry)
    return answers


def compile_with_llm() -> None:
    from auto_ontology.semantic.compile import run_semantic_compilation

    run_semantic_compilation(DATABASE)


def export(out: Path) -> dict[str, Any]:
    from auto_ontology.server.model_interchange import service
    from auto_ontology.server.model_interchange.schemas import (
        ExportRequest,
        ModelFormat,
    )

    native = service.export_model(ExportRequest())
    (out / "hello_shop.auto-ontology.yaml").write_text(native)
    ossie = service.export_model(ExportRequest(format=ModelFormat.OSSIE))
    (out / "hello_shop.ossie.yaml").write_text(ossie)
    zipped = service.export_ossie_documents(
        ExportRequest(format=ModelFormat.OSSIE, include_ontology=True))
    (out / "hello_shop.ossie-ontology.zip").write_bytes(zipped)
    logger.info("exported native YAML, Ossie YAML and Ossie ontology zip")
    return yaml.safe_load(native)


def iter_sql_attributes(document: dict[str, Any]) -> list[dict[str, Any]]:
    """The export groups SQL attributes by source (manual, sql, table, ...)."""
    grouped = document["semantic_layer"].get("sql_attributes") or {}
    if isinstance(grouped, list):
        return grouped
    return [{**a, "source": src} for src, attrs in grouped.items() for a in attrs]


def run_sql_attributes(db_path: Path, document: dict[str, Any]) -> list[dict]:
    """Execute every exported SQL attribute against the source database."""
    results = []
    with sqlite3.connect(db_path) as conn:
        for attr in iter_sql_attributes(document):
            sql = attr.get("sql") or ""
            entry = {"name": attr.get("name"), "term_id": attr.get("term_id"),
                     "description": attr.get("description"), "sql": sql}
            try:
                cur = conn.execute(sql)
                entry["columns"] = [d[0] for d in cur.description]
                entry["rows"] = [list(r) for r in cur.fetchall()]
            except sqlite3.Error as exc:  # compiled SQL may target another dialect
                entry["error"] = str(exc)
            results.append(entry)
    return results


def glossary() -> list[dict[str, Any]]:
    """Terms with synonyms and certification, read back through the DAL."""
    from auto_ontology.dal.terms import fetch_all_terms

    keep = ("id", "name", "description", "synonyms", "name_certified",
            "description_certified", "certification")
    return [{k: t.get(k) for k in keep} for t in fetch_all_terms()]


def join_paths() -> list[dict[str, Any]]:
    """Ask Auto Ontology for semantic join routes between term columns."""
    from auto_ontology.dal.attributes import find_join_path

    _, columns = catalog_ids()
    wanted = (
        (("customers", "country"), ("products", "category")),
        (("customers", "full_name"), ("order_lines", "quantity")),
        (("orders", "order_date"), ("products", "name")),
    )
    paths = []
    for src, dst in wanted:
        if src not in columns or dst not in columns:
            continue
        hops = find_join_path(columns[src], columns[dst])
        paths.append({"from": ".".join(src), "to": ".".join(dst),
                      "hops": json.loads(json.dumps(hops, default=str))})
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("build"))
    parser.add_argument("--mode", choices=["deterministic", "compile"],
                        default="deterministic")
    parser.add_argument("--pad-embeddings", type=int, default=0, metavar="DIM",
                        help="zero-pad embeddings to DIM (2048 for Auto Ontology's "
                             "store) when the embedding model is smaller")
    parser.add_argument("--ask", type=Path, metavar="QUESTIONS_JSON",
                        help="after compiling, ask Auto Ontology's agent these questions")
    parser.add_argument("--ask-budget", type=float, default=1500, metavar="SECONDS",
                        help="stop asking new questions after this long")
    parser.add_argument("--label", default="",
                        help="free-text description of the models, shown on the site")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    out: Path = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    db_path = out / f"{DATABASE}.sqlite"
    # Auto Ontology resolves connections (and their SQL dialect) from here.
    os.environ["CONNECTION_STRINGS"] = f"sqlite:///{db_path}"

    build_sqlite(db_path)
    if args.mode == "deterministic":
        stub_embeddings()
    elif args.pad_embeddings:
        pad_embeddings(args.pad_embeddings)
    reset_and_ingest(db_path)
    if args.mode == "deterministic":
        seed_semantic_layer()
    else:
        compile_with_llm()

    document = export(out)

    from auto_ontology.version import get_app_version

    agent = []
    if args.ask:
        if args.mode == "deterministic":
            logger.warning("--ask needs an LLM and embeddings; ignored in deterministic mode")
        else:
            agent = ask_agent(args.ask.resolve(), args.ask_budget)

    data = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": args.mode,
        "label": args.label,
        "models": model_info(args.mode),
        "auto_ontology_version": get_app_version(),
        "document": document,
        "glossary": glossary(),
        "join_paths": join_paths(),
        "sql_results": run_sql_attributes(db_path, document),
        "agent": agent,
    }
    (out / "ontology.json").write_text(json.dumps(data, indent=2, default=str))
    logger.info("wrote %s", out / "ontology.json")


if __name__ == "__main__":
    main()
