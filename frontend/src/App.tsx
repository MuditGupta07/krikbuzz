import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, simulateBall } from "./api/client";
import { AskPanel } from "./components/AskPanel";
import { AuthModal } from "./components/AuthModal";
import { BallFeed } from "./components/BallFeed";
import { ChatPanel } from "./components/ChatPanel";
import { Header } from "./components/Header";
import { Leaderboard } from "./components/Leaderboard";
import { PredictionsPanel } from "./components/PredictionsPanel";
import { Scoreboard } from "./components/Scoreboard";
import { ScorecardModal } from "./components/ScorecardModal";
import { useAuth } from "./hooks/useAuth";
import { useMatchStream } from "./hooks/useMatchStream";
import { usePreferences } from "./hooks/usePreferences";
import type { AppTab } from "./types";
import { getLocalizedCommentary } from "./utils/localization";
import { playBallEventSfx } from "./utils/stadiumAudio";

const MATCH_ID = "demo";

const MOBILE_NAV: { id: AppTab; label: string }[] = [
  { id: "match", label: "Match" },
  { id: "predict", label: "Predict" },
  { id: "ranks", label: "Ranks" },
  { id: "chat", label: "Chat" },
  { id: "ask", label: "Ask AI" },
];

function NavIcon({ id, active }: { id: AppTab; active: boolean }) {
  const cls = `h-5 w-5 ${active ? "text-kb-accent" : "text-kb-muted"}`;
  switch (id) {
    case "match":
      return (
        <svg className={cls} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="12" cy="12" r="9" />
          <path d="M5.6 5.6a14 14 0 0 1 12.8 12.8" />
        </svg>
      );
    case "predict":
      return (
        <svg className={cls} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="12" cy="12" r="9" />
          <circle cx="12" cy="12" r="5" />
          <circle cx="12" cy="12" r="1.5" fill="currentColor" />
        </svg>
      );
    case "ranks":
      return (
        <svg className={cls} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6" />
          <path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18" />
          <path d="M4 22h16" />
          <path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22" />
          <path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22" />
          <path d="M18 2H6v7a6 6 0 0 0 12 0V2Z" />
        </svg>
      );
    case "chat":
      return (
        <svg className={cls} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
        </svg>
      );
    case "ask":
      return (
        <svg className={cls} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
          <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
          <line x1="12" x2="12" y1="19" y2="22" />
        </svg>
      );
  }
}

