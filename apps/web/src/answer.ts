// The web mirror of the verified generation result (ADR-015/047). Claims arrive here only
// once they have passed the L1+L2/L3 gate — the panel grows as evidence is confirmed and
// never renders then retracts. Abstention and confidence are first-class states, not errors.

export interface VerifiedClaim {
  text: string;
  citationAnchorIds: string[];
  // Surfaced confidence comes from the grounding gate, never a retrieval/rerank score
  // (§7.5) — 0..1, rendered as a legible band, not a raw number.
  confidence: number;
}

export interface Answer {
  abstained: boolean;
  claims: VerifiedClaim[];
  reason: string | null;
}

export type ConfidenceBand = "high" | "medium" | "low";

/** Map a gate confidence to a legible band for display (surfaced, not hidden). */
export function confidenceBand(confidence: number): ConfidenceBand {
  if (confidence >= 0.85) return "high";
  if (confidence >= 0.6) return "medium";
  return "low";
}
