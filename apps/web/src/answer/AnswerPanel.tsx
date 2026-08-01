// The AI answer panel renders the verified generation result as first-class trust states
// (ADR-025/047): each claim carries clickable inline citations and a surfaced confidence
// band, and abstention is a rendered, legible state — never an error or a blank. Claims are
// already verified when they reach here, so the panel only ever grows; it never retracts.

import { confidenceBand, type Answer } from "../answer";

export interface AnswerPanelProps {
  answer: Answer;
  /** Called with a citation's anchor id when the user clicks it — drives the reader. */
  onCite: (anchorId: string) => void;
}

const bandLabel = { high: "High", medium: "Medium", low: "Low" } as const;

export function AnswerPanel({ answer, onCite }: AnswerPanelProps) {
  if (answer.abstained) {
    return (
      <section className="answer" aria-label="AI answer">
        <p role="status" className="abstention">
          {answer.reason ?? "insufficient evidence in the available sources"}
        </p>
      </section>
    );
  }

  return (
    <section className="answer" aria-label="AI answer">
      <ol className="claims">
        {answer.claims.map((claim, i) => {
          const band = confidenceBand(claim.confidence);
          return (
            <li key={i} className="claim">
              <p className="claim-text">{claim.text}</p>
              <p className={`confidence ${band}`}>
                Confidence: <span>{bandLabel[band]}</span>
              </p>
              <ul className="citations" aria-label="Citations">
                {claim.citationAnchorIds.map((id, j) => (
                  <li key={id}>
                    <button
                      type="button"
                      onClick={() => onCite(id)}
                      aria-label={`View cited source ${j + 1} for this claim`}
                    >
                      Source {j + 1}
                    </button>
                  </li>
                ))}
              </ul>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
