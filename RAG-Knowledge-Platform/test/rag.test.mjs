import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { buildChunks, fixedChunks, graphChunks } from '../src/chunking.mjs';
import { Retriever, answer } from '../src/retrieval.mjs';
const corpus = JSON.parse(await readFile(new URL('../data/corpus.json', import.meta.url), 'utf8'));

test('window chunks preserve words and terminate, including exact final windows', () => {
  const doc = { id: 'd', title: 'D', sections: [{ heading: 'h', text: 'one two three four five six seven' }] };
  const chunks = fixedChunks(doc, 4, 1);
  assert.equal(chunks.length, 3);
  assert.equal(chunks.at(-1).text, 'six seven');
  assert.throws(() => fixedChunks(doc, 4, 4));
  assert.throws(() => fixedChunks(doc, 2, -1));
});

test('decision chunks retain both branch labels, roles and destinations', () => {
  const decision = graphChunks(corpus.workflows[0]).find(c => c.nodeId === 'label');
  assert.match(decision.text, /If readable: Technician: Record/);
  assert.match(decision.text, /If unreadable: Intake coordinator:/);
});

test('graph validation rejects dangling edges and bounds cycles', () => {
  const graph = { id: 'cycle', title: 'Cycle', start: 'a',
    nodes: [{ id: 'a', role: 'R', text: 'Alpha' }, { id: 'b', role: 'R', text: 'Beta' }],
    edges: [{ from: 'a', to: 'b', label: 'next' }, { from: 'b', to: 'a', label: 'retry' }] };
  assert.match(graphChunks(graph)[0].text, /cycle boundary/);
  assert.throws(() => graphChunks({ ...graph, edges: [{ from: 'a', to: 'missing' }] }));
  assert.throws(() => graphChunks({ ...graph, start: 'missing' }));
  assert.throws(() => graphChunks({ ...graph, nodes: [...graph.nodes, graph.nodes[0]] }));
});

test('retrieval ranks exact topical evidence and enforces filters across methods', () => {
  const index = new Retriever(buildChunks(corpus));
  for (const method of ['bm25', 'tfidf', 'hybrid']) {
    assert.equal(index.search('calibration instrument reservations', { method })[0].sourceId, 'instrument-guide');
    assert.ok(index.search('specimen label', { method, sourceId: 'specimen-intake' }).every(r => r.sourceId === 'specimen-intake'));
  }
  assert.deepEqual(index.search('astrophysics nebula'), []);
  assert.deepEqual(index.search('the and is'), []);
  assert.deepEqual(new Retriever([]).search('archive'), []);
});

test('extractive response quotes real chunks and abstains without support', () => {
  const index = new Retriever(buildChunks(corpus));
  const result = answer('specimen label unreadable', index.search('specimen label unreadable'));
  assert.equal(result.mode, 'extractive');
  for (const citation of result.citations) assert.ok(index.chunks.some(c => c.id === citation.id && c.text === citation.quote));
  assert.equal(answer('weather forecast', index.search('weather forecast')).mode, 'abstain');
  assert.equal(answer('specimen galaxy nebula orbit supernova', index.search('specimen')).mode, 'abstain');
});

test('CLI retrieves evidence and rejects invalid arguments', () => {
  const run = args => spawnSync(process.execPath, [fileURLToPath(new URL('../src/cli.mjs', import.meta.url)), ...args], { encoding: 'utf8' });
  const supported = run(['specimen label unreadable']);
  assert.equal(supported.status, 0, supported.stderr);
  assert.match(supported.stdout, /Mode: extractive/);
  assert.match(supported.stdout, /Retrieved chunks:/);
  assert.match(run(['weather forecast']).stdout, /Mode: abstain/);
  for (const args of [[], ['label', 'bad'], ['label', 'graph', 'bad'], [' '], ['x'.repeat(501)]]) {
    assert.equal(run(args).status, 1);
  }
});
