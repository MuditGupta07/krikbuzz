import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, postChat } from "../api/client";
import type { ChatMessage, User } from "../types";

interface ChatPanelProps {
  matchId: string;
  messages: ChatMessage[];
  loading: boolean;
  token: string | null;
  user: User | null;
  onRequireAuth: () => void;
}

export function ChatPanel({
  matchId,
  messages,
  loading,
  token,
  user,
  onRequireAuth,
}: ChatPanelProps) {
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!token || !user) {
      onRequireAuth();
      return;
    }
    const trimmed = text.trim();
    if (!trimmed) return;

    setSending(true);
    setError(null);
    try {
      await postChat(matchId, token, trimmed);
      setText("");
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 429) {
          setError("Slow down — max 5 messages per 10s");
        } else if (err.status === 422) {
          setError("Message blocked by AI moderation");
        } else if (err.status === 401) {
          setError("Please log in to send chat messages.");
          onRequireAuth();
        } else {
          setError(err.message);
        }
      } else {
        setError("Failed to send message. Please try again.");
      }
    } finally {
      setSending(false);
    }
  };

  return (
    <section
      aria-label="Live Fan Chat"
      className="flex h-[460px] flex-col rounded-2xl border border-slate-800 bg-slate-900/50 p-4 lg:h-[520px]"
    >
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-xs font-bold uppercase tracking-wider text-slate-300">
          Fan Chat
        </h2>
        <span className="text-[11px] text-slate-500">Moderated · 5/10s</span>
      </div>

      <div
        aria-live="polite"
        className="flex-1 space-y-2.5 overflow-y-auto pr-1"
      >
        {loading && messages.length === 0 ? (
          <div className="space-y-2.5 py-2" aria-label="Loading chat messages">
            {[0, 1, 2].map((i) => (
              <div key={i} className="animate-pulse space-y-1">
                <div className="h-3 w-20 rounded bg-slate-800" />
                <div className="h-8 w-4/5 rounded-xl bg-slate-800/80" />
              </div>
            ))}
          </div>
        ) : messages.length === 0 ? (
          <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-slate-800 px-4 text-center">
            <p className="text-xs text-slate-400">
              No chat messages yet. Say hello to fellow fans!
            </p>
          </div>
        ) : (
          messages.map((msg) => {
            const isMine = user && msg.user_id === user.id;
            return (
              <div
                key={msg.id}
                className={`flex flex-col ${isMine ? "items-end" : "items-start"}`}
              >
                <span className="mb-0.5 px-1 text-[10px] font-semibold text-slate-400">
                  {msg.user_name}
                </span>
                <p
                  className={`max-w-[85%] break-words rounded-2xl px-3 py-2 text-xs leading-relaxed ${
                    isMine
                      ? "bg-emerald-500/20 text-emerald-100 border border-emerald-500/30"
                      : "bg-slate-800/90 text-slate-100"
                  }`}
                >
                  {msg.text}
                </p>
              </div>
            );
          })
        )}
        <div ref={endRef} />
      </div>

      {error && (
        <div
          role="alert"
          className="mt-2 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs font-medium text-rose-300"
        >
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="mt-3 flex gap-2">
        <input
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={user ? "Cheer for your team..." : "Log in to chat..."}
          maxLength={500}
          aria-label="Chat message"
          className="min-w-0 flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
        />
        <button
          type="submit"
          disabled={sending || (user !== null && !text.trim())}
          className="shrink-0 rounded-xl bg-emerald-500 px-3.5 py-2 text-xs font-bold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {user ? (sending ? "..." : "Send") : "Login"}
        </button>
      </form>
    </section>
  );
}
