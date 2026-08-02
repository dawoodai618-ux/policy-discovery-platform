"""Live demo — grounded, cited Q&A over a policy paper (the project's MVP, on the web).

This is a thin UI over the project's *real* pipeline: it reuses the exact ingest, retrieval,
supplied-context closure, Claude generation (structured claims via a strict tool schema), and
the deterministic **L1** grounding check from ``apps/api``. The only demo-specific piece is an
in-memory store (``memory_store.InMemoryStore``) so it needs no database. Every answer is
either **cited to an exact passage** or the system **abstains** — it never fabricates.

Run locally:   streamlit run demo/app.py   (needs ANTHROPIC_API_KEY in env or st.secrets)
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import streamlit as st

# --- make the repo's real packages importable (no pip install of the workspace needed) ---
_REPO = Path(__file__).resolve().parents[1]
for _src in (_REPO / "packages" / "schema" / "src", _REPO / "apps" / "api" / "src"):
    if str(_src) not in sys.path:
        sys.path.insert(0, str(_src))

from memory_store import InMemoryStore  # noqa: E402

from policy_api.slice.embedding import BgeEmbedding  # noqa: E402
from policy_api.slice.generate import ClaudeGenerator  # noqa: E402
from policy_api.slice.pipeline import answer_query, ingest_pdf  # noqa: E402

SAMPLE_DIR = _REPO / "demo" / "sample_papers"

st.set_page_config(page_title="Policy Paper AI — Live Demo", page_icon="📑", layout="centered")


def _api_key() -> str | None:
    try:
        key = st.secrets.get("ANTHROPIC_API_KEY")  # type: ignore[no-untyped-call]
        if key:
            return str(key)
    except Exception:
        pass
    return os.environ.get("ANTHROPIC_API_KEY")


@st.cache_resource(show_spinner="Loading the embedding model (first run downloads it)…")
def _embedder() -> BgeEmbedding:
    return BgeEmbedding()


@st.cache_resource(show_spinner="Reading and indexing this paper…")
def _corpus_for(path_str: str) -> tuple[InMemoryStore, str]:
    """Ingest one PDF into a fresh in-memory store (cached per file path)."""
    store = InMemoryStore()
    result = ingest_pdf(Path(path_str), store, _embedder())  # type: ignore[arg-type]
    return store, result.manifestation_id


def _ingest_upload(data: bytes, name: str) -> tuple[InMemoryStore, str]:
    tmp = Path(tempfile.gettempdir()) / f"upload_{abs(hash(data))}_{name}"
    tmp.write_bytes(data)
    return _corpus_for(str(tmp))


# --------------------------------------------------------------------------------------------
st.title("📑 Policy Paper AI")
st.caption(
    "Ask a question about a policy paper and get an answer **cited to the exact passage** — "
    "or an honest *“the source doesn’t say.”* Nothing is fabricated."
)

with st.sidebar:
    st.header("1 · Choose a paper")
    samples = sorted(SAMPLE_DIR.glob("*.pdf")) if SAMPLE_DIR.exists() else []
    labels = ["— Upload my own —"] + [p.stem.replace("_", " ") for p in samples]
    choice = st.radio("Source document", labels, index=1 if samples else 0)
    uploaded = None
    if choice == "— Upload my own —":
        uploaded = st.file_uploader("Upload a policy PDF", type=["pdf"])
    st.divider()
    st.caption(
        "Reuses the project's real ingest → retrieve → grounding pipeline with an in-memory "
        "index. Every claim passes the deterministic **L1** anchor check before it is shown."
    )

key = _api_key()
if not key:
    st.error(
        "No Anthropic API key configured. Set **ANTHROPIC_API_KEY** as a Streamlit secret "
        "(Manage app → Settings → Secrets) or an environment variable, then reload."
    )
    st.stop()

# Resolve the selected document into an indexed store.
store: InMemoryStore | None = None
doc_label = ""
try:
    if choice == "— Upload my own —":
        if uploaded is not None:
            store, _ = _ingest_upload(uploaded.getvalue(), uploaded.name)
            doc_label = uploaded.name
    else:
        picked = samples[labels.index(choice) - 1]
        store, _ = _corpus_for(str(picked))
        doc_label = choice
except Exception as exc:  # surface ingest problems plainly
    st.error(f"Could not read that PDF: {exc}")
    st.stop()

st.subheader("2 · Ask a question")
if store is None:
    st.info("⬅️ Upload a PDF in the sidebar to begin.")
    st.stop()

st.markdown(f"**Reading:** {doc_label}")
question = st.text_input(
    "Your question",
    placeholder="e.g. What emissions reduction target does the paper recommend?",
)
ask = st.button("Ask", type="primary", disabled=not question.strip())

if ask and question.strip():
    with st.spinner("Retrieving passages and verifying a grounded answer…"):
        generator = ClaudeGenerator(api_key=key)
        answer, context = answer_query(question, store, _embedder(), generator, k=5)  # type: ignore[arg-type]

    st.divider()
    st.subheader("Answer")
    if answer.abstained:
        st.warning(
            "**The source doesn’t answer this.** Rather than guess, the system abstains — "
            "this is the anti-fabrication guarantee working, not a failure.",
            icon="🛑",
        )
    else:
        by_anchor = {p.anchor.anchor_id: p for p in context.closure}
        for i, claim in enumerate(answer.claims, start=1):
            st.markdown(f"**{i}.** {claim.text}")
            for anchor_id in claim.citation_anchor_ids:
                passage = by_anchor.get(anchor_id)
                if passage is None:
                    continue
                snippet = " ".join(passage.text.split())
                if len(snippet) > 320:
                    snippet = snippet[:317] + "…"
                with st.expander(f"📎 Source · {passage.anchor.section_path}"):
                    st.write(snippet)
        st.caption(
            f"{len(answer.claims)} verified claim(s) · every citation passed the L1 check "
            f"against the {len(context.allowed_anchor_ids)} passages the model was allowed to use."
        )
