import { execFile } from 'node:child_process';
import { createHash, randomBytes } from 'node:crypto';
import { createServer } from 'node:http';
import { z } from 'zod';
import { createKnowledgeClient, parseBaseUrl } from './client.js';

const grantPattern = /^[A-Za-z0-9_-]{43}$/;
const session = z.object({ token: z.string().regex(/^kcli_[A-Za-z0-9_-]{43}$/) });

function openBrowser(url: string): void {
  const [command, args] = process.platform === 'darwin' ? ['open', [url]]
    : process.platform === 'win32' ? ['rundll32.exe', ['url.dll,FileProtocolHandler', url]]
    : ['xdg-open', [url]];
  execFile(command, args, error => {
    if (error) process.stderr.write('Could not open the browser automatically. Open the printed URL.\n');
  });
}

export async function browserLogin(baseUrl: string, launch: boolean): Promise<string> {
  const base = parseBaseUrl(baseUrl);
  const verifier = randomBytes(32).toString('base64url');
  const challenge = createHash('sha256').update(verifier).digest('base64url');
  type LoginResult = { grant: string } | { error: string };
  let complete!: (result: LoginResult) => void;
  const callback = new Promise<LoginResult>(resolve => { complete = resolve; });
  const server = createServer((request, response) => {
    const expectedHost = '127.0.0.1:' + port;
    if (request.method !== 'GET' || request.headers.host !== expectedHost ||
        !request.url?.startsWith('/callback?')) {
      response.writeHead(404).end();
      return;
    }
    const url = new URL(request.url, 'http://' + expectedHost);
    const grant = url.searchParams.get('grant');
    const error = url.searchParams.get('error');
    if (url.searchParams.get('challenge') !== challenge ||
        !(grant ? grantPattern.test(grant) : error === 'denied' || error === 'unavailable')) {
      response.writeHead(404).end();
      return;
    }
    response.writeHead(200, {
      'Content-Type': 'text/plain; charset=utf-8',
      'Cache-Control': 'no-store',
      'Referrer-Policy': 'no-referrer',
      Connection: 'close',
    }).end(grant ? 'Return to your terminal to finish signing in.' : 'Knowledge login was denied.');
    complete(grant ? { grant } : { error: error === 'unavailable' ? 'upstream' : 'denied' });
  });
  let port = 0;
  await new Promise<void>((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  const timer = setTimeout(() => complete({ error: 'timeout' }), 300000);
  try {
    const address = server.address();
    if (!address || typeof address === 'string') throw new Error('Cannot start the login callback.');
    port = address.port;
    const start = new URL('api/v1/knowledge/auth/start', base);
    start.searchParams.set('port', String(port));
    start.searchParams.set('challenge', challenge);
    process.stderr.write('Open this URL on this computer to sign in with Feishu:\n' + start.href + '\n');
    if (launch) openBrowser(start.href);
    const result = await callback;
    if ('error' in result) {
      const message = result.error === 'upstream' ? 'Feishu login service unavailable.'
        : result.error === 'timeout' ? 'Feishu login timed out.' : 'Feishu login was denied.';
      throw new Error(message);
    }
    const client = createKnowledgeClient({ baseUrl, apiKey: '' });
    return session.parse(await client.post('/auth/exchange', { grant: result.grant, verifier })).token;
  } finally {
    clearTimeout(timer);
    server.close();
    server.closeAllConnections();
  }
}
