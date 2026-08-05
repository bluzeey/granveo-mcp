import { readFile, readdir } from 'node:fs/promises';
import { join } from 'node:path';
import { compileFromFile } from 'json-schema-to-typescript';

const SCHEMAS_DIR = join(import.meta.dirname, '..', 'schemas');
const TS_OUT_DIR = join(import.meta.dirname, '..', 'ts');

async function main(): Promise<void> {
  async function collectJsonFiles(dir: string): Promise<string[]> {
    const entries = await readdir(dir, { withFileTypes: true });
    const files: string[] = [];
    for (const entry of entries) {
      const full = join(dir, entry.name);
      if (entry.isDirectory()) {
        files.push(...(await collectJsonFiles(full)));
      } else if (entry.name.endsWith('.json')) {
        files.push(full);
      }
    }
    return files;
  }

  const schemaFiles = await collectJsonFiles(SCHEMAS_DIR);
  const tsFiles = await readdir(TS_OUT_DIR).catch(() => []);

  if (tsFiles.length === 0) {
    console.error('No generated TypeScript files found. Run `pnpm run generate` first.');
    process.exit(1);
  }

  let stale = 0;

  for (const schemaFile of schemaFiles) {
    const baseName = schemaFile.split('/').pop()!.replace('.json', '');
    const tsPath = join(TS_OUT_DIR, `${baseName}.ts`);

    try {
      const fresh = await compileFromFile(schemaFile, {
        bannerComment: '',
        cwd: SCHEMAS_DIR,
        style: { singleQuote: true, semi: true },
      });
      const existing = await readFile(tsPath, 'utf-8');

      const normalize = (s: string) => s.replace(/\s+/g, ' ').trim();
      if (normalize(fresh) !== normalize(existing)) {
        console.error(`STALE: ${baseName}.ts does not match ${name}`);
        stale++;
      }
    } catch (err) {
      console.error(`ERROR checking ${baseName}:`, err);
      stale++;
    }
  }

  if (stale > 0) {
    console.error(`\n${stale} generated file(s) are out of sync. Run \`pnpm run generate\`.`);
    process.exit(1);
  } else {
    console.log(`All ${schemaFiles.length} generated files are in sync.`);
  }
}

main().catch((err) => {
  console.error('Schema check failed:', err);
  process.exit(1);
});
