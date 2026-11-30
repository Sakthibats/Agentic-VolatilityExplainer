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

/* Verbatim from saved eval runs (evals/results/2026-11-30-cost.jsonl, warm cache): real model
   output on recorded market data. Don't edit the wording; replace a whole example instead. */
const EXAMPLES: Example[] = [
  {
    heading: "It beat earnings. Why did it fall 15%?",
    ticker: "DT",
    date: "3 Nov 2026",
    model: "GPT-6 Luna",
    overview:
      "DT is at $47.03, down 14.7% today. It usually moves up to about 2.6% a day, so today's move is unusually large for DT. Zooming out, it is down 14.1% this week (larger than usual for DT, and very large by most stocks' standards).",
    summary:
      "DT is most likely down because investors focused on softer growth and margin signals in its earnings outlook, despite the EPS beat. The Nov. 3 earnings coverage highlighted flat net new ARR and lower net retention [2], while another report cited reduced near-term margin expectations tied to the Arize deal [4]. Target cuts from Needham and BTIG on Nov. 3 reinforce that concern, though they may be reactions to the same results.",
    topCause: {
      hypothesis: "Earnings outlook disappointed despite EPS beat",
      confidence: "high",
    },
    citations: [
      {
        number: 2,
        source: "Yahoo",
        url: "https://finnhub.io/api/news?id=1477421dd90fc821158d464610013bbb67fc36dd5fe25c72a7962e391058d1c8",
      },
      {
        number: 4,
        source: "Yahoo",
        url: "https://finnhub.io/api/news?id=4e18e1f584ef7e419785303ad7c1c450625997c86947437e01e2d09127ab1d1d",
      },
    ],
  },
  {
    heading: "Down 16%, and no headline explains it",
    ticker: "MTSI",
    date: "22 Oct 2026",
    model: "Claude Haiku 5.5",
    overview:
      "MTSI is at $229.73, down 15.9% today. It usually moves up to about 4.3% a day, so today's move is unusually large for MTSI. Zooming out, it is down 18.7% over the past 2 weeks (normal for MTSI, but very large by most stocks' standards) and up 94.6% over the past year (normal for MTSI, but very large by most stocks' standards).",
    summary:
      "The data does not show a clear cause for MTSI's 15.9% drop today. It moved against a rising tech sector, so the cause looks stock-specific, but no dated company news explains it. Earnings are not until November 5, so they are not the trigger. Treat the cause as unknown for now.",
    topCause: {
      hypothesis: "Stock-specific selling after a huge run-up, cause not identified",
      confidence: "low",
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
