import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { createServer } from 'node:http';
import { mkdtemp, rm, stat, writeFile } from 'node:fs/promises';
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
    assert.deepEqual(JSON.parse((await command(['auth', 'status'])).stdout), {
      authenticated: true, method: 'api_key', usage: { items: [] },
    });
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
    assert.equal(calls.length, 4);
    await command(['auth', 'logout']);
    await assert.rejects(command(['usage']));
  } finally {
    await new Promise(resolve => http.close(resolve));
    await rm(dir, { recursive: true, force: true });
  }
});

test('legacy browser credentials are blocked and can be cleared without contacting the API', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'knowledge-legacy-'));
  const secret = 'legacy-reader-credential';
  const file = join(dir, 'credentials.json');
  const checkObsolete = error => {
    assert.equal(error.stdout, '');
    assert.match(error.stderr, /API Key/);
    assert.doesNotMatch(error.stderr, new RegExp(secret));
    return true;
  };
  let callCount = 0;
  const http = createServer((_request, response) => {
    callCount++;
    response.setHeader('Content-Type', 'application/json');
    response.end('{}');
  });
  await new Promise(resolve => http.listen(0, '127.0.0.1', resolve));
  const baseUrl = 'http://127.0.0.1:' + http.address().port;
  const env = { PATH: process.env.PATH, KNOWLEDGE_CONFIG_DIR: dir };
  const command = args => run(process.execPath, [path, ...args], { env, timeout: 2000 });
  try {
    await writeFile(file, JSON.stringify({ baseUrl, apiKey: secret, method: 'feishu' }), {
      mode: 0o600,
    });
    await assert.rejects(command(['auth', 'status']), checkObsolete);
    await assert.rejects(command(['usage']), checkObsolete);
    await assert.rejects(command(['mcp']), checkObsolete);
    await assert.rejects(
      run(process.execPath, ['dist/cli.js'], { env, timeout: 2000 }), checkObsolete,
    );
    assert.deepEqual(JSON.parse((await command(['auth', 'logout'])).stdout), { loggedOut: true });
    await assert.rejects(stat(file), { code: 'ENOENT' });
    assert.equal(callCount, 0);
  } finally {
    await new Promise(resolve => http.close(resolve));
    await rm(dir, { recursive: true, force: true });
  }
});

test('auth login requires a piped API Key and rejects credential arguments without echoing them', async () => {
  const secret = 'should-not-be-in-error';
  const command = args => {
    const child = run(process.execPath, [path, 'auth', 'login', ...args], { timeout: 2000 });
    child.child.stdin.end();
    return child;
  };
  await assert.rejects(command(['--api-url', 'https://example.test']), error => {
    assert.equal(error.stdout, '');
    assert.match(error.stderr, /API Key.+stdin/);
    return true;
  });
  await assert.rejects(command(['--api-key', secret]), error => {
    assert.equal(error.stdout, '');
    assert.doesNotMatch(error.stderr, new RegExp(secret));
    return true;
  });
  await assert.rejects(command(['--api-url', 'https://example.test', '--api-key-stdin']), error => {
    assert.equal(error.stdout, '');
    assert.match(error.stderr, /API Key/);
    return true;
  });
});
