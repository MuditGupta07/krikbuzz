import { memo, useMemo } from "react";
import type { BallEvent, InningsSummaryEvent, MatchSummary } from "../types";

interface ScoreboardProps {
  match: MatchSummary | null;
  latestBall: BallEvent | undefined;
  currentOverBalls: BallEvent[];
  loading: boolean;
  inningsSummary: InningsSummaryEvent | null;
  onDismissSummary: () => void;
}

function getPillVisual(ball: BallEvent): {
  label: string;
  cls: string;
  anim: string;
} {
  if (ball.is_wicket) {
    return {
      label: "W",
      cls: "bg-[#FF5C68] text-[#090D0B] border-[#FF5C68]",
      anim: "anim-wicket-flash",
    };
  }
  if (ball.extra_type === "wide") {
    return {
      label: "WD",
      cls: "bg-amber-400/15 text-amber-300 border-amber-400/40",
      anim: "anim-ball-in",
    };
  }
  if (ball.extra_type === "noball") {
    return {
      label: "NB",
      cls: "bg-amber-400/15 text-amber-300 border-amber-400/40",
      anim: "anim-ball-in",
    };
  }
  if (ball.runs_off_bat === 6) {
    return {
      label: "6",
      cls: "bg-[#36D99A] text-[#090D0B] border-[#36D99A] ring-1 ring-amber-300/70",
      anim: "anim-boundary-pop",
    };
  }
  if (ball.runs_off_bat === 4) {
    return {
      label: "4",
      cls: "bg-[#B6FF5C] text-[#090D0B] border-[#B6FF5C]",
      anim: "anim-boundary-pop",
    };
  }
  return {
    label: String(ball.runs_off_bat + ball.extras),
    cls:
      ball.runs_off_bat + ball.extras === 0
        ? "bg-[#101713] text-[#929F96] border-[#26332B]"
        : "bg-[#1B2620] text-[#F4F7F4] border-[#26332B]",
    anim: "anim-ball-in",
  };
}

