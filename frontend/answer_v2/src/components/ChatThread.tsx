import { type RefObject } from 'react';
import {
  BarChart3,
  Table2,
  ShieldCheck,
  AlertTriangle,
  HelpCircle,
  Info,
  Sparkles,
  Ban,
  Database,
  Lightbulb,
} from 'lucide-react';
import type { ApiTerminalResponse, DemoRole } from '../api/contract';
import {
  rowLabel, ratioLabel, ratioValue,
  formatDelta,
  formatMetricValue,
  responseUnit,
  roleLabel,
  statusLabel,
} from '../utils/format';
import { EvidencePopover } from './EvidencePopover';
import type { WorkbenchTab } from './WorkbenchDrawer';
import type { CategoryFilter } from './PriceVolumeChart';

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  timestamp: string;
  text?: string;
  kind?: 'streaming' | 'response';
  response?: ApiTerminalResponse;
  submissionId?: string;
}

interface ChatThreadProps {
  messages: ChatMessage[];
  activeRole: DemoRole;
  threadId: string;
  onOpenWorkbench: (
    response: ApiTerminalResponse,
    tab: WorkbenchTab,
    category: CategoryFilter,
    triggerEl: HTMLElement | null,
  ) => void;
  onFollowUpClick: (followUpText: string) => void;
  bottomRef: RefObject<HTMLDivElement | null>;
}

