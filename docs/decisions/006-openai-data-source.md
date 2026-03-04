# 006 — OpenAI/ChatGPT Data Source

**Date:** 2026-03-04
**Status:** Implemented

## Context

Added OpenAI/ChatGPT as the 4th data source. Export contains 6 JSON files (`conversations-000.json` through `conversations-005.json`) with 549 total conversations, plus a `shared_conversations.json`.

## Decisions

### Tree-walk parsing
OpenAI conversations use a tree structure (`mapping`), not a flat list. Each node has `id`, `parent`, `children`, and optionally `message`. The active path is extracted by walking from `current_node` to root via parent pointers, then reversing.

### Roles extracted
Only `user` and `assistant` roles are kept. `system` (empty prompts) and `tool` (code execution, browsing) messages are skipped — consistent with the "don't process code blocks" rule.

### Non-string parts skipped
Message parts can be dicts (images, tool calls). Only string parts are concatenated. Non-string parts are silently dropped.

### shared_conversations.json skipped
Contains 6 entries with only metadata (`conversation_id`, `title`, `is_anonymous`). No `mapping` or message content. All 6 `conversation_id` values reference conversations already present in the main files. Skipping avoids duplicates.

## Result

- 549 raw → 522 parsed, 27 skipped (all `too_long` >100k chars)
- All 522 processed through Qwen with 0 failures
- Parser: `spike_openai_parser.py`
- Output: `output/openai/*.json`
