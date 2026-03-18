---
name: knowledge-retrieval
description: Search FlowCRM product documentation for relevant information. Use when the customer asks about product features, how-to questions, or needs technical guidance.
---

# Knowledge Retrieval

Search the product knowledge base for documentation relevant to a customer's question.

## When to Use

When the customer asks about:
- Product features or capabilities
- How-to guidance (e.g., "How do I reset my password?")
- Technical information or troubleshooting
- Integration setup (Gmail, calendar, etc.)

## How It Works

Use the `search_knowledge_base` MCP tool or call `KnowledgeBase.search()` directly. The knowledge base loads `context/product-docs.md`, splits it into sections by `## ` headers, and performs keyword-based search with phrase and title bonuses.

### Inputs

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| query | str | Yes | Search query derived from customer message |
| max_results | int | No | Maximum results to return (default 3-5) |

### Outputs

| Field | Type | Description |
|-------|------|-------------|
| results | list[dict] | Matching docs with `title`, `content`, `relevance_score` |
| count | int | Number of results found |
| context_for_llm | str | Pre-formatted context string to inject into LLM prompt |

## Search Scoring

Each section is scored by:
1. **Keyword matches**: count of query words found in content
2. **Phrase bonus**: +3 if the exact multi-word query appears
3. **Title bonus**: +2 for each query word found in the section title
4. Sections with score 0 are excluded

Results are sorted by `relevance_score` descending.

## Integration with LLM Response

The `context_for_llm` output is designed to be injected directly into the system prompt under `## Knowledge Base Context`. The LLM is instructed to ONLY answer using this context and never make up information.

If no results are found, the LLM should tell the customer it doesn't have that information and suggest contacting support.

## Key Files

- `src/agent/knowledge_base.py` — `KnowledgeBase` class with `search()` and `format_results_for_llm()`
- `context/product-docs.md` — Source documentation (split by `## ` headers)
- `src/agent/mcp_server.py` — `search_knowledge_base` MCP tool (tool 1)
