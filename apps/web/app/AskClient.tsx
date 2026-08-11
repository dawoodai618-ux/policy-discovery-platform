"use client";

// The search-and-ask surface. It streams, so the ADR-047 ordering guarantee is visible here:
// sources land first as real provenance, verified claims append one at a time, and abstention is a
// rendered state with its own live region rather than an empty result.
//
// The component holds no verification logic and must not acquire any. Everything it receives has
// already passed L1+L2/L3 server-side, which is exactly why there is no "checking…" state per
// claim: a claim either exists (verified) or does not exist yet.
//
// Live regions are chosen for what they announce, not decoratively. Claims arrive in a polite
// region so a screen-reader user is told the answer is growing without losing their place;
// abstention uses `role="status"` because it is the *result*, not progress.

import { useCallback, useRef, useState } from "react";

import type { ApiClaim, ApiPassage } from "../src/api/client";
import { ApiError, search as searchApi } from "../src/api/client";
import { askStream } from "../src/api/stream";

const DEV_SESSION = process.env.NEXT_PUBLIC_DEV_SESSION ?? "dev-session";

type Phase = "idle" | "streaming" | "done" | "error";

function confidenceBandLabel(confidence: number | null): string {
  if (confidence === null) return "unrated";
  if (confidence >= 0.85) return "high confidence";
  if (confidence >= 0.6) return "medium confidence";
  return "low confidence";
}

export function AskClient() {
  const [query, setQuery] = useState("");
  const [phase, setPhase] = useState<Phase>("idle");
  const [sources, setSources] = useState<string[]>([]);
  const [claims, setClaims] = useState<ApiClaim[]>([]);
  const [abstention, setAbstention] = useState<string | null>(null);
  const [results, setResults] = useState<ApiPassage[]>([]);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const submit = useCallback(
    async (event: React.FormEvent) => {
      event.preventDefault();
      if (!query.trim()) return;

      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      setPhase("streaming");
      setSources([]);
      setClaims([]);
      setAbstention(null);
      setError(null);
      setResults([]);

      // Search runs alongside the answer so the user always has browsable evidence, including
      // when the answer abstains — an abstention with no way forward is a dead end.
      searchApi(DEV_SESSION, query)
        .then((r) => setResults(r.passages))
        .catch(() => setResults([]));

      await askStream(
        DEV_SESSION,
        query,
        {
          onSources: setSources,
          onClaim: (claim) => setClaims((prev) => [...prev, claim]),
          onAbstention: setAbstention,
          onComplete: () => setPhase("done"),
          onError: (err) => {
            setError(
              err instanceof ApiError && err.status === 429
                ? "Your usage quota is exhausted. Try again later."
                : err.message,
            );
            setPhase("error");
          },
        },
        { signal: controller.signal },
      );
    },
    [query],
  );

  return (
    <>
      <h1>Ask a question of the policy corpus</h1>

      <form className="ask-form" onSubmit={submit}>
        <div>
          <label htmlFor="q">Your question</label>
          <input
            id="q"
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="What was the fiscal deficit in 2023?"
            autoComplete="off"
          />
        </div>
        <button type="submit" disabled={phase === "streaming" || !query.trim()}>
          {phase === "streaming" ? "Answering…" : "Ask"}
        </button>
      </form>

      <p className="status-line" role="status">
        {phase === "streaming" && "Retrieving sources and verifying claims…"}
        {phase === "done" && claims.length > 0 && `${claims.length} verified claim(s).`}
        {phase === "idle" && "Answers are shown only after each claim passes verification."}
      </p>

      {error && (
        <div className="panel" role="alert">
          <h2>Something went wrong</h2>
          <p>{error}</p>
        </div>
      )}

      {sources.length > 0 && (
        <section className="panel" aria-labelledby="sources-h">
          <h2 id="sources-h">Sources consulted</h2>
          {/* Disclosed before any claim — real, checkable provenance rather than a spinner. */}
          <ul>
            {sources.map((anchor) => (
              <li key={anchor}>
                <a href={`/reader/${encodeURIComponent(anchor)}`}>{anchor}</a>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="panel" aria-labelledby="answer-h">
        <h2 id="answer-h">Answer</h2>
        <div aria-live="polite" aria-relevant="additions">
          {claims.map((claim, index) => (
            <article className="claim" key={`${claim.text}-${index}`}>
              <p>{claim.text}</p>
              <p className="claim__cite">
                <span className="status-line">{confidenceBandLabel(claim.confidence)} · </span>
                {claim.citation_anchor_ids.map((anchor) => (
                  <a key={anchor} href={`/reader/${encodeURIComponent(anchor)}`}>
                    {anchor}
                  </a>
                ))}
              </p>
            </article>
          ))}
        </div>

        {abstention && (
          // A rendered state, not an empty panel (ADR-047).
          <p className="abstention" role="status">
            <strong>No answer given.</strong> {abstention}
          </p>
        )}

        {phase === "idle" && !abstention && claims.length === 0 && (
          <p className="status-line">Ask a question to see verified, cited claims here.</p>
        )}
      </section>

      {results.length > 0 && (
        <section className="panel" aria-labelledby="results-h">
          <h2 id="results-h">Matching passages</h2>
          <ul>
            {results.map((passage) => (
              <li key={passage.id}>
                <a href={`/reader/${encodeURIComponent(passage.id)}`}>
                  {passage.text.slice(0, 160)}
                </a>
                <span className="status-line">
                  {" "}
                  — {passage.kind}, parse v{passage.parse_version}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
