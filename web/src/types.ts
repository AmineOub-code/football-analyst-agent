export interface Shot {
  player: string;
  opponent: string;
  competition_label: string;
  match_date: string;
  minute: number;
  x: number;
  y: number;
  is_goal: boolean;
  shot_type: string;
  body_part: string;
  statsbomb_xg: number;
  xg_model: number;
}

export interface ShotMapData {
  title: string;
  summary: {
    shots: number;
    goals: number;
    xg_statsbomb: number;
    xg_model: number;
    goals_minus_xg: number;
    headers: number;
    penalties: number;
    avg_distance_yards: number | null;
  };
  shots: Shot[];
  other_matching_players?: string[];
}

export interface Verification {
  ok: boolean;
  checked: string[];
  supported: string[];
  derived: string[];
  unsupported: string[];
  note?: string;
}

export type Step =
  | { type: "llm"; latency_ms: number; input_tokens: number; output_tokens: number; tool_calls: { name: string; args: Record<string, unknown> }[] }
  | { type: "tool"; name: string; args: Record<string, unknown>; latency_ms: number; error: string | null }
  | ({ type: "verify" } & Verification);

export interface Answer {
  answer: string;
  verification: Verification | null;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  tools_used: string[];
}

export type AgentEvent =
  | { event: "step"; data: Step }
  | { event: "artifact"; data: ShotMapData }
  | { event: "answer"; data: Answer }
  | { event: "error"; data: { message: string } };

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  answer?: Answer;
  steps?: Step[];
  error?: string;
  pending?: boolean;
}
