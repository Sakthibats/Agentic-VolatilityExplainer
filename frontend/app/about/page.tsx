import type { Metadata } from "next";

import {
  AUTHOR_NAME,
  AUTHOR_URL,
  OG_IMAGE,
  REPO_URL,
  REPORT_URL,
  SITE_NAME,
} from "@/lib/site";

const TITLE = `About — ${SITE_NAME}`;
const DESCRIPTION =
  "How the agent investigates a stock move: price and volatility computed in code first, then a bounded tool-use loop that pulls news, options, analysts, sector and macro data, with every source linked.";

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: "/about" },
  // Replaces the layout's openGraph object wholesale, so siteName, type and the image are
  // repeated here.
  openGraph: {
    type: "website",
    siteName: SITE_NAME,
    url: "/about",
    title: TITLE,
    description: DESCRIPTION,
    locale: "en_US",
    images: [OG_IMAGE],
  },
};

const PILLARS = [
  {
    icon: "⚙️",
    title: "Deterministic first",
    body: "Live price, volatility, and a statistical significance check run in plain code before any model call. The model reads that verdict; it never decides whether a move is unusual.",
  },
  {
    icon: "🧠",
    title: "Agentic when it counts",
    body: "A bounded agent decides for itself which evidence is worth pulling: news, options, analysts, sector, or macro. A routine move usually needs none of it, so the answer stays short and cheap.",
  },
  {
    icon: "🧩",
    title: "Swappable tools and models",
    body: "Each data source is a separate tool with its own fallback, and OpenAI and Claude run the same loop behind one interface, so either can change without redesigning the agent.",
  },
];

const PIPELINE = [
  {
    icon: "📊",
    title: "1. Pull price, volatility & events, always, no LLM call",
    body: "Every investigation starts the same way: latest price, multi-horizon % change, realized volatility, and the earnings and events calendar are fetched in parallel by code, before the model is invoked.",
  },
  {
    icon: "⚡",
    title: "2. Statistical significance verdict",
    body: "Each horizon is compared with the stock's own realized volatility (typical below 1.5×, unusual from 2.5×) and with an absolute size floor. Code also writes the “what happened” paragraph, which you see before the model has written anything.",
  },
  {
    icon: "🔀",
    title: "3. Results handed over as tool calls",
    body: "The pre-fetched price and events are spliced into the conversation as if the model had asked for them itself, which saves a model round trip.",
  },
  {
    icon: "🧠",
    title: "4. The LLM decides what else is needed",
    body: "Reasoning is handled by a fast, low-cost model, OpenAI by default or Claude Haiku, switchable from the logo at the left of the search bar. Both run the same tool-use loop on the same data. In at most 7 turns, the model decides what is still missing, such as news, analyst actions, options, sector, or macro, and calls the relevant tools in parallel.",
  },
  {
    icon: "✅",
    title: "5. Synthesize, with a hard grounding rule",
    body: "The model must finish by submitting one structured answer: evidence tiles, then ranked hypotheses with confidence, then the explanation. It cites headlines by number, and the server turns each number into a real link or removes it. It is instructed to say “Data unavailable” rather than invent a number.",
  },
];

