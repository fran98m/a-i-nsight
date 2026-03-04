# 003: Use temperature 0.1 for Qwen summarization

## Context
We want deterministic, factual summaries — not creative output. Temperature 0 can cause
repetition loops in some models; 0.1 provides near-deterministic output with minimal drift.

## Decision
Set `temperature=0.1` for all Qwen API calls.

## Consequence
Output is highly reproducible. Re-running the same conversation will produce nearly identical
summaries. Can be tuned later if summaries feel too rigid.