export const Scoreboard = memo(function Scoreboard({
  match,
  latestBall,
  currentOverBalls,
  loading,
  inningsSummary,
  onDismissSummary,
}: ScoreboardProps) {
  const orderedOverBalls = useMemo(
    () => [...currentOverBalls].reverse(),
    [currentOverBalls]
  );

  if (loading && !match && !latestBall) {
    return (
      <section
        aria-label="Live Scoreboard loading"
        className="stadium-card min-h-[148px] p-4 sm:min-h-[212px] sm:p-5"
      >
        <div className="animate-pulse space-y-3">
          <div className="h-3 w-36 rounded bg-[#26332B]" />
          <div className="flex items-end justify-between">
            <div className="h-11 w-40 rounded bg-[#26332B]" />
            <div className="flex gap-4">
              <div className="h-10 w-16 rounded bg-[#26332B]" />
              <div className="h-10 w-16 rounded bg-[#26332B]" />
            </div>
          </div>
          <div className="h-9 w-full rounded-xl bg-[#101713]" />
        </div>
      </section>
    );
  }

  const runs = latestBall?.total_runs ?? match?.scorecard.runs ?? 0;
  const wickets = latestBall?.total_wickets ?? match?.scorecard.wickets ?? 0;
  const overs = latestBall?.overs ?? match?.scorecard.overs ?? "0.0";
  const runRate = latestBall?.run_rate ?? match?.scorecard.run_rate ?? 0;
  const innings = latestBall?.innings ?? match?.current_innings ?? 1;
  const cycle = latestBall?.match_cycle ?? match?.current_cycle ?? 1;
  const nextOver = latestBall?.nextOver ?? match?.nextOver ?? 0;
  const legalBalls = latestBall?.legal_balls ?? match?.scorecard.legal_balls ?? 0;
  const remainingLegalSlots = Math.max(0, 6 - (legalBalls % 6 === 0 && legalBalls > 0 ? 6 : legalBalls % 6));
  const activeOverLabel = latestBall ? latestBall.over_number + 1 : 1;
  const battingTeam = innings === 1 ? match?.team_a ?? "IND" : match?.team_b ?? "AUS";
  const bowlingTeam = innings === 1 ? match?.team_b ?? "AUS" : match?.team_a ?? "IND";

  const eventFlash = latestBall?.is_wicket
    ? "border-[#FF5C68]/50"
    : latestBall?.runs_off_bat === 6
    ? "border-[#36D99A]/50"
    : latestBall?.runs_off_bat === 4
    ? "border-[#B6FF5C]/50"
    : "border-[#26332B]";

  return (
    <div className="space-y-3">
      <section
        aria-label="Live Scoreboard"
        aria-live="polite"
        className={`rounded-[14px] border bg-[#141D18] p-3.5 transition-colors duration-300 sm:p-5 ${eventFlash}`}
      >
        {/* Top metadata row */}
        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-semibold uppercase tracking-wider text-[#929F96]">
          <div className="flex items-center gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-md border border-[#B6FF5C]/30 bg-[#B6FF5C]/10 px-2 py-0.5 text-[#B6FF5C]">
              <span className="h-1.5 w-1.5 rounded-full bg-[#B6FF5C] anim-live-pulse" />
              {battingTeam}
            </span>
            <span>vs {bowlingTeam}</span>
          </div>
          <span className="tabular-nums">
            C{cycle} · INN {innings} · NEXT OV #{nextOver < 20 ? nextOver + 1 : "—"}
          </span>
        </div>

        {/* Hero Score Row */}
        <div className="mt-2 flex flex-wrap items-end justify-between gap-3">
          <div className="flex items-baseline gap-2.5">
            <span className="font-display text-4xl font-bold leading-none tabular-nums tracking-tight text-[#F4F7F4] sm:text-5xl lg:text-6xl">
              {runs}/{wickets}
            </span>
            <span className="font-display text-base font-semibold tabular-nums text-[#929F96] sm:text-lg">
              ({overs})
            </span>
          </div>

          <div className="flex items-center gap-4 sm:gap-6">
            <div className="text-right">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-[#929F96]">
                CRR
              </p>
              <p className="font-display text-lg font-bold tabular-nums text-[#B6FF5C] sm:text-2xl">
                {runRate.toFixed(2)}
              </p>
            </div>
            <div className="text-right">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-[#929F96]">
                SEQ
              </p>
              <p className="font-display text-lg font-bold tabular-nums text-[#F4F7F4] sm:text-2xl">
                {latestBall?.seq ?? match?.last_seq ?? 0}
              </p>
            </div>
          </div>
        </div>

        {/* Over Timeline Strip (fixed min-height for CLS = 0) */}
        <div className="mt-3 border-t border-[#26332B] pt-3">
          <div className="flex items-center justify-between gap-2 text-[10px] font-semibold uppercase tracking-wider text-[#929F96]">
            <span>Over {activeOverLabel} Timeline</span>
            {latestBall && (
              <span className="truncate font-normal normal-case text-[#929F96]">
                {latestBall.bowler} → {latestBall.batter}
              </span>
            )}
          </div>
          <div
            className="no-scrollbar mt-2 flex min-h-[34px] items-center gap-1.5 overflow-x-auto"
            aria-label={`Deliveries in over ${activeOverLabel}`}
          >
            {orderedOverBalls.map((ball) => {
              const pill = getPillVisual(ball);
              return (
                <span
                  key={ball.seq}
                  className={`font-display inline-flex h-8 min-w-8 shrink-0 items-center justify-center rounded-full border px-1.5 text-xs font-bold tabular-nums ${pill.cls} ${pill.anim}`}
                  title={`${ball.over_number}.${ball.ball_in_over}: ${ball.bowler} to ${ball.batter}`}
                >
                  {pill.label}
                </span>
              );
            })}

            {/* Animated incoming-ball indicator + remaining legal ball slots */}
            {Array.from({ length: remainingLegalSlots }).map((_, idx) => (
              <span
                key={`slot-${activeOverLabel}-${idx}`}
                aria-hidden="true"
                className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-dashed ${
                  idx === 0
                    ? "border-[#B6FF5C]/60 bg-[#B6FF5C]/5"
                    : "border-[#26332B] bg-[#101713]/60"
                }`}
              >
                {idx === 0 && (
                  <span className="h-1.5 w-1.5 rounded-full bg-[#B6FF5C] anim-live-pulse" />
                )}
              </span>
            ))}
          </div>
        </div>

        {/* Live AI Commentary Spotlight (reserved min-height for CLS = 0) */}
        <div className="mt-3 hidden min-h-[52px] rounded-xl border border-[#26332B] bg-[#101713] px-3 py-2.5 lg:block">
          <p className="text-[10px] font-semibold uppercase tracking-wider text-[#36D99A]">
            Live AI Commentary
          </p>
          <p className="mt-0.5 line-clamp-2 text-xs leading-relaxed text-[#F4F7F4]">
            {latestBall?.commentary ??
              (latestBall
                ? `Generating commentary for ${latestBall.over_number}.${latestBall.ball_in_over}...`
                : "Waiting for the next live delivery...")}
          </p>
        </div>
      </section>

      {inningsSummary && (
        <div
          role="status"
          aria-live="polite"
          className="rounded-[14px] border border-amber-400/40 bg-amber-400/10 p-3.5"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="font-display text-xs font-bold uppercase tracking-wider text-amber-300">
                Innings {inningsSummary.innings} Summary · AI Highlights
              </p>
              <ul className="mt-1.5 space-y-1 text-xs leading-relaxed text-amber-50">
                {inningsSummary.highlights.map((line, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-300" />
                    <span>{line}</span>
                  </li>
                ))}
              </ul>
            </div>
            <button
              type="button"
              onClick={onDismissSummary}
              aria-label="Dismiss innings summary"
              className="shrink-0 rounded-lg p-1 text-amber-200/70 transition-colors hover:bg-amber-400/20 hover:text-amber-100"
            >
              <svg
                className="h-4 w-4"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
              >
                <path d="M18 6 6 18M6 6l12 12" />
              </svg>
            </button>
          </div>
        </div>
      )}
    </div>
  );
});
