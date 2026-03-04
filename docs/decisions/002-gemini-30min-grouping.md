# 002: Group Gemini entries by 30-minute gap

## Context
Gemini exports are flat HTML — one div per prompt-response pair, no conversation boundaries.
We need to reconstruct conversations from individual entries.

## Decision
Sort entries chronologically, then group consecutive entries with < 30 minute gap into one
conversation. This produces ~370 conversations from ~3086 work entries and ~743 from ~6838
personal entries.

## Consequence
Conversations that had a natural 30+ minute pause will be split into two. Rapid-fire
unrelated prompts within 30 min will be merged. Both cases are rare enough to accept.
