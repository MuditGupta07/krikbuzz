import { memo, useCallback, useEffect, useMemo, useState } from "react";
import type {
  BallEvent,
  InningsSummaryEvent,
  LanguageCode,
  MatchSummary,
} from "../types";
import { getLocalizedCommentary } from "../utils/localization";

interface ScoreboardProps {
  match: MatchSummary | null;
  latestBall: BallEvent | undefined;
  currentOverBalls: BallEvent[];
  loading: boolean;
  language: LanguageCode;
  commentaryPlaying: boolean;
  onToggleCommentary: () => void;
  onOpenScorecard: () => void;
  inningsSummary: InningsSummaryEvent | null;
  onDismissSummary: () => void;
}

const LIVE_SHARE_URL = "https://krikbuzz-l9yy.onrender.com/";

function getPillVisual(ball: BallEvent): {
  label: string;
  cls: string;
  anim: string;
} {
  if (ball.is_wicket) {
    return {
      label: "W",
      cls: "bg-kb-danger text-white border-kb-danger",
      anim: "anim-wicket-flash",
    };
  }
  if (ball.extra_type === "wide") {
    return {
      label: "WD",
      cls: "bg-amber-500/15 text-amber-500 border-amber-500/40",
      anim: "anim-ball-in",
    };
  }
  if (ball.extra_type === "noball") {
    return {
      label: "NB",
      cls: "bg-amber-500/15 text-amber-500 border-amber-500/40",
      anim: "anim-ball-in",
    };
  }
  if (ball.runs_off_bat === 6) {
    return {
      label: "6",
      cls: "bg-kb-secondary text-kb-secondary-fg border-kb-secondary ring-1 ring-amber-400/70",
      anim: "anim-boundary-pop",
    };
  }
  if (ball.runs_off_bat === 4) {
    return {
      label: "4",
      cls: "bg-kb-accent text-kb-accent-fg border-kb-accent",
      anim: "anim-boundary-pop",
    };
  }
  return {
    label: String(ball.runs_off_bat + ball.extras),
    cls:
      ball.runs_off_bat + ball.extras === 0
        ? "bg-kb-bg-alt text-kb-muted border-kb-border"
        : "bg-kb-elevated text-kb-text border-kb-border",
    anim: "anim-ball-in",
  };
}