export default function App() {
  const { token, user, login, signup, logout } = useAuth();
  const stream = useMatchStream(MATCH_ID);
  const prefs = usePreferences();

  const [authOpen, setAuthOpen] = useState(false);
  const [scorecardOpen, setScorecardOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<AppTab>("match");
  const [simulating, setSimulating] = useState(false);
  const [adminError, setAdminError] = useState<string | null>(null);

  const lastPlayedSfxSeqRef = useRef<number | null>(null);
  const lastSpokenSeqRef = useRef<number | null>(null);

  const openAuth = useCallback(() => setAuthOpen(true), []);
  const closeAuth = useCallback(() => setAuthOpen(false), []);
  const openScorecard = useCallback(() => setScorecardOpen(true), []);
  const closeScorecard = useCallback(() => setScorecardOpen(false), []);

  const handleSimulate = useCallback(async () => {
    if (!token) return;
    setSimulating(true);
    setAdminError(null);
    try {
      await simulateBall(MATCH_ID, token);
    } catch (err) {
      if (err instanceof ApiError) {
        setAdminError(err.message);
      } else {
        setAdminError("Failed to simulate ball.");
      }
    } finally {
      setSimulating(false);
    }
  }, [token]);

  const handleRetry = useCallback(() => {
    void stream.reloadInitialData();
  }, [stream.reloadInitialData]);

  const latestBall = stream.balls[0];

  // Trigger subtle stadium SFX on live 4 / 6 / W deliveries (skip historical replay)
  useEffect(() => {
    if (!latestBall) return;
    if (lastPlayedSfxSeqRef.current === null) {
      lastPlayedSfxSeqRef.current = latestBall.seq;
      return;
    }
    if (latestBall.seq <= lastPlayedSfxSeqRef.current) return;
    lastPlayedSfxSeqRef.current = latestBall.seq;
    if (prefs.sfxEnabled && stream.connectionStatus === "connected") {
      playBallEventSfx(latestBall);
    }
  }, [latestBall, prefs.sfxEnabled, stream.connectionStatus]);

  // Live Commentary Play/Pause (auto-speaks incoming commentary; cancels stale speech)
  useEffect(() => {
    if (!prefs.commentaryPlaying || !latestBall) return;
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const text = getLocalizedCommentary(latestBall, prefs.language);
    if (!text) return;
    if (lastSpokenSeqRef.current === latestBall.seq) return;
    lastSpokenSeqRef.current = latestBall.seq;

    try {
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = prefs.language === "hi" ? "hi-IN" : "en-IN";
      utterance.rate = 1.05;
      window.speechSynthesis.speak(utterance);
    } catch {
      // Ignore synthesis errors
    }
  }, [latestBall, prefs.commentaryPlaying, prefs.language]);

  const currentOverBalls = useMemo(() => {
    if (!latestBall) return [];
    return stream.balls.filter(
      (b) =>
        b.match_cycle === latestBall.match_cycle &&
        b.innings === latestBall.innings &&
        b.over_number === latestBall.over_number
    );
  }, [stream.balls, latestBall]);

  const overInProgress = useMemo(() => {
    const cycle = latestBall?.match_cycle ?? stream.match?.current_cycle ?? 1;
    const innings = latestBall?.innings ?? stream.match?.current_innings ?? 1;
    const nextOver = latestBall?.nextOver ?? stream.match?.nextOver ?? 0;
    return stream.balls.some(
      (b) =>
        b.match_cycle === cycle &&
        b.innings === innings &&
        b.over_number === nextOver
    );
  }, [stream.balls, latestBall, stream.match]);

  return (
    <div className="min-h-screen overflow-x-hidden text-kb-text">
      <Header
        match={stream.match}
        connectionStatus={stream.connectionStatus}
        user={user}
        theme={prefs.theme}
        onCycleTheme={prefs.cycleTheme}
        language={prefs.language}
        onChangeLanguage={prefs.setLanguage}
        sfxEnabled={prefs.sfxEnabled}
        onToggleSfx={prefs.toggleSfx}
        onOpenAuth={openAuth}
        onLogout={logout}
        onSimulate={handleSimulate}
        simulating={simulating}
      />

      <main className="mx-auto max-w-[1440px] space-y-3.5 px-3 pb-24 pt-3 sm:px-5 lg:pb-6 lg:pt-4">
        {stream.isOffline && (
          <div
            role="status"
            aria-live="polite"
            className="kb-warning-box flex flex-wrap items-center justify-between gap-2 rounded-xl px-4 py-2 text-xs font-medium"
          >
            <div className="flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-current" aria-hidden="true" />
              <span>
                Offline — showing cached scorecard
                {!stream.hasCachedData ? " (no cached deliveries yet)" : ""}. Will auto-sync on reconnect.
              </span>
            </div>
          </div>
        )}

        {stream.initialError && !stream.isOffline && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-kb-danger/40 bg-kb-danger/10 px-4 py-2.5 text-xs text-kb-danger"
          >
            <span>Failed to load initial match state: {stream.initialError}</span>
            <button
              type="button"
              onClick={handleRetry}
              className="rounded-lg border border-kb-danger/40 bg-kb-danger/15 px-2.5 py-1 font-semibold text-kb-text hover:opacity-90"
            >
              Retry
            </button>
          </div>
        )}

        {adminError && (
          <div
            role="alert"
            className="kb-warning-box flex items-center justify-between gap-2 rounded-xl px-4 py-2 text-xs"
          >
            <span>Simulate failed: {adminError}</span>
            <button
              type="button"
              onClick={() => setAdminError(null)}
              className="font-semibold hover:opacity-80"
              aria-label="Dismiss error"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Mobile compact sticky Scoreboard */}
        <div className="kb-overlay sticky top-14 z-20 -mx-3 px-3 pb-2 pt-1 backdrop-blur-md lg:hidden">
          <Scoreboard
            match={stream.match}
            latestBall={latestBall}
            currentOverBalls={currentOverBalls}
            loading={stream.initialLoading}
            language={prefs.language}
            commentaryPlaying={prefs.commentaryPlaying}
            onToggleCommentary={prefs.toggleCommentary}
            onOpenScorecard={openScorecard}
            inningsSummary={stream.inningsSummary}
            onDismissSummary={stream.dismissInningsSummary}
          />
        </div>

        {/* Desktop 3-column connected match centre; Mobile tab-switched panels */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          {/* LEFT COLUMN (Desktop): Ball-by-ball Feed | MOBILE: Match tab */}
          <div
            id="panel-match"
            role="tabpanel"
            aria-labelledby="tab-match"
            className={`${
              activeTab === "match" ? "block" : "hidden"
            } lg:col-span-4 lg:block xl:col-span-3`}
          >
            <BallFeed
              balls={stream.balls}
              loading={stream.initialLoading}
              language={prefs.language}
            />
          </div>

          {/* CENTER COLUMN (Desktop): Hero Scoreboard + Live Chat | MOBILE: Chat tab */}
          <div className="space-y-4 lg:col-span-4 xl:col-span-5">
            <div className="hidden lg:block">
              <Scoreboard
                match={stream.match}
                latestBall={latestBall}
                currentOverBalls={currentOverBalls}
                loading={stream.initialLoading}
                language={prefs.language}
                commentaryPlaying={prefs.commentaryPlaying}
                onToggleCommentary={prefs.toggleCommentary}
                onOpenScorecard={openScorecard}
                inningsSummary={stream.inningsSummary}
                onDismissSummary={stream.dismissInningsSummary}
              />
            </div>

            <div
              id="panel-chat"
              role="tabpanel"
              aria-labelledby="tab-chat"
              className={`${activeTab === "chat" ? "block" : "hidden"} lg:block`}
            >
              <ChatPanel
                matchId={MATCH_ID}
                messages={stream.chatMessages}
                loading={stream.initialLoading}
                token={token}
                user={user}
                onRequireAuth={openAuth}
              />
            </div>
          </div>

          {/* RIGHT COLUMN (Desktop): PredictionArena + Leaderboard + AskPanel */}
          <div className="space-y-4 lg:col-span-4 xl:col-span-4">
            <div
              id="panel-predict"
              role="tabpanel"
              aria-labelledby="tab-predict"
              className={`${activeTab === "predict" ? "block" : "hidden"} lg:block`}
            >
              <PredictionsPanel
                matchId={MATCH_ID}
                match={stream.match}
                latestBall={latestBall}
                overInProgress={overInProgress}
                token={token}
                user={user}
                onRequireAuth={openAuth}
              />
            </div>

            <div
              id="panel-ranks"
              role="tabpanel"
              aria-labelledby="tab-ranks"
              className={`${activeTab === "ranks" ? "block" : "hidden"} lg:block`}
            >
              <Leaderboard
                entries={stream.leaderboard}
                loading={stream.initialLoading}
                lastScoredInfo={stream.lastScoredInfo}
              />
            </div>

            <div
              id="panel-ask"
              role="tabpanel"
              aria-labelledby="tab-ask"
              className={`${activeTab === "ask" ? "block" : "hidden"} lg:block`}
            >
              <AskPanel matchId={MATCH_ID} language={prefs.language} />
            </div>
          </div>
        </div>
      </main>

      {/* Fixed Mobile Bottom Navigation Bar (5 destinations) */}
      <nav
        aria-label="Match centre navigation"
        role="tablist"
        className="kb-overlay pb-safe fixed inset-x-0 bottom-0 z-30 border-t border-kb-border px-1.5 pt-1.5 backdrop-blur-md lg:hidden"
      >
        <div className="mx-auto grid max-w-lg grid-cols-5 gap-1">
          {MOBILE_NAV.map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                id={`tab-${tab.id}`}
                type="button"
                role="tab"
                aria-selected={active}
                aria-controls={`panel-${tab.id}`}
                onClick={() => setActiveTab(tab.id)}
                className="relative flex flex-col items-center justify-center gap-0.5 rounded-xl py-1.5 transition-colors hover:bg-kb-card"
              >
                {active && (
                  <span
                    aria-hidden="true"
                    className="absolute top-0 h-0.5 w-8 rounded-full bg-kb-accent"
                  />
                )}
                <NavIcon id={tab.id} active={active} />
                <span
                  className={`text-[10px] font-semibold tracking-wide ${
                    active ? "text-kb-accent" : "text-kb-muted"
                  }`}
                >
                  {tab.label}
                </span>
              </button>
            );
          })}
        </div>
      </nav>

      <AuthModal
        open={authOpen}
        onClose={closeAuth}
        onLogin={login}
        onSignup={signup}
      />

      <ScorecardModal
        open={scorecardOpen}
        match={stream.match}
        scorecard={stream.scorecard}
        onClose={closeScorecard}
      />
    </div>
  );
}
