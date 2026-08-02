# Live demo — grounded, cited policy-paper Q&A

This is the project's MVP as a clickable web app: pick (or upload) a policy paper, ask a
question, and get an answer **cited to the exact passage** — or an honest abstention. It
reuses the repository's real pipeline (ingest → retrieve → supplied-context closure → Claude
structured-claim generation → deterministic **L1** grounding check); the only demo-specific
part is an in-memory index (`memory_store.py`) so no database is required.

## Run it locally

```bash
# from the repo root
pip install -r demo/requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...        # your key (Windows: set ANTHROPIC_API_KEY=...)
streamlit run demo/app.py
```

First launch downloads a small local embedding model (~130 MB, one time).

## Publish it as a live link (Streamlit Community Cloud — free)

This gives your `*.streamlit.app` URL that anyone can open. It needs a one-time sign-in with
your GitHub account (a few clicks), and your API key is stored as a **secret** — never in the
repo.

1. Go to **https://share.streamlit.io** and **Sign in with GitHub**.
2. Click **Create app** → **Deploy a public app from GitHub**.
3. Fill in:
   - **Repository:** `dawoodai618-ux/policy-discovery-platform`
   - **Branch:** `main`
   - **Main file path:** `demo/app.py`
4. Open **Advanced settings → Secrets** and paste:
   ```toml
   ANTHROPIC_API_KEY = "sk-ant-your-real-key"
   ```
5. Click **Deploy**. First build takes a few minutes (it installs deps and downloads the
   embedding model). When it's done you get a public URL to share.

> **Cost note:** each question makes one Claude API call (a few cents at most). The key is
> yours and stays a secret in Streamlit; it is never committed to the repository.

## What it demonstrates

- **Grounding:** every claim is bound to a real passage anchor and shown with its source snippet.
- **Anti-fabrication:** ask something the paper doesn't cover and it **abstains** instead of guessing.
- **Real components:** the same retrieval + Claude generation + L1 verification used across the
  build — just with an in-memory index instead of Postgres/pgvector.
