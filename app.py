"""
app.py - Streamlit interface for the ResearchPilot dashboard (Member 3).

Run with:   python -m streamlit run app.py

How it connects
---------------
The dashboard talks ONLY to Member 4's controller, agent.py:

    from agent import run_research
    result = run_research(topic: str, max_papers: int) -> dict

The returned dict must contain:
    "papers"   list[dict]   papers from research_finder.py (Member 1)
    "analysis" dict         from research_analyst.py (Member 2):
                            summary, comparison, gaps (list), conclusion
and may contain (all optional):
    "trace"    list         execution steps recorded by logger.py
    "errors"   list[str]    problems that happened (partial results are fine)

If agent.py does not exist yet, the app runs in demo mode with placeholder data.
The full paper format is documented at the top of storage.py.
"""

from __future__ import annotations

import re
from datetime import datetime

import streamlit as st

import storage

st.set_page_config(page_title="ResearchPilot", page_icon="📚", layout="wide")
storage.init_db()

MAX_TOPIC_LENGTH = 300


# --------------------------------------------------------------------------- #
# Input cleaning (first layer of security: the controller should validate too)
# --------------------------------------------------------------------------- #
def clean_topic(raw: str) -> tuple[str, bool]:
    """Strip control characters, collapse whitespace, cap the length."""
    text = re.sub(r"[\x00-\x1f\x7f]", " ", raw or "")
    text = re.sub(r"\s+", " ", text).strip()
    truncated = len(text) > MAX_TOPIC_LENGTH
    return text[:MAX_TOPIC_LENGTH].strip(), truncated


# --------------------------------------------------------------------------- #
# Backend hookup (agent.py if present, otherwise demo data)
# --------------------------------------------------------------------------- #
def _demo_pipeline(topic: str, max_papers: int) -> dict:
    approaches = ["Transformer-based", "Graph-based", "Rule-based", "Hybrid", "Reinforcement learning"]
    papers = []
    for i, approach in enumerate(approaches[: max(1, min(max_papers, 5))], 1):
        papers.append({
            "title": f"{approach} Methods for {topic}",
            "authors": ["A. Researcher", "B. Scientist", "C. Scholar"],
            "published": f"{2019 + i}-06-01",
            "abstract": f"This placeholder abstract describes a {approach.lower()} "
                        f"approach to {topic}. Connect agent.py to see real papers.",
            "url": "https://arxiv.org",
            "source": "demo",
            "relevance_score": 96 - 14 * i,
            "relevance_reason": f"Directly studies {approach.lower()} techniques.",
        })
    return {
        "papers": papers,
        "analysis": {
            "summary": f"Demo analysis of {len(papers)} papers on **{topic}**.",
            "comparison": "- **Transformer-based**: strong accuracy, high compute cost\n"
                          "- **Graph-based**: captures relationships, harder to scale\n"
                          "- **Rule-based**: transparent but inflexible",
            "gaps": ["Few studies use real-world, noisy data",
                     "Limited comparison across domains",
                     "Little work on efficiency"],
            "conclusion": "Connect the real agent to replace this placeholder text.",
        },
        "trace": [
            {"step": "demo_finder", "status": "ok", "detail": f"{len(papers)} placeholder papers"},
            {"step": "demo_analyst", "status": "ok", "detail": "placeholder analysis"},
        ],
        "errors": [],
    }


def _load_backend():
    """Return (run_fn, is_demo, load_error)."""
    try:
        from agent import run_research          # Member 4's controller
        return run_research, False, None
    except ModuleNotFoundError as exc:
        if exc.name == "agent":                 # agent.py simply doesn't exist yet
            return _demo_pipeline, True, None
        # agent.py exists but one of ITS imports failed (e.g. a missing package)
        return _demo_pipeline, True, f"agent.py could not be loaded: {exc}"
    except Exception as exc:                    # any other error while importing
        return _demo_pipeline, True, f"agent.py could not be loaded: {exc}"


run_backend, DEMO_MODE, LOAD_ERROR = _load_backend()


# --------------------------------------------------------------------------- #
# Session state + actions
# --------------------------------------------------------------------------- #
st.session_state.setdefault("record", None)
st.session_state.setdefault("saved_id", None)


def save_current() -> None:
    rec = st.session_state.record
    if rec is None:
        return
    rid = storage.save_research(
        rec["topic"], rec["papers"], rec["analysis"],
        rec.get("metadata"), rec.get("notes", ""),
    )
    st.session_state.saved_id = rid
    rec["id"] = rid


