import { memo, useCallback, useState, type FormEvent } from "react";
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

export const AskPanel = memo(function AskPanel({ matchId }: AskPanelProps) {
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
      className="stadium-card flex flex-col p-4"
    >
      <div className="mb-2.5 flex items-center justify-between gap-2">
        <div>
          <h2 className="font-display text-xs font-bold uppercase tracking-wider text-[#F4F7F4]">
            Ask the Match
          </h2>
          <p className="mt-0.5 text-[11px] text-[#929F96]">
            Grounded strictly in live DB stats
          </p>
        </div>

        {ttsSupported && (
          <label className="flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg border border-[#26332B] bg-[#101713] px-2 py-1 text-[10px] font-medium text-[#929F96]">
            <input
              type="checkbox"
              checked={readAloud}
              onChange={(e) => setReadAloud(e.target.checked)}
              className="h-3 w-3 accent-[#B6FF5C]"
            />
            <span>Voice</span>
          </label>
        )}
      </div>

      {/* Pill-shaped suggested questions */}
      <div className="no-scrollbar mb-2.5 flex gap-1.5 overflow-x-auto pb-0.5">
        {STARTER_CHIPS.map((chip) => (
          <button
            key={chip}
            type="button"
            disabled={asking}
            onClick={() => void submitQuestion(chip)}
            className="shrink-0 rounded-full border border-[#26332B] bg-[#101713] px-2.5 py-1 text-[11px] font-medium text-[#929F96] transition-colors hover:border-[#36D99A]/60 hover:bg-[#36D99A]/10 hover:text-[#36D99A] disabled:opacity-45"
          >
            {chip}
          </button>
        ))}
      </div>

      {/* Input + Glowing #B6FF5C Voice Mic button */}
      <form onSubmit={handleSubmit} className="flex gap-2">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask score, top scorer, CRR..."
          aria-label="Ask a question about the match"
          className="min-w-0 flex-1 rounded-xl border border-[#26332B] bg-[#090D0B] px-3 py-2 text-xs text-[#F4F7F4] placeholder:text-[#929F96]/60 focus:border-[#B6FF5C] focus:outline-none focus:ring-1 focus:ring-[#B6FF5C]"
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
              ? "anim-live-pulse border-[#B6FF5C] bg-[#B6FF5C] text-[#090D0B]"
              : "border-[#B6FF5C]/40 bg-[#B6FF5C]/10 text-[#B6FF5C] hover:opacity-90"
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
          className="shrink-0 rounded-xl bg-[#36D99A] px-3 py-2 text-xs font-semibold text-[#090D0B] transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-45"
        >
          {asking ? "..." : "Ask"}
        </button>
      </form>

      {isListening && (
        <p
          role="status"
          className="mt-2 flex items-center gap-2 text-xs font-semibold text-[#B6FF5C]"
        >
          <span className="h-2 w-2 rounded-full bg-[#B6FF5C] anim-live-pulse" />
          Listening... speak your question
        </p>
      )}

      {(error || voiceError) && (
        <div
          role="alert"
          className="mt-2 rounded-xl border border-[#FF5C68]/40 bg-[#FF5C68]/10 px-3 py-1.5 text-xs font-medium text-[#FF5C68]"
        >
          {error || voiceError}
        </div>
      )}

      <div className="stadium-scroll mt-3 max-h-48 min-h-[84px] space-y-2 overflow-y-auto pr-1">
        {asking && (
          <div
            className="animate-pulse rounded-xl border border-[#36D99A]/30 bg-[#101713] p-2.5"
            aria-label="Computing grounded answer"
          >
            <div className="h-3 w-1/3 rounded bg-[#26332B]" />
            <div className="mt-1.5 h-3.5 w-full rounded bg-[#26332B]/70" />
          </div>
        )}

        {history.length === 0 && !asking ? (
          <p className="rounded-xl border border-dashed border-[#26332B] py-5 text-center text-xs text-[#929F96]">
            Tap a chip, type, or use the mic to query live stats.
          </p>
        ) : (
          history.map((item) => (
            <article
              key={item.id}
              className="rounded-xl border border-[#26332B] bg-[#101713] p-2.5 text-xs"
            >
              <p className="font-semibold text-[#B6FF5C]">{item.question}</p>
              <p className="mt-1 leading-relaxed text-[#F4F7F4]">
                {item.answer}
              </p>
            </article>
          ))
        )}
      </div>
    </section>
  );
});
