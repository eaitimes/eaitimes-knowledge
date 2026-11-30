#!/usr/bin/env node
import { parseArgs } from 'node:util';
import { z } from 'zod';
import { browserLogin } from './browser.js';
import { ApiError, createKnowledgeClient, parseBaseUrl } from './client.js';
import { clearProfile, loadProfile, resolveProfile, saveProfile, type Profile } from './credentials.js';
import { articleId, readInput, readerSearchInput } from './inputs.js';

const help = `knowledge-cli auth login --api-url URL [--api-key-stdin | --no-browser]
knowledge-cli auth status
knowledge-cli auth logout
knowledge-cli search QUESTION [--limit N]
knowledge-cli article get ID
knowledge-cli article read ID [--limit N] [--offset N]
knowledge-cli article links ID
knowledge-cli usage
knowledge-cli mcp

Query commands emit JSON. For scripts and MCP, set KNOWLEDGE_API_URL and KNOWLEDGE_API_KEY together.`;

const paging = { limit: { type: 'string' }, offset: { type: 'string' } } as const;
const invalid = () => new Error('Invalid arguments. Run knowledge-cli --help.');

function asInteger(value?: string): number | undefined {
  if (value === undefined) return undefined;
  if (!/^\d+$/.test(value)) throw invalid();
  return Number(value);
}

async function login(args: string[]) {
  const { values } = parseArgs({ args, options: {
    'api-url': { type: 'string' }, 'api-key-stdin': { type: 'boolean' }, 'no-browser': { type: 'boolean' },
  } });
  const baseUrl = parseBaseUrl(values['api-url'] ?? process.env.KNOWLEDGE_API_URL ?? '').href;
  const method = values['api-key-stdin'] ? 'api_key' : 'feishu';
  if (values['api-key-stdin'] && values['no-browser']) throw invalid();
  let apiKey: string;
  if (method === 'api_key') {
    if (process.stdin.isTTY) throw new Error('Supply the API Key on stdin from your secret store.');
    let input = '';
    for await (const chunk of process.stdin) {
      input += String(chunk);
      if (input.length > 260) throw new Error('Invalid knowledge credential.');
    }
    apiKey = input.trim();
    if (!apiKey) throw new Error('Credential required.');
  } else {
    apiKey = await browserLogin(baseUrl, !values['no-browser']);
  }
  const client = createKnowledgeClient({ baseUrl, apiKey });
  try {
    if (method === 'api_key') await client.get('/usage');
    await saveProfile({ baseUrl, apiKey, method });
  } catch (error) {
    if (method === 'feishu') await client.post('/auth/logout').catch(() => {});
    throw error;
  }
  return { authenticated: true, method };
}

async function logout() {
  const profile = await loadProfile().catch(() => undefined);
  await clearProfile();
  if (profile?.method === 'feishu') {
    try {
      await createKnowledgeClient(profile).post('/auth/logout');
    } catch {
      throw new Error('Local credentials cleared. Remote session revocation failed; it expires within 8 hours.');
    }
  }
  return { loggedOut: true };
}

async function query(command: string, args: string[]) {
  const [action, ...rest] = args;
  let path: string;
  let params: Record<string, string | number> | undefined;
  let linksId: string | undefined;
  if (command === 'search') {
    const { positionals, values } = parseArgs({
      args, options: { limit: paging.limit }, allowPositionals: true,
    });
    if (positionals.length !== 1) throw invalid();
    const body = readerSearchInput.parse({ question: positionals[0], limit: asInteger(values.limit) });
    return createKnowledgeClient(await resolveProfile()).post('/search', body);
  }
  if (command === 'usage' && args.length === 0) {
    path = '/usage';
  } else if (command === 'article' && ['get', 'links', 'read'].includes(action)) {
    const { positionals, values } = parseArgs({
      args: rest, options: paging, allowPositionals: true,
    });
    if (action !== 'read' && Object.keys(values).length) throw invalid();
    if (positionals.length !== 1) throw invalid();
    const id = articleId.parse(positionals[0]);
    path = '/articles/' + id;
    if (action === 'read') {
      path += '/content';
      const read = readInput.parse({ id, limit: asInteger(values.limit), offset: asInteger(values.offset) });
      params = { offset: read.offset, limit: read.limit };
    }
    if (action === 'links') linksId = id;
  } else {
    throw invalid();
  }
  const result = await createKnowledgeClient(await resolveProfile()).get(path, params);
  if (linksId) {
    const article = z.object({ publications: z.array(z.unknown()) }).parse(result);
    return { id: linksId, publications: article.publications };
  }
  return result;
}

async function startMcp(profile: Profile) {
  const [{ StdioServerTransport }, { createKnowledgeServer }] = await Promise.all([
    import('@modelcontextprotocol/sdk/server/stdio.js'), import('./server.js'),
  ]);
  await createKnowledgeServer(profile).connect(new StdioServerTransport());
}

async function main() {
  const args = process.argv.slice(2);
  if (!args.length || (args.length === 1 && ['--help', '-h'].includes(args[0]))) {
    console.log(help);
    return;
  }
  const [command, ...rest] = args;
  if (command === 'mcp' && rest.length === 0) {
    await startMcp(await resolveProfile());
    return;
  }
  let result: unknown;
  if (command === 'auth') {
    const [action, ...options] = rest;
    if (action === 'login') {
      result = await login(options);
    } else if (action === 'logout' && !options.length) {
      result = await logout();
    } else if (action === 'status' && !options.length) {
      const profile = await resolveProfile();
      const usage = await createKnowledgeClient(profile).get('/usage');
      result = { authenticated: true, method: profile.method, usage };
    } else {
      throw invalid();
    }
  } else {
    result = await query(command, rest);
  }
  console.log(JSON.stringify(result ?? null));
}

try {
  await main();
} catch (error) {
  const code = (error as NodeJS.ErrnoException).code;
  if (error instanceof ApiError) {
    console.error(JSON.stringify(error.payload));
  } else if (error instanceof z.ZodError || code?.startsWith('ERR_PARSE_ARGS')) {
    console.error(invalid().message);
  } else {
    // Report only errors generated by the CLI itself. System errors may include local paths.
    console.error(error instanceof Error && !code ? error.message : 'Knowledge CLI command failed.');
  }
  process.exitCode = 1;
}
