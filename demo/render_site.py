"""Render build/ontology.json into a self-contained static site for GitHub Pages.

Plain standard library on purpose: this step runs after the ontology build and
needs nothing from Auto Ontology itself.

    python demo/render_site.py --build build --site site
"""

from __future__ import annotations

import argparse
import html
import json
import math
import shutil
from pathlib import Path
from typing import Any

DOWNLOADS = (
    ("hello_shop.ossie.yaml", "Apache Ossie semantic model (YAML)"),
    ("hello_shop.ossie-ontology.zip", "Ossie semantic model + ontology + mapping (zip)"),
    ("hello_shop.auto-ontology.yaml", "Native Auto Ontology model document (YAML)"),
    ("ontology.json", "Everything on this page as JSON"),
    ("hello_shop.sqlite", "The Hello Shop source database (SQLite)"),
)

e = html.escape


def index(document: dict[str, Any]):
    """Lookup tables from the exported model document."""
    tables: dict[str, dict] = {}
    column_table: dict[str, str] = {}
    columns: dict[str, dict] = {}
    for db in document["data_layer"]["databases"]:
        for schema in db["schemas"]:
            for table in schema["tables"]:
                tables[table["id"]] = table
                for col in table["columns"]:
                    columns[col["id"]] = col
                    column_table[col["id"]] = table["id"]
    attr_term: dict[str, str] = {}
    for term in document["semantic_layer"]["terms"]:
        for attr in term.get("columns_attributes") or []:
            attr_term[attr["id"]] = term["id"]
    return tables, columns, column_table, attr_term


def term_relationships(document, column_table, attr_term, table_term, columns):
    """Term -> Term edges derived from the semantic FKs."""
    edges = []
    for fk in document["semantic_layer"].get("semantic_fks") or []:
        src_table = column_table.get(fk["column_id"])
        src_term = table_term.get(src_table)
        dst_term = attr_term.get(fk["column_attribute_id"])
        if src_term and dst_term:
            edges.append((src_term, dst_term, columns[fk["column_id"]]["name"]))
    return edges


