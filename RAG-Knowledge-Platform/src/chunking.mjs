// Independent implementation using explicit graph identifiers; no application exports.
export function fixedChunks(document, size = 40, overlap = 10) {
  if (!Number.isInteger(size) || !Number.isInteger(overlap) || size < 1 || overlap < 0 || overlap >= size) {
    throw new Error('Expected 0 <= overlap < size, with integer sizes.');
  }
  const words = document.sections.map(s => `${s.heading}: ${s.text}`).join(' ').split(/\s+/);
  const chunks = [];
  for (let offset = 0; offset < words.length; offset += size - overlap) {
    chunks.push({ id: `${document.id}:window:${offset}`, sourceId: document.id,
      title: document.title, heading: `Words ${offset + 1}–${Math.min(offset + size, words.length)}`,
      text: words.slice(offset, offset + size).join(' '), kind: 'document' });
    if (offset + size >= words.length) break;
  }
  return chunks;
}

export function sectionChunks(document) {
  return document.sections.map((section, i) => ({ id: `${document.id}:section:${i}`,
    sourceId: document.id, title: document.title, heading: section.heading,
    text: section.text, kind: 'document' }));
}

export function graphChunks(workflow, maxHops = 3) {
  if (!Number.isInteger(maxHops) || maxHops < 1 || maxHops > 20) throw new Error('maxHops must be 1–20.');
  const nodes = new Map(workflow.nodes.map(n => [n.id, n]));
  if (nodes.size !== workflow.nodes.length) throw new Error('Duplicate node identifier.');
  if (!nodes.has(workflow.start)) throw new Error('Missing start node.');
  const outgoing = new Map(workflow.nodes.map(n => [n.id, []]));
  for (const edge of workflow.edges) {
    if (!nodes.has(edge.from) || !nodes.has(edge.to)) throw new Error('Dangling workflow edge.');
    outgoing.get(edge.from).push(edge);
  }
  const describe = id => `${nodes.get(id).role}: ${nodes.get(id).text}`;
  const preview = (id, seen = new Set(), depth = 0) => {
    if (seen.has(id)) return '[cycle boundary]';
    if (depth >= maxHops) return '[hop boundary]';
    const nextSeen = new Set([...seen, id]);
    const node = nodes.get(id);
    // Keep each decision in its own chunk so one branch cannot consume the graph.
    if (node.decision) return `${describe(id)} [see decision chunk]`;
    return [describe(id), ...outgoing.get(id).map(e =>
      `[${e.label}] ${preview(e.to, nextSeen, depth + 1)}`)].join(' ');
  };
  return workflow.nodes.map(node => ({
    id: `${workflow.id}:node:${node.id}`, sourceId: workflow.id,
    title: workflow.title, heading: node.decision ? 'Decision and labeled alternatives' : node.role,
    kind: 'workflow', nodeId: node.id,
    text: node.decision
      ? [describe(node.id), ...outgoing.get(node.id).map(e =>
        `If ${e.label}: ${preview(e.to, new Set([node.id]))}`)].join(' ')
      : preview(node.id)
  }));
}

export function buildChunks(corpus, strategy = 'graph') {
  if (!['fixed', 'section', 'graph'].includes(strategy)) throw new Error('Unknown chunk strategy.');
  const documents = corpus.documents.flatMap(d => strategy === 'fixed' ? fixedChunks(d) : sectionChunks(d));
  const workflows = corpus.workflows.flatMap(w => {
    if (strategy === 'graph') return graphChunks(w);
    const flat = { id: w.id, title: w.title,
      sections: w.nodes.map(n => ({ heading: n.role, text: n.text })) };
    return strategy === 'fixed' ? fixedChunks(flat) : sectionChunks(flat);
  });
  return [...documents, ...workflows];
}
