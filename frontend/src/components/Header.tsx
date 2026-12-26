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
  { dot: string; text: string; label: string }
> = {
  connected: {
    dot: "bg-emerald-400 animate-pulse",
    text: "text-emerald-300",
    label: "LIVE",
  },
  reconnecting: {
    dot: "bg-amber-400 animate-pulse",
    text: "text-amber-300",
    label: "RECONNECTING",
  },
  error: {
    dot: "bg-rose-500",
    text: "text-rose-300",
    label: "OFFLINE",
  },
};

export function Header({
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
    <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-slate-950/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-2 px-3 py-2.5 sm:px-5">
        <div className="flex min-w-0 items-center gap-2.5">
          <div className="flex items-center gap-1.5">
            <span
              className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-500 text-xs font-black text-slate-950 shadow-sm shadow-emerald-500/30"
              aria-hidden="true"
            >
              KB
            </span>
            <span className="text-base font-extrabold tracking-tight text-white sm:text-lg">
              Krikbuzz <span className="text-emerald-400">Live</span>
            </span>
          </div>
          {match && (
            <span className="hidden truncate rounded-md border border-slate-800 bg-slate-900 px-2 py-0.5 text-xs font-medium text-slate-300 md:inline-block">
              {match.title}
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          <div
            className="flex items-center gap-1.5 rounded-full border border-slate-800 bg-slate-900/90 px-2.5 py-1 text-[11px] font-semibold tracking-wide"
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
              className="rounded-lg border border-sky-500/40 bg-sky-500/10 px-2.5 py-1 text-xs font-semibold text-sky-300 transition hover:bg-sky-500/20 disabled:opacity-50"
            >
              {simulating ? "Bowling..." : "Simulate Ball"}
            </button>
          )}

          {user ? (
            <div className="flex items-center gap-1.5">
              <span className="hidden items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 text-xs text-slate-200 sm:inline-flex">
                <span className="max-w-[100px] truncate font-medium">
                  {user.name}
                </span>
                <span
                  className={`rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${
                    user.role === "admin"
                      ? "bg-amber-500/20 text-amber-300"
                      : "bg-emerald-500/15 text-emerald-300"
                  }`}
                >
                  {user.role}
                </span>
              </span>
              <button
                type="button"
                onClick={onLogout}
                className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs font-medium text-slate-300 transition hover:border-slate-600 hover:text-white"
              >
                Logout
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={onOpenAuth}
              className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-bold text-slate-950 transition hover:bg-emerald-400"
            >
              Login / Sign Up
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
