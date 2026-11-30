"""
storage.py - Persistence and report generation for ResearchPilot's dashboard.

Responsibilities
----------------
1. Save / load / delete research sessions (SQLite, no extra dependencies).
2. Save research notes.
3. Build downloadable reports (Markdown, HTML, JSON, CSV) with references.

DATA CONTRACT (the dashboard receives this from Member 4's agent.py)
-------------------------------------------------------------------
run_research(topic, max_papers) returns a dict:

    "papers"   list of paper dicts (from research_finder.py, Member 1):
        title            str   (required)
        authors          list[str] or "A, B, C"
        published        "2024-05-01..." (or "year": 2024)   -> shown as the year
        abstract         str
        url              str
        source           str   e.g. "arXiv"
        citations        int   (optional)
        relevance_score  0-100 (optional; values between 0 and 1 count as fractions)
        relevance_reason str   (optional)
        If no relevance score is given, the dashboard simply hides the bar.

    "analysis" dict (from research_analyst.py, Member 2) or a Markdown string:
        summary     str          key findings
        comparison  str          comparison of research methodologies
        gaps        list[str]    research gaps / opportunities
        conclusion  str

    "trace"    list (optional)   execution steps (logger.py); dicts or strings
    "errors"   list[str] (optional)   problems; partial results are still shown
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
# Database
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


def _ensure_column(conn, table: str, column: str, ddl: str) -> None:
    """Add a column to an existing table (migrates databases from older versions)."""
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def init_db() -> None:
    """Create tables if missing and upgrade old ones. Safe to call repeatedly."""
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS research (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                topic       TEXT NOT NULL,
                created_at  TEXT NOT NULL,
                analysis    TEXT NOT NULL DEFAULT '',
                metadata    TEXT NOT NULL DEFAULT '{}',
                notes       TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS papers (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                research_id      INTEGER NOT NULL
                                 REFERENCES research(id) ON DELETE CASCADE,
                position         INTEGER NOT NULL,
                title            TEXT NOT NULL,
                authors          TEXT,
                year             TEXT,
                abstract         TEXT,
                url              TEXT,
                source           TEXT,
                citations        INTEGER,
                relevance_score  REAL,
                relevance_reason TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_papers_research
                ON papers(research_id);
            """
        )
        _ensure_column(conn, "research", "notes", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "papers", "relevance_score", "REAL")
        _ensure_column(conn, "papers", "relevance_reason", "TEXT")


# --------------------------------------------------------------------------- #
# Normalisation (the one place to fix format differences between members)
# --------------------------------------------------------------------------- #
def _to_score(value: Any) -> float | None:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    if 0 <= x <= 1:
        x *= 100
    return round(max(0.0, min(100.0, x)), 1)


def fmt_score(score: float | None) -> str:
    if score is None:
        return "n/a"
    return f"{int(score)}" if float(score).is_integer() else f"{score:.1f}"


def normalize_paper(p: dict[str, Any]) -> dict[str, Any]:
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
        "relevance_score": _to_score(
            p.get("relevance_score", p.get("relevance", p.get("score")))
        ),
        "relevance_reason": str(
            p.get("relevance_reason") or p.get("reason") or ""
        ).strip(),
    }


