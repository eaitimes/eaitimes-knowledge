import { randomUUID } from 'node:crypto';
import { lstat, mkdir, readFile, rename, rm, writeFile } from 'node:fs/promises';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { z } from 'zod';

const StoredProfile = z.object({
  baseUrl: z.string(),
  apiKey: z.string(),
  method: z.enum(['api_key', 'feishu']),
}).strict();

export type Profile = z.infer<typeof StoredProfile>;

function paths() {
  const dir = process.env.KNOWLEDGE_CONFIG_DIR || join(homedir(), '.config', 'jushijiyuan-knowledge');
  return { dir, file: join(dir, 'credentials.json') };
}

export async function loadProfile(): Promise<Profile | undefined> {
  const { file } = paths();
  try {
    const info = await lstat(file);
    if (!info.isFile() || (process.platform !== 'win32' && (info.mode & 0o077) !== 0)) {
      throw new Error('Unsafe local credentials file.');
    }
    return StoredProfile.parse(JSON.parse(await readFile(file, 'utf8')));
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === 'ENOENT') return undefined;
    throw new Error('Cannot read local credentials. Check the file permissions or run auth logout.');
  }
}

export async function resolveProfile(): Promise<Profile> {
  const { KNOWLEDGE_API_URL: baseUrl, KNOWLEDGE_API_KEY: apiKey } = process.env;
  if (apiKey && baseUrl) return { baseUrl, apiKey, method: 'api_key' };
  if (apiKey) throw new Error('Set KNOWLEDGE_API_URL with KNOWLEDGE_API_KEY.');
  const profile = await loadProfile();
  if (!profile) throw new Error('Run auth login or set KNOWLEDGE_API_URL and KNOWLEDGE_API_KEY.');
  if (baseUrl && new URL(baseUrl).href.replace(/\/+$/, '') !== new URL(profile.baseUrl).href.replace(/\/+$/, '')) {
    throw new Error('KNOWLEDGE_API_URL differs from the saved service. Run auth login for that service.');
  }
  return profile;
}

export async function saveProfile(profile: Profile): Promise<void> {
  const { dir, file } = paths();
  const temp = join(dir, '.credentials-' + randomUUID());
  try {
    await mkdir(dir, { recursive: true, mode: 0o700 });
    await writeFile(temp, JSON.stringify(profile), { mode: 0o600, flag: 'wx' });
    await rename(temp, file);
  } catch {
    throw new Error('Cannot save local credentials.');
  } finally {
    await rm(temp, { force: true }).catch(() => {});
  }
}

export async function clearProfile(): Promise<void> {
  await rm(paths().file, { force: true });
}
