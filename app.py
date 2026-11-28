"""
app.py - Streamlit interface for the ResearchPilot dashboard.

Run with:   python -m streamlit run app.py

Connecting teammates' code
--------------------------
Put collector.py and analyzer.py in the same folder. The app expects:

    collect_papers(topic: str, max_papers: int) -> list[dict]       (Member 1)
    analyze_papers(topic: str, papers: list[dict]) -> dict | str    (Member 2)

If their function names differ, edit the two import lines in _load_backend().
The exact data format is documented at the top of storage.py.
Until the modules exist the app runs in demo mode with placeholder data.
"""

from __future__ import annotations

from datetime import datetime

import streamlit as st

import storage

st.set_page_config(page_title="ResearchPilot", page_icon="📚", layout="wide")
storage.init_db()


# --------------------------------------------------------------------------- #
# Backend hookup (real modules if present, otherwise demo data)
# --------------------------------------------------------------------------- #
def _demo_collect(topic: str, max_papers: int) -> list[dict]:
    approaches = ["Transformer-based", "Graph-based", "Rule-based", "Hybrid", "Reinforcement learning"]
    papers = []
    for i, approach in enumerate(approaches[: max(1, min(max_papers, 5))], 1):
        papers.append({
            "title": f"{approach} Methods for {topic}",
            "authors": ["A. Researcher", "B. Scientist", "C. Scholar"],
            "year": 2019 + i,
            "abstract": f"This placeholder abstract describes a {approach.lower()} "
                        f"approach to {topic}. Connect the real collector to see actual papers.",
            "url": "https://arxiv.org",
            "source": "demo",
            "citations": 15 * i,
            "relevance_score": 96 - 14 * i,
            "relevance_reason": f"Directly studies {approach.lower()} techniques for the topic.",
        })
    return papers


def _demo_analyze(topic: str, papers: list[dict]) -> dict:
    return {
        "summary": f"Demo analysis of {len(papers)} papers on **{topic}**. "
                   "Most work reports improved accuracy over earlier baselines.",
        "comparison": "- **Transformer-based**: strong accuracy, high compute cost\n"
                      "- **Graph-based**: captures relationships, harder to scale\n"
                      "- **Rule-based**: transparent but inflexible",
        "gaps": ["Few studies evaluate on real-world, noisy data",
                 "Limited comparison across languages and domains",
                 "Little work on efficiency and low-resource settings"],
        "conclusion": "Connect the real analyzer to replace this placeholder text.",
    }


def _load_backend():
    """Return (collect_fn, analyze_fn, is_demo)."""
    try:
        # >>> EDIT THESE two lines to match your teammates' names <<<
        from collector import collect_papers      # Member 1
        from analyzer import analyze_papers       # Member 2
        return collect_papers, analyze_papers, False
    except ImportError:
        return _demo_collect, _demo_analyze, True


collect_fn, analyze_fn, DEMO_MODE = _load_backend()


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


def run_research(topic: str, max_papers: int, auto_save: bool) -> None:
    with st.status("Running research agent...", expanded=True) as status:
        st.write("🔎 Searching databases and collecting papers...")
        papers = [storage.normalize_paper(p) for p in collect_fn(topic, max_papers)]
        st.write(f"Found {len(papers)} papers.")
        st.write("🧠 Analyzing papers...")
        analysis = storage.normalize_analysis(analyze_fn(topic, papers))
        status.update(label="Research complete", state="complete")

    st.session_state.record = {
        "id": None,
        "topic": topic,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "analysis": analysis,
        "papers": papers,
        "metadata": {"max_papers": max_papers, "demo": DEMO_MODE},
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

if DEMO_MODE:
    st.warning("Demo mode: `collector` / `analyzer` modules not found, "
               "showing placeholder data.", icon="⚠️")

with st.form("topic_form"):
    topic = st.text_input(
        "Research topic",
        placeholder="e.g. Retrieval-augmented generation for medical question answering",
    )
    submitted = st.form_submit_button("🚀 Start research", type="primary")

if submitted:
    if not topic.strip():
        st.error("Please enter a research topic.")
    else:
        try:
            run_research(topic.strip(), max_papers, auto_save)
        except Exception as exc:  # show backend errors instead of crashing
            st.error(f"Research failed: {exc}")

rec = st.session_state.record
if rec is None:
    st.info("Start a new research run or load a saved one from the sidebar.")
    st.stop()

analysis = storage.normalize_analysis(rec["analysis"])
papers = rec["papers"]
scores = [p["relevance_score"] for p in papers if p["relevance_score"] is not None]

st.subheader(f"Topic: {rec['topic']}")
m1, m2, m3, m4 = st.columns(4)
m1.metric("Papers collected", len(papers))
m2.metric("Avg. relevance", f"{sum(scores) / len(scores):.0f}/100" if scores else "n/a")
m3.metric("Created", str(rec["created_at"]).replace("T", " "))
m4.metric("Status", "Saved ✅" if st.session_state.saved_id else "Not saved")

if not st.session_state.saved_id:
    if st.button("💾 Save this research"):
        save_current()
        st.rerun()

tab_papers, tab_analysis, tab_notes, tab_report = st.tabs(
    ["📄 Papers", "🧠 Analysis", "📝 Notes", "⬇️ Report"]
)

# ----- Papers -------------------------------------------------------------- #
with tab_papers:
    if not papers:
        st.info("No papers were collected.")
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
                meta = [", ".join(p["authors"]) or "Unknown authors", p["year"], p["source"],
                        f"{p['citations']} citations" if p["citations"] is not None else ""]
                st.caption(" · ".join(m for m in meta if m))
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
    notes = st.text_area(
        "Research notes", value=rec.get("notes", ""), height=250,
        key=f"notes_{rec['created_at']}_{rec['topic']}",
    )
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
    # use the latest text from the notes box, even if "Save notes" wasn't clicked
    notes_key = f"notes_{rec['created_at']}_{rec['topic']}"
    export = {**rec, "analysis": analysis, "notes": st.session_state.get(notes_key, rec.get("notes", ""))}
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
