// U1 recovery transport: original bridge kept immutable; restored native hub on local8773.
import fs from 'node:fs/promises';
import { createRequire } from 'node:module';

const require = createRequire('C:/Users/Administrator/.dsh/profiles/web/node_modules/@zseven-w/dsh-crew/package.json');
const { Client } = require('@modelcontextprotocol/sdk/client/index.js');
const { StdioClientTransport } = require('@modelcontextprotocol/sdk/client/stdio.js');
const request = JSON.parse(await fs.readFile(process.argv[2], 'utf8'));
if (request.previous_approval_record) {
  const approval = JSON.parse(await fs.readFile(request.previous_approval_record, 'utf8'));
  if (approval.verdict !== 'pass') throw new Error('Previous item has not passed independent review; dispatch refused');
}
if (request.task_file) request.arguments.task = await fs.readFile(request.task_file, 'utf8');
const client = new Client({ name: 'codex-collection-workflow', version: '1.0.0' }, { capabilities: {} });
try {
  await client.connect(new StdioClientTransport({
    command: 'node',
    args: ['C:/Users/Administrator/.dsh/profiles/web/node_modules/@zseven-w/dsh-crew/lib/server.mjs'],
    env: { ...process.env, DSHPLUGIN_CREW_HUB: 'http://127.0.0.1:8773' },
    stderr: 'pipe',
  }));
  if (request.name === 'dsh_spawn_worker' || request.name === 'dsh_run_worker') {
    await client.callTool({ name: 'dsh_worker_config', arguments: { mode: 'hub' } });
  }
  const result = await client.callTool({ name: request.name, arguments: request.arguments }, undefined,
    { timeout: request.timeout_ms ?? 180000 });
  for (const block of result.content ?? []) {
    if (block.type !== 'text') continue;
    try {
      const payload = JSON.parse(block.text);
      if (request.receipt_file && payload.id && payload.sessionId) {
        const receipt = Object.fromEntries(['id','sessionId','tier','model','provider','status','startedAt','endedAt','error','stopReason'].filter(key => key in payload).map(key => [key,payload[key]]));
        await fs.writeFile(request.receipt_file, JSON.stringify(receipt,null,2)+'\n','utf8');
      }
      const shown = request.output_fields
        ? Object.fromEntries([...new Set([...request.output_fields, 'ok', 'error', 'rejected_by'])].filter(key => key in payload).map(key => [key, payload[key]]))
        : request.name === 'dsh_worker_result' && payload.status === 'running'
        ? Object.fromEntries(['id', 'status', 'step', 'toolCalls', 'currentTool', 'error'].map(key => [key, payload[key]]))
        : payload;
      console.log(JSON.stringify(shown, null, 2));
    }
    catch { console.log(block.text); }
  }
  if (result.isError) process.exitCode = 1;
} catch (error) {
  console.error(JSON.stringify({ error: error.message, doNotResubmit: true }));
  process.exitCode = 1;
} finally {
  await client.close();
}
