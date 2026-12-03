const stop = new Set('a an the is are was were to of for in on at and or with do does how what when which should i it be from'.split(' '));
export function tokenize(text) {
  return (text.toLowerCase().match(/[a-z0-9]+/g) ?? []).filter(t => !stop.has(t));
}
const counts = terms => {
  const result = new Map();
  for (const t of terms) result.set(t, (result.get(t) ?? 0) + 1);
  return result;
};

export class Retriever {
  constructor(chunks) {
    this.chunks = chunks;
    this.terms = chunks.map(c => tokenize(`${c.title} ${c.heading} ${c.text}`));
    this.tf = this.terms.map(counts);
    this.df = new Map();
    for (const tf of this.tf) for (const term of tf.keys()) this.df.set(term, (this.df.get(term) ?? 0) + 1);
    this.averageLength = this.terms.reduce((n, terms) => n + terms.length, 0) / (chunks.length || 1);
    this.idf = t => Math.log(1 + (chunks.length + 1) / ((this.df.get(t) ?? 0) + 1));
    this.norms = this.tf.map(tf => Math.hypot(...[...tf].map(([t, f]) => (1 + Math.log(f)) * this.idf(t))));
  }

  search(query, { method = 'hybrid', k = 4, sourceId } = {}) {
    if (!['bm25', 'tfidf', 'hybrid'].includes(method)) throw new Error('Unknown retrieval method.');
    if (!Number.isInteger(k) || k < 1 || k > 20) throw new Error('k must be 1–20.');
    const queryTF = counts(tokenize(query));
    if (!queryTF.size) return [];
    const queryNorm = Math.hypot(...[...queryTF].map(([t, f]) => (1 + Math.log(f)) * this.idf(t)));
    const candidates = this.chunks.map((chunk, i) => {
      let bm25 = 0;
      let dot = 0;
      for (const [term, queryFrequency] of queryTF) {
        const f = this.tf[i].get(term) ?? 0;
        if (!f) continue;
        const df = this.df.get(term);
        const idf = Math.log(1 + (this.chunks.length - df + 0.5) / (df + 0.5));
        bm25 += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * this.terms[i].length / this.averageLength));
        dot += (1 + Math.log(f)) * (1 + Math.log(queryFrequency)) * this.idf(term) ** 2;
      }
      return { chunk, bm25, tfidf: dot / ((this.norms[i] * queryNorm) || 1) };
    }).filter(r => (!sourceId || r.chunk.sourceId === sourceId) && r.bm25 > 0);
    const rank = field => [...candidates].sort((a, b) => b[field] - a[field] || a.chunk.id.localeCompare(b.chunk.id));
    if (method !== 'hybrid') return rank(method).slice(0, k).map(r => ({ ...r.chunk, score: r[method] }));
    const scores = new Map();
    for (const ranking of [rank('bm25'), rank('tfidf')]) {
      ranking.forEach((r, i) => scores.set(r.chunk.id, (scores.get(r.chunk.id) ?? 0) + 1 / (60 + i + 1)));
    }
    return candidates.map(r => ({ ...r.chunk, score: scores.get(r.chunk.id) }))
      .sort((a, b) => b.score - a.score || a.id.localeCompare(b.id)).slice(0, k);
  }
}

export function answer(query, results) {
  // Coverage is a transparent heuristic, not calibrated confidence or entailment.
  const terms = [...new Set(tokenize(query))];
  const evidence = new Set(tokenize(results.map(r => r.text).join(' ')));
  const coverage = terms.filter(t => evidence.has(t)).length / (terms.length || 1);
  if (!results.length || coverage < 0.45) return {
    mode: 'abstain', text: 'Insufficient matching evidence in the synthetic corpus.', citations: [], coverage
  };
  const citations = results.slice(0, 2).map(r => ({ id: r.id, title: r.title, heading: r.heading, quote: r.text }));
  return { mode: 'extractive', text: citations.map((c, i) => `[${i + 1}] ${c.quote}`).join('\n\n'), citations, coverage };
}
