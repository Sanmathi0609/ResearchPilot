"""
storage.py - Persistence and report generation for the Research Dashboard.

Responsibilities
----------------
1. Save / load / delete research sessions (SQLite, no external dependencies).
2. Build downloadable reports (Markdown, HTML, JSON, CSV).

Data shapes
-----------
Paper (dict):
    title: str                      (required)
    authors: list[str] | str
    year: int | str
    abstract: str
    url: str
    source: str                     (e.g. "arXiv", "Semantic Scholar")
    citations: int

Analysis: a Markdown string, or a dict of {section_title: text_or_list}.

Record (returned by load_research):
    {"id", "topic", "created_at", "analysis", "papers", "metadata"}
"""

from __future__ import annotations

import csv
import html
import io
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

DB_PATH = Path(os.environ.get("RESEARCH_DB", "data/research.db"))


# --------------------------------------------------------------------------- #
# Database helpers
# --------------------------------------------------------------------------- #
@contextmanager
def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create tables if they do not exist. Safe to call on every app start."""
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS research (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                topic       TEXT NOT NULL,
                created_at  TEXT NOT NULL,
                analysis    TEXT NOT NULL DEFAULT '',
                metadata    TEXT NOT NULL DEFAULT '{}'
            );
            CREATE TABLE IF NOT EXISTS papers (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                research_id INTEGER NOT NULL
                            REFERENCES research(id) ON DELETE CASCADE,
                position    INTEGER NOT NULL,
                title       TEXT NOT NULL,
                authors     TEXT,
                year        TEXT,
                abstract    TEXT,
                url         TEXT,
                source      TEXT,
                citations   INTEGER
            );
            CREATE INDEX IF NOT EXISTS idx_papers_research
                ON papers(research_id);
            """
        )


# --------------------------------------------------------------------------- #
# Normalisation helpers
# --------------------------------------------------------------------------- #
def normalize_paper(p: dict[str, Any]) -> dict[str, Any]:
    """Coerce a paper dict from the collector into the standard shape."""
    authors = p.get("authors") or []
    if isinstance(authors, str):
        authors = [a.strip() for a in re.split(r",|;| and ", authors) if a.strip()]
    citations = p.get("citations", p.get("citation_count"))
    try:
        citations = int(citations) if citations not in (None, "") else None
    except (TypeError, ValueError):
        citations = None
    return {
        "title": str(p.get("title") or "Untitled").strip(),
        "authors": [str(a) for a in authors],
        "year": str(p.get("year") or p.get("published") or "")[:4],
        "abstract": str(p.get("abstract") or p.get("summary") or "").strip(),
        "url": str(p.get("url") or p.get("link") or "").strip(),
        "source": str(p.get("source") or "").strip(),
        "citations": citations,
    }


def analysis_to_markdown(analysis: Any) -> str:
    """Accept a string or a dict of sections and return Markdown text."""
    if analysis is None:
        return ""
    if isinstance(analysis, str):
        return analysis
    if isinstance(analysis, dict):
        parts = []
        for title, body in analysis.items():
            parts.append(f"## {str(title).replace('_', ' ').title()}")
            if isinstance(body, (list, tuple)):
                parts.append("\n".join(f"- {item}" for item in body))
            else:
                parts.append(str(body))
        return "\n\n".join(parts)
    return str(analysis)


# --------------------------------------------------------------------------- #
# Save / load / delete
# --------------------------------------------------------------------------- #
def save_research(
    topic: str,
    papers: list[dict],
    analysis: Any,
    metadata: dict | None = None,
) -> int:
    """Persist one research session and return its new id."""
    init_db()
    now = datetime.now().isoformat(timespec="seconds")
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO research (topic, created_at, analysis, metadata) "
            "VALUES (?, ?, ?, ?)",
            (
                topic.strip(),
                now,
                analysis_to_markdown(analysis),
                json.dumps(metadata or {}, default=str),
            ),
        )
        rid = cur.lastrowid
        rows = []
        for i, raw in enumerate(papers):
            p = normalize_paper(raw)
            rows.append(
                (
                    rid, i, p["title"], json.dumps(p["authors"]), p["year"],
                    p["abstract"], p["url"], p["source"], p["citations"],
                )
            )
        conn.executemany(
            "INSERT INTO papers (research_id, position, title, authors, year, "
            "abstract, url, source, citations) VALUES (?,?,?,?,?,?,?,?,?)",
            rows,
        )
    return rid


