import { readdir, readFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
// An allowlist makes accidental notebook, index, export, or data additions fail closed.
export const publicFiles = new Set([
  '.gitignore', 'package.json', 'README.md', 'LICENSE',
  '.github/workflows/ci.yml',
  'data/corpus.json', 'data/evaluation.json',
  'docs/ARCHITECTURE.md', 'docs/PROJECT_WALKTHROUGH.md', 'docs/DATA_CARD.md',
  'docs/TEXT_PROCESSING.md', 'docs/WORKFLOW_CHUNKING.md', 'docs/VECTOR_SEARCH.md', 'docs/APPLICATION_INTEGRATION.md',
  'docs/RESULTS.md',
  'src/chunking.mjs', 'src/retrieval.mjs', 'src/cli.mjs',
  'scripts/evaluate.mjs', 'scripts/privacy-check.mjs', 'test/rag.test.mjs'
]);
const patterns = [
  ['local user path', new RegExp('[A-Z]:[\\\\/]+Users[\\\\/]', 'i')],
  ['cloud resource identifier', new RegExp('oc' + 'id1\\.', 'i')],
  ['organization reference', new RegExp('\\b(?:' + ['ora' + 'cle', 'ci' + 'h', 'na' + 'mer', 'ns' + 'dh'].join('|') + ')\\b', 'i')],
  ['private address', /\b(?:10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(?:1[6-9]|2\d|3[01])\.\d+\.\d+)\b/],
  ['email address', /\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/i],
  ['credential assignment', /\b(?:password|api[_-]?key|access[_-]?token|client[_-]?secret)\b\s*[:=]\s*["'][^"'\s]{6,}["']/i],
  ['private key material', /-----BEGIN [A-Z ]*PRIVATE KEY-----/]
];
const issues = [];
const seen = new Set();
async function walk(directory, relative = '') {
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    if (!relative && ['.git', 'node_modules'].includes(entry.name) && entry.isDirectory()) continue;
    const rel = [relative, entry.name].filter(Boolean).join('/');
    const absolute = path.join(directory, entry.name);
    if (entry.isSymbolicLink()) { issues.push(`${rel}: symbolic link is not allowed`); continue; }
    if (entry.isDirectory()) { await walk(absolute, rel); continue; }
    // Generated evaluation output is checked too; it remains excluded from Git.
    if (!publicFiles.has(rel) && rel !== 'outputs/evaluation.json') issues.push(`${rel}: not in public file allowlist`);
    seen.add(rel);
    const content = await readFile(absolute, 'utf8');
    for (const [label, pattern] of patterns) if (pattern.test(content)) issues.push(`${rel}: ${label}`);
  }
}
await walk(root);
for (const file of publicFiles) if (!seen.has(file)) issues.push(`${file}: expected public file missing`);
if (issues.length) {
  console.error('Privacy review failed (values are intentionally omitted):\n' + issues.join('\n'));
  process.exitCode = 1;
} else console.log(`Privacy check passed: ${seen.size} files; expected public files only, with no configured pattern matches.`);