export const Scoreboard = memo(function Scoreboard({
  match,
  latestBall,
  currentOverBalls,
  loading,
  language,
  commentaryPlaying,
  onToggleCommentary,
  onOpenScorecard,
  inningsSummary,
  onDismissSummary,
}: ScoreboardProps) {
  const [copiedToast, setCopiedToast] = useState(false);

  useEffect(() => {
    if (!copiedToast) return;
    const t = window.setTimeout(() => setCopiedToast(false), 2000);
    return () => window.clearTimeout(t);
  }, [copiedToast]);

  const orderedOverBalls = useMemo(
    () => [...currentOverBalls].reverse(),
    [currentOverBalls]
  );

  const runs = latestBall?.total_runs ?? match?.scorecard.runs ?? 0;
  const wickets = latestBall?.total_wickets ?? match?.scorecard.wickets ?? 0;
  const overs = latestBall?.overs ?? match?.scorecard.overs ?? "0.0";
  const runRate = latestBall?.run_rate ?? match?.scorecard.run_rate ?? 0;
  const innings = latestBall?.innings ?? match?.current_innings ?? 1;
  const cycle = latestBall?.match_cycle ?? match?.current_cycle ?? 1;
  const nextOver = latestBall?.nextOver ?? match?.nextOver ?? 0;
  const legalBalls = latestBall?.legal_balls ?? match?.scorecard.legal_balls ?? 0;
  const remainingLegalSlots = Math.max(
    0,
    6 - (legalBalls % 6 === 0 && legalBalls > 0 ? 6 : legalBalls % 6)
  );
  const activeOverLabel = latestBall ? latestBall.over_number + 1 : 1;
  const battingTeam = innings === 1 ? match?.team_a ?? "IND" : match?.team_b ?? "AUS";
  const bowlingTeam = innings === 1 ? match?.team_b ?? "AUS" : match?.team_a ?? "IND";

  const spotlightCommentary = latestBall
    ? getLocalizedCommentary(latestBall, language)
    : null;

  const handleShare = useCallback(async () => {
    const lastBallSummary = latestBall
      ? `${latestBall.over_number}.${latestBall.ball_in_over} — ${
          spotlightCommentary ?? `${latestBall.runs_off_bat} runs`
        }`
      : "Live match in progress";
    const cardText = [
      `🏏 KRIKBUZZ LIVE — ${match?.team_a ?? "IND"} vs ${match?.team_b ?? "AUS"}`,
      `📊 Score: ${runs}/${wickets} (${overs} ov) | CRR: ${runRate.toFixed(2)}`,
      `🔥 Last Ball: ${lastBallSummary}`,
      "⚡ Watch live, predict overs & ask AI:",
      LIVE_SHARE_URL,
    ].join("\n");

    const isMobileTouch =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(pointer: coarse)").matches &&
      typeof navigator !== "undefined" &&
      typeof navigator.share === "function";

    if (isMobileTouch) {
      try {
        await navigator.share({
          title: "Krikbuzz Live Score",
          text: cardText,
        });
        return;
      } catch {
        // User cancelled or share failed — fall through to clipboard copy
      }
    }

    try {
      await navigator.clipboard.writeText(cardText);
      setCopiedToast(true);
    } catch {
      try {
        const ta = document.createElement("textarea");
        ta.value = cardText;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
      } catch {
        // ignore fallback failure
      }
      setCopiedToast(true);
    }
  }, [latestBall, spotlightCommentary, match, runs, wickets, overs, runRate]);

  if (loading && !match && !latestBall) {
    return (
      <section
        aria-label="Live Scoreboard loading"
        className="stadium-card min-h-[148px] p-4 sm:min-h-[212px] sm:p-5"
      >
        <div className="animate-pulse space-y-3">
          <div className="h-3 w-36 rounded bg-kb-border" />
          <div className="flex items-end justify-between">
            <div className="h-11 w-40 rounded bg-kb-border" />
            <div className="flex gap-4">
              <div className="h-10 w-16 rounded bg-kb-border" />
              <div className="h-10 w-16 rounded bg-kb-border" />
            </div>
          </div>
          <div className="h-9 w-full rounded-xl bg-kb-bg-alt" />
        </div>
      </section>
    );
  }

  const eventFlash = latestBall?.is_wicket
    ? "border-kb-danger/60"
    : latestBall?.runs_off_bat === 6
    ? "border-kb-secondary/60"
    : latestBall?.runs_off_bat === 4
    ? "border-kb-accent/60"
    : "border-kb-border";

  const ttsSupported =
    typeof window !== "undefined" && "speechSynthesis" in window;

  return (
    <div className="relative space-y-3">
      <section
        aria-label="Live Scoreboard"
        aria-live="polite"
        className={`rounded-[14px] border bg-kb-card p-3.5 transition-colors duration-300 sm:p-5 ${eventFlash}`}
      >
        {/* Top metadata row + Share / Commentary Controls */}
        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-semibold uppercase tracking-wider text-kb-muted">
          <div className="flex items-center gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-md border border-kb-accent/35 bg-kb-accent/10 px-2 py-0.5 text-kb-accent">
              <span className="h-1.5 w-1.5 rounded-full bg-kb-accent anim-live-pulse" />
              {battingTeam}
            </span>
            <span>vs {bowlingTeam}</span>
          </div>

          <div className="flex items-center gap-1.5">
            {ttsSupported && (
              <button
                type="button"
                onClick={onToggleCommentary}
                aria-pressed={commentaryPlaying}
                aria-label={
                  commentaryPlaying
                    ? "Pause live commentary audio"
                    : "Play live commentary audio"
                }
                className={`inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide transition-opacity hover:opacity-85 ${
                  commentaryPlaying
                    ? "border-kb-accent/50 bg-kb-accent/15 text-kb-accent"
                    : "border-kb-border bg-kb-bg-alt text-kb-muted"
                }`}
              >
                <span aria-hidden="true">{commentaryPlaying ? "⏸" : "▶"}</span>
                <span className="hidden sm:inline">
                  {commentaryPlaying ? "Pause Audio" : "Play Audio"}
                </span>
              </button>
            )}

            <button
              type="button"
              onClick={onOpenScorecard}
              aria-label="Open full match scorecard"
              className="inline-flex items-center gap-1 rounded-lg border border-kb-border bg-kb-bg-alt px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-kb-text transition-colors hover:border-kb-secondary/60 hover:text-kb-secondary"
            >
              <span>Full Scorecard</span>
            </button>

            <button
              type="button"
              onClick={() => void handleShare()}
              aria-label="Share live score card"
              className="inline-flex items-center gap-1 rounded-lg border border-kb-border bg-kb-bg-alt px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-kb-text transition-colors hover:border-kb-accent/60 hover:text-kb-accent"
            >
              <span aria-hidden="true">↗</span>
              <span>Share Score</span>
            </button>
          </div>
        </div>

        {/* Hero Score Row */}
        <div className="mt-2 flex flex-wrap items-end justify-between gap-3">
          <div className="flex items-baseline gap-2.5">
            <span className="font-display text-4xl font-bold leading-none tabular-nums tracking-tight text-kb-text sm:text-5xl lg:text-6xl">
              {runs}/{wickets}
            </span>
            <span className="font-display text-base font-semibold tabular-nums text-kb-muted sm:text-lg">
              ({overs})
            </span>
          </div>

          <div className="flex items-center gap-4 sm:gap-6">
            <div className="text-right">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-kb-muted">
                CRR
              </p>
              <p className="font-display text-lg font-bold tabular-nums text-kb-accent sm:text-2xl">
                {runRate.toFixed(2)}
              </p>
            </div>
            <div className="text-right">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-kb-muted">
                Next
              </p>
              <p className="font-display text-lg font-bold tabular-nums text-kb-secondary sm:text-2xl">
                #{nextOver < 20 ? nextOver + 1 : "—"}
              </p>
            </div>
            <div className="hidden text-right sm:block">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-kb-muted">
                C{cycle}·I{innings}
              </p>
              <p className="font-display text-lg font-bold tabular-nums text-kb-text sm:text-2xl">
                #{latestBall?.seq ?? match?.last_seq ?? 0}
              </p>
            </div>
          </div>
        </div>

        {/* Live Crease Bar */}
        {(match?.scorecard.striker || match?.scorecard.current_bowler) && (
          <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-kb-border bg-kb-bg-alt px-2.5 py-2 text-[11px] tabular-nums">
            <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 min-w-0">
              {match.scorecard.striker && (
                <span className="font-semibold text-kb-text">
                  <span className="text-kb-accent">
                    {match.scorecard.striker.name}*
                  </span>{" "}
                  {match.scorecard.striker.runs}{" "}
                  <span className="text-kb-muted">
                    ({match.scorecard.striker.balls})
                  </span>
                </span>
              )}
              {match.scorecard.non_striker && (
                <span className="text-kb-muted">
                  <span className="text-kb-text">
                    {match.scorecard.non_striker.name}
                  </span>{" "}
                  {match.scorecard.non_striker.runs} (
                  {match.scorecard.non_striker.balls})
                </span>
              )}
              {match.scorecard.current_bowler && (
                <span className="text-kb-muted">
                  ·{" "}
                  <span className="font-medium text-kb-secondary">
                    {match.scorecard.current_bowler.name}
                  </span>{" "}
                  {match.scorecard.current_bowler.overs}-0-
                  {match.scorecard.current_bowler.runs}-
                  {match.scorecard.current_bowler.wickets}
                </span>
              )}
            </div>

            <span className="shrink-0 rounded-full border border-kb-border bg-kb-card px-2 py-0.5 text-[10px] font-semibold text-kb-text">
              {innings === 2 &&
              match.scorecard.runs_needed !== null &&
              match.scorecard.runs_needed !== undefined &&
              match.scorecard.runs_needed > 0
                ? `Need ${match.scorecard.runs_needed} off ${match.scorecard.balls_remaining ?? 0}b${
                    match.scorecard.required_run_rate !== null &&
                    match.scorecard.required_run_rate !== undefined
                      ? ` · RRR ${match.scorecard.required_run_rate.toFixed(2)}`
                      : ""
                  }`
                : match.scorecard.match_result && innings === 2
                ? match.scorecard.match_result
                : `Overs left: ${match.scorecard.overs_remaining ?? "20.0"}`}
            </span>
          </div>
        )}

        {/* Over Timeline Strip (fixed min-height for CLS = 0) */}
        <div className="mt-3 border-t border-kb-border pt-3">
          <div className="flex items-center justify-between gap-2 text-[10px] font-semibold uppercase tracking-wider text-kb-muted">
            <span>Over {activeOverLabel} Timeline</span>
            {latestBall && (
              <span className="truncate font-normal normal-case text-kb-muted">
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

            {Array.from({ length: remainingLegalSlots }).map((_, idx) => (
              <span
                key={`slot-${activeOverLabel}-${idx}`}
                aria-hidden="true"
                className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-dashed ${
                  idx === 0
                    ? "border-kb-accent/60 bg-kb-accent/5"
                    : "border-kb-border bg-kb-bg-alt/60"
                }`}
              >
                {idx === 0 && (
                  <span className="h-1.5 w-1.5 rounded-full bg-kb-accent anim-live-pulse" />
                )}
              </span>
            ))}
          </div>
        </div>

        {/* Live AI Commentary Spotlight (reserved min-height for CLS = 0) */}
        <div className="mt-3 hidden min-h-[54px] rounded-xl border border-kb-border bg-kb-bg-alt px-3 py-2.5 lg:block">
          <div className="flex items-center justify-between gap-2">
            <p className="text-[10px] font-semibold uppercase tracking-wider text-kb-secondary">
              Live AI Commentary · {language.toUpperCase()}
            </p>
            {commentaryPlaying && (
              <span className="text-[10px] font-semibold text-kb-accent">
                ● ON AIR
              </span>
            )}
          </div>
          <p className="mt-0.5 line-clamp-2 text-xs leading-relaxed text-kb-text">
            {spotlightCommentary ??
              (latestBall
                ? `Generating commentary for ${latestBall.over_number}.${latestBall.ball_in_over}...`
                : "Waiting for the next live delivery...")}
          </p>
        </div>
      </section>

      {copiedToast && (
        <div
          role="status"
          aria-live="polite"
          className="fixed left-1/2 top-16 z-50 -translate-x-1/2 rounded-full border border-kb-accent/50 bg-kb-card px-4 py-1.5 text-xs font-semibold text-kb-accent shadow-lg anim-ball-in"
        >
          Copied live score card!
        </div>
      )}

      {inningsSummary && (
        <div
          role="status"
          aria-live="polite"
          className="kb-warning-box rounded-[14px] p-3.5"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="font-display text-xs font-bold uppercase tracking-wider">
                Innings {inningsSummary.innings} Summary · AI Highlights
              </p>
              <ul className="mt-1.5 space-y-1 text-xs leading-relaxed">
                {inningsSummary.highlights.map((line, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-current" />
                    <span>{line}</span>
                  </li>
                ))}
              </ul>
            </div>
            <button
              type="button"
              onClick={onDismissSummary}
              aria-label="Dismiss innings summary"
              className="shrink-0 rounded-lg p-1 opacity-75 transition-opacity hover:opacity-100"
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
