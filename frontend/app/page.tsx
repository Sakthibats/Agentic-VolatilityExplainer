"use client";

import {
  AlertTriangle,
  LineChart as LineChartIcon,
  Search as SearchIcon,
  ShieldAlert,
} from "lucide-react";
import { EvidenceTiles } from "@/components/evidence-tiles";
import { ExampleAnswers } from "@/components/example-answers";
import { isWebUrl, Md } from "@/components/md";
import { Hypotheses } from "@/components/hypotheses";
import { useInvestigation } from "@/components/investigation-provider";
import { PriceChart } from "@/components/price-chart";
import { QueryBar } from "@/components/query-bar";
import { StatsPanel } from "@/components/stats-panel";
import { InvestigationLog } from "@/components/timeline";
import { useTypewriter } from "@/lib/use-typewriter";

const EXAMPLES = [
  "why did TSLA drop today?",
  "what happened to gold?",
  "is NVDA overvalued?",
  "why is the market down?",
];

export default function Home() {
  // State lives in the root layout so navigating to /about and back doesn't
  // discard the investigation — see components/investigation-provider.tsx.
  const {
    phase,
    query,
    setQuery,
    steps,
    overview,
    partialSummary,
    result,
    message,
    ticker,
    stats,
    runCount,
    investigate,
    stop,
  } = useInvestigation();

  // Both paragraphs are revealed at a steady pace (see lib/use-typewriter.ts) rather than
  // popping in as the blocks the server happens to send. The streamed text hands over to the
  // result's authoritative text mid-reveal without restarting, and the "why" waits until the
  // "what happened" paragraph has been fully written.
  const overviewText = result ? result.overview : overview;
  const explanationText = result ? result.summary : partialSummary;
  const shownOverview = useTypewriter(overviewText);
  const overviewTyping = shownOverview.length < overviewText.length;
  const shownExplanation = useTypewriter(explanationText, { paused: overviewTyping });
  const explanationTyping = shownExplanation.length < explanationText.length;

  const liveStatus =
    phase === "running"
      ? `Investigating${ticker ? ` ${ticker}` : ""}…`
      : phase === "done"
        ? `Investigation complete. ${result?.hypotheses.length ?? 0} likely causes found.`
        : phase === "guardrail"
          ? "Query out of scope."
          : phase === "error"
            ? "Investigation failed."
            : "";

  return (
    <div className="space-y-6">
      {/* The page's one h1, for search engines and screen readers. The visible name sits in
          the shared header, which can't hold it: About has its own h1. */}
      <h1 className="sr-only">Agentic Market Explainer: why did a stock move?</h1>
      <p className="sr-only" role="status" aria-live="polite">
        {liveStatus}
      </p>
      <QueryBar
        value={query}
        onChange={setQuery}
        onSubmit={investigate}
        onStop={stop}
        busy={phase === "running"}
      />

      {phase === "guardrail" && (
        <div className="flex items-start gap-3 rounded-lg border bg-accent p-4 text-sm text-accent-foreground">
          <ShieldAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
          <p>{message}</p>
        </div>
      )}

      {phase === "error" && (
        <div className="flex items-start gap-3 rounded-lg border border-neg/40 bg-neg/5 p-4 text-sm">
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-neg" aria-hidden />
          <p>Something went wrong: {message}</p>
        </div>
      )}

      {(phase === "running" || phase === "done") && (
        <div className="grid gap-6 lg:grid-cols-[1fr_400px]">
          <div className="stagger space-y-6">
            <div className="flex items-start gap-3">
              {ticker && (
                <span className="inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-full border border-primary/25 bg-accent px-3.5 text-xs font-semibold text-primary">
                  ▲ {ticker}
                </span>
              )}
              <div className="min-w-0 flex-1">
                <InvestigationLog steps={steps} finished={phase === "done"} />
              </div>
            </div>
            {/* One card for both states, so the streaming text is replaced in place by
                the final summary rather than the card unmounting and remounting. The
                "what happened" paragraph lands first, straight from the price data; the
                "why" paragraph streams in beneath it once the model has ranked its
                hypotheses. */}
            {(overviewText || explanationText) && (
              <section className="rise-in space-y-2">
                <h2 className="micro-label">Overall Summary</h2>
                <div className="elevated rounded-xl border-0 bg-card p-5 sm:p-6" style={{ borderLeft: "4px solid var(--primary)" }}>
                  <h3 className="mb-2 text-sm font-semibold tracking-tight">
                    {ticker ? `${ticker} — Price Movement Analysis` : "Price Movement Analysis"}
                  </h3>
                  <div className="space-y-3 text-[15px] leading-7 sm:text-base">
                    {overviewText && (
                      <p>
                        {shownOverview}
                        {overviewTyping && <Caret />}
                      </p>
                    )}
                    {!overviewTyping &&
                      (result?.summary && !explanationTyping ? (
                        <p>
                          <Md text={result.summary} citations={result.citations} />
                        </p>
                      ) : (
                        (explanationText || phase === "running") && (
                          <p>
                            {/* Plain text until fully revealed — a half-written ** would
                                render as literal asterisks. The caret alone, before any
                                text, marks the model still working out the "why". */}
                            {shownExplanation.replace(/\*/g, "")}
                            <Caret />
                          </p>
                        )
                      ))}
                    {result && result.citations.length > 0 && !explanationTyping && (
                      <p className="flex flex-wrap gap-x-3 gap-y-1 text-xs">
                        {result.citations
                          .filter((c) => isWebUrl(c.url))
                          .map((c) => (
                            <a
                              key={c.number}
                              href={c.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-primary underline-offset-2 hover:underline"
                            >
                              [{c.number}] {c.source}
                            </a>
                          ))}
                      </p>
                    )}
                  </div>
                </div>
              </section>
            )}
            {result && (
              <>
                {result.status === "incomplete" && (
                  <p className="text-xs text-muted-foreground">
                    The investigation hit its turn limit before a full write-up —
                    the evidence gathered so far is shown below.
                  </p>
                )}
                {result.hypotheses.length > 0 && (
                  <section className="space-y-2">
                    <h2 className="micro-label">Most Likely Causes</h2>
                    <Hypotheses hypotheses={result.hypotheses} />
                  </section>
                )}
                {result.tiles.length > 0 && (
                  <section className="space-y-2">
                    <h2 className="micro-label">Agent Findings</h2>
                    <EvidenceTiles tiles={result.tiles} />
                  </section>
                )}
              </>
            )}
          </div>
          <aside className="stagger space-y-5">
            {ticker && <PriceChart ticker={ticker} />}
            {stats && <StatsPanel title="Snapshot" stats={stats.quick} />}
            {stats && <StatsPanel title="Analyst targets" stats={stats.analyst} />}
          </aside>
        </div>
      )}

      {phase === "idle" && (
        <div className="grid items-stretch gap-6 lg:grid-cols-[1fr_400px]">
          <section className="flex flex-col space-y-2">
            <h2 className="micro-label">Analysis</h2>
            <div className="elevated flex min-h-[210px] flex-1 flex-col items-center justify-center gap-2.5 rounded-2xl border-0 bg-card p-6 text-center">
              <div className="flex size-11 items-center justify-center rounded-full bg-accent">
                <SearchIcon className="size-5 text-primary/70" aria-hidden />
              </div>
              <p className="text-sm font-medium text-muted-foreground">
                Start an investigation
              </p>
              <p className="max-w-sm text-sm text-muted-foreground">
                The agent pulls real price and volatility data first, then investigates
                what the evidence warrants.
              </p>
              <div className="mt-1 grid w-full max-w-md grid-cols-1 gap-2 sm:grid-cols-2">
                {EXAMPLES.map((ex) => (
                  <button
                    key={ex}
                    type="button"
                    onClick={() => investigate(ex)}
                    className="min-h-9 rounded-full border bg-background px-3.5 py-1.5 text-xs text-muted-foreground transition-colors hover:border-primary hover:text-primary active:bg-accent"
                  >
                    {ex}
                  </button>
                ))}
              </div>
            </div>
          </section>
          <section className="flex flex-col space-y-2">
            <h2 className="micro-label">Price</h2>
            <div className="elevated flex min-h-[210px] flex-1 flex-col items-center justify-center gap-2.5 rounded-2xl border-0 bg-card p-6 text-center">
              <div className="flex size-11 items-center justify-center rounded-full bg-accent">
                <LineChartIcon className="size-5 text-primary/70" aria-hidden />
              </div>
              <p className="text-sm font-medium text-muted-foreground">Price chart</p>
              <p className="max-w-[220px] text-sm text-muted-foreground">
                Chart and stats appear once you analyze a ticker.
              </p>
            </div>
          </section>
        </div>
      )}

      {phase === "idle" && <ExampleAnswers />}

      {runCount > 0 && (
        <p className="text-right text-[11px] text-muted-foreground">
          {runCount} {runCount === 1 ? "analysis" : "analyses"} this session
        </p>
      )}
    </div>
  );
}

function Caret() {
  return (
    <span
      className="ml-0.5 inline-block h-4 w-px animate-pulse bg-primary align-middle"
      aria-hidden
    />
  );
}
