import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { mkdtemp, rm } from 'node:fs/promises';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { promisify } from 'node:util';

const [binary, packageDir] = process.argv.slice(2).map(value => resolve(value));
const sdkPath = join(packageDir, 'node_modules/@modelcontextprotocol/sdk/dist/esm');
const { pathToFileURL } = await import('node:url');
const sdk = file => import(pathToFileURL(join(sdkPath, file)).href);
const { Client } = await sdk('client/index.js');
const { StdioClientTransport } = await sdk('client/stdio.js');
const dir = await mkdtemp(join(tmpdir(), 'knowledge-binary-'));
const key = 'synthetic-release-test-key';
const api = createServer((request, response) => {
  if (request.headers.authorization !== 'Bearer ' + key ||
      !['/api/v1/knowledge/usage', '/api/v1/knowledge/discover'].includes(request.url)) {
    response.writeHead(401).end();
    return;
  }
  response.writeHead(200, { 'content-type': 'application/json' });
  response.end(request.url.endsWith('/discover') ? '{"items":[]}' : '{"remaining":7}');
});
await new Promise(resolve => api.listen(0, '127.0.0.1', resolve));
const apiUrl = 'http://127.0.0.1:' + api.address().port;
const env = { ...process.env, KNOWLEDGE_CONFIG_DIR: dir };
delete env.KNOWLEDGE_API_URL;
delete env.KNOWLEDGE_API_KEY;
delete env.KNOWLEDGE_CRAWLER_API_KEY;
const run = args => promisify(execFile)(binary, args, { cwd: dirname(binary), env, timeout: 10000 });
const client = new Client({ name: 'binary-smoke-test', version: '1' });

try {
  assert.match((await run(['--help'])).stdout, /knowledge-cli mcp/);
  const support = JSON.parse((await run(['support'])).stdout);
  assert.match(support.feedback.url, /shrcnMDNJg2AiLKMpTr1RqpgIYg$/);
  assert.match(support.community.url, /shrcnABEyMCEnQXgDVSi7vxO7mf$/);
  assert.match(support.community.qr_image_url, /assets\/eaitimes-community\.png$/);
  const login = run(['auth', 'login', '--api-url', apiUrl, '--api-key-stdin']);
  login.child.stdin.end(key + '\n');
  assert.equal(JSON.parse((await login).stdout).authenticated, true);
  assert.equal(JSON.parse((await run(['auth', 'status'])).stdout).usage.remaining, 7);
  assert.deepEqual(JSON.parse((await run(['discover', '触觉传感器', '--source-type', 'paper'])).stdout), {items: []});

  const transport = new StdioClientTransport({ command: binary, args: ['mcp'], env, stderr: 'pipe' });
  let stderr = '';
  transport.stderr.on('data', chunk => { stderr += chunk; });
  await client.connect(transport, { timeout: 10000 });
  assert.equal(client.getServerVersion().version, '0.4.2');
  assert.match(client.getInstructions() ?? '', /get_support_info/);
  const supportResult = await client.callTool({ name: 'get_support_info', arguments: {} });
  assert.equal(supportResult.isError, undefined);
  assert.deepEqual(JSON.parse(supportResult.content[0].text), support);
  const result = await client.callTool({ name: 'get_usage', arguments: {} });
  assert.deepEqual(JSON.parse(result.content[0].text), { remaining: 7 });
  assert.equal(stderr, '');
  await client.close();
  assert.equal(JSON.parse((await run(['auth', 'logout'])).stdout).loggedOut, true);
  console.log('Verified help, API Key login, discovery, MCP, and logout.');
} finally {
  await client.close();
  await new Promise(resolve => api.close(resolve));
  await rm(dir, { recursive: true, force: true });
}