def run_research_ui(topic: str, max_papers: int, auto_save: bool) -> None:
    with st.status("Running research agent...", expanded=True) as status:
        st.write("🤖 Agent is searching, analyzing and compiling results...")
        result = run_backend(topic, max_papers)
        if not isinstance(result, dict):
            raise TypeError("agent.run_research must return a dict with 'papers' and 'analysis'")
        papers = [storage.normalize_paper(p) for p in (result.get("papers") or [])]
        analysis = storage.normalize_analysis(result.get("analysis"))
        trace = result.get("trace") or []
        errors = [str(e) for e in (result.get("errors") or [])]
        st.write(f"Received {len(papers)} papers.")
        status.update(
            label="Research complete" if not errors else "Finished with warnings",
            state="complete",
        )

    st.session_state.record = {
        "id": None,
        "topic": topic,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "analysis": analysis,
        "papers": papers,
        "metadata": {"max_papers": max_papers, "demo": DEMO_MODE,
                     "trace": trace, "errors": errors},
        "notes": "",
    }
    st.session_state.saved_id = None
    if auto_save:
        save_current()


# --------------------------------------------------------------------------- #
# Sidebar
# --------------------------------------------------------------------------- #
with st.sidebar:
    st.header("⚙️ Settings")
    max_papers = st.slider("Max papers to collect", 3, 50, 10)
    min_rel = st.slider("Minimum relevance to show", 0, 100, 0)
    auto_save = st.checkbox("Auto-save results", value=True)

    st.divider()
    st.header("🗂️ Saved research")
    history = storage.list_research()
    if not history:
        st.caption("Nothing saved yet.")
    for item in history:
        c1, c2 = st.columns([5, 1])
        if c1.button(
            item["topic"][:32], key=f"load_{item['id']}",
            help=f"{item['created_at']} · {item['paper_count']} papers",
        ):
            st.session_state.record = storage.load_research(item["id"])
            st.session_state.saved_id = item["id"]
            st.rerun()
        if c2.button("🗑", key=f"del_{item['id']}", help="Delete"):
            storage.delete_research(item["id"])
            if st.session_state.saved_id == item["id"]:
                st.session_state.record = None
                st.session_state.saved_id = None
            st.rerun()


# --------------------------------------------------------------------------- #
# Main page
# --------------------------------------------------------------------------- #
st.title("📚 ResearchPilot")
st.caption("Enter a topic. The agent collects papers, evaluates relevance, "
           "compares approaches and finds research gaps.")

if LOAD_ERROR:
    st.error(LOAD_ERROR)
if DEMO_MODE:
    st.warning("Demo mode: `agent.py` not connected, showing placeholder data.", icon="⚠️")

with st.form("topic_form"):
    topic_raw = st.text_input(
        "Research topic",
        placeholder="e.g. Retrieval-augmented generation for medical question answering",
    )
    submitted = st.form_submit_button("🚀 Start research", type="primary")

if submitted:
    topic, truncated = clean_topic(topic_raw)
    if not topic:
        st.error("Please enter a research topic.")
    else:
        if truncated:
            st.info(f"Topic shortened to {MAX_TOPIC_LENGTH} characters.")
        try:
            run_research_ui(topic, max_papers, auto_save)
        except Exception as exc:  # never crash the dashboard on backend errors
            st.error(f"Research failed: {exc}")

rec = st.session_state.record
if rec is None:
    st.info("Start a new research run or load a saved one from the sidebar.")
    st.stop()

analysis = storage.normalize_analysis(rec["analysis"])
papers = rec["papers"]
meta = rec.get("metadata") or {}
trace = meta.get("trace") or []
errors = meta.get("errors") or []
scores = [p["relevance_score"] for p in papers if p["relevance_score"] is not None]

st.subheader(f"Topic: {rec['topic']}")
if errors:
    st.warning("The agent reported problems: " + "; ".join(errors[:3]) +
               (" ..." if len(errors) > 3 else "") + "  (see the Trace tab)")
if not papers:
    st.warning("No papers were found for this topic. Try different keywords.")

m1, m2, m3, m4 = st.columns(4)
m1.metric("Papers collected", len(papers))
m2.metric("Avg. relevance", f"{sum(scores) / len(scores):.0f}/100" if scores else "n/a")
m3.metric("Created", str(rec["created_at"]).replace("T", " "))
m4.metric("Status", "Saved ✅" if st.session_state.saved_id else "Not saved")

if not st.session_state.saved_id:
    if st.button("💾 Save this research"):
        save_current()
        st.rerun()

tab_papers, tab_analysis, tab_notes, tab_report, tab_trace = st.tabs(
    ["📄 Papers", "🧠 Analysis", "📝 Notes", "⬇️ Report", "🔍 Trace"]
)