def list_research() -> list[dict]:
    """Return lightweight summaries of all saved sessions, newest first."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT r.id, r.topic, r.created_at,
                   (SELECT COUNT(*) FROM papers p WHERE p.research_id = r.id)
                       AS paper_count
            FROM research r
            ORDER BY r.created_at DESC, r.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def load_research(research_id: int) -> dict | None:
    """Load a full session (with papers), or None if it does not exist."""
    init_db()
    with _connect() as conn:
        r = conn.execute(
            "SELECT * FROM research WHERE id = ?", (research_id,)
        ).fetchone()
        if r is None:
            return None
        paper_rows = conn.execute(
            "SELECT * FROM papers WHERE research_id = ? ORDER BY position",
            (research_id,),
        ).fetchall()
    papers = [
        {
            "title": p["title"],
            "authors": json.loads(p["authors"] or "[]"),
            "year": p["year"] or "",
            "abstract": p["abstract"] or "",
            "url": p["url"] or "",
            "source": p["source"] or "",
            "citations": p["citations"],
        }
        for p in paper_rows
    ]
    return {
        "id": r["id"],
        "topic": r["topic"],
        "created_at": r["created_at"],
        "analysis": r["analysis"],
        "papers": papers,
        "metadata": json.loads(r["metadata"] or "{}"),
    }


def delete_research(research_id: int) -> None:
    init_db()
    with _connect() as conn:
        conn.execute("DELETE FROM research WHERE id = ?", (research_id,))


# --------------------------------------------------------------------------- #
# Report builders
# --------------------------------------------------------------------------- #
def _fmt_authors(authors: list[str], limit: int = 4) -> str:
    if not authors:
        return "Unknown authors"
    if len(authors) > limit:
        return ", ".join(authors[:limit]) + " et al."
    return ", ".join(authors)


def build_markdown_report(record: dict) -> str:
    """Full report as Markdown."""
    papers = record.get("papers", [])
    lines = [
        f"# Research Report: {record['topic']}",
        "",
        f"*Generated: {str(record.get('created_at', '')).replace('T', ' ')}*",
        f"*Papers reviewed: {len(papers)}*",
        "",
        "## AI Analysis",
        "",
        analysis_to_markdown(record.get("analysis")) or "_No analysis available._",
        "",
        "## Collected Papers",
        "",
    ]
    for i, p in enumerate(papers, 1):
        title = f"[{p['title']}]({p['url']})" if p.get("url") else p["title"]
        meta = " | ".join(
            x for x in [
                _fmt_authors(p.get("authors", [])),
                str(p.get("year") or ""),
                p.get("source") or "",
                f"{p['citations']} citations" if p.get("citations") is not None else "",
            ] if x
        )
        lines.append(f"### {i}. {title}")
        lines.append(f"*{meta}*")
        lines.append("")
        if p.get("abstract"):
            lines.append(p["abstract"])
            lines.append("")
    return "\n".join(lines)


def _markdown_to_html(md: str) -> str:
    """Use the `markdown` package if installed; otherwise a tiny fallback."""
    try:
        import markdown  # type: ignore

        return markdown.markdown(md, extensions=["extra"])
    except ImportError:
        pass
    out, in_list = [], False
    for line in md.splitlines():
        s = html.escape(line.rstrip())
        if s.startswith("- ") or s.startswith("* "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{s[2:]}</li>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        m = re.match(r"^(#{1,4})\s+(.*)", s)
        if m:
            n = len(m.group(1))
            out.append(f"<h{n}>{m.group(2)}</h{n}>")
        elif s.strip():
            s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
            out.append(f"<p>{s}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def build_html_report(record: dict) -> str:
    """Self-contained, print-friendly HTML report (open in browser -> Save as PDF)."""
    papers = record.get("papers", [])
    analysis_html = _markdown_to_html(
        analysis_to_markdown(record.get("analysis")) or "_No analysis available._"
    )
    paper_html = []
    for i, p in enumerate(papers, 1):
        title = html.escape(p["title"])
        if p.get("url"):
            title = f'<a href="{html.escape(p["url"])}">{title}</a>'
        meta = " &middot; ".join(
            html.escape(x) for x in [
                _fmt_authors(p.get("authors", [])),
                str(p.get("year") or ""),
                p.get("source") or "",
                f"{p['citations']} citations" if p.get("citations") is not None else "",
            ] if x
        )
        paper_html.append(
            f"<div class='paper'><h3>{i}. {title}</h3>"
            f"<div class='meta'>{meta}</div>"
            f"<p>{html.escape(p.get('abstract', ''))}</p></div>"
        )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Research Report: {html.escape(record['topic'])}</title>
<style>
 body {{ font-family: Georgia, serif; max-width: 820px; margin: 2rem auto;
        padding: 0 1rem; line-height: 1.6; color: #222; }}
 h1 {{ border-bottom: 2px solid #444; padding-bottom: .3rem; }}
 h2 {{ margin-top: 2rem; color: #1a3a5c; }}
 .meta {{ color: #666; font-size: .9rem; font-style: italic; }}
 .paper {{ margin-bottom: 1.4rem; page-break-inside: avoid; }}
 a {{ color: #1a56a0; }}
</style></head><body>
<h1>Research Report: {html.escape(record['topic'])}</h1>
<p class="meta">Generated {html.escape(str(record.get('created_at', '')))}
 &middot; {len(papers)} papers reviewed</p>
<h2>AI Analysis</h2>
{analysis_html}
<h2>Collected Papers</h2>
{''.join(paper_html)}
</body></html>"""


def build_json_report(record: dict) -> str:
    return json.dumps(record, indent=2, ensure_ascii=False, default=str)


def build_csv_report(record: dict) -> str:
    """Papers only, as CSV (opens in Excel)."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["title", "authors", "year", "source", "citations", "url", "abstract"])
    for p in record.get("papers", []):
        writer.writerow([
            p["title"], "; ".join(p.get("authors", [])), p.get("year", ""),
            p.get("source", ""), p.get("citations") if p.get("citations") is not None else "",
            p.get("url", ""), p.get("abstract", ""),
        ])
    return buf.getvalue()


def safe_filename(topic: str, ext: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", topic).strip("_").lower()[:50] or "research"
    return f"{slug}_report.{ext}"
