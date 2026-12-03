# Workflow Knowledge Assistant

A document and workflow knowledge assistant built around retrieval-augmented generation (RAG). The development work brings together document extraction, text preprocessing, contextual chunking, sentence embeddings, similarity search, and source-grounded answers.

The main challenge was preserving context: a paragraph needs its heading, while a workflow action needs its role, preceding decision, and branch condition.

This repository documents that development process and includes an independently written retrieval implementation using fictional examples. Original documents, application exports, credentials, stored vectors, and business records are excluded.

## Project coverage

| Area | Development work | Included here |
| --- | --- | --- |
| Knowledge preparation | Documentation collection, HTML parsing, file organization, PDF extraction, OCR exploration | [Text processing](docs/TEXT_PROCESSING.md) |
| NLP | Tokenization, stop words, stemming, lemmatization, part-of-speech tagging, named entities | Explanations and tradeoffs |
| Document chunking | Headings, word limits, overlapping windows | Runnable section and window chunkers |
| Workflow chunking | XML graphs, coordinate matching, traversal, roles, decisions, narrative chunks | [Workflow notes](docs/WORKFLOW_CHUNKING.md) and graph chunker |
| Semantic retrieval | SentenceTransformer embeddings, normalization, FAISS, database-backed vector retrieval | [Vector search](docs/VECTOR_SEARCH.md) |
| Vector inspection | Tabular vector parsing and t-SNE plots | Explanation of the analysis |
| Answers | Top-k context, prompt construction, local transformer generation exploration | Cited extractive responses |
| Application integration | Workflow metadata, assistant interaction, chat feedback design | [Integration notes](docs/APPLICATION_INTEGRATION.md) |
| Script preparation | Handler-level separation of automation scripts | [Project walkthrough](docs/PROJECT_WALKTHROUGH.md) |

The table separates the original notebook and application work from code shipped here. The runnable code uses BM25 and TF-IDF with optional rank fusion. It does not bundle the original Python environment, a neural embedding model, a database connection, or an LLM. Responses quote evidence rather than generate new prose.

## Development process

1. Prepare a knowledge base from documents and notes.
2. Study preprocessing and its effect on meaning.
3. Split documents into contextual chunks.
4. Convert diagrams into branch-aware process text.
5. Explore sentence embeddings, vector storage, and similarity search.
6. Inspect vectors and assemble retrieved context.
7. Connect retrieval concepts to assistant interactions and feedback.

The [project walkthrough](docs/PROJECT_WALKTHROUGH.md) explains these stages, the problems encountered, and the reasons for the approaches used. It distinguishes implemented code from exploratory work.

## Run the included code

Requires Node.js 22 or newer. No package installation, external service, or credentials are needed.

```sh
node src/cli.mjs "What happens when a specimen label is unreadable?"
```

Optional arguments select chunking and retrieval:

```sh
node src/cli.mjs "What happens if an archive checksum differs?" graph hybrid
node src/cli.mjs "Who resolves instrument reservations?" section bm25
node src/cli.mjs "What does the intake register store?" fixed tfidf
```

Chunking: `graph`, `section`, `fixed`. Retrieval: `hybrid`, `bm25`, `tfidf`.

The command prints cited excerpts and ranked chunk identifiers. An unrelated question can produce an insufficient-evidence response. All example procedures are fictional.

## Repository structure

```text
data/                            Fictional guides, workflows, and check queries
src/chunking.mjs                 Windows, sections, and graph-aware chunks
src/retrieval.mjs                Ranking, fusion, and cited excerpts
src/cli.mjs                      Command-line entry point
docs/PROJECT_WALKTHROUGH.md       Development stages and lessons
docs/TEXT_PROCESSING.md           Collection, extraction, OCR, and NLP
docs/WORKFLOW_CHUNKING.md          Diagram parsing and branch preservation
docs/VECTOR_SEARCH.md             Embeddings, indexing, similarity, visualization
docs/APPLICATION_INTEGRATION.md   Context assembly and assistant integration
docs/ARCHITECTURE.md              Included implementation
docs/DATA_CARD.md                 Example-data provenance
docs/RESULTS.md                   Retrieval check results
scripts/                         Evaluation and public-content checks
test/                            Chunking, retrieval, and CLI tests
.github/workflows/ci.yml          Automated checks
```

## Validation

```sh
node --test
node scripts/evaluate.mjs
node scripts/privacy-check.mjs
```

Evaluation compares nine configurations on 12 small, hand-authored queries. Detailed output goes to the Git-ignored `outputs/` directory. See [results and definitions](docs/RESULTS.md). These are functional checks, not measurements on the original documents.

## Data and scope

The documentation explains techniques without reproducing internal schemas, diagrams, prompts, records, infrastructure details, or source outputs. No website, model weights, binary vector index, private metadata, or connection configuration is required.

The MIT license applies to the original files in this repository.
