import { useState } from "react";
import { ApiError, simulateBall } from "./api/client";
import { AskPanel } from "./components/AskPanel";
import { AuthModal } from "./components/AuthModal";
import { BallFeed } from "./components/BallFeed";
import { ChatPanel } from "./components/ChatPanel";
import { Header } from "./components/Header";
import { PredictionsPanel } from "./components/PredictionsPanel";
import { Scoreboard } from "./components/Scoreboard";
import { useAuth } from "./hooks/useAuth";
import { useMatchStream } from "./hooks/useMatchStream";
import type { AppTab } from "./types";

const MATCH_ID = "demo";

const MOBILE_TABS: { id: AppTab; label: string }[] = [
  { id: "feed", label: "Feed" },
  { id: "predict", label: "Predict" },
  { id: "chat", label: "Chat" },
  { id: "ask", label: "Ask" },
];

export default function App() {
  const { token, user, login, signup, logout } = useAuth();
  const stream = useMatchStream(MATCH_ID);

  const [authOpen, setAuthOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<AppTab>("feed");
  const [simulating, setSimulating] = useState(false);
  const [adminError, setAdminError] = useState<string | null>(null);

  const handleSimulate = async () => {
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
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <Header
        match={stream.match}
        connectionStatus={stream.connectionStatus}
        user={user}
        onOpenAuth={() => setAuthOpen(true)}
        onLogout={logout}
        onSimulate={() => void handleSimulate()}
        simulating={simulating}
      />

      <main className="mx-auto max-w-7xl space-y-4 px-3 py-4 sm:px-5 sm:py-5">
        {stream.initialError && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200"
          >
            <span>Failed to load initial match state: {stream.initialError}</span>
            <button
              type="button"
              onClick={() => void stream.reloadInitialData()}
              className="rounded-lg bg-rose-500/20 px-2.5 py-1 font-semibold text-rose-100 hover:bg-rose-500/30"
            >
              Retry
            </button>
          </div>
        )}

        {adminError && (
          <div
            role="alert"
            className="flex items-center justify-between rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-2 text-xs text-amber-200"
          >
            <span>Simulate failed: {adminError}</span>
            <button
              type="button"
              onClick={() => setAdminError(null)}
              className="font-semibold hover:text-white"
              aria-label="Dismiss error"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Sticky Scoreboard */}
        <div className="sticky top-[53px] z-20 -mx-3 bg-slate-950/90 px-3 pb-2 pt-1 backdrop-blur-md sm:static sm:mx-0 sm:bg-transparent sm:p-0">
          <Scoreboard
            match={stream.match}
            latestBall={stream.balls[0]}
            loading={stream.initialLoading}
            inningsSummary={stream.inningsSummary}
            onDismissSummary={stream.dismissInningsSummary}
          />

          {/* Mobile Tab Bar */}
          <nav
            aria-label="Match centre sections"
            role="tablist"
            className="mt-3 grid grid-cols-4 gap-1 rounded-xl border border-slate-800 bg-slate-900/90 p-1 lg:hidden"
          >
            {MOBILE_TABS.map((tab) => {
              const selected = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  id={`tab-${tab.id}`}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  aria-controls={`panel-${tab.id}`}
                  onClick={() => setActiveTab(tab.id)}
                  className={`rounded-lg py-2 text-xs font-bold transition ${
                    selected
                      ? "bg-emerald-500 text-slate-950 shadow-sm"
                      : "text-slate-400 hover:bg-slate-800 hover:text-slate-100"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </nav>
        </div>

        {/* Responsive 3-column layout on desktop; single active tab on mobile */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div
            id="panel-feed"
            role="tabpanel"
            aria-labelledby="tab-feed"
            className={`${
              activeTab === "feed" ? "block" : "hidden"
            } lg:col-span-5 lg:block`}
          >
            <BallFeed balls={stream.balls} loading={stream.initialLoading} />
          </div>

          <div
            id="panel-predict"
            role="tabpanel"
            aria-labelledby="tab-predict"
            className={`${
              activeTab === "predict" ? "block" : "hidden"
            } lg:col-span-3 lg:block`}
          >
            <PredictionsPanel
              matchId={MATCH_ID}
              match={stream.match}
              balls={stream.balls}
              leaderboard={stream.leaderboard}
              lastScoredInfo={stream.lastScoredInfo}
              loading={stream.initialLoading}
              token={token}
              user={user}
              onRequireAuth={() => setAuthOpen(true)}
            />
          </div>

          <div className="space-y-4 lg:col-span-4">
            <div
              id="panel-ask"
              role="tabpanel"
              aria-labelledby="tab-ask"
              className={`${activeTab === "ask" ? "block" : "hidden"} lg:block`}
            >
              <AskPanel matchId={MATCH_ID} />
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
                onRequireAuth={() => setAuthOpen(true)}
              />
            </div>
          </div>
        </div>
      </main>

      <AuthModal
        open={authOpen}
        onClose={() => setAuthOpen(false)}
        onLogin={login}
        onSignup={signup}
      />
    </div>
  );
}
