import type { AgentEvent, ShotMapData } from "./types";

/** Découpe un flux Server-Sent Events en événements complets (gère \n et \r\n). */
export function parseSSE(buffer: string): { events: { event: string; data: string }[]; rest: string } {
  const normalized = buffer.replace(/\r\n/g, "\n");
  const blocks = normalized.split("\n\n");
  const rest = blocks.pop() ?? "";
  const events = blocks
    .map((block) => {
      let event = "message";
      const data: string[] = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
      }
      return { event, data: data.join("\n") };
    })
    .filter((e) => e.data.length > 0);
  return { events, rest };
}

export async function streamChat(
  question: string,
  history: { role: string; content: string }[],
  onEvent: (e: AgentEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({ question, history }),
    signal,
  });
  if (!res.ok || !res.body) throw new Error(`Erreur HTTP ${res.status}`);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const { events, rest } = parseSSE(buffer);
    buffer = rest;
    for (const e of events) onEvent({ event: e.event, data: JSON.parse(e.data) } as AgentEvent);
  }
}

export async function getExamples(): Promise<string[]> {
  const res = await fetch("/api/examples");
  return res.ok ? res.json() : [];
}

export async function predictXg(x: number, y: number, body_part: string): Promise<{ xg: number; distance_yards: number }> {
  const res = await fetch("/api/xg", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ x, y, body_part }),
  });
  if (!res.ok) throw new Error(`Erreur HTTP ${res.status}`);
  return res.json();
}

export async function getShots(params: Record<string, string>): Promise<ShotMapData> {
  const res = await fetch(`/api/shots?${new URLSearchParams(params)}`);
  if (!res.ok) throw new Error(`Erreur HTTP ${res.status}`);
  return res.json();
}
