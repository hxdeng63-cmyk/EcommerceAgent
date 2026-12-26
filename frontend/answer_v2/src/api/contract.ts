/**
 * CommerceAgent V2 隔离接口契约（严格仅依赖约定标准 JSON 字段，不依赖未约定扩展字段）
 */

export type DemoRole = 'ops' | 'manager' | 'analyst';
export type ApiScenario = 'complete' | 'missing';
export type TerminalStatus = 'answered' | 'partial' | 'clarify' | 'denied' | 'fallback' | 'error';
export type RowCategory = string;

export interface AskRequestPayload {
  query: string;
  thread_id: string;
  scenario?: ApiScenario;
}

export interface AsyncSubmitResponse {
  submission_id: string;
}

export interface PendingResultResponse {
  status: 'pending';
}

export interface ApiEvidenceItem {
  id: string;
  source: string;
  detail: string;
  published_at?: string;
  retrieved_at?: string;
}

export interface ApiDecompositionRow {
  category: RowCategory;
  period?: string;
  share?: number | null;
  mom_pct?: number | null;
  before: number | null;
  after: number | null;
  volume: number | null;
  price: number | null;
}

export interface ApiTerminalResponse {
  status: TerminalStatus;
  answer: string;
  scope: string;
  gaps: string[];
  hypotheses: string[];
  needed: string[];
  advice: string[];
  follow_up: string | null;
  evidence: ApiEvidenceItem[];
  rows: ApiDecompositionRow[];
}

export type PollResultResponse = PendingResultResponse | ApiTerminalResponse;

export const DEMO_ROLES: Array<{
  id: DemoRole;
  label: string;
  shortLabel: string;
  scopeLabel: string;
}> = [
  { id: 'analyst', label: '分析师 · 全站指标', shortLabel: '分析师', scopeLabel: '可见 M01–M20 已签口径' },
  { id: 'ops', label: '运营 · 授权品类 M11', shortLabel: '运营', scopeLabel: '仅可见授权品类绝对金额' },
  { id: 'manager', label: '管理层 · 全站汇总', shortLabel: '管理层', scopeLabel: '可见全站汇总，无品类明细' },
];

export const VALID_TERMINAL_STATUSES = new Set<TerminalStatus>([
  'answered',
  'partial',
  'clarify',
  'denied',
  'fallback',
  'error',
]);

export const VALID_ROW_CATEGORY_RE = /^[A-Za-z0-9_.:/-]{1,80}$/;

function isNullableNumber(val: unknown): val is number | null {
  return val === null || (typeof val === 'number' && Number.isFinite(val));
}

function isStringArray(val: unknown): val is string[] {
  return Array.isArray(val) && val.every((item) => typeof item === 'string');
}

function isEvidenceItem(val: unknown): val is ApiEvidenceItem {
  if (!val || typeof val !== 'object') return false;
  const obj = val as Record<string, unknown>;
  if (typeof obj.id !== 'string' || typeof obj.source !== 'string' || typeof obj.detail !== 'string') {
    return false;
  }
  if (obj.published_at !== undefined && typeof obj.published_at !== 'string') return false;
  if (obj.retrieved_at !== undefined && typeof obj.retrieved_at !== 'string') return false;
  return true;
}

function isDecompositionRow(val: unknown): val is ApiDecompositionRow {
  if (!val || typeof val !== 'object') return false;
  const obj = val as Record<string, unknown>;
  return (
    typeof obj.category === 'string' &&
    VALID_ROW_CATEGORY_RE.test(obj.category) &&
    isNullableNumber(obj.before) &&
    isNullableNumber(obj.after) &&
    isNullableNumber(obj.volume) &&
    (obj.period === undefined || typeof obj.period === 'string') &&
    (obj.share === undefined || isNullableNumber(obj.share)) &&
    (obj.mom_pct === undefined || isNullableNumber(obj.mom_pct)) &&
    isNullableNumber(obj.price)
  );
}

export function isPendingResponse(val: unknown): val is PendingResultResponse {
  if (!val || typeof val !== 'object') return false;
  return (val as Record<string, unknown>).status === 'pending';
}

export function parseTerminalResponse(val: unknown): ApiTerminalResponse | null {
  if (!val || typeof val !== 'object') return null;
  const obj = val as Record<string, unknown>;
  if (typeof obj.status !== 'string' || !VALID_TERMINAL_STATUSES.has(obj.status as TerminalStatus)) {
    return null;
  }
  if (typeof obj.answer !== 'string' || typeof obj.scope !== 'string') return null;
  if (
    !isStringArray(obj.gaps) ||
    !isStringArray(obj.hypotheses) ||
    !isStringArray(obj.needed) ||
    !isStringArray(obj.advice)
  ) {
    return null;
  }
  if (!(obj.follow_up === null || typeof obj.follow_up === 'string')) return null;
  if (!Array.isArray(obj.evidence) || !obj.evidence.every(isEvidenceItem)) return null;
  if (!Array.isArray(obj.rows) || !obj.rows.every(isDecompositionRow)) return null;

  // Strictly pick only the agreed contract fields — never depend on extra fields
  return {
    status: obj.status as TerminalStatus,
    answer: obj.answer,
    scope: obj.scope,
    gaps: obj.gaps,
    hypotheses: obj.hypotheses,
    needed: obj.needed,
    advice: obj.advice,
    follow_up: obj.follow_up,
    evidence: obj.evidence.map((ev) => {
      const clean: ApiEvidenceItem = {
        id: ev.id,
        source: ev.source,
        detail: ev.detail,
      };
      if (ev.published_at !== undefined) clean.published_at = ev.published_at;
      if (ev.retrieved_at !== undefined) clean.retrieved_at = ev.retrieved_at;
      return clean;
    }),
    rows: obj.rows.map((r) => ({
      category: r.category,
      period: r.period,
      share: r.share,
      mom_pct: r.mom_pct,
      before: r.before,
      after: r.after,
      volume: r.volume,
      price: r.price,
    })),
  };
}
