import { isWebUrl, Md } from "@/components/md";
import type { Citation, Hypothesis } from "@/lib/api";
import { REPO_URL } from "@/lib/site";

interface Example {
  heading: string;
  ticker: string;
  date: string;
  model: string;
  overview: string;
  summary: string;
  topCause: Pick<Hypothesis, "hypothesis" | "confidence">;
  citations: Citation[];
}

/* Verbatim from saved eval runs (evals/results/2026-11-30-cost.jsonl): real model output on
   recorded market data, with each price, sector and event claim also checked against the
   market. Don't edit the wording; replace a whole example instead, and check it the same way:
   fixtures before 2026-11-13 can hold the previous day's sector move and longer horizons. */
const EXAMPLES: Example[] = [
  {
    heading: "It beat earnings. Why did it fall 16%?",
    ticker: "HPE",
    date: "24 Nov 2026",
    model: "GPT-6 Luna",
    overview:
      "HPE closed at $40.19, down 16.3% today. It usually moves up to about 7.2% a day, so today's move is larger than usual for HPE, and very large by most stocks' standards. Zooming out, it is down 12.8% this week (normal for HPE, but very large by most stocks' standards) and down 16.1% over the past 2 weeks (normal for HPE, but very large by most stocks' standards). After hours it is at $39.66, down 1.3% from that close.",
    summary:
      "HPE’s drop most likely reflects investors’ concerns about margins in the earnings report, despite the EPS beat; the evidence is suggestive, not conclusive. A Nov. 24 headline explicitly connected the selloff with Q4 earnings and margin fears [1]. Broader tech weakness may also have contributed, but the available market data cannot show how much.",
    topCause: {
      hypothesis: "Earnings reaction driven by margin fears",
      confidence: "medium",
    },
    citations: [
      {
        number: 1,
        source: "Yahoo",
        url: "https://finnhub.io/api/news?id=db54d13b7d863c9f3a1044fff8277862b2e43ec946ae9ef2cd121ba7b6d7c274",
      },
    ],
  },
  {
    heading: "“Why did LLY move today?” It didn't.",
    ticker: "LLY",
    date: "27 Nov 2026",
    model: "Claude Haiku 5.5",
    overview:
      "LLY closed at $1,392.38, up 0.0% today. It usually moves up to about 2.0% a day, so today's move is normal for LLY. Every timeframe from today to the past year is within its normal range. After hours it is at $1,398.51, up 0.4% from that close.",
    summary:
      "LLY did not move meaningfully today. It closed essentially flat, which is ordinary for this stock, so no specific cause is needed. No recent catalyst lines up with today's session, and the last earnings report was a month ago. After hours it rose about 0.4%, a thinly traded move with no clear reason.",
    topCause: {
      hypothesis: "No special catalyst; ordinary day-to-day trading noise",
      confidence: "high",
    },
    citations: [],
  },
];

/** Landing-page samples, so a first visitor sees an answer before asking anything. */
export function ExampleAnswers() {
  return (
    <section className="space-y-2">
      <h2 className="micro-label">Example Answers</h2>
      <div className="grid gap-4 lg:grid-cols-2">
        {EXAMPLES.map((ex) => (
          <article
            key={ex.ticker}
            className="elevated flex flex-col gap-3 rounded-2xl border-0 bg-card p-5 sm:p-6"
            style={{ borderLeft: "4px solid var(--primary)" }}
          >
            <header className="space-y-1">
              <h3 className="text-sm font-semibold tracking-tight">{ex.heading}</h3>
              <p className="text-xs text-muted-foreground">
                {ex.ticker} · {ex.date} · {ex.model}
              </p>
            </header>
            <p className="text-sm leading-relaxed text-muted-foreground">{ex.overview}</p>
            <p className="text-sm leading-relaxed">
              <Md text={ex.summary} citations={ex.citations} />
            </p>
            <footer className="mt-auto space-y-1 border-t pt-3 text-xs text-muted-foreground">
              <p>
                Top-ranked cause: {ex.topCause.hypothesis}{" "}
                <span className="font-semibold text-foreground">
                  ({ex.topCause.confidence} confidence)
                </span>
              </p>
              {ex.citations.length > 0 && (
                <p className="flex flex-wrap gap-x-3 gap-y-1">
                  {ex.citations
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
            </footer>
          </article>
        ))}
      </div>
      <p className="text-xs text-muted-foreground">
        Real output on recorded market data, as of each date: code writes the first paragraph and
        the model writes the second. Examples, not an accuracy score or financial advice.{" "}
        <a
          href={`${REPO_URL}/blob/main/evals/results/2026-11-30-cost.jsonl`}
          target="_blank"
          rel="noopener noreferrer"
          className="text-primary underline-offset-2 hover:underline"
        >
          Saved runs
        </a>
      </p>
    </section>
  );
}