const TOOLS = [
  {
    icon: "📊",
    name: "get_price_data",
    module: "price.py",
    body: "Latest price, multi-horizon % change, and annualized realized volatility. Finnhub quote first for the live tick, yfinance always for the historical series (and as the price fallback).",
  },
  {
    icon: "📉",
    name: "get_options_data",
    module: "options.py",
    body: "ATM implied volatility, where it sits across strikes in the same chain (not a historical IV rank), put/call ratio, and skew.",
  },
  {
    icon: "🎯",
    name: "get_options_positioning",
    module: "options.py",
    body: "Deeper 2–4 week positioning: max pain, call/put open-interest walls, IV term-structure trend, and unusual volume-vs-open-interest activity.",
  },
  {
    icon: "📰",
    name: "get_news",
    module: "news.py",
    body: "Headlines for the ticker from the last 7 days. Finnhub first, yfinance fallback.",
  },
  {
    icon: "🌐",
    name: "get_macro",
    module: "macro.py",
    body: "Market-wide context, cached once and shared across tickers: VIX from FRED (yfinance fallback) and the S&P 500's daily change from yfinance, each with its own date.",
  },
  {
    icon: "📅",
    name: "get_events",
    module: "events.py",
    body: "Earnings in both directions — the quarter just reported (with the actual-vs-expected beat or miss) and the next one scheduled (Finnhub, yfinance fallback) — plus recent ex-dividend dates and the next FOMC meeting.",
  },
  {
    icon: "🎯",
    name: "get_analyst_sentiment",
    module: "analyst.py",
    body: "Recent analyst upgrades and downgrades with their price-target changes, plus where the Street stands now: consensus rating, whether it's been improving or deteriorating, and how far apart the price targets are.",
  },
  {
    icon: "🏭",
    name: "get_sector_comparison",
    module: "sector.py",
    body: "Compares the stock's multi-horizon moves against its sector ETF's moves, to separate stock-specific news from a sector-wide drift.",
  },
];

/* Headlines only, quoted from docs/EVALUATION.md, where the figures are maintained. */
const TESTING = [
  {
    title: "400+ offline tests",
    body: "They cover the data tools and their fallbacks, the agent loop, scope and ticker checks, caching, the API, both vendors' adapters, and the eval harness, with no network or model calls. Scripted fake model streams drive the real loop. Separate live checks confirm every week that the data sources still return what the code expects.",
  },
  {
    title: "Replay evaluation",
    body: "Recorded trading days are replayed through the production loop and scored in plain code for structure, figures that match the data, citations, length, speed, and cost. 480 runs: 40 cases, four model setups, three repeats each.",
  },
  {
    title: "Claude vs. OpenAI",
    body: "The evaluation found the production model at the time, Claude Haiku 4.5, cost 12 to 20 times more than the alternatives and broke more writing rules. Claude runs moved to Haiku 5.5 after its failures were fixed, and GPT-6 Luna became the default.",
  },
  {
    title: "Under $2 per 1,000 investigations",
    body: "Measured over 120 replayed runs, counting model cost only, on both vendors and with the prompt cache both cold and warm. Both list the same prices; Claude costs more because it counts more tokens for the same text.",
  },
];

const FAQS = [
  {
    q: "Is this financial advice?",
    a: "No. This is an informational and educational tool that describes recent price action. It does not predict future moves or recommend buying, selling, or holding anything. Always verify important numbers against a primary source and consult a licensed financial advisor before acting.",
  },
  {
    q: "Where does the data come from?",
    a: "Every number comes from a live API call inside one of these tools, or a short-lived cache of one: Finnhub for live quotes and news (with yfinance fallback), FRED for macro (yfinance ^VIX fallback), and yfinance for history, options chains, analyst consensus, earnings dates, and sector classification. Every tool degrades gracefully — if a source fails, it falls through to the next rather than erroring out the whole query.",
  },
  {
    q: "Why didn't it look at news or options for my query?",
    a: "Usually because the move didn't clear the significance bar. Every horizon is scored on two axes: a relative ratio against the stock's own realized volatility, and an absolute magnitude floor. A routine 0.5% drift fails both, so the model is told to give a short answer instead of hunting for a catalyst.",
  },
  {
    q: "Can the AI make up numbers?",
    a: "It's discouraged, not impossible. Price and volatility are computed in plain code, and the model is told to use only numbers from its tool results. In the 480-run model evaluation, 96% to 100% of the % and $ figures matched the recorded data, depending on the model. It can still misread a headline or attach a real number to the wrong fact, so verify anything you act on.",
  },
  {
    q: "What's the difference between this and a normal chatbot?",
    a: "A general chatbot answers a “why did this stock move” question from stale training data and a confident guess. This app pulls current price, volatility, and event data before the model reasons about anything, lets it fetch more evidence, and requires a structured answer whose news links come from the server, never from the model.",
  },
  {
    q: "Does this work for non-US stocks?",
    a: "Best support is US-listed equities and ETFs. Non-US tickers may resolve with sparse or missing data, or not at all — treat results outside US markets as unreliable for now.",
  },
];

