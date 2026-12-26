import type { BallEvent } from "../types";

interface BallFeedProps {
  balls: BallEvent[];
  loading: boolean;
}

function getOutcomeBadge(ball: BallEvent): { label: string; cls: string } {
  if (ball.is_wicket) {
    return {
      label: "W",
      cls: "bg-rose-600 text-white font-black shadow-sm shadow-rose-600/40",
    };
  }
  if (ball.extra_type === "wide") {
    return {
      label: "WD",
      cls: "bg-amber-500/20 text-amber-300 border border-amber-500/40 font-bold",
    };
  }
  if (ball.extra_type === "noball") {
    return {
      label: "NB",
      cls: "bg-amber-500/20 text-amber-300 border border-amber-500/40 font-bold",
    };
  }
  if (ball.runs_off_bat === 6) {
    return {
      label: "6",
      cls: "bg-emerald-500 text-slate-950 font-black shadow-sm shadow-emerald-500/40",
    };
  }
  if (ball.runs_off_bat === 4) {
    return {
      label: "4",
      cls: "bg-sky-500 text-slate-950 font-black shadow-sm shadow-sky-500/40",
    };
  }
  if (ball.runs_off_bat === 0 && ball.extras === 0) {
    return { label: "•", cls: "bg-slate-800 text-slate-400 font-bold" };
  }
  return {
    label: String(ball.runs_off_bat + ball.extras),
    cls: "bg-slate-800 text-slate-100 font-bold border border-slate-700",
  };
}

export function BallFeed({ balls, loading }: BallFeedProps) {
  return (
    <section
      aria-label="Ball by Ball Feed"
      className="flex flex-col rounded-2xl border border-slate-800 bg-slate-900/50 p-4"
    >
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-xs font-bold uppercase tracking-wider text-slate-300">
          Ball-by-Ball Feed
        </h2>
        <span className="rounded-full bg-slate-800 px-2 py-0.5 text-[11px] font-medium text-slate-400">
          {balls.length} recent
        </span>
      </div>

      {loading && balls.length === 0 ? (
        <div className="space-y-3 py-2" aria-label="Loading deliveries">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="flex animate-pulse items-start gap-3">
              <div className="h-6 w-10 rounded bg-slate-800" />
              <div className="h-8 w-8 rounded-full bg-slate-800" />
              <div className="flex-1 space-y-2">
                <div className="h-3.5 w-2/3 rounded bg-slate-800" />
                <div className="h-3 w-full rounded bg-slate-800/70" />
              </div>
            </div>
          ))}
        </div>
      ) : balls.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 py-10 text-center">
          <p className="text-sm font-medium text-slate-400">
            Waiting for the next delivery...
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Live balls stream every 3 seconds automatically.
          </p>
        </div>
      ) : (
        <ul className="max-h-[540px] divide-y divide-slate-800/70 overflow-y-auto pr-1">
          {balls.map((b) => {
            const badge = getOutcomeBadge(b);
            return (
              <li key={b.seq} className="py-3 first:pt-1 last:pb-1">
                <div className="flex items-start gap-3">
                  <span className="mt-0.5 inline-flex w-11 shrink-0 justify-center rounded-md bg-slate-800/80 px-1.5 py-0.5 font-mono text-[11px] font-semibold tabular-nums text-slate-300">
                    {b.over_number}.{b.ball_in_over}
                  </span>

                  <span
                    className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs ${badge.cls}`}
                    aria-label={`Outcome ${badge.label}`}
                  >
                    {badge.label}
                  </span>

                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <p className="truncate text-sm font-semibold text-slate-100">
                        {b.bowler} to {b.batter}
                      </p>
                      <span className="shrink-0 font-mono text-xs font-semibold tabular-nums text-slate-400">
                        {b.total_runs}/{b.total_wickets}
                      </span>
                    </div>

                    {b.commentary ? (
                      <p className="mt-1 text-xs leading-relaxed text-slate-300">
                        {b.commentary}
                      </p>
                    ) : (
                      <p className="mt-1 text-xs italic text-slate-500">
                        {b.is_wicket
                          ? `OUT (${b.wicket_type ?? "wicket"})`
                          : b.extra_type
                          ? `${b.extra_type} (+${b.extras} extra)`
                          : `${b.runs_off_bat} run${b.runs_off_bat === 1 ? "" : "s"}`}{" "}
                        · generating commentary...
                      </p>
                    )}
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
