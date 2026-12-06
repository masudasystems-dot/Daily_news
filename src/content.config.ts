import { defineCollection, z } from 'astro:content';
import { glob } from 'astro/loaders';

const posts = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './posts' }),
  schema: z.object({
    title: z.string().min(1),
    date: z.coerce.date(),
    tags: z.array(z.string().min(1)).min(1).max(8),
    readingTime: z.string().default('12 min'),
    description: z.string().optional(),
  }),
});

export const collections = { posts };
