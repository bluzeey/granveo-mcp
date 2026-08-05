import { readFileSync } from 'node:fs';
import { mkdir, readFile, readdir, writeFile } from 'node:fs/promises';
import { join, relative, sep } from 'node:path';
import { compile, compileFromFile } from 'json-schema-to-typescript';

const SCHEMAS_DIR = join(import.meta.dirname, '..', 'schemas');
const TS_OUT_DIR = join(import.meta.dirname, '..', 'ts');
const PY_OUT_DIR = join(import.meta.dirname, '..', 'src', 'granveo_contracts');

interface SchemaEntry {
  name: string;
  path: string;
  category: string;
  id: string;
}

async function collectSchemas(dir: string, category: string): Promise<SchemaEntry[]> {
  const entries = await readdir(dir, { withFileTypes: true });
  const result: SchemaEntry[] = [];

  for (const entry of entries) {
    const fullPath = join(dir, entry.name);
    if (entry.isDirectory()) {
      const subCategory = `${category}/${entry.name}`.replace(/^\//, '');
      const subEntries = await collectSchemas(fullPath, subCategory);
      result.push(...subEntries);
    } else if (entry.name.endsWith('.json')) {
      const name = entry.name.replace(/\.json$/, '');
      const content = JSON.parse(await readFile(fullPath, 'utf-8'));
      const id = content.$id || '';
      const cat = category.replace(/^\//, '');
      result.push({ name, path: fullPath, category: cat, id });
    }
  }

  return result;
}

function buildSchemaMap(schemas: SchemaEntry[]): Map<string, string> {
  const map = new Map<string, string>();
  for (const schema of schemas) {
    if (schema.id) {
      const content = readFileSync(schema.path, 'utf-8');
      map.set(schema.id, content);
    }
  }
  return map;
}

function buildResolver(schemaMap: Map<string, string>) {
  return {
    order: 1,
    canRead: true,
    read(file: { url: string }) {
      const url = file.url;
      const key = url.split('#')[0];
      if (schemaMap.has(key)) {
        return JSON.parse(schemaMap.get(key)!);
      }
      throw new Error(`Cannot resolve $ref: ${url}`);
    },
  };
}

function getRelativePath(schema: SchemaEntry): string {
  const rel = relative(SCHEMAS_DIR, schema.path);
  return `schemas/${rel.split(sep).join('/')}`;
}

async function generateTS(schemas: SchemaEntry[]): Promise<void> {
  await mkdir(TS_OUT_DIR, { recursive: true });

  const schemaMap = buildSchemaMap(schemas);
  const resolver = buildResolver(schemaMap);

  const indexLines: string[] = [];

  for (const schema of schemas) {
    const rawSchema = JSON.parse(await readFile(schema.path, 'utf-8'));

    const ts = await compile(rawSchema, schema.name, {
      bannerComment: `// AUTO-GENERATED from ${getRelativePath(schema)}. Do not edit.`,
      cwd: SCHEMAS_DIR,
      style: { singleQuote: true, semi: true },
      $refOptions: {
        resolve: { granveo: resolver },
      },
    });

    const outPath = join(TS_OUT_DIR, `${schema.name}.ts`);
    await writeFile(outPath, ts, 'utf-8');
    indexLines.push(`export * from './${schema.name}';`);
  }

  await writeFile(join(TS_OUT_DIR, 'index.ts'), `${indexLines.join('\n')}\n`, 'utf-8');
  console.log(`Generated ${schemas.length} TypeScript files in ${TS_OUT_DIR}`);
}

async function generatePySchemaManifest(schemas: SchemaEntry[]): Promise<void> {
  await mkdir(PY_OUT_DIR, { recursive: true });

  const manifest = schemas.map((s) => ({
    name: s.name,
    category: s.category || '',
    file: relative(join(SCHEMAS_DIR, '..'), s.path).split(sep).join('/'),
  }));

  const json = JSON.stringify(manifest, null, 2);
  await writeFile(
    join(PY_OUT_DIR, '_schema_manifest.py'),
    `# AUTO-GENERATED. Do not edit.\nSCHEMA_MANIFEST = ${json.replace(/true/g, 'True').replace(/false/g, 'False').replace(/null/g, 'None')}\n`,
    'utf-8',
  );

  console.log(`Generated Python manifest with ${schemas.length} schemas in ${PY_OUT_DIR}`);
}

async function main(): Promise<void> {
  console.log('Collecting schemas...');
  const schemas = await collectSchemas(SCHEMAS_DIR, '');
  console.log(`Found ${schemas.length} schemas`);

  console.log('Generating TypeScript types...');
  await generateTS(schemas);

  console.log('Generating Python manifest...');
  await generatePySchemaManifest(schemas);

  console.log('Done.');
}

main().catch((err) => {
  console.error('Schema generation failed:', err);
  process.exit(1);
});
