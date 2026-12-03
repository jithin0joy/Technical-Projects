import { readFile } from 'node:fs/promises';
import { buildChunks } from './chunking.mjs';
import { Retriever, answer } from './retrieval.mjs';

const [query, strategy = 'graph', method = 'hybrid', ...extra] = process.argv.slice(2);
if (!query || query === '--help') {
  console.log('Usage: node src/cli.mjs "your question" [graph|section|fixed] [hybrid|bm25|tfidf]');
  if (!query) process.exitCode = 1;
} else {
  try {
    if (!query.trim() || query.length > 500 || extra.length) throw new Error('Supply one question of 1–500 characters, followed by optional strategy and method.');
    const corpus = JSON.parse(await readFile(new URL('../data/corpus.json', import.meta.url), 'utf8'));
    const results = new Retriever(buildChunks(corpus, strategy)).search(query, { method });
    const response = answer(query, results);
    console.log(response.text);
    console.log(`\nMode: ${response.mode} | Chunking: ${strategy} | Retrieval: ${method}`);
    if (results.length) {
      console.log('\nRetrieved chunks:');
      for (const [i, item] of results.entries()) console.log(`${i + 1}. ${item.id} | ${item.title} | ${item.score.toFixed(4)}`);
    }
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
