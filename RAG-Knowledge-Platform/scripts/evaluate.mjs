import { readFile, mkdir, writeFile } from 'node:fs/promises';
import { buildChunks } from '../src/chunking.mjs';
import { Retriever, answer } from '../src/retrieval.mjs';
const root = new URL('../', import.meta.url);
const corpus = JSON.parse(await readFile(new URL('data/corpus.json', root), 'utf8'));
const cases = JSON.parse(await readFile(new URL('data/evaluation.json', root), 'utf8'));
const mean = values => values.reduce((a, b) => a + b, 0) / (values.length || 1);
const round = value => Number(value.toFixed(4));
const runs = [];
for (const strategy of ['fixed', 'section', 'graph']) {
  const chunks = buildChunks(corpus, strategy);
  const index = new Retriever(chunks);
  for (const method of ['bm25', 'tfidf', 'hybrid']) {
    const details = cases.map(item => {
      const retrieved = index.search(item.query, { method, k: 4 });
      const response = answer(item.query, retrieved);
      const sources = [...new Set(retrieved.map(r => r.sourceId))];
      const firstRank = retrieved.findIndex(r => item.relevantSources.includes(r.sourceId));
      const relevantCount = item.relevantSources.filter(id => sources.includes(id)).length;
      return { id: item.id, answerable: item.relevantSources.length > 0,
        recallAt4: item.relevantSources.length ? relevantCount / item.relevantSources.length : null,
        reciprocalRank: item.relevantSources.length ? (firstRank < 0 ? 0 : 1 / (firstRank + 1)) : null,
        abstained: response.mode === 'abstain',
        branchCompleteAt4: item.branchTerms ? retrieved.some(r => item.branchTerms.every(t => r.text.includes(t))) : null,
        retrievedIds: retrieved.map(r => r.id) };
    });
    const positive = details.filter(d => d.answerable);
    const negative = details.filter(d => !d.answerable);
    runs.push({ strategy, method, chunkCount: chunks.length,
      sourceRecallAt4: round(mean(positive.map(d => d.recallAt4))),
      sourceMRRAt4: round(mean(positive.map(d => d.reciprocalRank))),
      unanswerableAbstentionRate: round(mean(negative.map(d => Number(d.abstained)))),
      answerableAbstentionRate: round(mean(positive.map(d => Number(d.abstained)))),
      branchCompleteAt4: round(mean(details.filter(d => d.branchCompleteAt4 !== null).map(d => Number(d.branchCompleteAt4)))),
      details });
  }
}
const report = { corpus: 'synthetic-v1', k: 4, cases: cases.length,
  note: 'Hand-authored development set. Branch labels favor the graph representation. Not an independent benchmark.', runs };
await mkdir(new URL('outputs/', root), { recursive: true });
await writeFile(new URL('outputs/evaluation.json', root), JSON.stringify(report, null, 2) + '\n');
console.table(runs.map(({ details, ...summary }) => summary));
console.log('Wrote outputs/evaluation.json');
