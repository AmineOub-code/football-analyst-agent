import { useEffect, useRef, useState } from "react";
import { getExamples, streamChat } from "./api";
import { ShotMap, XgExplorer } from "./components/ShotMap";
import { Trace } from "./components/Trace";
import type { ChatMessage, ShotMapData } from "./types";

function VerifiedBadge({ msg }: { msg: ChatMessage }) {
  const v = msg.answer?.verification;
  if (!v || v.checked.length === 0) return null;
  return v.ok ? (
    <span className="badge ok" title={`Chiffres vérifiés : ${[...v.supported, ...v.derived].join(", ")}`}>
      ✓ {v.checked.length} chiffre{v.checked.length > 1 ? "s" : ""} vérifié{v.checked.length > 1 ? "s" : ""}
    </span>
  ) : (
    <span className="badge ko" title="Ces chiffres ne viennent d'aucun outil">
      ⚠ chiffres non sourcés : {v.unsupported.join(", ")}
    </span>
  );
}

export default function App() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [examples, setExamples] = useState<string[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [artifact, setArtifact] = useState<ShotMapData | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    getExamples().then(setExamples).catch(() => setExamples([]));
  }, []);
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const ask = async (question: string) => {
    if (!question.trim() || busy) return;
    const history = messages
      .filter((m) => !m.error && !m.pending)
      .map((m) => ({ role: m.role, content: m.content }))
      .slice(-8);
    setInput("");
    setBusy(true);
    setMessages((m) => [...m, { role: "user", content: question }, { role: "assistant", content: "", steps: [], pending: true }]);
    const update = (fn: (m: ChatMessage) => ChatMessage) =>
      setMessages((all) => [...all.slice(0, -1), fn(all[all.length - 1])]);
    try {
      await streamChat(question, history, (e) => {
        if (e.event === "step") update((m) => ({ ...m, steps: [...(m.steps ?? []), e.data] }));
        else if (e.event === "artifact") setArtifact(e.data);
        else if (e.event === "answer") update((m) => ({ ...m, content: e.data.answer, answer: e.data, pending: false }));
        else if (e.event === "error") update((m) => ({ ...m, error: e.data.message, pending: false }));
      });
    } catch (err) {
      update((m) => ({ ...m, error: `Impossible de joindre l'API (${(err as Error).message}).`, pending: false }));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="layout">
      <header>
        <div>
          <h1>Football Analyst Agent</h1>
          <p className="muted">
            Agent IA sur les données StatsBomb : PSG en Ligue 1 2021-2023, Coupe du monde 2022, Euro 2024.
            Chaque chiffre de la réponse est vérifié contre les données.
          </p>
          <p className="muted small">
            Données :{" "}
            <a href="https://github.com/statsbomb/open-data" target="_blank" rel="noreferrer">
              StatsBomb Open Data
            </a>
          </p>
        </div>
      </header>

      <main className="chat">
        <div className="messages">
          {messages.length === 0 && (
            <div className="empty">
              <p>Posez une question, par exemple :</p>
              <div className="examples">
                {examples.map((ex) => (
                  <button key={ex} onClick={() => ask(ex)}>
                    {ex}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m, i) => (
            <div key={i} className={`msg ${m.role}`}>
              {m.role === "assistant" && m.pending && (
                <div className="thinking">
                  <span className="dot" /> {m.steps?.length ? `${m.steps.length} étape(s)…` : "Réflexion…"}
                </div>
              )}
              {m.content && <div className="bubble">{m.content}</div>}
              {m.error && <div className="bubble error">{m.error}</div>}
              {m.role === "assistant" && !m.pending && <VerifiedBadge msg={m} />}
              {m.role === "assistant" && m.steps && m.steps.length > 0 && <Trace steps={m.steps} answer={m.answer} />}
            </div>
          ))}
          <div ref={bottom} />
        </div>
        <form
          className="composer"
          onSubmit={(e) => {
            e.preventDefault();
            ask(input);
          }}
        >
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ex. : Combien de passes décisives Messi en Ligue 1 2022/2023 ?"
            disabled={busy}
            aria-label="Question"
          />
          <button type="submit" disabled={busy || !input.trim()}>
            Envoyer
          </button>
        </form>
      </main>

      <aside className="side">
        {artifact ? <ShotMap data={artifact} /> : null}
        <XgExplorer />
      </aside>
    </div>
  );
}
