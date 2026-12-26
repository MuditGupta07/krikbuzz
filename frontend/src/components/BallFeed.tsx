import { memo, useMemo, useState } from "react";
import type { BallEvent } from "../types";

interface BallFeedProps {
  balls: BallEvent[];
  loading: boolean;
}

const DEFAULT_VISIBLE = 60;

function getOutcomeBadge(ball: BallEvent): {
  label: string;
  cls: string;
  anim: string;
} {
  if (ball.is_wicket) {
    return {
      label: "W",
      cls: "bg-[#FF5C68] text-[#090D0B] font-bold",
      anim: "anim-wicket-flash",
    };
  }
  if (ball.extra_type === "wide") {
    return {
      label: "WD",
      cls: "bg-amber-400/15 text-amber-300 border border-amber-400/40 font-bold",
      anim: "",
    };
  }
  if (ball.extra_type === "noball") {
    return {
      label: "NB",
      cls: "bg-amber-400/15 text-amber-300 border border-amber-400/40 font-bold",
      anim: "",
    };
  }
  if (ball.runs_off_bat === 6) {
    return {
      label: "6",
      cls: "bg-[#36D99A] text-[#090D0B] font-bold ring-1 ring-amber-300/70",
      anim: "anim-boundary-pop",
    };
  }
  if (ball.runs_off_bat === 4) {
    return {
      label: "4",
      cls: "bg-[#B6FF5C] text-[#090D0B] font-bold",
      anim: "anim-boundary-pop",
    };
  }
  if (ball.runs_off_bat === 0 && ball.extras === 0) {
    return {
      label: "•",
      cls: "bg-[#101713] text-[#929F96] border border-[#26332B] font-bold",
      anim: "",
    };
  }
  return {
    label: String(ball.runs_off_bat + ball.extras),
    cls: "bg-[#1B2620] text-[#F4F7F4] border border-[#26332B] font-bold",
    anim: "",
  };
}

export const BallFeed = memo(function BallFeed({ balls, loading }: BallFeedProps) {
  const [showOlder, setShowOlder] = useState(false);

  const visibleBalls = useMemo(
    () => (showOlder ? balls : balls.slice(0, DEFAULT_VISIBLE)),
    [balls, showOlder]
  );
  const hiddenCount = Math.max(0, balls.length - DEFAULT_VISIBLE);

  return (
    <section
      aria-label="Ball by Ball Feed"
      className="stadium-card flex flex-col p-4"
    >
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="font-display text-xs font-bold uppercase tracking-wider text-[#F4F7F4]">
          Ball-by-Ball Feed
        </h2>
        <span className="rounded-full border border-[#26332B] bg-[#101713] px-2 py-0.5 text-[11px] font-medium tabular-nums text-[#929F96]">
          {visibleBalls.length} shown
        </span>
      </div>

      {loading && balls.length === 0 ? (
        <div className="space-y-3 py-2" aria-label="Loading deliveries">
          {[0, 1, 2, 3, 4].map((i) => (
            <div key={i} className="flex animate-pulse items-start gap-3">
              <div className="h-6 w-11 rounded-md bg-[#26332B]" />
              <div className="h-8 w-8 rounded-full bg-[#26332B]" />
              <div className="flex-1 space-y-2">
                <div className="h-3.5 w-2/3 rounded bg-[#26332B]" />
                <div className="h-8 w-full rounded bg-[#101713]" />
              </div>
            </div>
          ))}
        </div>
      ) : balls.length === 0 ? (
        <div className="rounded-xl border border-dashed border-[#26332B] py-10 text-center">
          <p className="text-sm font-medium text-[#929F96]">
            Waiting for the next delivery...
          </p>
          <p className="mt-1 text-xs text-[#929F96]/70">
            Live balls stream every 3 seconds automatically.
          </p>
        </div>
      ) : (
        <>
          <ul className="stadium-scroll max-h-[620px] divide-y divide-[#26332B]/70 overflow-y-auto pr-1">
            {visibleBalls.map((b, idx) => {
              const badge = getOutcomeBadge(b);
              return (
                <li
                  key={b.seq}
                  className={`py-3 first:pt-1 last:pb-1 ${idx === 0 ? "anim-ball-in" : ""}`}
                >
                  <div className="flex items-start gap-2.5">
                    <span className="mt-0.5 inline-flex w-11 shrink-0 justify-center rounded-md border border-[#26332B] bg-[#101713] px-1 py-0.5 font-mono text-[11px] font-semibold tabular-nums text-[#929F96]">
                      {b.over_number}.{b.ball_in_over}
                    </span>

                    <span
                      className={`font-display inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs ${badge.cls} ${idx === 0 ? badge.anim : ""}`}
                      aria-label={`Outcome ${badge.label}`}
                    >
                      {badge.label}
                    </span>

                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <p className="truncate text-xs font-semibold text-[#F4F7F4] sm:text-sm">
                          {b.bowler} to {b.batter}
                        </p>
                        <span className="shrink-0 font-mono text-xs font-semibold tabular-nums text-[#929F96]">
                          {b.total_runs}/{b.total_wickets}
                        </span>
                      </div>

                      {/* Fixed min-height commentary slot prevents CLS when async commentary arrives */}
                      <p className="mt-1 min-h-[2rem] text-xs leading-relaxed text-[#929F96]">
                        {b.commentary ? (
                          <span className="text-[#F4F7F4]/85">{b.commentary}</span>
                        ) : (
                          <span className="italic">
                            {b.is_wicket
                              ? `OUT (${b.wicket_type ?? "wicket"})`
                              : b.extra_type
                              ? `${b.extra_type} (+${b.extras} extra)`
                              : `${b.runs_off_bat} run${b.runs_off_bat === 1 ? "" : "s"}`}
                            {" · commentary pending"}
                          </span>
                        )}
                      </p>
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>

          {hiddenCount > 0 && (
            <button
              type="button"
              onClick={() => setShowOlder((v) => !v)}
              className="mt-3 w-full rounded-xl border border-[#26332B] bg-[#101713] py-2 text-xs font-medium text-[#929F96] transition-colors hover:text-[#F4F7F4]"
            >
              {showOlder ? "Show latest 60 balls" : `Show ${hiddenCount} older balls`}
            </button>
          )}
        </>
      )}
    </section>
  );
});