def graph_svg(terms, tables, table_term, edges, key: str = "g") -> str:
    """A small SVG: terms on a circle, their tables just outside it."""
    width, height = 760, 460
    cx, cy, r_term, r_table = width / 2, height / 2, 130, 205
    pos: dict[str, tuple[float, float]] = {}
    n = max(len(terms), 1)
    for i, term in enumerate(terms):
        angle = -math.pi / 2 + 2 * math.pi * i / n - math.pi / 4
        pos[term["id"]] = (cx + r_term * math.cos(angle) * 1.45,
                           cy + r_term * math.sin(angle))
        for table_id, owner in table_term.items():
            if owner == term["id"]:
                pos[table_id] = (cx + r_table * math.cos(angle) * 1.6,
                                 cy + r_table * math.sin(angle))

    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" '
             'aria-label="Ontology graph of the Hello Shop" class="graph">',
             f'<defs><marker id="arrow-{key}" viewBox="0 0 10 10" refX="10" refY="5" '
             'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
             '<path d="M0,0 L10,5 L0,10 z" class="arrowhead"/></marker></defs>']
    # term -> table "represents" links
    for table_id, term_id in table_term.items():
        if table_id in pos and term_id in pos:
            (x1, y1), (x2, y2) = pos[term_id], pos[table_id]
            parts.append(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" '
                         f'y2="{y2:.0f}" class="represents"/>')
    # term -> term relationships
    for src, dst, via in edges:
        if src not in pos or dst not in pos or src == dst:
            continue
        (x1, y1), (x2, y2) = pos[src], pos[dst]
        dx, dy = x2 - x1, y2 - y1
        dist = math.hypot(dx, dy) or 1
        # stop the line at the node's edge
        sx, sy = x1 + dx / dist * 48, y1 + dy / dist * 22
        ex, ey = x2 - dx / dist * 52, y2 - dy / dist * 24
        mx, my = (sx + ex) / 2 - dy / dist * 18, (sy + ey) / 2 + dx / dist * 18
        parts.append(f'<path d="M{sx:.0f},{sy:.0f} Q{mx:.0f},{my:.0f} '
                     f'{ex:.0f},{ey:.0f}" class="relation" '
                     f'marker-end="url(#arrow-{key})"/>')
        parts.append(f'<text x="{mx:.0f}" y="{my:.0f}" class="edge-label">'
                     f'{e(via)}</text>')
    for table_id, term_id in table_term.items():
        if table_id in pos:
            x, y = pos[table_id]
            name = tables[table_id]["name"]
            w = 12 + 7.4 * len(name)
            parts.append(f'<rect x="{x - w / 2:.0f}" y="{y - 13:.0f}" '
                         f'width="{w:.0f}" height="26" rx="4" class="table-node"/>'
                         f'<text x="{x:.0f}" y="{y + 4:.0f}" class="table-label">'
                         f'{e(name)}</text>')
    for term in terms:
        if term["id"] not in pos:
            continue
        x, y = pos[term["id"]]
        parts.append(f'<ellipse cx="{x:.0f}" cy="{y:.0f}" rx="58" ry="24" '
                     'class="term-node"/>'
                     f'<text x="{x:.0f}" y="{y + 5:.0f}" class="term-label">'
                     f'{e(term["name"])}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def table_html(columns: list[str], rows: list[list]) -> str:
    head = "".join(f"<th>{e(str(c))}</th>" for c in columns)
    body = "".join(
        "<tr>" + "".join(f"<td>{e(_fmt(v))}</td>" for v in row) + "</tr>"
        for row in rows)
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead>' \
           f"<tbody>{body}</tbody></table></div>"


def _fmt(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:,.2f}"
    return "" if value is None else str(value)


def render_panel(data: dict[str, Any], key: str, prefix: str) -> str:
    document = data["document"]
    tables, columns, column_table, attr_term = index(document)
    terms = document["semantic_layer"]["terms"]
    glossary = {g["name"]: g for g in data.get("glossary", [])}
    term_by_id = {t["id"]: t for t in terms}
    table_term = {tid: t["id"] for t in terms for tid in t.get("represents") or []}
    edges = term_relationships(document, column_table, attr_term, table_term, columns)

    cards = []
    for term in terms:
        g = glossary.get(term["name"], {})
        badge = ""
        if g.get("name_certified") or g.get("description_certified"):
            what = [k for k, f in (("name", "name_certified"),
                                   ("description", "description_certified"))
                    if g.get(f)]
            badge = f'<span class="badge">certified: {e(", ".join(what))}</span>'
        syn = ", ".join(g.get("synonyms") or [])
        owned = ", ".join(tables[t]["name"] for t in term.get("represents") or []
                          if t in tables)
        attrs = "".join(
            f"<li><b>{e(a['name'])}</b> → <code>"
            f"{e(tables[column_table[a['column_id']]]['name'])}."
            f"{e(columns[a['column_id']]['name'])}</code>"
            f"<br><small>{e(a.get('description') or '')}</small></li>"
            for a in term.get("columns_attributes") or [] if a["column_id"] in columns)
        cards.append(
            f'<article class="card"><h3>{e(term["name"])} {badge}</h3>'
            f'<p>{e(term.get("description") or "")}</p>'
            f'<p class="meta">Table: <code>{e(owned)}</code>'
            + (f"<br>Synonyms: {e(syn)}" if syn else "")
            + f"</p><ul>{attrs}</ul></article>")

    relations = "".join(
        f"<li><b>{e(term_by_id[a]['name'])}</b> ─ <code>{e(via)}</code> → "
        f"<b>{e(term_by_id[b]['name'])}</b></li>" for a, b, via in edges)

    paths = []
    for p in data.get("join_paths", []):
        hops = p["hops"]
        if hops:
            chain = " ⟶ ".join(
                [f"<code>{e(hops[0]['source_table'])}</code>"]
                + [f"<code>{e(h['target_table'])}</code>" for h in hops])
            on = "<br>".join(
                f"<small>ON {e(h['source_table'])}.{e(h['source_column'])} = "
                f"{e(h['target_table'])}.{e(h['target_column'])}</small>"
                for h in hops)
        else:
            chain, on = "<em>no route</em>", ""
        paths.append(f"<li><code>{e(p['from'])}</code> → <code>{e(p['to'])}</code>"
                     f"<div class='chain'>{chain}</div>{on}</li>")

    metrics = []
    for r in data.get("sql_results", []):
        term = term_by_id.get(r.get("term_id"), {}).get("name", "")
        result = (f'<p class="error">{e(r["error"])}</p>' if r.get("error")
                  else table_html(r["columns"], r["rows"]))
        metrics.append(
            f'<article class="card"><h3>{e(r["name"])} '
            f'<span class="pill">{e(term)}</span></h3>'
            f'<p>{e(r.get("description") or "")}</p>'
            f'<pre><code>{e(r["sql"])}</code></pre>{result}</article>')

    downloads = "".join(
        f'<li><a href="{e(prefix + f)}" download>{e(f)}</a> — {e(d)}</li>'
        for f, d in DOWNLOADS)

    n_tables, n_cols = len(tables), len(columns)
    n_attrs = sum(len(t.get("columns_attributes") or []) for t in terms)
    stats = [("tables", n_tables), ("columns", n_cols), ("terms", len(terms)),
             ("column attributes", n_attrs), ("relationships", len(edges)),
             ("SQL attributes", len(data.get("sql_results", [])))]
    stats_html = "".join(f'<div class="stat"><span>{v}</span>{e(k)}</div>'
                         for k, v in stats)
    return PANEL.format(
        intro=intro(data),
        version=e(str(data.get("auto_ontology_version", "?"))),
        generated=e(data.get("generated_at", "")),
        stats=stats_html,
        graph=graph_svg(terms, tables, table_term, edges, key),
        cards="".join(cards),
        relations=relations or "<li>none</li>",
        paths="".join(paths) or "<li>none</li>",
        metrics="".join(metrics) or "<p class='meta'>None in this ontology.</p>",
        downloads=downloads,
    )


TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hello Auto Ontology</title>
<meta name="description" content="A hello world demo of NVIDIA Auto Ontology, built by GitHub Actions.">
<style>
:root {{
  --bg: #f7f8f5; --surface: #ffffff; --text: #1c1f1a; --muted: #5d6458;
  --border: #dde1d8; --accent: #4a7a00; --accent-soft: #e9f3d6;
  --table: #eef0eb; --code: #f1f3ee;
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    --bg: #121411; --surface: #1b1e19; --text: #e7eae3; --muted: #a3ab9d;
    --border: #2f342c; --accent: #8cc63f; --accent-soft: #24311a;
    --table: #262a23; --code: #20241e;
  }}
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--bg); color: var(--text);
  font: 16px/1.55 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }}
