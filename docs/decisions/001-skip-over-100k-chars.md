# 001: Skip conversations over 100k characters

## Context
Qwen 3.5 27B runs with 32768 token context window. At ~4 chars/token, 100k chars ≈ 25k tokens.
Adding the system prompt (~500 tokens) and output buffer (~1000 tokens) leaves no headroom.

## Decision
Skip any conversation where `len(conversation_text) > 100_000`. Log to `skipped_*.json` with
id, name, reason (`"too_long"`), and char_count.

## Consequence
~4-6% of conversations will be skipped. These are typically very long debugging sessions.
A future Layer 2 could chunk these with rolling context.
