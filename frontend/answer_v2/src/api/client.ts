/**
 * CommerceAgent V2 同源接口客户端（真实 fetch，仅连接当前同源 /api/v2/*）
 * 请求头：X-Demo-Role: ops | manager | analyst（本机明文内网角色头，非生产鉴权）
 */

import {
  isPendingResponse,
  parseTerminalResponse,
  type ApiTerminalResponse,
  type AskRequestPayload,
  type DemoRole,
} from './contract';

export type TransportMode = 'api';

export function detectDefaultTransportMode(): TransportMode {
  return 'api';
}

function makeClientError(message: string, role: DemoRole): ApiTerminalResponse {
  return {
    status: 'error',
    answer: message,
    scope: `传输模式=同源接口 · 角色=${role}`,
    gaps: ['未能获得符合 V2 接口契约的终态响应。'],
    hypotheses: [],
    needed: [],
    advice: [
      '请确认隔离 V2 后端已在当前同源服务运行并挂载 /api/v2/* 路由。',
    ],
    follow_up: null,
    evidence: [],
    rows: [],
  };
}

async function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  if (ms <= 0) return;
  await new Promise<void>((resolve, reject) => {
    const timer = window.setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      window.clearTimeout(timer);
      reject(new DOMException('Aborted', 'AbortError'));
    };
    if (signal) {
      if (signal.aborted) {
        onAbort();
        return;
      }
      signal.addEventListener('abort', onAbort, { once: true });
    }
  });
}

async function readJsonSafe(res: Response): Promise<unknown> {
  try {
    return await res.json();
  } catch {
    return null;
  }
}

export async function askDirect(
  payload: AskRequestPayload,
  role: DemoRole,
  mode: TransportMode,
  signal?: AbortSignal,
): Promise<ApiTerminalResponse> {
  void mode;
  const res = await fetch('/api/v2/ask', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Demo-Role': role,
    },
    body: JSON.stringify(payload),
    signal,
  });

  const data = await readJsonSafe(res);
  const parsed = parseTerminalResponse(data);
  if (parsed) return parsed;

  if (!res.ok) {
    return makeClientError(`接口返回 HTTP ${res.status}，且响应体不符合 V2 终态契约。`, role);
  }
  return makeClientError('接口响应缺少必需契约字段或字段类型不合法。', role);
}

export interface AskAsyncOptions {
  mode: TransportMode;
  role: DemoRole;
  signal?: AbortSignal;
  pollIntervalMs?: number;
  maxPolls?: number;
  onSubmitted?: (submissionId: string) => void;
}

export async function askViaAsyncContract(
  payload: AskRequestPayload,
  opts: AskAsyncOptions,
): Promise<ApiTerminalResponse> {
  const { mode, role, signal, pollIntervalMs = 120, maxPolls = 60, onSubmitted } = opts;
  void mode;

  // 1. Submit POST /api/v2/ask/async
  let submissionId: string;
  {
    const submitRes = await fetch('/api/v2/ask/async', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Demo-Role': role,
      },
      body: JSON.stringify(payload),
      signal,
    });

    const submitData = await readJsonSafe(submitRes);
    // Support structured business denial/error directly on submit if backend returns terminal JSON
    const maybeTerminal = parseTerminalResponse(submitData);
    if (maybeTerminal) return maybeTerminal;

    if (!submitRes.ok) {
      return makeClientError(`异步提交失败（HTTP ${submitRes.status}）。`, role);
    }

    const subId = submitData && typeof submitData === 'object'
      ? (submitData as Record<string, unknown>).submission_id
      : null;
    if (typeof subId !== 'string' || !subId) {
      return makeClientError('异步提交响应缺少有效的 submission_id 字段。', role);
    }
    submissionId = subId;
  }

  onSubmitted?.(submissionId);

  // 2. Poll GET /api/v2/result/{submission_id} with the SAME X-Demo-Role header
  for (let i = 0; i < maxPolls; i += 1) {
    if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');

    let resultData: unknown;
    let resOk = true;
    let resStatus = 200;

    {
      const pollRes = await fetch(`/api/v2/result/${encodeURIComponent(submissionId)}`, {
        method: 'GET',
        headers: {
          'X-Demo-Role': role,
        },
        signal,
      });
      resOk = pollRes.ok;
      resStatus = pollRes.status;
      resultData = await readJsonSafe(pollRes);
    }

    if (isPendingResponse(resultData)) {
      await sleep(pollIntervalMs, signal);
      continue;
    }

    const parsed = parseTerminalResponse(resultData);
    if (parsed) return parsed;

    if (!resOk) {
      return makeClientError(`轮询结果失败（HTTP ${resStatus}）。`, role);
    }
    return makeClientError('轮询响应既非 pending 也不符合 V2 终态契约。', role);
  }

  return makeClientError('轮询异步结果超时，请稍后重试。', role);
}