main {{ max-width: 1040px; margin: 0 auto; padding: 32px 16px 64px; }}
h1 {{ font-size: 2rem; margin: 0 0 4px; }}
h2 {{ margin: 48px 0 12px; font-size: 1.35rem; }}
h3 {{ margin: 0 0 6px; font-size: 1.05rem; }}
a {{ color: var(--accent); }}
code, pre {{ font: 13px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; }}
pre {{ background: var(--code); padding: 10px 12px; border-radius: 6px;
  overflow-x: auto; white-space: pre-wrap; }}
.lead {{ color: var(--muted); max-width: 70ch; }}
.meta, small {{ color: var(--muted); }}
.stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
  gap: 10px; margin: 24px 0; }}
.stat {{ background: var(--surface); border: 1px solid var(--border);
  border-radius: 8px; padding: 10px 14px; color: var(--muted); font-size: .85rem; }}
.stat span {{ display: block; font-size: 1.6rem; font-weight: 650; color: var(--text); }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 14px; }}
.card {{ background: var(--surface); border: 1px solid var(--border);
  border-radius: 10px; padding: 16px 18px; min-width: 0; }}
.card ul {{ padding-left: 18px; margin: 8px 0 0; }}
.card li {{ margin-bottom: 6px; }}
.badge, .pill {{ font-size: .72rem; font-weight: 500; padding: 2px 8px;
  border-radius: 99px; vertical-align: middle; white-space: nowrap; }}
