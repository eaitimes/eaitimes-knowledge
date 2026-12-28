import test from 'node:test';
import assert from 'node:assert/strict';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { createKnowledgeServer } from '../dist/server.js';

const key = 'private-test-key';
async function connect(fetchImpl, extra = {}) {
  const server = createKnowledgeServer({ baseUrl: 'https://knowledge.example', apiKey: key, fetch: fetchImpl, ...extra });
  const client = new Client({ name: 'test', version: '1' });
  const [a,b] = InMemoryTransport.createLinkedPair();
  await Promise.all([server.connect(a), client.connect(b)]);
  return { client, close: async () => { await client.close(); await server.close(); } };
}
const json = body => new Response(JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } });
test('read-only tools advertise the expected names and query bounded API routes', async () => {
  const calls = [];
  const session = await connect(async (url, init) => { calls.push([String(url), init]); return json({ article: 'source' }); });
  try {
    const tools = (await session.client.listTools()).tools;
    assert.deepEqual(tools.map(t => t.name).sort(), ['discover_sources','find_wechat_articles','get_article','get_support_info','get_usage','read_article','search_articles']);
    assert.ok(tools.every(t => t.annotations.readOnlyHint === true));
    for (const [name,args] of [['find_wechat_articles',{question:'请问有哪些机器人文章'}],['search_articles',{q:'机器人'}],['get_article',{id:'abc'}],['read_article',{id:'abc'}],['get_usage',{}]]) {
      const result = await session.client.callTool({name,arguments:args});
      assert.equal(result.isError, undefined);
      assert.deepEqual(JSON.parse(result.content[0].text), {article:'source'});
    }
    assert.deepEqual(calls.map(c => new URL(c[0]).pathname + new URL(c[0]).search), ['/api/v1/knowledge/search','/api/v1/knowledge/articles?q=%E6%9C%BA%E5%99%A8%E4%BA%BA&limit=10&offset=0','/api/v1/knowledge/articles/abc','/api/v1/knowledge/articles/abc/content?offset=0&limit=4000','/api/v1/knowledge/usage']);
    assert.ok(calls.every(([,i]) => i.headers.Authorization === `Bearer ${key}` && i.redirect === 'error'));
    for (const args of [{q:''},{q:'x'.repeat(201)},{q:'x',limit:21},{q:'x',offset:10001},{q:'x',limit:0},{q:'x',identity:'admin'}]) {
      assert.equal((await session.client.callTool({name:'search_articles',arguments:args})).isError,true);
    }
    for (const args of [{id:'x',limit:8001},{id:'x',offset:-1},{id:'../usage'},{id:''}]) {
      assert.equal((await session.client.callTool({name:'read_article',arguments:args})).isError,true);
    }
    assert.equal(calls[0][1].method, 'POST');
    assert.deepEqual(JSON.parse(calls[0][1].body), { question: '请问有哪些机器人文章', limit: 10 });
    assert.equal((await session.client.callTool({
      name: 'find_wechat_articles', arguments: { question: '机器人', limit: 11 },
    })).isError, true);
    assert.equal(calls.length,5);
  } finally { await session.close(); }
});
test('MCP directs support questions to official links without calling the API', async () => {
  let calls = 0;
  const { client, close } = await connect(async () => { calls++; return json({}); });
  try {
    assert.match(client.getInstructions() ?? '', /get_support_info/);
    const result = await client.callTool({ name: 'get_support_info', arguments: {} });
    assert.equal(result.isError, undefined);
    const { feedback, community } = JSON.parse(result.content[0].text);
    assert.match(feedback.url, /\/shrcnMDNJg2AiLKMpTr1RqpgIYg$/);
    assert.match(community.url, /\/shrcnABEyMCEnQXgDVSi7vxO7mf$/);
    assert.match(community.qr_image_url, /\/assets\/eaitimes-community\.png$/);
    assert.equal(calls, 0);
  } finally {
    await close();
  }
});
test('discover_sources relays bounded discovery filters and preserves original source fields', async () => {
  const item = {
    id: 'radar-1', source_type: 'video', title: '抓取演示', content: '原文节选',
    original_summary: '', original_url: 'https://example.com/video', published_at: null,
  };
  const calls = [];
  const { client, close } = await connect(async (url, init) => {
    calls.push({ url: String(url), method: init.method, body: JSON.parse(init.body) });
    assert.equal(init.headers.Authorization, 'Bearer ' + key);
    return json({ items: [item], search_mode: 'keyword' });
  });
  const call = args => client.callTool({ name: 'discover_sources', arguments: args });
  try {
    for (const args of [{ question: '抓取' }, { question: '抓取', limit: 2, source_type: 'video', days: 365 }]) {
      const result = await call(args);
      assert.equal(result.isError, undefined);
      assert.deepEqual(JSON.parse(result.content[0].text), { items: [item], search_mode: 'keyword' });
    }
    assert.deepEqual(calls, [
      { url: 'https://knowledge.example/api/v1/knowledge/discover',
        method: 'POST', body: { question: '抓取', limit: 10 } },
      { url: 'https://knowledge.example/api/v1/knowledge/discover',
        method: 'POST', body: { question: '抓取', limit: 2, source_type: 'video', days: 365 } },
    ]);
    for (const args of [
      { question: ' ' },
      { question: 'x'.repeat(201) },
      { question: '抓取', limit: 11 },
      { question: '抓取', source_type: 'wechat' },
      { question: '抓取', days: 0 },
      { question: '抓取', days: '7' },
      { question: '抓取', identity: 'admin' },
    ]) {
      assert.equal((await call(args)).isError, true);
    }
    assert.equal(calls.length, 2);
  } finally { await close(); }
});
test('configuration rejects unsafe URLs and accepts explicit loopback HTTP', () => {
  for (const baseUrl of ['http://example.com','https://user:pass@example.com','https://example.com?q=x','https://example.com#x','file:///tmp/x']) {
    assert.throws(() => createKnowledgeServer({baseUrl,apiKey:key}));
  }
  for (const baseUrl of ['http://localhost:8000','http://127.0.0.1:8000','http://[::1]:8000']) {
    assert.doesNotThrow(() => createKnowledgeServer({baseUrl,apiKey:key}));
  }
  assert.throws(() => createKnowledgeServer({baseUrl:'https://example.com',apiKey:''}));
});
test('safe failures preserve bounded retryAfter without retries or response body leaks', async () => {
  for (const [status, expected] of [[401,'KNOWLEDGE_API_KEY'],[429,'retryAfter'],[500,'failed']]) {
    let count=0;
    const s=await connect(async()=> { count++; return new Response(key.repeat(100),{status,headers:{'Retry-After':'42'}}); });
    try {
      const r=await s.client.callTool({name:'get_usage',arguments:{}});
      assert.equal(r.isError,true); assert.match(r.content[0].text,new RegExp(expected));
      assert.ok(!r.content[0].text.includes(key)); assert.equal(count,1);
      if(status===429) assert.equal(JSON.parse(r.content[0].text).retryAfter,'42');
    } finally { await s.close(); }
  }
});
test('network failures, oversized responses, invalid JSON, and timeouts are safe', async () => {
  for (const fetchImpl of [async()=>{throw Error(key);}, async()=>new Response('x'.repeat(1048577)), async()=>new Response('not-json'), async(_u,i)=>new Promise((_resolve,reject)=>i.signal.addEventListener('abort',()=>reject(Error(key))))]) {
    const s=await connect(fetchImpl,{timeoutMs:15});
    try { const r=await s.client.callTool({name:'get_usage',arguments:{}}); assert.equal(r.isError,true); assert.ok(!r.content[0].text.includes(key)); } finally {await s.close();}
  }
});
test('stdio entrypoint speaks MCP against local HTTP without logging secrets', async () => {
  const { createServer } = await import('node:http');
  const { StdioClientTransport } = await import('@modelcontextprotocol/sdk/client/stdio.js');
  const http = createServer((request,response) => {
    assert.equal(request.url,'/api/v1/knowledge/usage');
    assert.equal(request.headers.authorization,`Bearer ${key}`);
    response.setHeader('Content-Type','application/json');
    response.end(JSON.stringify({remaining:7}));
  });
  await new Promise(resolve=>http.listen(0,'127.0.0.1',resolve));
  const transport = new StdioClientTransport({ command:process.execPath,args:['dist/cli.js'],env:{KNOWLEDGE_API_URL:`http://127.0.0.1:${http.address().port}`,KNOWLEDGE_API_KEY:key},stderr:'pipe' });
  let stderr=''; transport.stderr?.on('data',chunk=>{stderr+=chunk;});
  const client = new Client({name:'stdio-test',version:'1'});
  try {
    await client.connect(transport);
    assert.ok((await client.listTools()).tools.some(tool => tool.name === 'get_support_info'));
    const support = await client.callTool({ name: 'get_support_info', arguments: {} });
    assert.equal(JSON.parse(support.content[0].text).community.title, '具身纪元·具身智能研究交流群｜入群申请');
    const result=await client.callTool({name:'get_usage',arguments:{}});
    assert.deepEqual(JSON.parse(result.content[0].text),{remaining:7});
    assert.equal(stderr,'');
  } finally {await client.close();await new Promise(resolve=>http.close(resolve));}
});