const LIMITATIONS = [
  "US-market only. Price, options, news, and macro sources are all oriented around US-listed equities and ETFs; non-US tickers aren't reliably supported and thinly-covered US names may come back with sparse evidence.",
  "No intraday tick data or Level 2 order book. Options positioning and price moves are summarized, not tick-by-tick.",
  "The significance check means small, “boring” moves intentionally get a shallow investigation. This is a deliberate cost/latency tradeoff, not a coverage gap to fix.",
  "Like any LLM system, outputs can be incomplete, out of date, or simply wrong. Every claim should be checked against a primary source before you act on it.",
];

const ROADMAP = [
  {
    status: "Planned",
    title: "Crypto & FX coverage",
    body: "Extend beyond equities/ETFs to major crypto and FX pairs.",
  },
  {
    status: "Planned",
    title: "Multi-ticker comparisons",
    body: "Ask about two tickers at once (“AAPL vs MSFT this week”) in a single run.",
  },
  {
    status: "In progress",
    title: "Persistent query history",
    body: "Save past investigations across sessions instead of resetting on refresh.",
  },
];

function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <h2 className="flex items-center gap-2 text-xs font-bold uppercase tracking-[0.14em] text-primary">
      <span className="size-1.5 rounded-full bg-primary" aria-hidden />
      {children}
    </h2>
  );
}

function ExternalLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="font-medium text-primary underline-offset-2 hover:underline"
    >
      {children}
    </a>
  );
}