.badge {{ background: var(--accent-soft); color: var(--accent); }}
.pill {{ background: var(--table); color: var(--muted); }}
.figure {{ background: var(--surface); border: 1px solid var(--border);
  border-radius: 10px; padding: 8px; }}
.graph {{ width: 100%; height: auto; display: block; }}
.graph .term-node {{ fill: var(--accent-soft); stroke: var(--accent); stroke-width: 2; }}
.graph .term-label {{ fill: var(--text); font-weight: 650; font-size: 14px; text-anchor: middle; }}
.graph .table-node {{ fill: var(--table); stroke: var(--border); }}
.graph .table-label {{ fill: var(--muted); font: 12px ui-monospace, monospace; text-anchor: middle; }}
.graph .represents {{ stroke: var(--border); stroke-dasharray: 4 4; stroke-width: 1.5; }}
.graph .relation {{ fill: none; stroke: var(--accent); stroke-width: 2; }}
.graph .arrowhead {{ fill: var(--accent); }}
.graph .edge-label {{ fill: var(--muted); font: 11px ui-monospace, monospace;
  text-anchor: middle; paint-order: stroke; stroke: var(--surface); stroke-width: 4px; }}
.legend {{ color: var(--muted); font-size: .85rem; margin: 6px 4px 0; }}
.scroll {{ overflow-x: auto; }}
table {{ border-collapse: collapse; width: 100%; font-size: .9rem; margin-top: 8px; }}
th, td {{ text-align: left; padding: 5px 8px; border-bottom: 1px solid var(--border); }}
th {{ color: var(--muted); font-weight: 600; }}
.chain {{ margin: 4px 0 2px; }}
.list li {{ margin-bottom: 10px; }}
.error {{ color: #c0392b; }}
.tabs {{ display: flex; gap: 4px; border-bottom: 1px solid var(--border); margin: 28px 0 20px;
  overflow-x: auto; }}
.tabs button {{ font: inherit; font-weight: 600; color: var(--muted); background: none; border: 0;
  border-bottom: 3px solid transparent; padding: 10px 14px; cursor: pointer; white-space: nowrap; }}
.tabs button:hover {{ color: var(--text); }}
.tabs button[aria-selected="true"] {{ color: var(--accent); border-bottom-color: var(--accent); }}
.tabs button:focus-visible {{ outline: 2px solid var(--accent); outline-offset: -2px; border-radius: 4px; }}
.empty {{ max-width: 70ch; }}
.stack {{ display: grid; gap: 14px; }}
.answer {{ border-top: 1px solid var(--border); margin-top: 12px; padding-top: 10px; }}
.answer h4 {{ margin: 0 0 4px; font-size: .95rem; color: var(--accent); }}
details {{ margin-top: 8px; color: var(--muted); font-size: .88rem; }}
summary {{ cursor: pointer; }}
footer {{ margin-top: 56px; color: var(--muted); font-size: .85rem; }}
</style>
</head>
<body>
<main>
<h1>Hello, Auto Ontology</h1>
<p class="lead">A hello world for <a href="https://github.com/NVIDIA/auto-ontology">NVIDIA Auto Ontology</a>.
On every push, GitHub Actions starts Postgres + pgvector, creates a tiny <em>Hello Shop</em> SQLite database,
lets Auto Ontology build an ontology for it, exports it as <a href="https://ossie.apache.org/">Apache Ossie</a>,
and publishes this page to GitHub Pages. Same database, three ways to build the semantic layer, and an agent that answers questions with it:</p>

<div class="tabs" role="tablist" aria-label="How the ontology was built">{tabs}</div>
{panels}

<footer>Not affiliated with NVIDIA. Auto Ontology is Apache-2.0 licensed by NVIDIA Corporation.</footer>
</main>
<script>
(function () {{
  var tabs = Array.prototype.slice.call(document.querySelectorAll('[role="tab"]'));
  function show(id, focus) {{
    tabs.forEach(function (t) {{
      var on = t.getAttribute('aria-controls') === id;
      t.setAttribute('aria-selected', on ? 'true' : 'false');
      t.tabIndex = on ? 0 : -1;
      document.getElementById(t.getAttribute('aria-controls')).hidden = !on;
      if (on && focus) t.focus();
    }});
    try {{ history.replaceState(null, '', '#' + id); }} catch (e) {{}}
  }}
  tabs.forEach(function (t, i) {{
    t.addEventListener('click', function () {{ show(t.getAttribute('aria-controls')); }});
    t.addEventListener('keydown', function (ev) {{
      var d = ev.key === 'ArrowRight' ? 1 : ev.key === 'ArrowLeft' ? -1 : 0;
      if (d) show(tabs[(i + d + tabs.length) % tabs.length].getAttribute('aria-controls'), true);
    }});
  }});
  var start = location.hash.slice(1);
  if (tabs.some(function (t) {{ return t.getAttribute('aria-controls') === start; }})) show(start);
}})();
</script>
</body>
</html>
"""

PANEL = """<p class="meta">{intro}<br>Auto Ontology {version} · built {generated}</p>

<div class="stats">{stats}</div>

<h2>The ontology</h2>
<div class="figure">{graph}</div>
<p class="legend">Green ellipses are <b>terms</b> (business concepts), grey boxes the <b>tables</b> they map to,
arrows the <b>relationships</b> Auto Ontology knows from semantic foreign keys.</p>

<h2>Terms</h2>
<div class="grid">{cards}</div>

<h2>Relationships</h2>
<ul class="list">{relations}</ul>

<h2>Join paths found by Auto Ontology</h2>
<p class="lead">Computed with <code>auto_ontology.dal.attributes.find_join_path</code>: give it two columns,
it walks the semantic graph and returns the joins. This is how the agent knows how to reach a product
category from a customer's country.</p>
<ul class="list">{paths}</ul>

<h2>Metrics (SQL attributes), executed</h2>
<p class="lead">Reviewed SQL stored under a term, so every answer computes a measure the same way.
Each query below was run against the source database during the build.</p>
<div class="grid">{metrics}</div>

<h2>Downloads</h2>
<ul class="list">{downloads}</ul>
"""

INTRO_HAND = ("Auto Ontology ingested the catalog; the terms, attributes, relationships and "
              "metrics were written by hand through its data-access layer. No LLM, no API key.")
INTRO_LLM = ("Auto Ontology's semantic compilation generated this layer itself: it profiled the "
             "tables, named the terms, wrote descriptions, linked foreign keys and suggested SQL. "
             "{models}")

# (key, tab label, build sub-directory, how to turn it on when it was not built)
MODES = (
    ("hand", "Hand-authored", "deterministic", ""),
    ("ollama", "Ollama · open model", "ollama",
     "<p>This tab is built on every run by an open model served by "
     "<a href=\"https://ollama.com\">Ollama</a> on the GitHub Actions runner (CPU only, no key).</p>"),
    ("nvidia", "NVIDIA API", "nvidia",
     "<p>This tab uses NVIDIA-hosted Nemotron models, Auto Ontology's defaults. To turn it on, add a "
     "repository secret <code>NVIDIA_API_KEY</code> with an <code>nvapi-...</code> key from "
     "<a href=\"https://build.nvidia.com\">build.nvidia.com</a> "
     "(<b>Settings → Secrets and variables → Actions</b>) and re-run the workflow.</p>"),
)

NOT_BUILT = """<div class="card empty">
<h3>Not built in this run</h3>
{how}
{detail}
</div>
"""


def intro(data: dict[str, Any]) -> str:
    if data["mode"] == "deterministic":
        return e(INTRO_HAND)
    m = data.get("models") or {}
    parts = []
    if data.get("label"):
        parts.append(data["label"])
    if m.get("chat_model"):
        parts.append(f"chat model {m['chat_model']}")
    if m.get("embed_model"):
        parts.append(f"embedding model {m['embed_model']}")
    return e(INTRO_LLM.format(models=("Models: " + ", ".join(parts) + ".") if parts else ""))


def summary_markdown(label: str, data: dict[str, Any] | None, note: str = "") -> str:
    """A short Markdown digest of one tab, for the GitHub Actions job summary."""
    if data is None:
        return f"### {label}\n\nNot built. {note}\n"
    doc = data["document"]
    terms = doc["semantic_layer"]["terms"]
    syn = {g["name"]: ", ".join(g.get("synonyms") or []) for g in data.get("glossary", [])}
    lines = [f"### {label}", "", html.unescape(intro(data)), "",
             "| Term | Description | Synonyms | Attributes |", "| --- | --- | --- | --- |"]
    for t in terms:
        attrs = ", ".join(a["name"] for a in t.get("columns_attributes") or [])
        cell = lambda v: str(v or "").replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {cell(t['name'])} | {cell(t.get('description'))} | "
                     f"{cell(syn.get(t['name']))} | {cell(attrs)} |")
    results = data.get("sql_results", [])
    lines += ["", f"**Relationships:** {len(doc['semantic_layer'].get('semantic_fks') or [])} · "
              f"**SQL attributes:** {len(results)}"]
    for r in results:
        lines.append(f"- `{r['name']}`: {r.get('description') or ''}"
                     + (f" (error: {r['error']})" if r.get("error") else ""))
    return "\n".join(lines) + "\n"


AGENT_INTRO = """<p class="lead">Auto Ontology's question-answering agent — the loop behind Chat and the MCP
<code>ask_question</code> tool — answering the same questions with each LLM-built ontology. It searches
the ontology (<code>retrieve</code>), tries queries (<code>run_sql</code>) and submits SQL plus an answer
(<code>submit</code>). The last question has no answer in this data: a trustworthy agent says so instead of
inventing a number.</p>"""

AGENT_NOT_BUILT = """<div class="card empty"><h3>No agent answers in this run</h3>
<p>The agent runs inside the LLM tabs' jobs (Ollama, NVIDIA API). It needs a compiled ontology with
embeddings, so the hand-authored tab can't serve it. See those tabs for why they weren't built.</p></div>"""


def render_agent(runs: list[tuple[str, dict[str, Any]]]) -> str:
    """One card per question, with each model's answer next to the expected one."""
    runs = [(label, data) for label, data in runs if data.get("agent")]
    if not runs:
        return AGENT_NOT_BUILT
    questions = [a["question"] for a in runs[0][1]["agent"]]
    cards = []
    for i, question in enumerate(questions):
        expected = runs[0][1]["agent"][i].get("expected", "")
        answers = []
        for label, data in runs:
            a = data["agent"][i] if i < len(data["agent"]) else {}
            if a.get("error") and not a.get("answer"):
                body = f'<p class="error">{e(a["error"])}</p>'
            else:
                body = f"<p>{e(a.get('answer') or '')}</p>"
                if a.get("sql"):
                    body += f'<pre><code>{e(a["sql"])}</code></pre>'
                rows = a.get("rows")
                if isinstance(rows, list) and rows and isinstance(rows[0], list):
                    body += table_html(a.get("columns") or [""] * len(rows[0]), rows)
                elif isinstance(rows, list) and rows and isinstance(rows[0], dict):
                    cols = list(rows[0])
                    body += table_html(cols, [[r.get(c) for c in cols] for r in rows])
            if a.get("steps"):
                steps = "".join(f"<li>{e(t)}</li>" for t in a["steps"])
                body += f"<details><summary>{len(a['steps'])} agent steps</summary><ol>{steps}</ol></details>"
            secs = f' <span class="pill">{a["seconds"]}s</span>' if a.get("seconds") is not None else ""
            answers.append(f'<div class="answer"><h4>{e(label)}{secs}</h4>{body}</div>')
        cards.append(f'<article class="card"><h3>{e(question)}</h3>'
                     f'<p class="meta">Expected: {e(expected)}</p>{"".join(answers)}</article>')
    return AGENT_INTRO + '<div class="stack">' + "".join(cards) + "</div>"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=Path("build"),
                        help="holds one sub-directory per mode: deterministic/, compile/")
    parser.add_argument("--site", type=Path, default=Path("site"))
    parser.add_argument("--summary", type=Path,
                        help="also append a Markdown digest of every tab to this file")
    args = parser.parse_args()
    digest = ["## Hello Auto Ontology", ""]
    args.site.mkdir(parents=True, exist_ok=True)

    tabs, panels = [], []
    llm_runs: list[tuple[str, dict[str, Any]]] = []
    for i, (key, label, subdir, how) in enumerate(MODES):
        build = args.build / subdir
        data_file = build / "ontology.json"
        if data_file.exists():
            data = json.loads(data_file.read_text())
            if data["mode"] != "deterministic":
                llm_runs.append((label, data))
            digest.append(summary_markdown(label, data))
            body = render_panel(data, key, f"{subdir}/")
            (args.site / subdir).mkdir(exist_ok=True)
            for name, _ in DOWNLOADS:
                if (build / name).exists():
                    shutil.copy2(build / name, args.site / subdir / name)
        else:
            note = build / "NOT_BUILT.txt"
            detail = (f"<p class='meta'>{e(note.read_text().strip())}</p>"
                      if note.exists() else "")
            body = NOT_BUILT.format(how=how, detail=detail)
            digest.append(summary_markdown(
                label, None, note.read_text().strip() if note.exists() else ""))
        selected = "true" if i == 0 else "false"
        tabs.append(f'<button role="tab" id="tab-{key}" aria-controls="{key}" '
                    f'aria-selected="{selected}" tabindex="{0 if i == 0 else -1}">'
                    f"{e(label)}</button>")
        panels.append(f'<section role="tabpanel" id="{key}" aria-labelledby="tab-{key}"'
                      f'{"" if i == 0 else " hidden"}>{body}</section>')

    tabs.append('<button role="tab" id="tab-agent" aria-controls="agent" '
                'aria-selected="false" tabindex="-1">Agent</button>')
    panels.append('<section role="tabpanel" id="agent" aria-labelledby="tab-agent" hidden>'
                  f"{render_agent(llm_runs)}</section>")
    for label, data in llm_runs:
        if data.get("agent"):
            digest.append(f"### Agent ({label})\n")
            for a in data["agent"]:
                got = (a.get("answer") or a.get("error") or "").replace("\n", " ")[:300]
                digest.append(f"- **{a['question']}** → {got} _(expected: {a.get('expected', '')})_")
            digest.append("")

    page = TEMPLATE.format(tabs="".join(tabs), panels="\n".join(panels))
    (args.site / "index.html").write_text(page)
    (args.site / ".nojekyll").write_text("")
    if args.summary:
        with args.summary.open("a") as fh:
            fh.write("\n".join(digest))
    print(f"site written to {args.site.resolve()}")


if __name__ == "__main__":
    main()
