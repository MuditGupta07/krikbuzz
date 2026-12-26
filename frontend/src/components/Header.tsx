import { memo } from "react";
import type { ConnectionStatus, MatchSummary, User } from "../types";

interface HeaderProps {
  match: MatchSummary | null;
  connectionStatus: ConnectionStatus;
  user: User | null;
  onOpenAuth: () => void;
  onLogout: () => void;
  onSimulate: () => void;
  simulating: boolean;
}

const STATUS_STYLES: Record<
  ConnectionStatus,
  { dot: string; text: string; border: string; label: string }
> = {
  connected: {
    dot: "bg-[#B6FF5C] anim-live-pulse",
    text: "text-[#B6FF5C]",
    border: "border-[#B6FF5C]/30 bg-[#B6FF5C]/10",
    label: "LIVE",
  },
  reconnecting: {
    dot: "bg-amber-400 anim-live-pulse",
    text: "text-amber-300",
    border: "border-amber-500/30 bg-amber-500/10",
    label: "SYNCING",
  },
  error: {
    dot: "bg-[#FF5C68]",
    text: "text-[#FF5C68]",
    border: "border-[#FF5C68]/30 bg-[#FF5C68]/10",
    label: "OFFLINE",
  },
};

export const Header = memo(function Header({
  match,
  connectionStatus,
  user,
  onOpenAuth,
  onLogout,
  onSimulate,
  simulating,
}: HeaderProps) {
  const badge = STATUS_STYLES[connectionStatus];

  return (
    <header className="sticky top-0 z-30 border-b border-[#26332B] bg-[#090D0B]/90 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-[1440px] items-center justify-between gap-2 px-3 sm:px-5">
        <div className="flex min-w-0 items-center gap-2.5">
          <div className="flex items-center gap-2">
            <span
              className="font-display inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[#B6FF5C] text-xs font-bold tracking-tight text-[#090D0B]"
              aria-hidden="true"
            >
              KB
            </span>
            <span className="font-display truncate text-base font-bold tracking-tight text-[#F4F7F4] sm:text-lg">
              Krikbuzz <span className="text-[#B6FF5C]">Live</span>
            </span>
          </div>
          {match && (
            <span className="hidden truncate rounded-md border border-[#26332B] bg-[#141D18] px-2.5 py-0.5 text-xs font-medium text-[#929F96] md:inline-block">
              {match.title}
            </span>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <div
            className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold tracking-wider ${badge.border}`}
            aria-label={`Connection status: ${badge.label}`}
          >
            <span className={`h-2 w-2 rounded-full ${badge.dot}`} />
            <span className={badge.text}>{badge.label}</span>
          </div>

          {user?.role === "admin" && (
            <button
              type="button"
              onClick={onSimulate}
              disabled={simulating}
              className="hidden rounded-lg border border-[#36D99A]/40 bg-[#36D99A]/10 px-2.5 py-1.5 text-xs font-semibold text-[#36D99A] transition-opacity hover:opacity-85 disabled:opacity-50 sm:inline-flex"
            >
              {simulating ? "Bowling..." : "Simulate Ball"}
            </button>
          )}

          {user ? (
            <div className="flex items-center gap-1.5">
              <span className="hidden items-center gap-1.5 rounded-lg border border-[#26332B] bg-[#141D18] px-2.5 py-1 text-xs text-[#F4F7F4] sm:inline-flex">
                <span className="max-w-[96px] truncate font-medium">
                  {user.name}
                </span>
                <span
                  className={`rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${
                    user.role === "admin"
                      ? "bg-amber-400/20 text-amber-300"
                      : "bg-[#B6FF5C]/15 text-[#B6FF5C]"
                  }`}
                >
                  {user.role}
                </span>
              </span>
              <button
                type="button"
                onClick={onLogout}
                className="rounded-lg border border-[#26332B] bg-[#141D18] px-2.5 py-1.5 text-xs font-medium text-[#929F96] transition-colors hover:text-[#F4F7F4]"
              >
                Logout
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={onOpenAuth}
              className="rounded-lg bg-[#B6FF5C] px-3 py-1.5 text-xs font-semibold text-[#090D0B] transition-opacity hover:opacity-90"
            >
              Login
            </button>
          )}
        </div>
      </div>
    </header>
  );
});
