"""
app.py - Streamlit interface for the Research Dashboard.

Run with:   streamlit run app.py

Integration with teammates' modules
-----------------------------------
The dashboard expects two functions. Edit the two imports in `_load_backend()`
to match your teammates' module / function names:

    collect_papers(topic: str, max_papers: int) -> list[dict]     (Member 1)
    analyze_papers(topic: str, papers: list[dict]) -> str | dict  (Member 2)

Until those exist, the app falls back to demo data so the UI can be developed
and tested independently.
"""

from __future__ import annotations

from datetime import datetime

import streamlit as st

import storage

st.set_page_config(page_title="Research Dashboard", page_icon="📚", layout="wide")
storage.init_db()


# --------------------------------------------------------------------------- #
# Backend hookup
# --------------------------------------------------------------------------- #
def _demo_collect(topic: str, max_papers: int) -> list[dict]:
    return [
        {
            "title": f"Demo Paper {i}: Advances in {topic}",
            "authors": ["A. Researcher", "B. Scientist"],
            "year": 2020 + (i % 6),
            "abstract": f"This is placeholder abstract text about {topic}. "
                        "Connect the real collector to see actual papers.",
            "url": "https://arxiv.org",
            "source": "demo",
            "citations": 10 * i,
        }
        for i in range(1, min(max_papers, 5) + 1)
    ]


def _demo_analyze(topic: str, papers: list[dict]) -> str:
    return (
        f"## Overview\nDemo analysis of **{len(papers)}** papers on *{topic}*.\n\n"
        "## Key Themes\n- Theme one\n- Theme two\n\n"
        "## Research Gaps\n- Connect the real analysis agent to see results."
    )


def _load_backend():
    """Return (collect_fn, analyze_fn, is_demo)."""
    try:
        # >>> EDIT THESE to match your teammates' modules <<<
        from collector import collect_papers      # Member 1
        from analyzer import analyze_papers       # Member 2
        return collect_papers, analyze_papers, False
    except ImportError:
        return _demo_collect, _demo_analyze, True


collect_fn, analyze_fn, DEMO_MODE = _load_backend()


# --------------------------------------------------------------------------- #
# Session state
# --------------------------------------------------------------------------- #
if "record" not in st.session_state:
    st.session_state.record = None      # current research record (dict)
if "saved_id" not in st.session_state:
    st.session_state.saved_id = None    # DB id if current record is saved


def run_research(topic: str, max_papers: int, auto_save: bool) -> None:
    with st.status("Running research agent...", expanded=True) as status:
        st.write("🔎 Collecting papers...")
        papers = [storage.normalize_paper(p) for p in collect_fn(topic, max_papers)]
        st.write(f"Found {len(papers)} papers.")
        st.write("🧠 Analyzing papers...")
        analysis = storage.analysis_to_markdown(analyze_fn(topic, papers))
        status.update(label="Research complete", state="complete")

    st.session_state.record = {
        "id": None,
        "topic": topic,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "analysis": analysis,
        "papers": papers,
        "metadata": {"max_papers": max_papers, "demo": DEMO_MODE},
    }
    st.session_state.saved_id = None
    if auto_save:
        save_current()


def save_current() -> None:
    rec = st.session_state.record
    if rec is None:
        return
    rid = storage.save_research(
        rec["topic"], rec["papers"], rec["analysis"], rec.get("metadata")
    )
    st.session_state.saved_id = rid
    rec["id"] = rid


# --------------------------------------------------------------------------- #
# Sidebar: settings + history
# --------------------------------------------------------------------------- #
with st.sidebar:
    st.header("⚙️ Settings")
    max_papers = st.slider("Max papers to collect", 3, 50, 10)
    auto_save = st.checkbox("Auto-save results", value=True)

    st.divider()
    st.header("🗂️ Saved research")
    history = storage.list_research()
    if not history:
        st.caption("Nothing saved yet.")
    for item in history:
        col1, col2 = st.columns([5, 1])
        label = f"{item['topic'][:32]}"
        if col1.button(
            label, key=f"load_{item['id']}",
            help=f"{item['created_at']} · {item['paper_count']} papers",
            use_container_width=True,
        ):
            st.session_state.record = storage.load_research(item["id"])
            st.session_state.saved_id = item["id"]
            st.rerun()
        if col2.button("🗑", key=f"del_{item['id']}", help="Delete"):
            storage.delete_research(item["id"])
            if st.session_state.saved_id == item["id"]:
                st.session_state.record = None
                st.session_state.saved_id = None
            st.rerun()


