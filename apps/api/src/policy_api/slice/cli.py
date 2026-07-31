"""The ONE entry point for the M1 slice: `policy-slice ingest <pdf>` / `ask "<q>"`.

docker compose -f infra/docker-compose.yml up -d      # real Postgres+pgvector
export ANTHROPIC_API_KEY=...                           # real Claude Opus 4.8
uv run policy-slice ingest apps/api/tests/data/sample_policy_brief.pdf
uv run policy-slice ask "What emissions reduction target is recommended?"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from policy_api.slice.config import get_settings
from policy_api.slice.embedding import BgeEmbedding
from policy_api.slice.generate import ClaudeGenerator
from policy_api.slice.pipeline import answer_query, ingest_pdf
from policy_api.slice.stores import PostgresStore


def _open_store(dim: int) -> PostgresStore:
    settings = get_settings()
    store = PostgresStore(settings.database_url, dim)
    store.ensure_schema()
    return store


def _cmd_ingest(args: argparse.Namespace) -> int:
    pdf_path = Path(args.pdf)
    if not pdf_path.is_file():
        print(f"error: no such file: {pdf_path}", file=sys.stderr)
        return 2
    embedder = BgeEmbedding()
    store = _open_store(embedder.dim)
    result = ingest_pdf(pdf_path, store, embedder)
    print(
        f"ingested {pdf_path.name}: manifestation={result.manifestation_id} "
        f"passages={result.n_passages} embedded={result.n_embedded}"
    )
    return 0


def _cmd_ask(args: argparse.Namespace) -> int:
    settings = get_settings()
    if not settings.anthropic_api_key:
        print(
            "error: ANTHROPIC_API_KEY is not set — the `ask` path needs a real Claude call.\n"
            "Set it in .env (see .env.example) or the environment.",
            file=sys.stderr,
        )
        return 2

    embedder = BgeEmbedding()
    store = _open_store(embedder.dim)
    generator = ClaudeGenerator(api_key=settings.anthropic_api_key)
    answer, context = answer_query(args.question, store, embedder, generator, k=args.k)

    if answer.abstained:
        print(f"ABSTAIN: {answer.reason}")
        return 0

    by_anchor = {p.anchor.anchor_id: p for p in context.closure}
    for i, claim in enumerate(answer.claims, start=1):
        print(f"\n[{i}] {claim.text}")
        for anchor_id in claim.citation_anchor_ids:
            passage = by_anchor.get(anchor_id)
            if passage is None:
                print(f"      cite {anchor_id} (unresolved)")
                continue
            snippet = passage.text.strip().replace("\n", " ")
            if len(snippet) > 120:
                snippet = snippet[:117] + "..."
            print(f'      cite {passage.anchor.section_path} → "{snippet}"')
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="policy-slice", description="M1 walking skeleton.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ingest = sub.add_parser("ingest", help="ingest one PDF end to end")
    p_ingest.add_argument("pdf", help="path to an open-access policy PDF")
    p_ingest.set_defaults(func=_cmd_ingest)

    p_ask = sub.add_parser("ask", help="ask a grounded, cited question")
    p_ask.add_argument("question", help="the question to answer from the ingested corpus")
    p_ask.add_argument("--k", type=int, default=5, help="top-k child chunks to retrieve")
    p_ask.set_defaults(func=_cmd_ask)

    args = parser.parse_args(argv)
    func: object = args.func
    assert callable(func)
    return int(func(args))


if __name__ == "__main__":
    raise SystemExit(main())
