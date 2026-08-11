// The SSE client must not undo the server's ADR-047 ordering guarantee.
//
// The server emits sources before any claim and only emits claims that have already passed
// L1+L2/L3. A client can still break the guarantee by rendering a partial frame as content, by
// treating a truncated stream as a finished answer, or by silently swallowing an abstention. These
// tests pin all three.

import { describe, expect, it, vi } from "vitest";

import { dispatchSseEvent, parseSseBuffer } from "./stream";

describe("parseSseBuffer", () => {
  it("parses complete events and keeps a partial one buffered", () => {
    const raw =
      'event: sources\ndata: {"anchor_ids":["a1"]}\n\n' +
      'event: claim\ndata: {"text":"x"}\n\n' +
      "event: complete\ndata: {";

    const { events, rest } = parseSseBuffer(raw);

    expect(events.map((e) => e.event)).toEqual(["sources", "claim"]);
    // The half-arrived frame is held back rather than parsed — a partial claim must never render.
    expect(rest).toBe("event: complete\ndata: {");
  });

  it("returns nothing from a buffer with no complete event", () => {
    expect(parseSseBuffer('event: claim\ndata: {"te').events).toEqual([]);
  });
});

describe("dispatchSseEvent", () => {
  it("routes each event type to its handler", () => {
    const handlers = {
      onDisclosure: vi.fn(),
      onSources: vi.fn(),
      onClaim: vi.fn(),
      onAbstention: vi.fn(),
      onComplete: vi.fn(),
    };

    dispatchSseEvent({ event: "disclosure", data: '{"notice":"n"}' }, handlers);
    dispatchSseEvent({ event: "sources", data: '{"anchor_ids":["a1","a2"]}' }, handlers);
    dispatchSseEvent(
      { event: "claim", data: '{"text":"c","citation_anchor_ids":["a1"],"confidence":0.9}' },
      handlers,
    );
    dispatchSseEvent({ event: "abstention", data: '{"reason":"no evidence"}' }, handlers);
    dispatchSseEvent({ event: "complete", data: '{"model_stamp":"local:..."}' }, handlers);

    expect(handlers.onDisclosure).toHaveBeenCalledWith("n");
    expect(handlers.onSources).toHaveBeenCalledWith(["a1", "a2"]);
    expect(handlers.onClaim).toHaveBeenCalledWith(
      expect.objectContaining({ text: "c", citation_anchor_ids: ["a1"] }),
    );
    expect(handlers.onAbstention).toHaveBeenCalledWith("no evidence");
    expect(handlers.onComplete).toHaveBeenCalledWith("local:...");
  });

  it("drops a malformed frame instead of rendering it", () => {
    const onClaim = vi.fn();
    dispatchSseEvent({ event: "claim", data: "not json" }, { onClaim });
    expect(onClaim).not.toHaveBeenCalled();
  });

  it("ignores an unknown event type rather than guessing at it", () => {
    const handlers = { onClaim: vi.fn(), onAbstention: vi.fn() };
    dispatchSseEvent({ event: "something-new", data: "{}" }, handlers);
    expect(handlers.onClaim).not.toHaveBeenCalled();
    expect(handlers.onAbstention).not.toHaveBeenCalled();
  });
});

describe("event ordering as delivered to the UI", () => {
  it("delivers sources before any claim", () => {
    const seen: string[] = [];
    const raw =
      'event: sources\ndata: {"anchor_ids":["a1"]}\n\n' +
      'event: claim\ndata: {"text":"one","citation_anchor_ids":["a1"]}\n\n' +
      'event: claim\ndata: {"text":"two","citation_anchor_ids":["a1"]}\n\n' +
      'event: complete\ndata: {"model_stamp":"s"}\n\n';

    for (const event of parseSseBuffer(raw).events) {
      dispatchSseEvent(event, {
        onSources: () => seen.push("sources"),
        onClaim: () => seen.push("claim"),
        onComplete: () => seen.push("complete"),
      });
    }

    expect(seen).toEqual(["sources", "claim", "claim", "complete"]);
    expect(seen.indexOf("sources")).toBeLessThan(seen.indexOf("claim"));
  });

  it("surfaces an abstention as an event, never as an empty answer", () => {
    const seen: string[] = [];
    const raw =
      'event: sources\ndata: {"anchor_ids":[]}\n\n' +
      'event: abstention\ndata: {"reason":"insufficient evidence in the available sources"}\n\n' +
      'event: complete\ndata: {"model_stamp":"s"}\n\n';

    for (const event of parseSseBuffer(raw).events) {
      dispatchSseEvent(event, {
        onSources: () => seen.push("sources"),
        onClaim: () => seen.push("claim"),
        onAbstention: () => seen.push("abstention"),
        onComplete: () => seen.push("complete"),
      });
    }

    expect(seen).toEqual(["sources", "abstention", "complete"]);
    expect(seen).not.toContain("claim");
  });
});