export default function AboutPage() {
  return (
    <div className="space-y-12">
      {/* ── Under the hood — hero card ─────────────────────────────────── */}
      <section className="elevated rounded-3xl border border-primary/15 bg-gradient-to-br from-accent/60 via-card to-card p-6 sm:p-10">
        <p className="text-xs font-bold uppercase tracking-[0.14em] text-primary">
          Under the Hood
        </p>
        <h1 className="mt-2 text-xl font-bold tracking-tight sm:text-2xl">
          How Agentic Market Explainer works
        </h1>
        <p className="mt-4 max-w-4xl text-[15px] leading-7 text-muted-foreground sm:text-base">
          Every stock move gets a headline. Almost none of them get a real answer. You
          open a chatbot, ask why your position is down 8%, and it gives you a
          plausible-sounding paragraph pulled from training data that&rsquo;s months
          old, with no idea what the price, volume, or news actually did today. I
          built this because that isn&rsquo;t good enough for anyone trying to
          understand what happened. Agentic Market Explainer pulls the actual
          price, volatility, and events first, then the news, options, and analyst data
          it needs, before it says why a stock moved. It shows its work, and when the
          evidence doesn&rsquo;t point to a cause, it is told to say so.
        </p>
        <p className="mt-4 text-sm text-muted-foreground">
          Designed, built and run by <ExternalLink href={AUTHOR_URL}>{AUTHOR_NAME}</ExternalLink>.
          The code, tests and design decisions are{" "}
          <ExternalLink href={REPO_URL}>on GitHub</ExternalLink>.
        </p>
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {PILLARS.map((p) => (
            <div
              key={p.title}
              className="elevated lift rounded-xl border-0 bg-card p-5"
              style={{ borderTop: "4px solid var(--primary)" }}
            >
              <span className="text-2xl" aria-hidden>
                {p.icon}
              </span>
              <h3 className="mt-3 text-sm font-semibold">{p.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                {p.body}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* ── Pipeline ───────────────────────────────────────────────────── */}
      <section className="space-y-5">
        <SectionLabel>Pipeline</SectionLabel>
        <ol className="space-y-5">
          {PIPELINE.map((step) => (
            <li key={step.title} className="flex gap-4">
              <span className="mt-0.5 text-lg" aria-hidden>
                {step.icon}
              </span>
              <div>
                <h3 className="text-sm font-semibold">{step.title}</h3>
                <p className="mt-1 max-w-3xl text-sm leading-relaxed text-muted-foreground">
                  {step.body}
                </p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      {/* ── Data tools ─────────────────────────────────────────────────── */}
      <section className="space-y-5">
        <SectionLabel>Data Tools</SectionLabel>
        <div className="grid gap-4 sm:grid-cols-2">
          {TOOLS.map((t) => (
            <div key={t.name + t.module} className="elevated lift rounded-xl border-0 bg-card p-5">
              <div className="flex items-center gap-2">
                <span aria-hidden>{t.icon}</span>
                <code className="text-[13px] font-semibold">{t.name}</code>
                <span className="ml-auto rounded-full bg-muted px-2.5 py-0.5 text-[10px] text-muted-foreground">
                  {t.module}
                </span>
              </div>
              <p className="mt-2.5 text-sm leading-relaxed text-muted-foreground">
                {t.body}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* ── How it's tested ────────────────────────────────────────────── */}
      <section className="space-y-5">
        <SectionLabel>How It&rsquo;s Tested</SectionLabel>
        <div className="grid gap-4 sm:grid-cols-2">
          {TESTING.map((t) => (
            <div key={t.title} className="elevated rounded-xl border-0 bg-card p-5">
              <h3 className="text-sm font-semibold">{t.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{t.body}</p>
            </div>
          ))}
        </div>
        <p className="max-w-3xl text-sm leading-relaxed text-muted-foreground">
          The main limitation: there is no labelled ground truth yet, so none of this shows
          whether the top-ranked cause is the <em>true</em> one, and a real number attached to
          the wrong fact would pass the figure check. Hand-labelled cases are the next step.
          Methods, full tables and caveats are in the{" "}
          <ExternalLink href={REPORT_URL}>evaluation report</ExternalLink>.
        </p>
      </section>

      {/* ── FAQs ───────────────────────────────────────────────────────── */}
      <section className="space-y-5">
        <SectionLabel>FAQs</SectionLabel>
        <div className="space-y-3">
          {FAQS.map((f) => (
            <details key={f.q} className="group elevated rounded-xl border-0 bg-card px-5 py-4">
              <summary className="cursor-pointer select-none text-sm font-medium marker:text-primary">
                {f.q}
              </summary>
              <p className="mt-2 max-w-3xl text-sm leading-relaxed text-muted-foreground">
                {f.a}
              </p>
            </details>
          ))}
        </div>
      </section>

      {/* ── Limitations ────────────────────────────────────────────────── */}
      <section className="space-y-5">
        <SectionLabel>Limitations</SectionLabel>
        <div className="elevated rounded-xl border-0 bg-card p-6">
          <ul className="list-disc space-y-3 pl-5 text-sm leading-relaxed text-muted-foreground">
            {LIMITATIONS.map((l) => (
              <li key={l.slice(0, 24)}>{l}</li>
            ))}
          </ul>
        </div>
      </section>

      {/* ── Roadmap ────────────────────────────────────────────────────── */}
      <section className="space-y-5">
        <SectionLabel>On the Roadmap</SectionLabel>
        <div className="space-y-3">
          {ROADMAP.map((r) => (
            <div key={r.title} className="elevated flex flex-wrap items-baseline gap-x-4 gap-y-1 rounded-xl border-0 bg-card px-5 py-4">
              <span
                className={
                  r.status === "In progress"
                    ? "rounded-full border border-primary/30 bg-accent px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-primary"
                    : "rounded-full border bg-muted px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-muted-foreground"
                }
              >
                {r.status}
              </span>
              <h3 className="text-sm font-semibold">{r.title}</h3>
              <p className="w-full pl-0 text-sm text-muted-foreground sm:w-auto sm:flex-1">
                {r.body}
              </p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
