import { memo, useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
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

const MAX_RENDERED_MESSAGES = 100;

const CRICKET_REACTIONS: { text: string; ariaLabel: string }[] = [
  { text: "4️⃣ FOUR!", ariaLabel: "React with FOUR" },
  { text: "6️⃣ SIX!", ariaLabel: "React with SIX" },
  { text: "💀 WICKET!", ariaLabel: "React with WICKET" },
  { text: "🙌 WIDE", ariaLabel: "React with WIDE" },
  { text: "🚨 NO BALL", ariaLabel: "React with NO BALL" },
  { text: "🔥 WHAT A BALL!", ariaLabel: "React with WHAT A BALL" },
  { text: "😄", ariaLabel: "React with smiling emoji" },
  { text: "🤩", ariaLabel: "React with star-struck emoji" },
  { text: "😱", ariaLabel: "React with shocked emoji" },
  { text: "😭", ariaLabel: "React with crying emoji" },
  { text: "😡", ariaLabel: "React with angry emoji" },
  { text: "👏", ariaLabel: "React with clapping emoji" },
];

const USERNAME_COLORS = [
  "text-[#B6FF5C]",
  "text-[#36D99A]",
  "text-sky-300",
  "text-amber-300",
  "text-purple-300",
  "text-pink-300",
  "text-cyan-300",
];

function getUsernameColor(seed: string): string {
  let hash = 0;
  for (let i = 0; i < seed.length; i += 1) {
    hash = (hash * 31 + seed.charCodeAt(i)) >>> 0;
  }
  return USERNAME_COLORS[hash % USERNAME_COLORS.length];
}

export const ChatPanel = memo(function ChatPanel({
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

  const visibleMessages = useMemo(
    () => messages.slice(-MAX_RENDERED_MESSAGES),
    [messages]
  );

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [visibleMessages.length]);

  const sendText = useCallback(
    async (raw: string, clearInput: boolean) => {
      if (!token || !user) {
        onRequireAuth();
        return;
      }
      const trimmed = raw.trim();
      if (!trimmed || sending) return;

      setSending(true);
      setError(null);
      try {
        await postChat(matchId, token, trimmed);
        if (clearInput) setText("");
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
    },
    [matchId, token, user, sending, onRequireAuth]
  );

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void sendText(text, true);
  };

  const handleReaction = (reactionText: string) => {
    if (!token || !user) {
      onRequireAuth();
      return;
    }
    if (text.trim().length > 0) {
      setText((prev) => `${prev.trimEnd()} ${reactionText}`.slice(0, 500));
    } else {
      void sendText(reactionText, false);
    }
  };

  return (
    <section
      aria-label="Live Fan Chat"
      className="stadium-card flex h-[430px] flex-col p-4 lg:h-[400px]"
    >
      <div className="mb-2.5 flex items-center justify-between gap-2">
        <h2 className="font-display text-xs font-bold uppercase tracking-wider text-[#F4F7F4]">
          Fan Chat
        </h2>
        <span className="text-[11px] text-[#929F96]">Moderated · 5/10s</span>
      </div>

      {/* Compact Twitch/Discord-style message list */}
      <div
        aria-live="polite"
        className="stadium-scroll flex-1 space-y-1.5 overflow-y-auto pr-1"
      >
        {loading && visibleMessages.length === 0 ? (
          <div className="space-y-2 py-2" aria-label="Loading chat messages">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="animate-pulse">
                <div className="h-6 w-4/5 rounded-lg bg-[#101713]" />
              </div>
            ))}
          </div>
        ) : visibleMessages.length === 0 ? (
          <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-[#26332B] px-4 text-center">
            <p className="text-xs text-[#929F96]">
              No chat messages yet. Drop a reaction below!
            </p>
          </div>
        ) : (
          visibleMessages.map((msg) => (
            <div
              key={msg.id}
              className="rounded-lg bg-[#101713]/80 px-2.5 py-1.5 text-xs leading-relaxed"
            >
              <span
                className={`mr-1.5 font-semibold ${getUsernameColor(
                  msg.user_id || msg.user_name
                )}`}
              >
                {msg.user_name}:
              </span>
              <span className="break-words text-[#F4F7F4]">{msg.text}</span>
            </div>
          ))
        )}
        <div ref={endRef} />
      </div>

      {error && (
        <div
          role="alert"
          className="mt-2 rounded-xl border border-[#FF5C68]/40 bg-[#FF5C68]/10 px-3 py-1.5 text-xs font-medium text-[#FF5C68]"
        >
          {error}
        </div>
      )}

      {/* Quick Cricket-Reaction Bar */}
      <div
        className="no-scrollbar mt-2.5 flex items-center gap-1.5 overflow-x-auto pb-1"
        aria-label="Quick cricket reactions"
      >
        {CRICKET_REACTIONS.map((item) => (
          <button
            key={item.text}
            type="button"
            disabled={sending}
            aria-label={item.ariaLabel}
            onClick={() => handleReaction(item.text)}
            className="shrink-0 rounded-full border border-[#26332B] bg-[#101713] px-2.5 py-1 text-[11px] font-semibold text-[#F4F7F4] transition-colors hover:border-[#B6FF5C]/60 hover:bg-[#B6FF5C]/10 hover:text-[#B6FF5C] disabled:opacity-45"
          >
            {item.text}
          </button>
        ))}
      </div>

      <form onSubmit={handleSubmit} className="mt-1.5 flex gap-2">
        <input
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={user ? "Say something to the crowd..." : "Log in to chat..."}
          maxLength={500}
          aria-label="Chat message"
          className="min-w-0 flex-1 rounded-xl border border-[#26332B] bg-[#090D0B] px-3 py-2 text-xs text-[#F4F7F4] placeholder:text-[#929F96]/60 focus:border-[#B6FF5C] focus:outline-none focus:ring-1 focus:ring-[#B6FF5C]"
        />
        <button
          type="submit"
          disabled={sending || (user !== null && !text.trim())}
          className="shrink-0 rounded-xl bg-[#B6FF5C] px-3.5 py-2 text-xs font-semibold text-[#090D0B] transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-45"
        >
          {user ? (sending ? "..." : "Send") : "Login"}
        </button>
      </form>
    </section>
  );
});
