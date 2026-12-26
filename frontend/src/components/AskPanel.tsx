import { useCallback, useState, type FormEvent } from "react";
import { ApiError, askMatch } from "../api/client";
import { useVoiceAsk } from "../hooks/useVoiceAsk";

interface AskPanelProps {
  matchId: string;
}

interface QAItem {
  id: number;
  question: string;
  answer: string;
}

const STARTER_CHIPS = [
  "Who is the top scorer?",
  "What is the current run rate?",
  "Who has the most wickets?",
];

export function AskPanel({ matchId }: AskPanelProps) {
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<QAItem[]>([]);

  const {
    isSupported: voiceSupported,
    isListening,
    voiceError,
    startListening,
    stopListening,
    ttsSupported,
    readAloud,
    setReadAloud,
    speak,
  } = useVoiceAsk();

  const submitQuestion = useCallback(
    async (rawQuestion: string) => {
      const q = rawQuestion.trim();
      if (!q || asking) return;
      setQuestion(q);
      setAsking(true);
      setError(null);
      try {
        const res = await askMatch(matchId, q);
        const item: QAItem = {
          id: Date.now(),
          question: q,
          answer: res.answer,
        };
        setHistory((prev) => [item, ...prev].slice(0, 10));
        setQuestion("");
        speak(res.answer);
      } catch (err) {
        if (err instanceof ApiError) {
          setError(err.message);
        } else {
          setError("Could not reach Ask the Match. Try again.");
        }
      } finally {
        setAsking(false);
      }
    },
    [matchId, asking, speak]
  );

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void submitQuestion(question);
  };

  const handleMicClick = () => {
    if (isListening) {
      stopListening();
      return;
    }
    startListening((transcript) => {
      setQuestion(transcript);
      void submitQuestion(transcript);
    });
  };

  return (
    <section
      aria-label="Ask the Match"
      className="flex flex-col rounded-2xl border border-slate-800 bg-slate-900/50 p-4"
    >
      <div className="mb-3 flex items-center justify-between gap-2">
        <div>
          <h2 className="text-xs font-bold uppercase tracking-wider text-slate-300">
            Ask the Match
          </h2>
          <p className="mt-0.5 text-[11px] text-slate-400">
            Grounded strictly in live DB stats
          </p>
        </div>

        {ttsSupported && (
          <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950/70 px-2 py-1 text-[11px] text-slate-300">
            <input
              type="checkbox"
              checked={readAloud}
              onChange={(e) => setReadAloud(e.target.checked)}
              className="h-3.5 w-3.5 accent-emerald-500"
            />
            <span>Read aloud</span>
          </label>
        )}
      </div>

      {/* Starter chips */}
      <div className="mb-3 flex flex-wrap gap-1.5">
        {STARTER_CHIPS.map((chip) => (
          <button
            key={chip}
            type="button"
            disabled={asking}
            onClick={() => void submitQuestion(chip)}
            className="rounded-full border border-slate-700 bg-slate-950/70 px-2.5 py-1 text-[11px] font-medium text-slate-300 transition hover:border-sky-500/50 hover:bg-sky-500/10 hover:text-sky-200 disabled:opacity-50"
          >
            {chip}
          </button>
        ))}
      </div>

      {/* Input + Prominent Voice Mic Button */}
      <form onSubmit={handleSubmit} className="flex gap-2">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about score, batters, bowlers..."
          aria-label="Ask a question about the match"
          className="min-w-0 flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-xs text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500"
        />

        <button
          type="button"
          onClick={handleMicClick}
          disabled={!voiceSupported || asking}
          title={
            voiceSupported
              ? isListening
                ? "Stop listening"
                : "Ask by voice"
              : "Voice input not supported in this browser"
          }
          aria-label={isListening ? "Stop voice input" : "Ask by voice"}
          className={`inline-flex shrink-0 items-center justify-center rounded-xl border px-3 py-2.5 transition disabled:cursor-not-allowed disabled:opacity-40 ${
            isListening
              ? "animate-pulse border-rose-500 bg-rose-500/20 text-rose-300"
              : "border-sky-500/40 bg-sky-500/10 text-sky-300 hover:bg-sky-500/20"
          }`}
        >
          <svg
            className="h-4 w-4"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
            <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
            <line x1="12" x2="12" y1="19" y2="22" />
          </svg>
        </button>

        <button
          type="submit"
          disabled={asking || !question.trim()}
          className="shrink-0 rounded-xl bg-sky-500 px-3.5 py-2.5 text-xs font-bold text-slate-950 transition hover:bg-sky-400 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {asking ? "..." : "Ask"}
        </button>
      </form>

      {isListening && (
        <p
          role="status"
          className="mt-2 flex items-center gap-2 text-xs font-semibold text-rose-300"
        >
          <span className="h-2 w-2 rounded-full bg-rose-500 animate-ping" />
          Listening... speak your cricket question
        </p>
      )}

      {(error || voiceError) && (
        <div
          role="alert"
          className="mt-2 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs font-medium text-rose-300"
        >
          {error || voiceError}
        </div>
      )}

      <div className="mt-3 max-h-64 space-y-2.5 overflow-y-auto pr-1">
        {asking && (
          <div
            className="animate-pulse rounded-xl border border-sky-500/20 bg-sky-500/5 p-3"
            aria-label="Computing grounded answer"
          >
            <div className="h-3 w-1/3 rounded bg-slate-800" />
            <div className="mt-2 h-3.5 w-full rounded bg-slate-800/80" />
          </div>
        )}

        {history.length === 0 && !asking ? (
          <p className="rounded-xl border border-dashed border-slate-800 py-5 text-center text-xs text-slate-400">
            Tap a starter chip, type, or use the mic to query live match stats.
          </p>
        ) : (
          history.map((item) => (
            <article
              key={item.id}
              className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs"
            >
              <p className="font-semibold text-sky-300">{item.question}</p>
              <p className="mt-1.5 leading-relaxed text-slate-200">
                {item.answer}
              </p>
            </article>
          ))
        )}
      </div>
    </section>
  );
}