export function ChatThread({
  messages,
  activeRole,
  threadId,
  onOpenWorkbench,
  onFollowUpClick,
  bottomRef,
}: ChatThreadProps) {
  return (
    <section
      className="chat-log"
      role="log"
      aria-live="polite"
      aria-atomic="false"
      aria-relevant="additions"
      aria-label="经营分析对话记录"
    >
      <article className="welcome-card">
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap' }}>
          <h2 className="welcome-title">真实只读对话，按需展开 V2 数据工作台</h2>
          <span className="status-pill verified">
            同源接口模式 /api/v2
          </span>
        </div>
        <p className="welcome-desc">
          全部数值、表格、图表与证据均由 V2 响应契约动态驱动，空值不补零。
          当前本机明文角色头：<strong>{roleLabel(activeRole)}</strong>，非生产鉴权。
          切换角色将立即销毁旧历史、缓存与在途请求。
        </p>
        <div className="welcome-tags">
          <span className="meta-chip">
            <Sparkles size={13} aria-hidden="true" />
            Olist 只读数仓 · 已签指标口径
          </span>
          <span className="meta-chip mono">隔离会话：{threadId}</span>
        </div>
      </article>

      {messages.map((msg) => {
        if (msg.role === 'user') {
          return (
            <div key={msg.id} className="msg-row user">
              <div className="msg-meta">
                <span>{roleLabel(activeRole)}</span>
                <span className="num">{msg.timestamp}</span>
              </div>
              <div className="user-bubble">{msg.text}</div>
            </div>
          );
        }

        if (msg.kind === 'streaming' || !msg.response) {
          return (
            <div key={msg.id} className="msg-row assistant">
              <div className="msg-meta">
                <span>CommerceAgent V2</span>
                <span className="num">{msg.timestamp}</span>
              </div>
              <article className="assistant-card streaming" data-testid="streaming-card">
                <div className="typing-indicator" aria-label="正在等待接口返回">
                  <span className="typing-dot" aria-hidden="true" />
                  <span className="typing-dot" aria-hidden="true" />
                  <span className="typing-dot" aria-hidden="true" />
                  <span>
                    {msg.submissionId
                      ? `正在轮询异步结果（${msg.submissionId}）…`
                      : '正在提交 V2 请求…'}
                  </span>
                </div>
              </article>
            </div>
          );
        }

        const resp = msg.response;
        const isWarn =
          resp.status === 'partial' ||
          resp.status === 'denied' ||
          resp.status === 'error' ||
          resp.status === 'fallback';
        const hasRows = resp.rows.length > 0;
        const unit = responseUnit(resp);
        const isDecomposition = resp.rows.some(
          (row) => row.before !== null && (row.volume !== null || row.price !== null),
        );

        return (
          <div key={msg.id} className="msg-row assistant">
            <div className="msg-meta">
              <span>CommerceAgent V2</span>
              <span className="num">{msg.timestamp}</span>
              <span
                className={`status-pill ${
                  resp.status === 'answered'
                    ? 'verified'
                    : isWarn
                      ? 'missing'
                      : 'neutral'
                }`}
              >
                {statusLabel(resp.status)}
              </span>
            </div>

            <article
              className={`assistant-card ${isWarn ? 'missing-card' : ''}`}
              data-testid={`response-card-${resp.status}`}
            >
              {/* Scope Bar */}
              <div className="scope-bar" data-testid="response-scope">
                <span>口径：{resp.scope}</span>
              </div>

              {/* Main Verifiable Conclusion */}
              <p className="answer-headline" style={resp.status === 'denied' ? { display: 'flex', gap: 8, alignItems: 'flex-start' } : undefined}>
                {resp.status === 'denied' && (
                  <Ban size={18} style={{ flexShrink: 0, marginTop: 3, color: '#92400e' }} aria-hidden="true" />
                )}
                <span>{resp.answer}</span>
              </p>

              {/* Dynamic KPI Tiles driven ONLY by returned rows */}
              {hasRows && (
                <div
                  className={`kpi-grid num ${
                    resp.rows.length === 1
                      ? 'cols-1'
                      : resp.rows.length === 2
                        ? 'cols-2'
                        : resp.rows.length === 3
                          ? 'cols-3'
                          : ''
                  }`}
                >
                  {resp.rows.map((row) => {
                    const isIncomplete =
                      row.after === null ||
                      (isDecomposition && (row.volume === null || row.price === null));
                    const { delta, pctText } = formatDelta(row.before, row.after);
                    return (
                      <div
                        key={rowLabel(row)}
                        className={`kpi-tile ${
                          isIncomplete ? 'warn' : (delta ?? 0) < 0 ? 'neg' : (delta ?? 0) > 0 ? 'pos' : ''
                        }`}
                      >
                        <span className="kpi-label">{rowLabel(row)}</span>
                        <span className="kpi-value">
                          {isDecomposition
                            ? `${formatMetricValue(row.before, unit)} → ${formatMetricValue(row.after, unit)}`
                            : formatMetricValue(row.after, unit)}
                        </span>
                        <span className="kpi-sub">
                          {isIncomplete
                            ? '存在缺失字段（未补零）'
                            : isDecomposition
                              ? `${formatMetricValue(delta, unit, { signed: true })} (${pctText}) · 量 ${formatMetricValue(row.volume, unit, { signed: true })} / 价 ${formatMetricValue(row.price, unit, { signed: true })}`
                              : row.before === null
                                ? ratioLabel(row) ? ratioLabel(row) + ' ' + ratioValue(row) : unit || '按服务端已签口径展示'
                                : `期初 ${formatMetricValue(row.before, unit)} · ${formatMetricValue(delta, unit, { signed: true })} (${pctText})`}
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}

              {/* Structured Contract Arrays */}
              <div className="missing-sections">
                {resp.gaps.length > 0 && (
                  <div className="info-block gap">
                    <h3 className="info-block-title">
                      <AlertTriangle size={14} aria-hidden="true" />
                      缺口与冲突说明
                    </h3>
                    <ul className="info-list">
                      {resp.gaps.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {resp.hypotheses.length > 0 && (
                  <div className="info-block">
                    <h3 className="info-block-title">
                      <Lightbulb size={14} aria-hidden="true" />
                      待证假设（非已证实原因）
                    </h3>
                    <ul className="info-list">
                      {resp.hypotheses.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {resp.needed.length > 0 && (
                  <div className="info-block">
                    <h3 className="info-block-title">
                      <Database size={14} aria-hidden="true" />
                      所需补充数据
                    </h3>
                    <ul className="info-list">
                      {resp.needed.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {resp.advice.length > 0 && (
                  <div className="info-block">
                    <h3 className="info-block-title">
                      <Info size={14} aria-hidden="true" />
                      通用建议
                    </h3>
                    <ul className="info-list">
                      {resp.advice.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {resp.follow_up && (
                  <div className="info-block followup">
                    <h3 className="info-block-title">
                      <HelpCircle size={14} aria-hidden="true" />
                      追问（唯一）
                    </h3>
                    <p className="answer-text" style={{ fontSize: '13.5px', color: '#111827' }}>
                      {resp.follow_up}
                    </p>
                    <div className="followup-options">
                      <button
                        type="button"
                        className="followup-btn"
                        onClick={() => onFollowUpClick(resp.follow_up!)}
                      >
                        用此追问继续对话
                      </button>
                    </div>
                  </div>
                )}
              </div>

              {/* Evidence Chips */}
              {resp.evidence.length > 0 && (
                <div className="evidence-row">
                  <span className="evidence-label">证据（{resp.evidence.length}）：</span>
                  {resp.evidence.map((ev) => (
                    <EvidencePopover key={ev.id} record={ev} />
                  ))}
                </div>
              )}

              {/* Actions */}
              <div className="card-actions">
                <button
                  type="button"
                  className="action-primary"
                  onClick={(e) => onOpenWorkbench(resp, 'chart', 'ALL', e.currentTarget)}
                >
                  <BarChart3 size={14} aria-hidden="true" />
                  展开数据图表
                </button>
                <button
                  type="button"
                  className="action-secondary"
                  onClick={(e) => onOpenWorkbench(resp, 'table', 'ALL', e.currentTarget)}
                >
                  <Table2 size={14} aria-hidden="true" />
                  查看指标表格
                </button>
                <button
                  type="button"
                  className="action-secondary"
                  onClick={(e) => onOpenWorkbench(resp, 'evidence', 'ALL', e.currentTarget)}
                >
                  <ShieldCheck size={14} aria-hidden="true" />
                  证据与口径
                </button>
              </div>
            </article>
          </div>
        );
      })}

      <div ref={bottomRef} aria-hidden="true" />
    </section>
  );
}
