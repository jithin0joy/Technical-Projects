# Knowledge collection and text processing

## Collection and organization

The knowledge-base work explored requesting documentation, parsing HTML, resolving links, and organizing files. URL handling matters because relative paths, fragments, and repeated references can produce duplicate or missed content.

The handler-separation work treated a function and its preceding documentation as a unit. It included filename sanitization and command-line arguments. This is useful preparation for code-oriented knowledge, but the original scripts and extracted files are excluded.

## PDF extraction and OCR

The document notebooks contained PDF text extraction and OCR-related exploration. A useful processing sequence is:

1. Attempt direct text extraction.
2. Inspect the reading order and completeness.
3. Use OCR for image-based content where needed.
4. Review recognition errors, broken paragraphs, and lost headings.
5. Preserve source and section references before splitting.

Text extraction and OCR do not guarantee correct interpretation of columns, tables, or diagrams. The public package includes neither source PDFs nor an OCR integration.

## NLP techniques studied

| Technique | Purpose | Retrieval tradeoff |
| --- | --- | --- |
| Word tokenization | Identify searchable units | Rules affect identifiers and abbreviations |
| Sentence tokenization | Retain sentence boundaries | Lists and diagram labels may not be prose |
| Stop-word filtering | Reduce frequent terms | Negation and conditions can be lost |
| Stemming | Group rough word forms | Different meanings may collapse together |
| Lemmatization | Normalize grammatical forms | Quality depends on language and context |
| Part-of-speech tagging | Inspect grammatical roles | Fragments and technical terms can confuse tags |
| Named-entity recognition | Inspect entity-like spans | It is not a complete privacy filter |

The original preprocessing notebooks contain examples of these techniques. They need not all be applied to the final embedding input.

## Preserving meaning

For sentence embeddings, keep readable text and condition-action relationships. Normalize whitespace and extraction artifacts cautiously. Preserve meaningful numbers, negation, roles, branch labels, and technical terms.

A heavily stemmed search representation should not become the only stored copy of the evidence. The answer context needs readable source text even if a separate normalized form helps retrieval.

## Heading-based chunks and overlap

Split by topic before imposing size limits where possible. Carry the document title, heading, source identifier, and position into each chunk. Overlap can retain a boundary sentence but also duplicates evidence and consumes retrieval slots.

The packaged fixed-window chunker uses 40 words with 10 words of overlap for the small examples. These are public implementation settings, not recovered parameters from the original application or universal defaults.

`src/chunking.mjs` implements windows and sections. The lightweight tokenizer in `src/retrieval.mjs` serves lexical search; the Python extraction and NLP work is documented rather than included as a runtime dependency.
