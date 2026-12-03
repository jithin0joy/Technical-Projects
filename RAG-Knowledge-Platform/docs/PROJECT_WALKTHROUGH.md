# Project walkthrough

## Goal

The project addressed a knowledge-retrieval problem: useful information was spread across notes, documents, workflow diagrams, and scripts. Finding a matching word was not enough; an answer also needed the surrounding explanation, responsible role, and decision condition.

The development work followed two paths: preparing readable document chunks and converting workflow graphs into contextual narratives. Both supported retrieving evidence for an assistant.

This account summarizes techniques present in the original notebooks and application materials. Exploratory code and saved executions do not, by themselves, establish a completed deployment. The public implementation is a separate, portable version using fictional examples.

## 1. Collecting and organizing knowledge

The knowledge-base notebook explored HTTP requests, HTML parsing, URL resolution, and file organization. This preparation made documentation easier to locate and process before retrieval.

A separate script-splitting notebook worked with handler-level automation code. It included filename sanitization, detection of preceding documentation blocks, and a command-line wrapper. Keeping a handler with its documentation creates a more meaningful unit than splitting a script at arbitrary character positions.

The public package does not include a crawler, original automation scripts, or extracted files.

## 2. Extracting text

The document-analysis notebooks contained PDF extraction routines and explored OCR-related tools for image-based content. Extraction quality matters because lost headings, broken paragraphs, and mistaken characters affect every later chunk and embedding.

The sequence was to obtain text, inspect its quality, clean formatting artifacts, and preserve useful boundaries before chunking. See [text processing](TEXT_PROCESSING.md).

## 3. Studying NLP preprocessing

The preprocessing work covered word and sentence tokenization, stop words, stemming, lemmatization, part-of-speech tagging, and named-entity recognition.

These techniques serve different purposes. They are alternatives and inspection tools rather than a requirement to transform every document in every possible way. For semantic retrieval, readable sentences, negation, numeric conditions, and technical terms should remain intact.

## 4. Creating document chunks

The document notebooks explored splitting by heading and applying word limits with overlap. Headings retain topic context. Overlap helps when an explanation crosses a window boundary, although it can also create repeated retrieval results.

Small chunks may omit context; large chunks may combine unrelated topics. The packaged code includes fixed-window and section strategies so their output can be inspected directly.

## 5. Converting diagrams into context

The workflow notebooks explored XML parsing, vertices and edges, coordinate-based endpoint matching, sequential and recursive traversal, branch previews, and narrative construction. Multiple versions show iteration toward preserving decisions and downstream actions.

One difficulty was connecting an edge to a node when the endpoint was represented by coordinates. Another was expressing alternatives without implying that mutually exclusive actions all occur. Roles, branch labels, traversal order, and repeated-node detection all affect the resulting context.

The public graph chunker accepts explicit JSON connections rather than importing the original diagrams. See [workflow chunking](WORKFLOW_CHUNKING.md).

## 6. Building similarity search

The semantic-search work used SentenceTransformer embeddings and NumPy vector operations. It explored FAISS and database-backed retrieval of embeddings and chunk metadata.

A vector result needs a reliable mapping back to readable text, title, and heading. Normalization, consistent embedding dimensions, and a consistent encoder are also important. Original embeddings, stored indexes, metadata, and connection settings are excluded. See [vector search](VECTOR_SEARCH.md).

## 7. Inspecting vectors

The mapping notebooks explored parsing vectors from tabular values, projecting them with t-SNE, and displaying interactive plots. These plots can highlight records worth inspecting, but a visual cluster is not evidence that retrieval is accurate. The notebooks contain exploratory cells and errors, so this is described as analysis work rather than a validated visualization pipeline.

## 8. Assembling answers and application behavior

The document-analysis work explored local transformer generation, and the similarity-search notebook included context prompt construction. The application materials covered workflow metadata, chunk and vector preparation, assistant interactions, and chat-feedback changes.

These activities connect retrieval to an application response. The available files do not establish that every generation experiment or integration option was completed and validated. The public implementation returns exact excerpts with source identifiers and an insufficient-evidence rule. See [application integration](APPLICATION_INTEGRATION.md).

## Lessons from the work

| Problem | Approach |
| --- | --- |
| Inconsistent source text | Separate extraction from OCR and inspect the result |
| Weak topic boundaries | Preserve headings and use overlap selectively |
| Diagram labels without meaning | Reconstruct roles, transitions, and conditional paths |
| Coordinate-defined connections | Resolve endpoints carefully with a tolerance |
| Cycles and long paths | Track visited nodes and bound traversal |
| Vectors separated from sources | Preserve stable identifiers and metadata |
| Attractive but misleading plots | Verify source records and retrieval separately |
| Answers without enough evidence | Expose context and support abstention |
| Difficult-to-assess interactions | Associate feedback with specific messages |

The runnable package implements window, section, and graph chunking; lexical ranking and fusion; and cited excerpts. The documentation records the broader development work, including Python-based techniques not bundled as live integrations.