def _to_text(value: Any) -> str:
    """Turn str / list / dict into readable Markdown text."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        return "\n".join(f"- **{k}**: {_to_text(v)}" for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return "\n".join(
            f"- {_to_text(v)}" if not isinstance(v, dict) else _to_text(v)
            for v in value
        )
    return str(value)


def _to_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [_to_text(v) for v in value if _to_text(v)]
    text = _to_text(value)
    items = [re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s*", "", ln).strip()
             for ln in text.splitlines()]
    return [i for i in items if i]


_ALIASES = {
    "summary": ("summary", "findings", "key_findings", "overview"),
    "comparison": ("comparison", "comparisons", "approaches", "comparison_of_approaches"),
    "gaps": ("gaps", "research_gaps", "opportunities", "research_opportunities"),
    "conclusion": ("conclusion", "conclusions"),
}


def normalize_analysis(analysis: Any) -> dict[str, Any]:
    """Always return {"summary": str, "comparison": str, "gaps": [str], "conclusion": str}."""
    out: dict[str, Any] = {"summary": "", "comparison": "", "gaps": [], "conclusion": ""}
    if analysis is None:
        return out
    if isinstance(analysis, str):
        s = analysis.strip()
        if s.startswith("{"):
            try:
                return normalize_analysis(json.loads(s))
            except ValueError:
                pass
        out["summary"] = s
        return out
    if isinstance(analysis, dict):
        lowered = {str(k).lower().replace(" ", "_"): v for k, v in analysis.items()}
        used = set()
        for key, names in _ALIASES.items():
            for name in names:
                if name in lowered:
                    used.add(name)
                    out[key] = _to_list(lowered[name]) if key == "gaps" else _to_text(lowered[name])
                    break
        extras = [f"### {k.replace('_', ' ').title()}\n{_to_text(v)}"
                  for k, v in lowered.items() if k not in used]
        if extras:
            out["summary"] = (out["summary"] + "\n\n" + "\n\n".join(extras)).strip()
    return out


# --------------------------------------------------------------------------- #
# Save / load / delete
# --------------------------------------------------------------------------- #
def save_research(
    topic: str,
    papers: list[dict],
    analysis: Any,
    metadata: dict | None = None,
    notes: str = "",
) -> int:
    """Persist one research session and return its id."""
    init_db()
    now = datetime.now().isoformat(timespec="seconds")
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO research (topic, created_at, analysis, metadata, notes) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                topic.strip(), now,
                json.dumps(normalize_analysis(analysis), ensure_ascii=False),
                json.dumps(metadata or {}, default=str),
                notes or "",
            ),
        )
        rid = cur.lastrowid
        rows = []
        for i, raw in enumerate(papers):
            p = normalize_paper(raw)
            rows.append((
                rid, i, p["title"], json.dumps(p["authors"]), p["year"],
                p["abstract"], p["url"], p["source"], p["citations"],
                p["relevance_score"], p["relevance_reason"],
            ))
        conn.executemany(
            "INSERT INTO papers (research_id, position, title, authors, year, "
            "abstract, url, source, citations, relevance_score, relevance_reason) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            rows,
        )
    return rid


def update_notes(research_id: int, notes: str) -> None:
    init_db()
    with _connect() as conn:
        conn.execute("UPDATE research SET notes = ? WHERE id = ?", (notes, research_id))


def list_research() -> list[dict]:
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
    init_db()
    with _connect() as conn:
        r = conn.execute("SELECT * FROM research WHERE id = ?", (research_id,)).fetchone()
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
            "relevance_score": p["relevance_score"],
            "relevance_reason": p["relevance_reason"] or "",
        }
        for p in paper_rows
    ]
    return {
        "id": r["id"],
        "topic": r["topic"],
        "created_at": r["created_at"],
        "analysis": normalize_analysis(r["analysis"]),
        "papers": papers,
        "metadata": json.loads(r["metadata"] or "{}"),
        "notes": r["notes"] or "",
    }


def delete_research(research_id: int) -> None:
    init_db()
    with _connect() as conn:
        conn.execute("DELETE FROM research WHERE id = ?", (research_id,))


# --------------------------------------------------------------------------- #
# References + reports
# --------------------------------------------------------------------------- #
def rank_papers(papers: list[dict]) -> list[dict]:
    """Most relevant first (papers without a score go last, order kept)."""
    return sorted(papers, key=lambda p: -(p.get("relevance_score") or -1))


def _apa_authors(authors: list[str]) -> str:
    if not authors:
        return "Unknown author"
    if len(authors) > 6:
        return ", ".join(authors[:6]) + ", et al."
    if len(authors) == 1:
        return authors[0]
    return ", ".join(authors[:-1]) + ", & " + authors[-1]


def build_references(papers: list[dict]) -> list[str]:
    """APA-style reference strings, in relevance order."""
    refs = []
    for p in rank_papers(papers):
        parts = [f"{_apa_authors(p.get('authors', []))} ({p.get('year') or 'n.d.'}). {p['title']}."]
        if p.get("source"):
            parts.append(f"{p['source']}.")
        if p.get("url"):
            parts.append(p["url"])
        refs.append(" ".join(parts))
    return refs


def _paper_meta(p: dict) -> str:
    authors = p.get("authors", [])
    auth = ", ".join(authors[:4]) + (" et al." if len(authors) > 4 else "") if authors else "Unknown authors"
    return " | ".join(x for x in [
        auth, str(p.get("year") or ""), p.get("source") or "",
        f"{p['citations']} citations" if p.get("citations") is not None else "",
    ] if x)


def build_markdown_report(record: dict) -> str:
    papers = rank_papers(record.get("papers", []))
    a = normalize_analysis(record.get("analysis"))
    none = "_Not provided._"
    L = [
        f"# Research Report: {record['topic']}",
        "",
        f"*Generated: {str(record.get('created_at', '')).replace('T', ' ')}*  ",
        f"*Papers reviewed: {len(papers)}*",
        "",
        "## 1. Key Findings", "", a["summary"] or none, "",
        "## 2. Comparison of Approaches", "", a["comparison"] or none, "",
        "## 3. Research Opportunities", "",
    ]
    L += [f"- {g}" for g in a["gaps"]] or [none]
    L += ["", "## 4. Conclusion", "", a["conclusion"] or none, "",
          "## 5. Relevant Papers", ""]
    for i, p in enumerate(papers, 1):
        title = f"[{p['title']}]({p['url']})" if p.get("url") else p["title"]
        L.append(f"### {i}. {title}")
        L.append(f"*{_paper_meta(p)}*  ")
        if p.get("relevance_score") is not None:
            reason = f" - {p['relevance_reason']}" if p.get("relevance_reason") else ""
            L.append(f"**Relevance: {fmt_score(p['relevance_score'])}/100**{reason}")
        L.append("")
        if p.get("abstract"):
            L += [p["abstract"], ""]
    if (record.get("notes") or "").strip():
        L += ["## 6. Research Notes", "", record["notes"].strip(), ""]
    L += ["## References", ""]
    L += [f"{i}. {r}" for i, r in enumerate(build_references(papers), 1)] or [none]
    return "\n".join(L)


def _inline(s: str) -> str:
    s = html.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", s)
    s = re.sub(r"\[(.+?)\]\((.+?)\)", r'<a href="\2">\1</a>', s)
    return s


def _markdown_to_html(md: str) -> str:
    """Use the `markdown` package if installed; otherwise a small built-in converter."""
    try:
        import markdown  # type: ignore
        return markdown.markdown(md, extensions=["extra", "nl2br"])
    except ImportError:
        pass
    out: list[str] = []
    open_list = None
    for line in md.splitlines():
        ul = re.match(r"^\s*[-*]\s+(.*)", line)
        ol = re.match(r"^\s*\d+\.\s+(.*)", line)
        if ul or ol:
            tag = "ul" if ul else "ol"
            if open_list != tag:
                if open_list:
                    out.append(f"</{open_list}>")
                out.append(f"<{tag}>")
                open_list = tag
            out.append(f"<li>{_inline((ul or ol).group(1))}</li>")
            continue
        if open_list:
            out.append(f"</{open_list}>")
            open_list = None
        h = re.match(r"^(#{1,4})\s+(.*)", line)
        if h:
            n = len(h.group(1))
            out.append(f"<h{n}>{_inline(h.group(2))}</h{n}>")
        elif line.strip():
            out.append(f"<p>{_inline(line.strip())}</p>")
    if open_list:
        out.append(f"</{open_list}>")
    return "\n".join(out)


def build_html_report(record: dict) -> str:
    """Print-friendly HTML (open in a browser, then Print -> Save as PDF)."""
    body = _markdown_to_html(build_markdown_report(record))
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Research Report: {html.escape(record['topic'])}</title>
<style>
 body {{ font-family: Georgia, serif; max-width: 820px; margin: 2rem auto;
        padding: 0 1rem; line-height: 1.6; color: #222; }}
 h1 {{ border-bottom: 2px solid #444; padding-bottom: .3rem; }}
 h2 {{ margin-top: 2rem; color: #1a3a5c; }}
 h3 {{ margin-bottom: .2rem; }}
 a {{ color: #1a56a0; }}
 li {{ margin-bottom: .4rem; }}
 @media print {{ h3 {{ page-break-after: avoid; }} }}
</style></head><body>
{body}
</body></html>"""


def build_json_report(record: dict) -> str:
    data = dict(record)
    data["references"] = build_references(record.get("papers", []))
    return json.dumps(data, indent=2, ensure_ascii=False, default=str)


def build_csv_report(record: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["rank", "title", "authors", "year", "source", "citations",
                "relevance_score", "relevance_reason", "url", "abstract"])
    for i, p in enumerate(rank_papers(record.get("papers", [])), 1):
        w.writerow([
            i, p["title"], "; ".join(p.get("authors", [])), p.get("year", ""),
            p.get("source", ""),
            p["citations"] if p.get("citations") is not None else "",
            p["relevance_score"] if p.get("relevance_score") is not None else "",
            p.get("relevance_reason", ""), p.get("url", ""), p.get("abstract", ""),
        ])
    return buf.getvalue()


def safe_filename(topic: str, ext: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", topic).strip("_").lower()[:50] or "research"
    return f"{slug}_report.{ext}"
