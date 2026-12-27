/* API client for the FastAPI backend — mirrors backend/volatility_explainer/api/schemas.py.
   That file is the source of truth; keep these types in sync with it. */

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8080";

/** Which vendor runs an investigation (AnalyzeRequest.provider). The backend picks each
 *  vendor's model. */
export type LlmProvider = "anthropic" | "openai";

/** GET /v1/models — one vendor the model picker offers, as this server runs it. */
export interface ModelOption {
  provider: LlmProvider;
  /** Company display name: "OpenAI" | "Anthropic". */
  vendor: string;
  /** The model ID the server runs for this vendor. */
  model: string;
  /** OpenAI reasoning effort; null when the model has no separate reasoning step. */
  reasoning_effort: string | null;
  /** False when a run on this vendor would be refused; see `unavailable_reason`. */
  available: boolean;
  /** Why it's unavailable. Absent from backends that predate it: treat as "not_configured". */
  unavailable_reason?: "not_configured" | "out_of_credits" | null;
}

export interface Citation {
  number: number;
  source: string;
  url: string;
}

export interface Tile {
  agent: string;
  title: string;
  summary: string;
  reasoning: string;
  citations: Citation[];
}

export interface Hypothesis {
  rank: number;
  hypothesis: string;
  evidence: string;
  confidence: "high" | "medium" | "low";
  caveat: string;
}

export interface AnalysisResult {
  ticker: string | null;
  query: string;
  status: "complete" | "incomplete" | "guardrail" | "error";
  /** "What happened" — computed in code from the price data. */
  overview: string;
  /** "Why" — the model's explanation, written after its hypotheses. */
  summary: string;
  /** Sources cited in `summary`: a `[n]` marker there is the citation with that number. */
  citations: Citation[];
  tiles: Tile[];
  hypotheses: Hypothesis[];
  cache_hits: string[];
  error_message: string;
}

export interface PricePoint {
  date: string;
  close: number;
}

/** The chart's periods; the backend rejects anything else with a 422. */
export type ChartPeriod = "1W" | "1M" | "6M" | "YTD" | "1Y";

export interface PriceHistory {
  ticker: string;
  period: ChartPeriod;
  points: PricePoint[];
}

export interface Stat {
  label: string;
  value: string;
  delta: string | null;
}

export interface TickerStats {
  ticker: string;
  quick: Stat[];
  analyst: Stat[];
}

export interface AnalyzeCallbacks {
  onStarted?: (ticker: string, sessionId: string) => void;
  onStep?: (label: string) => void;
  /** The deterministic "what happened" paragraph, sent once right after the price fetch. */
  onOverview?: (text: string) => void;
  /** The "why" paragraph as written so far. CUMULATIVE, not a delta — replace, don't append.
   *  Always superseded by the `summary` on the final result. */
  onSummary?: (text: string) => void;
  onResult?: (result: AnalysisResult) => void;
  onGuardrail?: (message: string) => void;
  onError?: (message: string) => void;
}

/* The anonymous ID sent with each run: one per page load, held in memory only. Nothing is
 * stored on the device, so a reload or a new tab starts a new one (PRIVACY.md). Navigating
 * between pages keeps it: this module lives as long as the page. */
let pageSessionId: string | null = null;

function sessionId(): string {
  if (!pageSessionId) {
    pageSessionId = crypto.randomUUID();
    // Versions before 2026-12 kept the ID in localStorage across visits; drop that copy.
    try {
      localStorage.removeItem("volx_session_id");
    } catch {
      // storage blocked (private mode, settings): there is nothing to remove
    }
  }
  return pageSessionId;
}

/* What a reader sees when the request itself fails, in place of the browser's own text
 * ("TypeError: Failed to fetch", "Load failed") or a bare status code. */
export const UNREACHABLE_MESSAGE =
  "Couldn't reach the server. Check your connection and try again.";
const DROPPED_MESSAGE =
  "The connection closed before the investigation finished. Please try again.";

export function requestFailedMessage(status: number): string {
  if (status === 422) return "That question couldn't be read. Keep it under 500 characters and try again.";
  if (status === 429) return "Too many requests right now. Please wait a moment and try again.";
  if (status >= 500) return "The server is having trouble right now. Please try again in a minute.";
  return `The request failed (${status}). Please try again.`;
}

/* POST /v1/analyze streams SSE; EventSource can't POST, so parse the fetch body stream.
 * Never throws: every failure ends in exactly one onError call, unless the caller aborted. */
export async function analyzeStream(
  query: string,
  provider: LlmProvider,
  cb: AnalyzeCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/v1/analyze`, {
      method: "POST",
      headers: {
        "content-type": "application/json",
        "x-session-id": sessionId(),
      },
      // A backend older than the model picker ignores `provider` and uses its default.
      body: JSON.stringify({ query, provider }),
      signal,
    });
  } catch {
    // Offline, DNS, CORS, or a cold start that timed out: the browser says only "TypeError".
    if (!signal?.aborted) cb.onError?.(UNREACHABLE_MESSAGE);
    return;
  }
  if (!res.ok || !res.body) {
    cb.onError?.(requestFailedMessage(res.status));
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let eventName = "";
  let terminated = false;

  const dispatch = (name: string, data: string) => {
    let payload;
    try {
      payload = JSON.parse(data);
    } catch {
      return; // a garbled event is skipped; a lost terminal one is reported below
    }
    if (name === "result" || name === "guardrail" || name === "error") terminated = true;
    if (name === "investigation_started") cb.onStarted?.(payload.ticker, payload.session_id);
    else if (name === "step") cb.onStep?.(payload.label);
    else if (name === "overview") cb.onOverview?.(payload.text);
    else if (name === "summary") cb.onSummary?.(payload.text);
    else if (name === "result") cb.onResult?.(payload as AnalysisResult);
    else if (name === "guardrail") cb.onGuardrail?.(payload.message);
    else if (name === "error") cb.onError?.(payload.message);
  };

  for (;;) {
    let chunk: ReadableStreamReadResult<Uint8Array>;
    try {
      chunk = await reader.read();
    } catch {
      // The network dropped mid-run (or the caller aborted, which needs no message).
      break;
    }
    const { done, value } = chunk;
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let idx;
    while ((idx = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, idx).trimEnd();
      buffer = buffer.slice(idx + 1);
      if (line.startsWith("event:")) eventName = line.slice(6).trim();
      else if (line.startsWith("data:") && eventName) {
        dispatch(eventName, line.slice(5).trim());
        eventName = "";
      }
    }
  }

  // The stream can close with no terminal event: a backend restart (uvicorn --reload), a
  // crash or a dropped connection mid-run. Without this the caller never leaves its running
  // state and the query bar stays locked.
  if (!terminated && !signal?.aborted) {
    cb.onError?.(DROPPED_MESSAGE);
  }
}

export async function fetchHistory(
  ticker: string,
  period: ChartPeriod,
): Promise<PriceHistory> {
  const res = await fetch(
    `${API_BASE}/v1/tickers/${encodeURIComponent(ticker)}/history?period=${period}`,
  );
  if (!res.ok) throw new Error(`history ${res.status}`);
  return res.json();
}

export async function fetchStats(ticker: string): Promise<TickerStats> {
  const res = await fetch(
    `${API_BASE}/v1/tickers/${encodeURIComponent(ticker)}/stats`,
  );
  if (!res.ok) throw new Error(`stats ${res.status}`);
  return res.json();
}

export async function fetchModels(): Promise<ModelOption[]> {
  const res = await fetch(`${API_BASE}/v1/models`);
  if (!res.ok) throw new Error(`models ${res.status}`);
  return (await res.json()).options;
}
