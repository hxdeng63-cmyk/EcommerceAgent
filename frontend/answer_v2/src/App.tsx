import { useCallback, useEffect, useRef, useState } from 'react';
import { Tabs } from '@base-ui/react/tabs';
import {
  ArrowUp,
  LayoutPanelLeft,
  ShieldAlert,
  TrendingDown,
  UserCheck,
} from 'lucide-react';
import {
  DEMO_ROLES,
  type ApiScenario,
  type ApiTerminalResponse,
  type DemoRole,
} from './api/contract';
import {
  askViaAsyncContract,
} from './api/client';
import { createThreadId, nowLabel, roleLabel } from './utils/format';
import { ChatThread, type ChatMessage } from './components/ChatThread';
import { WorkbenchDrawer, type WorkbenchTab } from './components/WorkbenchDrawer';
import type { CategoryFilter } from './components/PriceVolumeChart';

interface QuickPrompt {
  id: string;
  label: string;
  query: string;
}

const REAL_SCENARIO: ApiScenario = 'complete';

function getQuickPromptsForRole(role: DemoRole): QuickPrompt[] {
  if (role === 'ops') {
    return [
      { id: 'ops-housewares', label: 'housewares M11', query: '查询 2018年7月 M11 housewares 品类销售额。' },
      { id: 'ops-bed-bath', label: 'bed_bath_table M11', query: '查询 2018年7月 M11 bed_bath_table 品类销售额。' },
      { id: 'ops-kb', label: 'M11 计算口径', query: '请解释 M11 品类销售贡献的定义和计算口径。' },
      { id: 'ops-boundary', label: '未授权品类边界', query: '查询 2018年7月 M11 health_beauty 品类销售额。' },
    ];
  }
  if (role === 'manager') {
    return [
      { id: 'mgr-m01', label: '全站 M01 销售额', query: '2018年7月 M01 商品销售额是多少？' },
      { id: 'mgr-m02', label: '全站 M02 订单数', query: '2018年7月 M02 有效订单数是多少？' },
      { id: 'mgr-kb', label: 'M04 计算口径', query: '什么是 M04 客单价的计算口径和定义？' },
      { id: 'mgr-boundary', label: '品类权限边界', query: '2018年7月 M11 housewares 品类销售额是多少？' },
    ];
  }
  return [
    { id: 'an-m11', label: '双品类 M11 对比', query: '查询 2018年7月 M11 housewares 和 bed_bath_table 品类销售额。' },
    { id: 'an-m01', label: '全站 M01 销售额', query: '2018年7月 M01 商品销售额是多少？' },
    { id: 'an-kb', label: 'M05 计算口径', query: '什么是 M05 支付金额合计的定义和计算口径？' },
    { id: 'an-fallback', label: '诚实能力边界', query: '咱们厂有多少全职员工？' },
  ];
}

function getDefaultQueryForRole(role: DemoRole): string {
  if (role === 'ops') return '查询 2018年7月 M11 housewares 和 bed_bath_table 品类销售额。';
  if (role === 'manager') return '2018年7月 M01 商品销售额是多少？';
  return '查询 2018年7月 M11 housewares 和 bed_bath_table 品类销售额。';
}

