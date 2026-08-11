// SSE client for the claim-by-claim answer stream (ADR-047).
//
// The ordering guarantee is the server's: sources are disclosed before any claim, and a claim is
// only emitted after it clears L1+L2/L3. The client's job is to *not undo* it. Two consequences
// shape this module:
//
//  * There is no "draft claim" state. Every claim that reaches `onClaim` is already verified, so
//    the UI has nothing provisional to paint and cannot show-then-retract.
//  * Abstention is an event, not the absence of events. A stream that ends without claims and
//    without an abstention is a transport failure, and is surfaced as one rather than rendered as
//    a silent empty answer.
//
// EventSource cannot POST, and the query goes in a body, so this parses the SSE framing off a
// fetch stream directly. The framing is small and fully specified: events separated by a blank
// line, `event:` and `data:` fields.

import { API_BASE } from "./client";
import type { ApiClaim } from "./client";

export interface StreamHandlers {
  onDisclosure?: (notice: string) => void;
  onSources?: (anchorIds: string[]) => void;
  onClaim?: (claim: ApiClaim) => void;
  onAbstention?: (reason: string) => void;
  onComplete?: (modelStamp: string) => void;
  onError?: (error: Error) => void;
}

interface SseEvent {
  event: string;
  data: string;
}

/** Split a raw SSE buffer into complete events, returning the unparsed remainder. */
export function parseSseBuffer(buffer: string): { events: SseEvent[]; rest: string } {
  const events: SseEvent[] = [];
  const blocks = buffer.split("\n\n");
  // The final block may be a partial event still arriving; it is kept for the next chunk.
  const rest = blocks.pop() ?? "";

  for (const block of blocks) {
    let event = "message";
    const dataLines: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
    }
    if (dataLines.length > 0) events.push({ event, data: dataLines.join("\n") });
  }
  return { events, rest };
}

/** Dispatch one parsed SSE event to the handlers. Exported for direct testing. */
export function dispatchSseEvent(event: SseEvent, handlers: StreamHandlers): void {
  let payload: Record<string, unknown>;
  try {
    payload = JSON.parse(event.data) as Record<string, unknown>;
  } catch {
    return; // a malformed frame is dropped, never rendered as content
  }

  switch (event.event) {
    case "disclosure":
      handlers.onDisclosure?.(String(payload.notice ?? ""));
      break;
    case "sources":
      handlers.onSources?.((payload.anchor_ids as string[]) ?? []);
      break;
    case "claim":
      handlers.onClaim?.(payload as unknown as ApiClaim);
      break;
    case "abstention":
      handlers.onAbstention?.(String(payload.reason ?? ""));
      break;
    case "complete":
      handlers.onComplete?.(String(payload.model_stamp ?? ""));
      break;
  }
}

/** Stream one answer. Resolves when the stream completes or errors. */
export async function askStream(
  session: string,
  query: string,
  handlers: StreamHandlers,
  options: { topK?: number; signal?: AbortSignal } = {},
): Promise<void> {
  try {
    const response = await fetch(`${API_BASE}/v1/ask/stream`, {
      method: "POST",
      headers: { Authorization: `Bearer ${session}`, "Content-Type": "application/json" },
      body: JSON.stringify({ query, top_k: options.topK ?? 5 }),
      signal: options.signal,
    });
    if (!response.ok || !response.body) {
      throw new Error(`stream failed: ${response.status}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let sawTerminal = false;

    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const { events, rest } = parseSseBuffer(buffer);
      buffer = rest;
      for (const event of events) {
        if (event.event === "complete") sawTerminal = true;
        dispatchSseEvent(event, handlers);
      }
    }

    // A stream that stops without its terminal event was truncated. Reporting it as an error
    // rather than as a finished answer is what stops a partial answer reading as a complete one.
    if (!sawTerminal) {
      handlers.onError?.(new Error("stream ended without a terminal event"));
    }
  } catch (error) {
    if ((error as Error)?.name === "AbortError") return;
    handlers.onError?.(error as Error);
  }
}
