import { memo } from "react";
import type { LeaderboardEntry } from "../types";

interface LeaderboardProps {
  entries: LeaderboardEntry[];
  loading: boolean;
  lastScoredInfo: {
    over: number;
    overRuns: number;
    actualBucket: string;
  } | null;
}

const PODIUM_STYLES: Record<
  number,
  { ring: string; badge: string; label: string }
> = {
  1: {
    ring: "border-[#B6FF5C]/50 bg-[#B6FF5C]/10",
    badge: "bg-[#B6FF5C] text-[#090D0B]",
    label: "1ST",
  },
  2: {
    ring: "border-[#36D99A]/40 bg-[#36D99A]/10",
    badge: "bg-[#36D99A] text-[#090D0B]",
    label: "2ND",
  },
  3: {
    ring: "border-amber-400/40 bg-amber-400/10",
    badge: "bg-amber-400 text-[#090D0B]",
    label: "3RD",
  },
};

export const Leaderboard = memo(function Leaderboard({
  entries,
  loading,
  lastScoredInfo,
}: LeaderboardProps) {
  const podium = entries.slice(0, 3);
  const rest = entries.slice(3);

  return (
    <section
      aria-label="Live Leaderboard"
      className="stadium-card p-4"
    >
      <div className="mb-3 flex items-center justify-between">
        <h2 className="font-display text-xs font-bold uppercase tracking-wider text-[#F4F7F4]">
          Leaderboard
        </h2>
        <span className="text-[11px] font-medium text-[#36D99A]">
          Live Rankings
        </span>
      </div>

      {lastScoredInfo && (
        <p className="mb-3 rounded-lg border border-[#26332B] bg-[#090D0B] px-2.5 py-1.5 text-[11px] text-[#929F96]">
          Last scored: Over {lastScoredInfo.over + 1} ·{" "}
          <span className="font-semibold tabular-nums text-[#F4F7F4]">
            {lastScoredInfo.overRuns} runs
          </span>{" "}
          ({lastScoredInfo.actualBucket})
        </p>
      )}

      {loading && entries.length === 0 ? (
        <div className="space-y-2" aria-label="Loading leaderboard">
          {[0, 1, 2].map((i) => (
            <div
              key={i}
              className="h-11 animate-pulse rounded-xl bg-[#101713]"
            />
          ))}
        </div>
      ) : entries.length === 0 ? (
        <div className="rounded-xl border border-dashed border-[#26332B] py-7 text-center">
          <p className="text-xs font-medium text-[#929F96]">
            No predictions yet
          </p>
          <p className="mt-1 text-[11px] text-[#929F96]/70">
            Lock a bucket to claim #1 on the podium.
          </p>
        </div>
      ) : (
        <div className="space-y-2.5">
          {/* Top-3 Podium Highlight */}
          <div className="grid grid-cols-3 gap-2">
            {podium.map((entry) => {
              const style = PODIUM_STYLES[entry.rank] ?? PODIUM_STYLES[3];
              return (
                <div
                  key={entry.user_id}
                  className={`flex min-w-0 flex-col items-center rounded-xl border p-2.5 text-center ${style.ring}`}
                >
                  <span
                    className={`rounded-full px-1.5 py-0.5 text-[9px] font-bold tracking-wider ${style.badge}`}
                  >
                    {style.label}
                  </span>
                  <p className="mt-1.5 w-full truncate text-xs font-semibold text-[#F4F7F4]">
                    {entry.name}
                  </p>
                  <p className="font-display mt-0.5 text-sm font-bold tabular-nums text-[#B6FF5C]">
                    {entry.points}
                  </p>
                  <p className="text-[9px] text-[#929F96]">
                    {entry.correct_predictions}/{entry.total_predictions} exact
                  </p>
                </div>
              );
            })}
          </div>

          {rest.length > 0 && (
            <ol className="divide-y divide-[#26332B]/70 border-t border-[#26332B]/70 pt-1">
              {rest.map((entry) => (
                <li
                  key={entry.user_id}
                  className="flex items-center justify-between gap-2 py-2 text-xs"
                >
                  <div className="flex min-w-0 items-center gap-2">
                    <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-[#101713] font-mono text-[10px] font-bold text-[#929F96]">
                      {entry.rank}
                    </span>
                    <span className="truncate font-medium text-[#F4F7F4]">
                      {entry.name}
                    </span>
                  </div>
                  <span className="shrink-0 font-display font-bold tabular-nums text-[#36D99A]">
                    {entry.points} pts
                  </span>
                </li>
              ))}
            </ol>
          )}
        </div>
      )}
    </section>
  );
});
