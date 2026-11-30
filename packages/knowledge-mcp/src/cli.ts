#!/usr/bin/env node
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { resolveProfile } from './credentials.js';
import { createKnowledgeServer } from './server.js';

try {
  const server = createKnowledgeServer(await resolveProfile());
  await server.connect(new StdioServerTransport());
} catch {
  console.error('Knowledge MCP startup failed. Run knowledge-cli auth login with an API Key or check KNOWLEDGE_API_URL and KNOWLEDGE_API_KEY.');
  process.exitCode = 1;
}
