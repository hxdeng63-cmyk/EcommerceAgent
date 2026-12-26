import type {
  ApiScenario,
  ApiDecompositionRow,
  ApiTerminalResponse,
  DemoRole,
  RowCategory,
  TerminalStatus,
} from '../api/contract';

export function categoryLabel(category: RowCategory): string {
  switch (category) {
    case 'TOTAL':
      return '合计';
    default:
      return category;
  }
}

export function rowLabel(row: ApiDecompositionRow): string {
  const label = categoryLabel(row.category);
  return row.period && !label.startsWith('month:') ? row.period + ' · ' + label : label;
}

export function ratioLabel(row: ApiDecompositionRow): string {
  return row.mom_pct !== undefined ? '环比' : row.share !== undefined ? '占比' : '';
}

export function ratioValue(row: ApiDecompositionRow): string {
  const ratio = row.mom_pct !== undefined ? row.mom_pct : row.share;
  return ratio == null ? '不可比 / NULL' : formatMetricValue(ratio, '%');
}

export function roleLabel(role: DemoRole): string {
  switch (role) {
    case 'analyst':
      return '分析师 · 全站指标';
    case 'ops':
      return '运营 · 授权品类 M11';
    case 'manager':
      return '管理层 · 全站汇总';
  }
}

export function scenarioLabel(scenario: ApiScenario, role?: DemoRole): string {
  void scenario;
  void role;
  return '真实只读模式';
}

export function statusLabel(status: TerminalStatus): string {
  switch (status) {
    case 'answered':
      return '已回答 · 契约数据';
    case 'partial':
      return '部分可核实 · 存在缺口';
    case 'clarify':
      return '待澄清（一项）';
    case 'denied':
      return '权限拒绝';
    case 'fallback':
      return '能力边界 / 诚实缺口';
    case 'error':
      return '请求/契约错误';
  }
}

export function formatMetricValue(
  value: number | null,
  unit = '',
  options?: { signed?: boolean },
): string {
  if (value === null) return '缺失/不可算';
  if (unit === '%') return (value * 100).toFixed(2) + '%';
  const abs = Math.abs(value).toLocaleString('zh-CN', { maximumFractionDigits: 2 });
  const suffix = unit ? ` ${unit}` : '';
  if (options?.signed) {
    if (value > 0) return `+${abs}${suffix}`;
    if (value < 0) return `-${abs}${suffix}`;
    return `0${suffix}`;
  }
  return value < 0 ? `-${abs}${suffix}` : `${abs}${suffix}`;
}

export function responseUnit(response: ApiTerminalResponse | null | undefined): string {
  if (!response) return '';
  const match = response.scope.match(/单位=([^|）]+)/);
  if (!match) return '';
  const unit = match[1].trim();
  if (/^(ratio|late_rate|bad_review_rate)$/.test(unit)) return '%';
  return unit.startsWith('BRL (') ? 'BRL' : unit;
}

export function formatDelta(before: number | null, after: number | null): {
  delta: number | null;
  pctText: string;
} {
  if (before === null || after === null) {
    return { delta: null, pctText: '不可计算' };
  }
  const delta = after - before;
  if (before === 0) {
    return { delta, pctText: '—' };
  }
  const pct = (delta / before) * 100;
  const sign = pct > 0 ? '+' : pct < 0 ? '-' : '';
  return { delta, pctText: `${sign}${Math.abs(pct).toFixed(1)}%` };
}

export function nowLabel(): string {
  return new Date().toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
}

export function createThreadId(role: DemoRole, scenario: ApiScenario): string {
  const rand = Math.random().toString(36).slice(2, 8);
  return `v2-${role}-${scenario}-${Date.now().toString(36)}-${rand}`;
}