# ----- Papers -------------------------------------------------------------- #
with tab_papers:
    if not papers:
        st.info("No papers to show.")
    else:
        f1, f2, f3 = st.columns([3, 2, 2])
        query = f1.text_input("Filter by keyword", key="paper_filter")
        sort_by = f2.selectbox(
            "Sort by",
            ["Relevance (highest)", "Year (newest)", "Citations (most)", "Title", "Original order"],
        )
        sources = sorted({p["source"] for p in papers if p["source"]})
        chosen = f3.multiselect("Source", sources, default=sources)

        shown = [
            p for p in papers
            if (p["relevance_score"] is None or p["relevance_score"] >= min_rel)
            and (not query or query.lower() in (p["title"] + p["abstract"]).lower())
            and (not p["source"] or p["source"] in chosen)
        ]
        if sort_by == "Relevance (highest)":
            shown = storage.rank_papers(shown)
        elif sort_by == "Year (newest)":
            shown.sort(key=lambda p: p["year"] or "0", reverse=True)
        elif sort_by == "Citations (most)":
            shown.sort(key=lambda p: p["citations"] or 0, reverse=True)
        elif sort_by == "Title":
            shown.sort(key=lambda p: p["title"].lower())

        st.caption(f"Showing {len(shown)} of {len(papers)} papers")
        for i, p in enumerate(shown, 1):
            score = p["relevance_score"]
            label = f"{i}. {p['title']}" + (f"  ·  {storage.fmt_score(score)}/100" if score is not None else "")
            with st.expander(label):
                if score is not None:
                    st.progress(score / 100, text=f"Relevance: {storage.fmt_score(score)}/100")
                    if p["relevance_reason"]:
                        st.caption(f"Why: {p['relevance_reason']}")
                info = [", ".join(p["authors"]) or "Unknown authors", p["year"], p["source"],
                        f"{p['citations']} citations" if p["citations"] is not None else ""]
                st.caption(" · ".join(m for m in info if m))
                st.write(p["abstract"] or "_No abstract available._")
                if p["url"]:
                    st.link_button("Open paper", p["url"])

# ----- Analysis ------------------------------------------------------------ #
with tab_analysis:
    st.subheader("Key findings")
    st.markdown(analysis["summary"] or "_Not provided._")
    st.subheader("Comparison of approaches")
    st.markdown(analysis["comparison"] or "_Not provided._")
    st.subheader("Research opportunities")
    if analysis["gaps"]:
        for gap in analysis["gaps"]:
            st.markdown(f"- {gap}")
    else:
        st.markdown("_Not provided._")
    st.subheader("Conclusion")
    st.markdown(analysis["conclusion"] or "_Not provided._")

# ----- Notes --------------------------------------------------------------- #
with tab_notes:
    st.write("Write your own notes about this research. They are included in the report.")
    notes_key = f"notes_{rec['created_at']}_{rec['topic']}"
    notes = st.text_area("Research notes", value=rec.get("notes", ""), height=250, key=notes_key)
    if st.button("💾 Save notes"):
        rec["notes"] = notes
        if st.session_state.saved_id:
            storage.update_notes(st.session_state.saved_id, notes)
            st.success("Notes saved.")
        else:
            st.info("Notes kept for this session. Click 'Save this research' "
                    "above to store them permanently.")

# ----- Report -------------------------------------------------------------- #
with tab_report:
    export = {**rec, "analysis": analysis,
              "notes": st.session_state.get(notes_key, rec.get("notes", ""))}
    md_report = storage.build_markdown_report(export)

    st.write("Download the full report: findings, comparison, research gaps, papers, notes and references.")
    d1, d2, d3, d4 = st.columns(4)
    d1.download_button("📝 Markdown", md_report, storage.safe_filename(rec["topic"], "md"), "text/markdown")
    d2.download_button("🌐 HTML (print to PDF)", storage.build_html_report(export),
                       storage.safe_filename(rec["topic"], "html"), "text/html")
    d3.download_button("📊 Papers CSV", storage.build_csv_report(export),
                       storage.safe_filename(rec["topic"], "csv"), "text/csv")
    d4.download_button("🧾 JSON", storage.build_json_report(export),
                       storage.safe_filename(rec["topic"], "json"), "application/json")

    with st.expander("Preview report", expanded=True):
        st.markdown(md_report)

# ----- Trace --------------------------------------------------------------- #
with tab_trace:
    st.write("Steps the agent executed for this research run (recorded by `logger.py`).")
    for err in errors:
        st.error(err)
    if not trace:
        st.info("No execution trace was provided by the agent.")
    else:
        icons = {"success": "✅", "started": "▶️", "warning": "⚠️", "failure": "❌"}
        for row in trace:
            if isinstance(row, dict):
                icon = icons.get(str(row.get("status", "")), "•")
                st.markdown(f"{icon} **{row.get('step', '')}** · {row.get('status', '')}")
                st.text(str(row.get("detail", "")))
            else:
                st.markdown(f"- {row}")
