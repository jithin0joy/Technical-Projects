# Workflow-aware chunking

## Why diagrams need a different approach

A workflow represents relationships as well as text. A box can name an action, a lane can identify its owner, and an arrow can specify when it happens. Flattening labels loses this structure.

For example, in the fictional corpus, a readable specimen label leads to registration, while an unreadable label leads to review. A chunk should retain each condition with its action rather than combining both as an unconditional instruction.

## XML and connection handling

The notebooks explored parsing diagram XML, identifying vertices and edges, reading text and styles, collecting geometric bounds, and building directed connections.

Some variants resolved endpoints from coordinates. A point can be compared with vertex centers, boundaries, or anchors using a tolerance. This helps with imperfect alignment but can attach an edge to the wrong nearby node. Explicit source and target identifiers should be preserved where available.

These were parts of the original exploration. The packaged code starts with explicit JSON node and edge identifiers and does not import private diagrams or XML exports.

## Narrative traversal

The workflow work explored sequential traversal, recursion, branch previews, and inline decision narratives. The key steps are:

1. Identify the starting node and its responsible role.
2. Follow directed transitions.
3. Attach decision labels to the corresponding downstream actions.
4. Preserve the distinction between mutually exclusive alternatives.
5. Detect repeated nodes and limit path length.
6. Retain references to continuations and other decisions.

Merges, loops, nested decisions, and off-page references complicate this process. A readable narrative is useful only if it remains faithful to the graph.

## Included implementation

`graphChunks` creates one chunk per node, including its role and description. Decision chunks add labeled outgoing alternatives and bounded downstream previews. A preview stops at another decision, a repeated node, or the hop limit.

Validation rejects duplicate identifiers, missing starts, and edges with unknown endpoints. Every node is indexed, including disconnected nodes; reachability and live workflow state are not inferred. The default preview bound of three hops is a packaging choice for these examples.

| Strategy | Representation |
| --- | --- |
| Fixed | Flatten node text and split into overlapping windows |
| Section | Represent each node independently |
| Graph | Retain roles, transitions, and labeled alternatives |

The graph strategy explicitly preserves information discarded by the other two. A check that both branch markers remain in a chunk verifies construction, not correct action selection by an assistant.
