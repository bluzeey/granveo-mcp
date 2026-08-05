import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const SCHEMAS_DIR = join(__dirname, '..', 'schemas');

export interface LoadedSchema {
  $id: string;
  title: string;
  [key: string]: unknown;
}

function loadSchemaFile(filePath: string): LoadedSchema {
  const content = readFileSync(filePath, 'utf-8');
  return JSON.parse(content);
}

function collectSchemaFiles(dir: string): string[] {
  const entries = readdirSync(dir, { withFileTypes: true });
  const files: string[] = [];
  for (const entry of entries) {
    const full = join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...collectSchemaFiles(full));
    } else if (entry.name.endsWith('.json')) {
      files.push(full);
    }
  }
  return files;
}

export function loadAllSchemas(): Map<string, LoadedSchema> {
  const map = new Map<string, LoadedSchema>();
  const files = collectSchemaFiles(SCHEMAS_DIR);
  for (const file of files) {
    const schema = loadSchemaFile(file);
    if (schema.$id) {
      map.set(schema.$id, schema);
    }
  }
  return map;
}

export function loadSchemaById(id: string): LoadedSchema | undefined {
  return loadAllSchemas().get(id);
}

export function loadSchemasByCategory(category: string): LoadedSchema[] {
  const dir = join(SCHEMAS_DIR, category);
  const files = collectSchemaFiles(dir);
  return files.map((f) => loadSchemaFile(f));
}

export const SCHEMA_CATEGORIES = {
  entities: 'entities',
  tools: 'tools',
  envelopes: 'envelopes',
  workflows: 'workflows',
} as const;

export type SchemaCategory = (typeof SCHEMA_CATEGORIES)[keyof typeof SCHEMA_CATEGORIES];
