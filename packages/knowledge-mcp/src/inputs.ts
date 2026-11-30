import { z } from 'zod';

export const articleId = z.string().min(1).max(200).regex(/^[A-Za-z0-9_-]+$/);
export const searchInput = z.object({
  q: z.string().trim().min(1).refine(value => Array.from(value).length <= 200),
  limit: z.number().int().min(1).max(20).default(10),
  offset: z.number().int().min(0).max(10000).default(0),
}).strict();
export const readInput = z.object({
  id: articleId,
  offset: z.number().int().min(0).max(1000000).default(0),
  limit: z.number().int().min(1).max(8000).default(4000),
}).strict();

export const readerSearchInput = z.object({
  question: z.string().trim().min(1).refine(value => Array.from(value).length <= 200),
  limit: z.number().int().min(1).max(10).default(10),
}).strict();

export const discoverInput = readerSearchInput.extend({
  source_type: z.enum(['paper', 'video', 'web']).optional().describe('Optional source type filter.'),
  days: z.number().int().min(1).max(365).optional().describe('Optional lookback in days.'),
});
