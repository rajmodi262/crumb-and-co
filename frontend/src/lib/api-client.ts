/**
 * API Client for the Crumb & Co. Content Pipeline Backend.
 * 
 * All frontend communication with the backend goes through this typed client.
 * The frontend NEVER imports agent or backend Python code directly.
 */

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';

// ── Types matching backend Pydantic models ────────────────────────

export interface RunListItem {
  run_id: string;
  started_at: string;
  status: string;
  spend_total: number;
}

export interface StartRunRequest {
  auto_approve?: boolean;
  offline?: boolean;
  /** Real-business mode: public sources scraped as inspiration (no login) */
  website_url?: string;
  instagram_handle?: string;
}

export interface StartRunResponse {
  run_id: string;
  status: string;
}

export interface HITLRequest {
  action: 'approve' | 'reject';
  feedback?: string;
}

export interface HITLResponse {
  run_id: string;
  gate: string;
  status: string;
}

export interface Asset {
  day: number;
  format: 'post' | 'video';
  file: string;
  caption_file: string;
  caption_text: string;
  qa_status: 'pending' | 'pass' | 'fail';
  qa_notes: string;
}

export interface Analysis {
  observed_facts: string[];
  assumptions: string[];
  target_audience_summary: string;
  strongest_offers: string[];
  brand_voice_summary: string;
  trust_signals: string[];
  customer_needs: string[];
  local_seasonal_opportunities: string[];
  gaps: string[];
}

export interface Strategy {
  week_objective: string;
  target_audience: string;
  content_pillars: string[];
  key_messages: string[];
  tone: string;
  ctas: string[];
  format_mix: {
    posts: number;
    videos: number;
  };
  reasoning: string;
}

export interface ContentPlanItem {
  day: number;
  date: string;
  format: 'post' | 'video';
  topic: string;
  hook: string;
  content_idea: string;
  caption_direction: string;
  cta: string;
  business_insight: string;
}

export interface TraceEvent {
  ts: string;
  run_id: string;
  agent: string;
  action: string;
  input_summary: string;
  output_summary: string;
  status: string;
  attempt: number;
  cost_inr: number;
  duration_ms: number;
  extra?: Record<string, unknown>;
}

export interface HealthResponse {
  status: string;
  version: string;
}

export interface RunState {
  run_id: string;
  started_at: string;
  status: string;
  business: Record<string, unknown> | null;
  source_pack: Record<string, unknown> | null;
  analysis: Analysis | null;
  strategy: Strategy | null;
  content_plan: ContentPlanItem[];
  assets: Asset[];
  spend: {
    total_inr: number;
    cap_inr: number;
    line_items: Array<{ tool: string; purpose: string; cost_inr: number }>;
  };
  hitl: {
    after_analysis: { status: string; feedback: string | null };
    after_strategy: { status: string; feedback: string | null };
    before_generation: { status: string; feedback: string | null };
  };
}

// ── API Client Functions ──────────────────────────────────────────

async function fetchJSON<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!response.ok) {
    const error = await response.text();
    throw new Error(`API Error ${response.status}: ${error}`);
  }
  return response.json();
}

/** GET /health */
export async function healthCheck(): Promise<HealthResponse> {
  return fetchJSON('/health');
}

/** POST /runs — Start a new pipeline run */
export async function startRun(request: StartRunRequest = {}): Promise<StartRunResponse> {
  return fetchJSON('/runs', {
    method: 'POST',
    body: JSON.stringify(request),
  });
}

/** GET /runs — List all runs */
export async function listRuns(): Promise<RunListItem[]> {
  return fetchJSON('/runs');
}

/** GET /runs/{id} — Get full run state */
export async function getRun(runId: string): Promise<RunState> {
  return fetchJSON(`/runs/${runId}`);
}

/** GET /runs/{id}/assets — List assets for a run */
export async function getAssets(runId: string): Promise<Asset[]> {
  return fetchJSON(`/runs/${runId}/assets`);
}

/** GET /runs/{id}/events — All recorded trace events for a run (Run Replay) */
export async function getRunEvents(runId: string, limit = 1000): Promise<TraceEvent[]> {
  return fetchJSON(`/runs/${runId}/events?limit=${limit}`);
}

/** POST /runs/{id}/hitl/{gate} — Submit HITL decision */
export async function submitHITL(
  runId: string,
  gate: string,
  request: HITLRequest
): Promise<HITLResponse> {
  return fetchJSON(`/runs/${runId}/hitl/${gate}`, {
    method: 'POST',
    body: JSON.stringify(request),
  });
}

/** Convert a backend file path such as outputs/assets/day_1_post/image.png into a browser URL.
 *
 * Every run overwrites the SAME file paths, so pass the run_id as `version` —
 * it becomes a cache-busting query param. Without it the browser keeps serving
 * the previous run's cached image forever.
 */
export function backendAssetUrl(filePath: string, version?: string): string {
  let normalized = filePath.replace(/\\/g, '/').replace(/^\/+/, '');
  if (normalized.startsWith('http://') || normalized.startsWith('https://')) {
    return normalized;
  }
  const outputsIndex = normalized.toLowerCase().lastIndexOf('outputs/');
  if (outputsIndex >= 0) {
    normalized = normalized.slice(outputsIndex);
  }
  const base = normalized.startsWith('outputs/')
    ? `${API_BASE}/${normalized}`
    : `${API_BASE}/outputs/${normalized}`;
  return version ? `${base}?v=${encodeURIComponent(version.slice(0, 8))}` : base;
}

/** GET /runs/{id}/trace — SSE stream of trace events */
export function subscribeToTrace(
  runId: string,
  onEvent: (event: TraceEvent) => void,
  onError?: (error: Error) => void
): () => void {
  const eventSource = new EventSource(`${API_BASE}/runs/${runId}/trace`);

  eventSource.onmessage = (e) => {
    try {
      const event: TraceEvent = JSON.parse(e.data);
      onEvent(event);
    } catch {
      // Skip keepalive or malformed events
    }
  };

  eventSource.onerror = () => {
    onError?.(new Error('SSE connection error'));
  };

  // Return unsubscribe function
  return () => eventSource.close();
}
