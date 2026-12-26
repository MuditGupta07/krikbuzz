import type { BallEvent, InningsSummaryEvent, MatchSummary } from "../types";

interface ScoreboardProps {
  match: MatchSummary | null;
  latestBall: BallEvent | undefined;
  loading: boolean;
  inningsSummary: InningsSummaryEvent | null;
  onDismissSummary: () => void;
}

export function Scoreboard({
  match,
  latestBall,
  loading,
  inningsSummary,
  onDismissSummary,
}: ScoreboardProps) {
  if (loading && !match && !latestBall) {
    return (
      <section
        aria-label="Live Scoreboard loading"
        className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4 sm:p-5"
      >
        <div className="animate-pulse space-y-3">
          <div className="h-3 w-36 rounded bg-slate-800" />
          <div className="flex items-end justify-between">
            <div className="h-10 w-40 rounded bg-slate-800" />
            <div className="flex gap-4">
              <div className="h-10 w-16 rounded bg-slate-800" />
              <div className="h-10 w-16 rounded bg-slate-800" />
            </div>
          </div>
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
  const battingTeam = innings === 1 ? match?.team_a ?? "IND" : match?.team_b ?? "AUS";
  const bowlingTeam = innings === 1 ? match?.team_b ?? "AUS" : match?.team_a ?? "IND";

  return (
    <div className="space-y-3">
      <section
        aria-label="Live Scoreboard"
        aria-live="polite"
        className="rounded-2xl border border-slate-800 bg-gradient-to-br from-slate-900 via-slate-900 to-slate-950 p-4 shadow-xl sm:p-5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          <div className="flex items-center gap-2">
            <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-emerald-300">
              {battingTeam} batting
            </span>
            <span>vs {bowlingTeam}</span>
          </div>
          <span>
            Cycle {cycle} · Innings {innings}
          </span>
        </div>

        <div className="mt-2.5 flex flex-wrap items-end justify-between gap-4">
          <div className="flex items-baseline gap-2.5">
            <span className="text-4xl font-black tabular-nums tracking-tight text-white sm:text-5xl">
              {runs}/{wickets}
            </span>
            <span className="text-base font-semibold tabular-nums text-slate-300 sm:text-lg">
              ({overs} ov)
            </span>
          </div>

          <div className="flex items-center gap-4 sm:gap-6">
            <div className="text-right">
              <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
                Run Rate
              </p>
              <p className="text-lg font-extrabold tabular-nums text-emerald-400 sm:text-xl">
                {runRate.toFixed(2)}
              </p>
            </div>
            <div className="text-right">
              <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
                Next Over
              </p>
              <p className="text-lg font-extrabold tabular-nums text-sky-400 sm:text-xl">
                #{nextOver < 20 ? nextOver + 1 : "—"}
              </p>
            </div>
            <div className="hidden text-right sm:block">
              <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
                Seq
              </p>
              <p className="text-lg font-bold tabular-nums text-slate-300 sm:text-xl">
                {latestBall?.seq ?? match?.last_seq ?? 0}
              </p>
            </div>
          </div>
        </div>
      </section>

      {inningsSummary && (
        <div
          role="status"
          aria-live="polite"
          className="rounded-2xl border border-amber-500/40 bg-amber-500/10 p-4"
        >
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-xs font-bold uppercase tracking-wider text-amber-300">
                Innings {inningsSummary.innings} Summary · AI Highlights
              </p>
              <ul className="mt-2 space-y-1 text-sm text-amber-50">
                {inningsSummary.highlights.map((line, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400" />
                    <span>{line}</span>
                  </li>
                ))}
              </ul>
            </div>
            <button
              type="button"
              onClick={onDismissSummary}
              aria-label="Dismiss innings summary"
              className="rounded-lg p-1 text-amber-200/70 transition hover:bg-amber-500/20 hover:text-amber-100"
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
}