function prefersReducedMotion(): boolean {
  if (typeof window === 'undefined' || !window.matchMedia) return false;
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

export function App() {
  const [role, setRole] = useState<DemoRole>('analyst');
  const [threadId, setThreadId] = useState<string>(() => createThreadId('analyst', REAL_SCENARIO));
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [activeResponse, setActiveResponse] = useState<ApiTerminalResponse | null>(null);
  const [input, setInput] = useState('');
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<WorkbenchTab>('chart');
  const [selectedCategory, setSelectedCategory] = useState<CategoryFilter>('ALL');
  const [announcement, setAnnouncement] = useState('');
  const [runtimeLabel, setRuntimeLabel] = useState('Stage C1 真实影子服务 · 正在读取运行态…');
  const [isDesktop, setIsDesktop] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth >= 960 : true,
  );

  const isComposingRef = useRef(false);
  const topOpenBtnRef = useRef<HTMLButtonElement | null>(null);
  const returnFocusRef = useRef<HTMLElement | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const msgSeqRef = useRef(1);
  const requestGenRef = useRef(0);
  const roleRef = useRef<DemoRole>('analyst');
  const threadIdRef = useRef<string>(threadId);
  const abortRef = useRef<AbortController | null>(null);
  const announceTimerRef = useRef<number | null>(null);

  useEffect(() => {
    roleRef.current = role;
    threadIdRef.current = threadId;
  }, [role, threadId]);

  useEffect(() => {
    const controller = new AbortController();
    void fetch('/api/v2/runtime/info', {
      credentials: 'same-origin',
      cache: 'no-store',
      headers: { 'X-Demo-Role': role },
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const info = await response.json() as {
          stage?: string;
          runtime_mode?: string;
          model?: string;
          auth_mode?: string;
          doris_remote_verified?: boolean;
          kb514_local_ready?: boolean;
        };
        if (info.runtime_mode !== 'real') throw new Error('NOT_REAL_MODE');
        const stageLabel = info.stage === 'C2' ? 'Stage C2 同壳集成' : 'Stage C1 真实影子';
        setRuntimeLabel(
          `${stageLabel} · ${info.model || 'model未知'} · Doris ${info.doris_remote_verified ? '已验证' : '未验证'} · ` +
          `KB ${info.kb514_local_ready ? '本地就绪' : '未就绪'} · ${info.auth_mode || 'auth未知'} · 明文内网角色头`,
        );
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === 'AbortError') return;
        setRuntimeLabel('运行态读取失败 · 未确认真实模式');
      });
    return () => controller.abort();
  }, [role]);

  useEffect(() => {
    const mq = window.matchMedia('(min-width: 960px)');
    const update = () => setIsDesktop(mq.matches);
    update();
    mq.addEventListener('change', update);
    return () => mq.removeEventListener('change', update);
  }, []);

  const announce = useCallback((text: string) => {
    if (announceTimerRef.current !== null) {
      window.clearTimeout(announceTimerRef.current);
    }
    setAnnouncement('');
    announceTimerRef.current = window.setTimeout(() => {
      announceTimerRef.current = null;
      setAnnouncement(text);
    }, 10);
  }, []);

  const cancelInFlight = useCallback(() => {
    requestGenRef.current += 1;
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
  }, []);

  useEffect(() => {
    return () => {
      cancelInFlight();
      if (announceTimerRef.current !== null) {
        window.clearTimeout(announceTimerRef.current);
      }
    };
  }, [cancelInFlight]);

  const scrollToLatest = useCallback(() => {
    if (drawerOpen) return;
    const behavior: ScrollBehavior = prefersReducedMotion() ? 'auto' : 'smooth';
    window.requestAnimationFrame(() => {
      bottomRef.current?.scrollIntoView({ behavior, block: 'end' });
    });
  }, [drawerOpen]);

  const runAsk = useCallback(
    async (opts: {
      query: string;
      targetRole: DemoRole;
      targetThreadId: string;
      replaceHistory?: boolean;
      openWorkbench?: boolean;
    }) => {
      cancelInFlight();
      const gen = requestGenRef.current;
      const controller = new AbortController();
      abortRef.current = controller;

      const seq = msgSeqRef.current++;
      const ts = nowLabel();
      const userId = `u-${seq}`;
      const botId = `a-${seq}`;

      const userMsg: ChatMessage = { id: userId, role: 'user', timestamp: ts, text: opts.query };
      const loadingMsg: ChatMessage = { id: botId, role: 'assistant', timestamp: ts, kind: 'streaming' };

      setMessages((prev) =>
        opts.replaceHistory
          ? [userMsg, loadingMsg]
          : [...prev.filter((m) => m.kind !== 'streaming'), userMsg, loadingMsg],
      );
      if (!opts.replaceHistory) {
        scrollToLatest();
      }

      try {
        const terminal = await askViaAsyncContract(
          {
            query: opts.query,
            thread_id: opts.targetThreadId,
            scenario: REAL_SCENARIO,
          },
          {
            mode: 'api',
            role: opts.targetRole,
            signal: controller.signal,
            pollIntervalMs: 150,
            onSubmitted: (submissionId) => {
              if (
                requestGenRef.current !== gen ||
                roleRef.current !== opts.targetRole ||
                threadIdRef.current !== opts.targetThreadId
              ) {
                return;
              }
              setMessages((prev) =>
                prev.map((m) => (m.id === botId ? { ...m, submissionId } : m)),
              );
            },
          },
        );

        // Stale-response guard: discard late replies if role/session switched.
        if (
          requestGenRef.current !== gen ||
          roleRef.current !== opts.targetRole ||
          threadIdRef.current !== opts.targetThreadId
        ) {
          return;
        }
        abortRef.current = null;

        setActiveResponse(terminal);
        setMessages((prev) =>
          prev.map((m) =>
            m.id === botId ? { id: botId, role: 'assistant', timestamp: ts, kind: 'response', response: terminal } : m,
          ),
        );

        if (opts.openWorkbench) {
          setDrawerOpen(true);
        }
        announce(`已收到响应（${terminal.status}）：${terminal.answer.slice(0, 60)}`);
        if (!opts.replaceHistory) scrollToLatest();
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        if (
          requestGenRef.current !== gen ||
          roleRef.current !== opts.targetRole ||
          threadIdRef.current !== opts.targetThreadId
        ) {
          return;
        }
        abortRef.current = null;
        const errResp: ApiTerminalResponse = {
          status: 'error',
          answer: `请求异常：${err instanceof Error ? err.message : String(err)}`,
          scope: `角色=${opts.targetRole} · 真实只读模式`,
          gaps: ['未能完成同源 /api/v2 异步请求。'],
          hypotheses: [],
          needed: [],
          advice: ['请检查网络或后端隔离服务状态后重试；未回退至本地写死数据。'],
          follow_up: null,
          evidence: [],
          rows: [],
        };
        setActiveResponse(errResp);
        setMessages((prev) =>
          prev.map((m) =>
            m.id === botId ? { id: botId, role: 'assistant', timestamp: ts, kind: 'response', response: errResp } : m,
          ),
        );
        announce(`请求异常：${errResp.answer}`);
      }
    },
    [announce, cancelInFlight, scrollToLatest],
  );

  // Initial load for the default analyst role via the real client contract.
  const didBootRef = useRef(false);
  useEffect(() => {
    if (didBootRef.current) return;
    didBootRef.current = true;
    void runAsk({
      query: getDefaultQueryForRole('analyst'),
      targetRole: 'analyst',
      targetThreadId: threadId,
      replaceHistory: true,
    });
  }, [runAsk, threadId]);

  /**
   * 切换角色时：强制销毁旧历史、旧缓存、旧响应、关闭抽屉并中止在途请求。
   */
  const resetAndSwitchContext = useCallback(
    (nextRole: DemoRole, reason: string) => {
      cancelInFlight();
      const nextThreadId = createThreadId(nextRole, REAL_SCENARIO);
      roleRef.current = nextRole;
      threadIdRef.current = nextThreadId;
      setRole(nextRole);
      setThreadId(nextThreadId);
      setMessages([]);
      setActiveResponse(null);
      setInput('');
      setDrawerOpen(false);
      setActiveTab('chart');
      setSelectedCategory('ALL');
      announce(`${reason}，已销毁旧会话、缓存与在途请求。`);

      void runAsk({
        query: getDefaultQueryForRole(nextRole),
        targetRole: nextRole,
        targetThreadId: nextThreadId,
        replaceHistory: true,
      });
    },
    [announce, cancelInFlight, runAsk],
  );

  const handleOpenWorkbench = useCallback(
    (
      response: ApiTerminalResponse,
      tab: WorkbenchTab,
      category: CategoryFilter,
      triggerEl: HTMLElement | null,
    ) => {
      returnFocusRef.current = triggerEl ?? topOpenBtnRef.current;
      setActiveResponse(response);
      setActiveTab(tab);
      setSelectedCategory(category);
      setDrawerOpen(true);
      const tabName = tab === 'chart' ? '数据图表' : tab === 'table' ? '指标表格' : '证据与口径';
      announce(`已展开分析工作台，视图：${tabName}。`);
    },
    [announce],
  );

  const handleDrawerOpenChange = useCallback(
    (nextOpen: boolean) => {
      setDrawerOpen(nextOpen);
      if (!nextOpen) {
        announce('已关闭分析工作台，焦点返回触发按钮。');
      }
    },
    [announce],
  );

  const handleSubmit = useCallback(
    (e?: React.FormEvent) => {
      e?.preventDefault();
      const trimmed = input.trim();
      if (!trimmed) return;
      setInput('');
      void runAsk({
        query: trimmed,
        targetRole: role,
        targetThreadId: threadId,
      });
    },
    [input, role, runAsk, threadId],
  );

  const quickPrompts = getQuickPromptsForRole(role);

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">
        跳至主对话内容
      </a>

      <div
        role="status"
        aria-live="polite"
        aria-atomic="true"
        className="sr-only"
        data-testid="status-announcer"
      >
        {announcement}
      </div>

      <header className="topbar">
        <div className="brand-group">
          <div className="brand-icon" aria-hidden="true">
            <TrendingDown size={19} strokeWidth={2.4} />
          </div>
          <div className="brand-meta">
            <div className="brand-title-row">
              <h1 className="brand-title">CommerceAgent V2</h1>
              <span
                className="sim-pill"
                data-testid="transport-badge"
                aria-label="当前为同源 V2 真实只读接口模式"
              >
                <span className="sim-dot" aria-hidden="true" />
                <span className="sim-pill-long">同源 /api/v2 · 真实只读</span>
                <span className="sim-pill-short">API</span>
              </span>
            </div>
            <span className="brand-sub">
              {roleLabel(role)} · 本机明文角色头，非生产鉴权
            </span>
          </div>
        </div>

        <div className="topbar-controls">
          <button
            ref={topOpenBtnRef}
            type="button"
            className="btn-workbench-open"
            data-testid="topbar-open-workbench"
            aria-expanded={drawerOpen}
            aria-haspopup="dialog"
            onClick={(e) => {
              if (activeResponse) {
                handleOpenWorkbench(activeResponse, activeTab, selectedCategory, e.currentTarget);
              } else {
                returnFocusRef.current = e.currentTarget;
                setDrawerOpen(true);
                announce('已展开分析工作台。');
              }
            }}
          >
            <LayoutPanelLeft size={16} aria-hidden="true" />
            <span className="btn-workbench-label-long">展开分析工作台</span>
            <span className="btn-workbench-label-short">工作台</span>
          </button>
        </div>
      </header>

      {/* Loopback role selector: plaintext header is intentional and non-production. */}
      <div className="context-strip">
        <div className="context-strip-inner">
          <div className="role-bar">
            <span className="role-badge-label">
              <UserCheck size={14} aria-hidden="true" />
              本机角色：
            </span>
            <Tabs.Root
              value={role}
              onValueChange={(val) => {
                const next = val as DemoRole;
                if (next !== role) {
                  resetAndSwitchContext(next, `已切换本机角色至「${roleLabel(next)}」`);
                }
              }}
            >
              <Tabs.List className="segmented" aria-label="本机明文角色切换（切换即销毁旧会话）">
                {DEMO_ROLES.map((r) => (
                  <Tabs.Tab key={r.id} value={r.id} className="segmented-tab">
                    <span className="role-tab-long">{r.label}</span>
                    <span className="role-tab-short">{r.shortLabel}</span>
                  </Tabs.Tab>
                ))}
              </Tabs.List>
            </Tabs.Root>
          </div>

        </div>
      </div>

      <main id="main-content" className="main-area">
        <div className="notice-banner">
          <div className="notice-banner-text">
            <ShieldAlert size={16} aria-hidden="true" />
            <span>
              同源接口模式（POST /api/v2/ask/async → GET /api/v2/result/[submission_id]）：
              X-Demo-Role 是保留的明文内网角色头，仅用于本机单人隔离演示，不代表生产多用户鉴权。
            </span>
          </div>
          {activeResponse && (
            <button
              type="button"
              className="notice-link-btn"
              onClick={(e) => handleOpenWorkbench(activeResponse, 'evidence', 'ALL', e.currentTarget)}
            >
              查看口径
            </button>
          )}
        </div>

        <ChatThread
          messages={messages}
          activeRole={role}
          threadId={threadId}
          onOpenWorkbench={handleOpenWorkbench}
          onFollowUpClick={(q) =>
            void runAsk({
              query: q,
              targetRole: role,
              targetThreadId: threadId,
            })
          }
          bottomRef={bottomRef}
        />
      </main>

      <div className="composer-dock">
        <div className="composer-inner">
          <nav className="prompt-strip" aria-label="示例提问快捷入口">
            {quickPrompts.map((p) => (
              <button
                key={p.id}
                type="button"
                className="prompt-chip"
                onClick={() =>
                  void runAsk({
                    query: p.query,
                    targetRole: role,
                    targetThreadId: threadId,
                  })
                }
              >
                {p.label}
              </button>
            ))}
          </nav>

          <form className="composer-box" onSubmit={handleSubmit}>
            <label htmlFor="chat-input" className="sr-only">
              输入 V2 经营分析提问
            </label>
            <textarea
              id="chat-input"
              className="composer-input"
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onCompositionStart={() => {
                isComposingRef.current = true;
              }}
              onCompositionEnd={() => {
                isComposingRef.current = false;
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey && !isComposingRef.current && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  handleSubmit();
                }
              }}
              placeholder="输入提问（支持多轮/原因/口径）…"
            />
            <button
              type="submit"
              className="composer-send"
              disabled={!input.trim()}
              aria-label="发送提问"
            >
              <ArrowUp size={19} strokeWidth={2.5} aria-hidden="true" />
            </button>
          </form>
        </div>
      </div>

      <div
        className="runtime-status-bar"
        data-testid="v2-real-runtime-bar"
        role="status"
        aria-label="V2 真实运行态"
      >
        <span className="runtime-status-dot" aria-hidden="true" />
        <span>{runtimeLabel}</span>
      </div>

      <WorkbenchDrawer
        open={drawerOpen}
        onOpenChange={handleDrawerOpenChange}
        isDesktop={isDesktop}
        role={role}
        response={activeResponse}
        activeTab={activeTab}
        onTabChange={(tab) => {
          setActiveTab(tab);
          const tabName = tab === 'chart' ? '数据图表' : tab === 'table' ? '指标表格' : '证据与口径';
          announce(`工作台切换至：${tabName}`);
        }}
        selectedCategory={selectedCategory}
        onSelectCategory={(cat) => {
          setSelectedCategory(cat);
          announce(`已切换下钻范围：${cat === 'ALL' ? '总览' : cat}`);
        }}
        returnFocusRef={returnFocusRef}
      />
    </div>
  );
}

export default App;