# --------------------------------------------------------------------------- #
# Main page
# --------------------------------------------------------------------------- #
st.title("📚 Research Dashboard")
st.caption("Enter a topic and let the agent collect and analyze papers for you.")

if DEMO_MODE:
    st.warning(
        "Demo mode: `collector` / `analyzer` modules not found, showing placeholder data.",
        icon="⚠️",
    )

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
        except Exception as exc:  # surface backend errors without crashing the UI
            st.error(f"Research failed: {exc}")

rec = st.session_state.record
if rec is None:
    st.info("Start a new research run or load a saved one from the sidebar.")
    st.stop()

# ----- Header for current record ------------------------------------------- #
st.subheader(f"Topic: {rec['topic']}")
c1, c2, c3 = st.columns(3)
c1.metric("Papers collected", len(rec["papers"]))
c2.metric("Created", str(rec["created_at"]).replace("T", " "))
c3.metric("Status", "Saved ✅" if st.session_state.saved_id else "Not saved")

if not st.session_state.saved_id:
    if st.button("💾 Save this research"):
        save_current()
        st.rerun()

tab_papers, tab_analysis, tab_report = st.tabs(
    ["📄 Papers", "🧠 AI Analysis", "⬇️ Report"]
)

# ----- Papers tab ---------------------------------------------------------- #
with tab_papers:
    papers = rec["papers"]
    if not papers:
        st.info("No papers were collected.")
    else:
        f1, f2, f3 = st.columns([3, 2, 2])
        query = f1.text_input("Filter by keyword", key="paper_filter")
        sort_by = f2.selectbox(
            "Sort by", ["Original order", "Year (newest)", "Citations (most)", "Title"]
        )
        sources = sorted({p["source"] for p in papers if p["source"]})
        chosen_sources = f3.multiselect("Source", sources, default=sources)

        shown = [
            p for p in papers
            if (not query or query.lower() in (p["title"] + p["abstract"]).lower())
            and (not sources or p["source"] in chosen_sources or not p["source"])
        ]
        if sort_by == "Year (newest)":
            shown.sort(key=lambda p: p["year"] or "0", reverse=True)
        elif sort_by == "Citations (most)":
            shown.sort(key=lambda p: p["citations"] or 0, reverse=True)
        elif sort_by == "Title":
            shown.sort(key=lambda p: p["title"].lower())

        st.caption(f"Showing {len(shown)} of {len(papers)} papers")
        for i, p in enumerate(shown, 1):
            with st.expander(f"{i}. {p['title']}"):
                meta = [
                    ", ".join(p["authors"]) or "Unknown authors",
                    p["year"],
                    p["source"],
                    f"{p['citations']} citations" if p["citations"] is not None else "",
                ]
                st.caption(" · ".join(m for m in meta if m))
                st.write(p["abstract"] or "_No abstract available._")
                if p["url"]:
                    st.link_button("Open paper", p["url"])

# ----- Analysis tab -------------------------------------------------------- #
with tab_analysis:
    if rec["analysis"]:
        st.markdown(rec["analysis"])
    else:
        st.info("No analysis available.")

# ----- Report tab ---------------------------------------------------------- #
with tab_report:
    st.write("Download the full report in your preferred format.")
    md_report = storage.build_markdown_report(rec)

    d1, d2, d3, d4 = st.columns(4)
    d1.download_button(
        "📝 Markdown", md_report, storage.safe_filename(rec["topic"], "md"),
        "text/markdown", use_container_width=True,
    )
    d2.download_button(
        "🌐 HTML (print to PDF)", storage.build_html_report(rec),
        storage.safe_filename(rec["topic"], "html"), "text/html",
        use_container_width=True,
    )
    d3.download_button(
        "📊 Papers CSV", storage.build_csv_report(rec),
        storage.safe_filename(rec["topic"], "csv"), "text/csv",
        use_container_width=True,
    )
    d4.download_button(
        "🧾 JSON", storage.build_json_report(rec),
        storage.safe_filename(rec["topic"], "json"), "application/json",
        use_container_width=True,
    )

    with st.expander("Preview report"):
        st.markdown(md_report)
