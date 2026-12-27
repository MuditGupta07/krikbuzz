import { memo } from "react";
import type {
  ConnectionStatus,
  LanguageCode,
  MatchSummary,
  ThemeId,
  User,
} from "../types";

interface HeaderProps {
  match: MatchSummary | null;
  connectionStatus: ConnectionStatus;
  user: User | null;
  theme: ThemeId;
  onCycleTheme: () => void;
  language: LanguageCode;
  onChangeLanguage: (lang: LanguageCode) => void;
  sfxEnabled: boolean;
  onToggleSfx: () => void;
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
    dot: "bg-kb-accent anim-live-pulse",
    text: "text-kb-accent",
    border: "border-kb-accent/40 bg-kb-accent/10",
    label: "LIVE",
  },
  reconnecting: {
    dot: "bg-amber-400 anim-live-pulse",
    text: "text-amber-400",
    border: "border-amber-500/40 bg-amber-500/10",
    label: "SYNC",
  },
  error: {
    dot: "bg-kb-danger",
    text: "text-kb-danger",
    border: "border-kb-danger/40 bg-kb-danger/10",
    label: "OFF",
  },
};

const THEME_META: Record<ThemeId, { label: string; icon: string }> = {
  afterdark: { label: "Stadium Afterdark", icon: "🏟️" },
  light: { label: "Broadcast Light", icon: "☀️" },
  midnight: { label: "Midnight Gold", icon: "✨" },
};

export const Header = memo(function Header({
  match,
  connectionStatus,
  user,
  theme,
  onCycleTheme,
  language,
  onChangeLanguage,
  sfxEnabled,
  onToggleSfx,
  onOpenAuth,
  onLogout,
  onSimulate,
  simulating,
}: HeaderProps) {
  const badge = STATUS_STYLES[connectionStatus];
  const themeMeta = THEME_META[theme];

  return (
    <header className="kb-overlay sticky top-0 z-30 border-b border-kb-border backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-[1440px] items-center justify-between gap-2 px-3 sm:px-5">
        <div className="flex min-w-0 items-center gap-2">
          <div className="flex items-center gap-1.5">
            <span
              className="font-display inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-kb-accent text-xs font-bold tracking-tight text-kb-accent-fg"
              aria-hidden="true"
            >
              KB
            </span>
            <span className="font-display truncate text-sm font-bold tracking-tight text-kb-text sm:text-lg">
              Krikbuzz <span className="text-kb-accent">Live</span>
            </span>
          </div>
          {match && (
            <span className="hidden truncate rounded-md border border-kb-border bg-kb-card px-2 py-0.5 text-xs font-medium text-kb-muted xl:inline-block">
              {match.title}
            </span>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
          {/* Language Selector */}
          <label className="sr-only" htmlFor="kb-lang-select">
            Select language
          </label>
          <select
            id="kb-lang-select"
            value={language}
            onChange={(e) => onChangeLanguage(e.target.value as LanguageCode)}
            aria-label="Commentary and AI language"
            className="rounded-lg border border-kb-border bg-kb-card px-1.5 py-1 text-[11px] font-semibold text-kb-text focus:border-kb-accent focus:outline-none sm:px-2"
          >
            <option value="en">EN</option>
            <option value="hinglish">Hinglish</option>
            <option value="hi">हिंदी</option>
          </select>

          {/* Theme Cycle Button */}
          <button
            type="button"
            onClick={onCycleTheme}
            title={`Theme: ${themeMeta.label} (click to switch)`}
            aria-label={`Switch theme (current: ${themeMeta.label})`}
            className="inline-flex h-7 w-7 items-center justify-center rounded-lg border border-kb-border bg-kb-card text-xs transition-opacity hover:opacity-80"
          >
            <span aria-hidden="true">{themeMeta.icon}</span>
          </button>

          {/* SFX Toggle */}
          <button
            type="button"
            onClick={onToggleSfx}
            aria-pressed={sfxEnabled}
            title={sfxEnabled ? "Mute stadium SFX" : "Enable stadium SFX (4/6/W)"}
            aria-label={sfxEnabled ? "Mute stadium sound effects" : "Enable stadium sound effects"}
            className={`inline-flex h-7 w-7 items-center justify-center rounded-lg border text-xs transition-opacity hover:opacity-80 ${
              sfxEnabled
                ? "border-kb-accent/50 bg-kb-accent/15 text-kb-accent"
                : "border-kb-border bg-kb-card text-kb-muted"
            }`}
          >
            <span aria-hidden="true">{sfxEnabled ? "🔊" : "🔇"}</span>
          </button>

          {/* Live Connection Pill */}
          <div
            className={`hidden items-center gap-1.5 rounded-full border px-2 py-1 text-[10px] font-semibold tracking-wider sm:flex ${badge.border}`}
            aria-label={`Connection status: ${badge.label}`}
          >
            <span className={`h-1.5 w-1.5 rounded-full ${badge.dot}`} />
            <span className={badge.text}>{badge.label}</span>
          </div>

          {user?.role === "admin" && (
            <button
              type="button"
              onClick={onSimulate}
              disabled={simulating}
              className="hidden rounded-lg border border-kb-secondary/50 bg-kb-secondary/10 px-2.5 py-1 text-xs font-semibold text-kb-secondary transition-opacity hover:opacity-85 disabled:opacity-50 md:inline-flex"
            >
              {simulating ? "Bowling..." : "Simulate"}
            </button>
          )}

          {user ? (
            <div className="flex items-center gap-1.5">
              <span className="hidden items-center gap-1.5 rounded-lg border border-kb-border bg-kb-card px-2 py-1 text-xs text-kb-text lg:inline-flex">
                <span className="max-w-[84px] truncate font-medium">
                  {user.name}
                </span>
                <span
                  className={`rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${
                    user.role === "admin"
                      ? "bg-amber-500/20 text-amber-500"
                      : "bg-kb-accent/15 text-kb-accent"
                  }`}
                >
                  {user.role}
                </span>
              </span>
              <button
                type="button"
                onClick={onLogout}
                className="rounded-lg border border-kb-border bg-kb-card px-2 py-1 text-xs font-medium text-kb-muted transition-colors hover:text-kb-text"
              >
                Logout
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={onOpenAuth}
              className="rounded-lg bg-kb-accent px-2.5 py-1 text-xs font-semibold text-kb-accent-fg transition-opacity hover:opacity-90 sm:px-3"
            >
              Login
            </button>
          )}
        </div>
      </div>
    </header>
  );
});
