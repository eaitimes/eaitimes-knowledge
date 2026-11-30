import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { createServer } from 'node:http';
import { mkdtemp, rm, stat } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { promisify } from 'node:util';

const run = promisify(execFile);
const path = 'dist/command.js';

test('CLI logs in with a key on stdin and queries through the saved profile', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'knowledge-cli-'));
  const key = 'synthetic-test-key';
  const pub = 'https://mp.weixin.qq.com/s/example';
  const calls = [];
  const http = createServer(async (request, response) => {
    calls.push(request.url);
    assert.equal(request.headers.authorization, 'Bearer ' + key);
    response.setHeader('Content-Type', 'application/json');
    if (request.url.endsWith('/search')) {
      assert.equal(request.method, 'POST');
      const parts = [];
      for await (const chunk of request) parts.push(chunk);
      assert.deepEqual(JSON.parse(Buffer.concat(parts)), { question: '找几篇灵巧手文章', limit: 2 });
      response.end(JSON.stringify({ items: [{ id: 'abc', wechat_url: pub }] }));
      return;
    }
    response.end(JSON.stringify(request.url.endsWith('/abc')
      ? { publications: [{ url: pub }] } : { items: [] }));
  });
  await new Promise(resolve => http.listen(0, '127.0.0.1', resolve));
  const env = { PATH: process.env.PATH, KNOWLEDGE_CONFIG_DIR: dir };
  const base = 'http://127.0.0.1:' + http.address().port + '/prefix';
  const command = args => run(process.execPath, [path, ...args], { env });
  try {
    const login = command(['auth', 'login', '--api-url', base, '--api-key-stdin']);
    login.child.stdin.end(key + '\n');
    assert.deepEqual(JSON.parse((await login).stdout), { authenticated: true, method: 'api_key' });
    const info = await stat(join(dir, 'credentials.json'));
    if (process.platform !== 'win32') assert.equal(info.mode & 0o777, 0o600);
    const search = await command(['search', '找几篇灵巧手文章', '--limit', '2']);
    assert.deepEqual(JSON.parse(search.stdout), { items: [{ id: 'abc', wechat_url: pub }] });
    await assert.rejects(command(['search', '灵巧手', '--limit', '11']));
    const res = await command(['article', 'links', 'abc']);
    assert.deepEqual(JSON.parse(res.stdout), { id: 'abc', publications: [{ url: pub }] });
    await assert.rejects(command(['article', 'get', '../usage']), error => {
      assert.equal(error.stdout, '');
      return /Invalid arguments/.test(error.stderr);
    });
    assert.equal(calls.length, 3);
    await command(['auth', 'logout']);
    await assert.rejects(command(['usage']));
  } finally {
    await new Promise(resolve => http.close(resolve));
    await rm(dir, { recursive: true, force: true });
  }
});

test('browser login receives a loopback grant, verifies its challenge, and revokes on logout', async () => {
  const { createHash } = await import('node:crypto');
  const { once } = await import('node:events');
  const dir = await mkdtemp(join(tmpdir(), 'knowledge-browser-'));
  const grant = 'g'.repeat(43);
  const token = 'kcli_' + 't'.repeat(43);
  let challenge;
  let revoked = false;
  const http = createServer(async (request, response) => {
    const path = '/api/v1/knowledge';
    const url = new URL(request.url, 'http://localhost');
    if (url.pathname === path + '/auth/start') {
      challenge = url.searchParams.get('challenge');
      response.writeHead(303, {
        Location: 'http://127.0.0.1:' + url.searchParams.get('port') +
          '/callback?grant=' + grant + '&challenge=' + challenge,
      }).end();
      return;
    }
    if (url.pathname === path + '/auth/exchange') {
      const parts = [];
      for await (const chunk of request) parts.push(chunk);
      const body = JSON.parse(Buffer.concat(parts));
      assert.equal(request.headers.authorization, undefined);
      assert.equal(body.grant, grant);
      assert.equal(createHash('sha256').update(body.verifier).digest('base64url'), challenge);
      response.end(JSON.stringify({ token }));
      return;
    }
    assert.equal(request.headers.authorization, 'Bearer ' + token);
    if (url.pathname === path + '/auth/logout') {
      revoked = true;
      response.writeHead(204).end();
    } else {
      response.end(JSON.stringify({ used_today: 0 }));
    }
  });
  await new Promise(resolve => http.listen(0, '127.0.0.1', resolve));
  const base = 'http://127.0.0.1:' + http.address().port;
  const env = { PATH: process.env.PATH, KNOWLEDGE_CONFIG_DIR: dir };
  const command = args => run(process.execPath, [path, ...args], { env });
  const login = command(['auth', 'login', '--api-url', base, '--no-browser']);
  try {
    let output = '';
    let link;
    while (!link) {
      const [chunk] = await once(login.child.stderr, 'data', { signal: AbortSignal.timeout(5000) });
      output += chunk;
      link = output.match(/(http:\/\/127\.0\.0\.1:[^\s]+)\n/)?.[1];
    }
    const start = new URL(link);
    const bad = await fetch('http://127.0.0.1:' + start.searchParams.get('port') +
      '/callback?grant=' + grant + '&challenge=wrong');
    assert.equal(bad.status, 404);
    const browser = await fetch(link);
    assert.equal(browser.status, 200);
    const result = await login;
    assert.deepEqual(JSON.parse(result.stdout), { authenticated: true, method: 'feishu' });
    assert.ok(!result.stderr.includes(token));
    const status = JSON.parse((await command(['auth', 'status'])).stdout);
    assert.equal(status.method, 'feishu');
    await command(['auth', 'logout']);
    assert.equal(revoked, true);
    await assert.rejects(command(['usage']));
  } finally {
    login.catch(() => {});
    login.child.kill();
    await new Promise(resolve => http.close(resolve));
    await rm(dir, { recursive: true, force: true });
  }
});
