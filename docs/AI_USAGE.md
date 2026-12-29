# AI usage
**Tool:** Claude Code (Anthropic) wrote nearly all code, tests, synthetic data and documentation in this repository, directed by the student.

**Mistakes found while building**
- It installed MCP SDK 2.x, which had renamed `FastMCP`. Fixed by pinning `mcp<2`.
- An empty cleaned text fell back to the user's unchecked edit (`cleaned or original`). A compliance test caught it.
- It relied on LangGraph's default asynchronous checkpoints. The crash drill caught it.
- Its first latency table timed cached reranker scores. The timing was redone with empty caches.
- Its first decision evaluation scored a perfect F1 because it took the first jobs of a file sorted by type, so it contained no scams and no jobs to skip. It now samples evenly across the file.
- It created a new HTTP client per call, which reloaded the certificate store each time: 2.3 s per MCP call on Windows. In-process tests could not show it. The browser tests did, and one shared TLS context fixed it.

**To be completed by the student:** what you reviewed, changed and can explain.
