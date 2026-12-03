# Included implementation

## Data flow

```text
Fictional guides and workflow graphs
    -> window / section / graph chunking
    -> in-memory lexical index
    -> command-line question
    -> BM25 / TF-IDF / rank fusion
    -> ranked chunks
    -> coverage check
    -> cited excerpts or insufficient-evidence response
```

## Modules

| Module | Responsibility |
| --- | --- |
| `src/chunking.mjs` | Windows, sections, and workflow graph representations |
| `src/retrieval.mjs` | Tokenization, index statistics, ranking, fusion, and responses |
| `src/cli.mjs` | Argument validation, corpus loading, and terminal output |
| `scripts/evaluate.mjs` | Repeatable chunking/ranking comparison |
| `scripts/privacy-check.mjs` | Expected-file and sensitive-pattern checks |

Document identifiers retain source and word offset or section position. Workflow identifiers retain source and node. These references connect retrieval and citations to the corpus.

Graph previews stop at another decision, a repeated node, or a hop bound. All nodes receive chunks, including disconnected nodes. The implementation does not model workflow execution state.

## Ranking details

The tokenizer lowercases text, extracts ASCII alphanumeric tokens, and removes a small stop list. Titles, headings, and body participate in indexing. BM25 uses `k1 = 1.2` and `b = 0.75`. TF-IDF uses log term frequency and smoothed inverse document frequency. Fusion adds reciprocal ranks with a constant of 60.

Candidates need at least one matching indexed term. Ties are resolved by identifier. An optional source filter is available through the module. Ranking scores are not calibrated confidence values.

## Execution

The CLI accepts a question and optional strategy and ranker. It makes no network requests, opens no port, and stores no conversation history. The evaluation command writes its report to the ignored outputs directory.

There are no third-party runtime dependencies. The Python, embedding, database, and application work is documented separately rather than shipped as an unconfigured integration.
