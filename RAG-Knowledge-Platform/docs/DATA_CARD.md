# Example data

The corpus was newly authored for this repository with coding-assistant assistance. It uses a fictional laboratory to illustrate documents, roles, checks, and conditional actions.

It contains four guides with seven sections and two workflow graphs containing nine nodes. The 12 check queries include nine answerable and three unsupported cases.

| File | Contents |
| --- | --- |
| `data/corpus.json` | Fictional text, nodes, roles, and labeled edges |
| `data/evaluation.json` | Queries, source labels, and two branch-marker checks |

These are not renamed or redacted business records. They contain no operational procedures from the original application and are not laboratory or safety guidance.

The corpus is small, English-only, internally consistent, and easy to inspect. Questions share vocabulary with the sources. There is no independent annotation process or held-out benchmark.

Original notebooks, documents, spreadsheets, diagrams, exports, audio, video, binary indexes, serialized metadata, credentials, connection settings, and stored embeddings are excluded.

Future additions should have documented provenance and redistribution rights. The public-file checker rejects unexpected files, but cannot establish ownership or detect every sensitive fact.
