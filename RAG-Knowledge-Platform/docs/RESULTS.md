# Retrieval checks

Run `node scripts/evaluate.mjs`. Per-query rankings and summaries are written to the Git-ignored `outputs/evaluation.json`.

The check set has nine answerable and three unsupported queries over four fictional guides and two workflows. Retrieval depth is four chunks.

| Chunking | Ranker | Chunks | Source recall@4 | Source MRR@4 | Both branch markers@4 |
| --- | --- | ---: | ---: | ---: | ---: |
| Fixed | BM25 | 14 | 1.0000 | 0.9167 | 0.0000 |
| Fixed | TF-IDF | 14 | 1.0000 | 0.9167 | 0.0000 |
| Fixed | Fusion | 14 | 1.0000 | 0.9167 | 0.0000 |
| Section | BM25 | 16 | 1.0000 | 0.9444 | 0.0000 |
| Section | TF-IDF | 16 | 1.0000 | 0.8889 | 0.0000 |
| Section | Fusion | 16 | 1.0000 | 0.9444 | 0.0000 |
| Graph | BM25 | 16 | 1.0000 | 1.0000 | 1.0000 |
| Graph | TF-IDF | 16 | 1.0000 | 1.0000 | 1.0000 |
| Graph | Fusion | 16 | 1.0000 | 1.0000 | 1.0000 |

All configurations abstain on the three unsupported cases and respond to the nine answerable ones.

## Definitions

Source recall@4 measures the fraction of labeled relevant sources represented in the top four chunks, averaged over answerable queries. Source MRR@4 is the reciprocal rank of the first relevant-source chunk, with zero when absent.

Both branch markers@4 checks whether a top-four chunk contains both exact decision-label markers in the two branch cases. Only graph chunking inserts those markers. This verifies representation construction, not correct branch selection.

## Interpretation

These results exercise the packaged code. They do not measure the original documents or application. Shared wording, source-level labels, a tiny corpus, and uncontrolled context lengths make the examples easy. A source match need not be the right passage, and a response need not be semantically correct.

Tests cover overlapping windows, branch text and roles, graph validation and cycles, retrieval filters, citation identity, insufficient-evidence behavior, and CLI execution.
