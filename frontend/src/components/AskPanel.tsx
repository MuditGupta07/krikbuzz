import { memo, useCallback, useState, type FormEvent } from "react";
import { ApiError, askMatch } from "../api/client";
import { useVoiceAsk } from "../hooks/useVoiceAsk";
import type { LanguageCode } from "../types";

interface AskPanelProps {
  matchId: string;
  language: LanguageCode;
}

interface QAItem {
  id: number;
  question: string;
  answer: string;
}

const STARTER_CHIPS: Record<LanguageCode, string[]> = {
  en: [
    "Which over was the most expensive?",
    "Compare the top 2 batters' strike rates",
    "How many boundaries in the last 3 overs?",
  ],
  hinglish: [
    "Sabse mehenga over kaunsa tha?",
    "Top 2 batters ka strike rate compare karo",
    "Last 3 overs mein kitni boundaries lagi?",
  ],
  hi: [
    "सबसे महंगा ओवर कौन सा था?",
    "शीर्ष 2 बल्लेबाज़ों के स्ट्राइक रेट की तुलना करें",
    "पिछले 3 ओवर में कितनी बाउंड्री लगीं?",
  ],
};

export const AskPanel = memo(function AskPanel({
  matchId,
  language,
}: AskPanelProps) {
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
  } = useVoiceAsk(language);

  const submitQuestion = useCallback(
    async (rawQuestion: string) => {
      const q = rawQuestion.trim();
      if (!q || asking) return;
      setQuestion(q);
      setAsking(true);
      setError(null);
      try {
        const res = await askMatch(matchId, q, language);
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
    [matchId, language, asking, speak]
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

  const chips = STARTER_CHIPS[language];

  return (
    <section aria-label="Ask the Match" className="stadium-card flex flex-col p-4">
      <div className="mb-2.5 flex items-center justify-between gap-2">
        <div>
          <h2 className="font-display text-xs font-bold uppercase tracking-wider text-kb-text">
            Ask the Match · Analyst
          </h2>
          <p className="mt-0.5 text-[11px] text-kb-muted">
            Grounded strictly in live DB stats ({language.toUpperCase()})
          </p>
        </div>

        {ttsSupported && (
          <label className="flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg border border-kb-border bg-kb-bg-alt px-2 py-1 text-[10px] font-medium text-kb-muted">
            <input
              type="checkbox"
              checked={readAloud}
              onChange={(e) => setReadAloud(e.target.checked)}
              className="h-3 w-3 accent-kb-accent"
            />
            <span>Voice</span>
          </label>
        )}
      </div>

      {/* Pill-shaped suggested questions */}
      <div className="no-scrollbar mb-2.5 flex gap-1.5 overflow-x-auto pb-0.5">
        {chips.map((chip) => (
          <button
            key={chip}
            type="button"
            disabled={asking}
            onClick={() => void submitQuestion(chip)}
            className="shrink-0 rounded-full border border-kb-border bg-kb-bg-alt px-2.5 py-1 text-[11px] font-medium text-kb-muted transition-colors hover:border-kb-secondary/60 hover:bg-kb-secondary/10 hover:text-kb-secondary disabled:opacity-45"
          >
            {chip}
          </button>
        ))}
      </div>

      {/* Input + Glowing Voice Mic button */}
      <form onSubmit={handleSubmit} className="flex gap-2">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask tactical or stat questions..."
          aria-label="Ask a question about the match"
          className="min-w-0 flex-1 rounded-xl border border-kb-border bg-kb-bg px-3 py-2 text-xs text-kb-text placeholder:text-kb-muted/70 focus:border-kb-accent focus:outline-none focus:ring-1 focus:ring-kb-accent"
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
          className={`inline-flex shrink-0 items-center justify-center rounded-xl border px-3 py-2 transition-opacity disabled:cursor-not-allowed disabled:opacity-40 ${
            isListening
              ? "anim-live-pulse border-kb-accent bg-kb-accent text-kb-accent-fg"
              : "border-kb-accent/40 bg-kb-accent/10 text-kb-accent hover:opacity-90"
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
          className="shrink-0 rounded-xl bg-kb-secondary px-3 py-2 text-xs font-semibold text-kb-secondary-fg transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-45"
        >
          {asking ? "..." : "Ask"}
        </button>
      </form>

      {isListening && (
        <p
          role="status"
          className="mt-2 flex items-center gap-2 text-xs font-semibold text-kb-accent"
        >
          <span className="h-2 w-2 rounded-full bg-kb-accent anim-live-pulse" />
          Listening ({language === "hi" ? "hi-IN" : "en-IN"})...
        </p>
      )}

      {(error || voiceError) && (
        <div
          role="alert"
          className="mt-2 rounded-xl border border-kb-danger/40 bg-kb-danger/10 px-3 py-1.5 text-xs font-medium text-kb-danger"
        >
          {error || voiceError}
        </div>
      )}

      <div className="stadium-scroll mt-3 max-h-48 min-h-[84px] space-y-2 overflow-y-auto pr-1">
        {asking && (
          <div
            className="animate-pulse rounded-xl border border-kb-secondary/30 bg-kb-bg-alt p-2.5"
            aria-label="Computing grounded answer"
          >
            <div className="h-3 w-1/3 rounded bg-kb-border" />
            <div className="mt-1.5 h-3.5 w-full rounded bg-kb-border/70" />
          </div>
        )}

        {history.length === 0 && !asking ? (
          <p className="rounded-xl border border-dashed border-kb-border py-5 text-center text-xs text-kb-muted">
            Ask comparative stats, tactical trends, or tap a chip.
          </p>
        ) : (
          history.map((item) => (
            <article
              key={item.id}
              className="rounded-xl border border-kb-border bg-kb-bg-alt p-2.5 text-xs"
            >
              <p className="font-semibold text-kb-accent">{item.question}</p>
              <p className="mt-1 leading-relaxed text-kb-text">{item.answer}</p>
            </article>
          ))
        )}
      </div>
    </section>
  );
});
