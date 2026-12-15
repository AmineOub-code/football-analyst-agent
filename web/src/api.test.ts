import { describe, expect, it } from "vitest";
import { parseSSE } from "./api";

describe("parseSSE", () => {
  it("découpe les événements et garde le reste incomplet", () => {
    const { events, rest } = parseSSE('event: step\r\ndata: {"a":1}\r\n\r\nevent: answer\r\ndata: {"b"');
    expect(events).toEqual([{ event: "step", data: '{"a":1}' }]);
    expect(rest).toBe('event: answer\ndata: {"b"');
  });

  it("joint les lignes data multiples", () => {
    const { events } = parseSSE("event: x\ndata: ligne1\ndata: ligne2\n\n");
    expect(events[0].data).toBe("ligne1\nligne2");
  });

  it("ignore les commentaires et les blocs vides", () => {
    const { events } = parseSSE(": ping\n\n\n\n");
    expect(events).toHaveLength(0);
  });
});
