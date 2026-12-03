# Embeddings, similarity search, and vector inspection

## Sentence embeddings

The semantic-search notebooks used SentenceTransformer encoders to turn chunks into numeric vectors. Queries and documents must use a compatible encoder configuration, dimension, and preprocessing.

The aim is to retrieve related meaning beyond exact words. Embeddings can help with paraphrases, but similar-looking procedures, opposite conditions, and numerical differences can still be confused. Inspect the source passage rather than treating similarity as correctness.

Original model weights, environments, and computed embeddings are excluded.

## Similarity and normalization

For nonzero vectors:

```text
cosine(query, chunk) = dot(query, chunk) / (norm(query) * norm(chunk))
```

If both vectors are normalized to unit length, their dot product equals cosine similarity. The notebooks included normalization and vector comparison operations. Consistent dimensions, model versions, numeric types, and similarity conventions are essential.

## FAISS and metadata

The document-analysis work explored FAISS alongside stored chunk metadata. Neighbor identifiers from an index must resolve to the correct title, heading, and text. Rebuilding or reordering chunks requires keeping this mapping consistent.

Binary indexes and serialized metadata can contain or encode private source information. None of the originals were copied into this repository.

## Database-backed retrieval

The similarity-search work explored retrieving vectors and chunk information through a relational database connection. A generic record might contain:

| Field | Purpose |
| --- | --- |
| Chunk identifier | Stable retrieval and citation reference |
| Source identifier and title | Provenance and grouping |
| Heading or workflow role | Local context |
| Text | Readable evidence |
| Embedding | Numeric representation |
| Model version | Identifies how a vector was produced |

This is an illustrative design, not an exported schema. No database identifiers, records, credentials, or connection settings are included.

## Vector inspection

The mapping work explored parsing vectors from tabular values, t-SNE projection, and interactive plotting. This can highlight outliers, duplicate-looking records, or groups worth inspecting.

Dimensionality reduction changes distance relationships. Plot parameters and random initialization can change the picture. Apparent clusters should lead to source inspection; they are not a measurement of retrieval accuracy.

## Search in the public package

The runnable implementation uses lexical methods without model downloads:

- BM25 combines term matches, frequency, and length normalization.
- TF-IDF cosine compares weighted token vectors.
- Reciprocal rank fusion combines both rankings with a constant of 60.

“Hybrid” here means two lexical rankers, not dense-plus-sparse retrieval. Results retain chunk identifiers and ranking scores. The broader neural and database work is documented above rather than represented as an included integration.
