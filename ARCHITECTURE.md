# Architecture

Parse exported AI chat history (Claude JSON + Gemini HTML + OpenAI/ChatGPT JSON), summarize each via local Qwen 3.5 27B through llama.cpp, save structured JSON. Layer 1 — no embeddings, no chunking, no rolling context.

## File Map

| Script | Reads | Writes | Dependencies |
|--------|-------|--------|-------------|
| `spike_claude_parser.py` | `data/conversations.json` | `parsed_claude.json`, `skipped_claude.json` | stdlib |
| `spike_gemini_parser.py` | CLI: `<html_file> <label>` | `parsed_gemini_{label}.json`, `skipped_gemini_{label}.json` | beautifulsoup4, lxml |
| `spike_openai_parser.py` | `data/openai/conversations-*.json` | `parsed_openai.json`, `skipped_openai.json` | stdlib |
| `parse_xml.py` | — (imported) | — | stdlib |
| `spike_qwen_single.py` | `parsed_*.json`, `prompts/qwen_analyst.xml` | `single_test_output.json` | openai, parse_xml |
| `process_all.py` | `parsed_*.json`, `prompts/qwen_analyst.xml` | `output/{source}/*.json`, `output/index.md`, `output/failures.json` | openai, parse_xml |
| `analyze.py` | `output/{source}/*.json` | 11 JSON/MD files + `output/dashboard.html` (see Analysis Outputs) | stdlib |

## Data Flow

```
data/conversations.json ──► spike_claude_parser.py ──► parsed_claude.json ─┐
                                                                           │
data/MyActivity_Work.html ─► spike_gemini_parser.py ─► parsed_gemini_work.json ─┤
                                                                                 ├──► process_all.py ──► output/{source}/*.json
data/MyActivity_Personal.html ► spike_gemini_parser.py ► parsed_gemini_personal.json ┤         │
                                                                                     │
data/openai/conversations-*.json ► spike_openai_parser.py ► parsed_openai.json ──────┘         │
                                                                                               ▼
prompts/qwen_analyst.xml ──────────────────────────────────────────────────► Qwen 3.5 27B   analyze.py
                                                                            (llama.cpp)        │
                                                                                               ▼
                                                                                     output/repeated_topics.json
                                                                                     output/timeline.md
                                                                                     output/unresolved.md
                                                                                     ... (11 analysis files)
                                                                                     output/dashboard.html
```

## Current Status

- [x] Project scaffolded (copilot instructions, architecture, decision docs, prompts)
- [x] Spike 1: Claude parser — 145 parsed, 17 skipped (7 empty, 10 too long)
- [x] Spike 2: Gemini parser — Work: 474 parsed/32 skipped, Personal: 656 parsed/72 skipped
- [x] Spike 3a: parse_xml.py — shared XML→dict parser with regex fallback
- [x] Spike 3b: spike_qwen_single.py — tested, produces valid JSON
- [x] Spike 4: OpenAI/ChatGPT parser — 522 parsed, 27 skipped (all too long). Tree-walk from current_node.
- [x] Pipeline: process_all.py — all 1,797 convos processed (100%), collision-safe filenames
- [x] Analysis: analyze.py — 11 outputs + HTML dashboard, fuzzy skills matching (Jaccard 0.35 threshold)

## Processing Results

| Source | Raw | Parsed | Skipped | Output | Failures | Status |
|--------|-----|--------|---------|--------|----------|--------|
| Claude | 162 | 145 | 17 | 145 | 0 | Complete |
| Gemini Work | 506 | 474 | 32 | 473 | 1 | Complete |
| Gemini Personal | 728 | 656 | 72 | 655 | 1 | Complete |
| OpenAI/ChatGPT | 549 | 522 | 27 | 522 | 0 | Complete |
| **Total** | **1,945** | **1,797** | **148** | **1,795** | **2** | **100%** |

### Skip Reasons
| Reason | Claude | Gemini Work | Gemini Personal | OpenAI | Total |
|--------|--------|-------------|-----------------|--------|-------|
| `no_messages` | 7 | 0 | 0 | 0 | 7 |
| `too_long` (>100k chars) | 10 | 32 | 72 | 27 | 141 |

### Failures (2, permanent — context overflow >32k tokens)
- `gemini_work_2026-01-20_449` — 35,868 tokens
- `gemini_personal_2025-02-12_285` — 37,499 tokens

### OpenAI Data Notes
- Source: `data/openai/conversations-000.json` through `conversations-005.json` (549 raw)
- `shared_conversations.json` contains 6 metadata-only entries (no message content), all referencing conversations already in the main files — skipped
- Conversation structure is a tree (mapping). Active path extracted by walking from `current_node` to root via parent pointers
- Only `user` and `assistant` roles with text content are extracted (system, tool messages skipped)

### Filename Collision Fix
- Original `output_path()` generated filenames as `{date}_{slugified_name}.json` — if multiple conversations shared the same date + name (e.g., unnamed Claude convos), later ones silently overwrote earlier ones
- Fix: when slug is empty, use first 8 chars of conversation ID; when collision detected, append `_2`, `_3`, etc.
- Affected 7 unnamed Claude conversations (previously colliding to `date_.json`); cleaned up 7 stale files
- See `docs/decisions/005-filename-collision-fix.md`

## Analysis Outputs (analyze.py)

| File | Description |
|------|-------------|
| `repeated_topics.json` | Tool/concept frequency counts with first/last seen dates (7,811 unique topics) |
| `timeline.md` | Monthly progression table + narrative |
| `unresolved.md` | Open questions grouped by domain |
| `skills_progression.json` | Skills learned → demonstrated tracking via fuzzy word-overlap matching (137/5,119 = 2% internalized) |
| `traversal_analysis.json` | Deviation/return patterns by source and month (ADHD pattern quantified) |
| `goal_completion.json` | Goal achieved rates by source/domain/complexity/month (82% overall) |
| `cross_platform_topics.json` | Topics spanning multiple sources (47 in all 4, 146 in 3+, 536 in 2+) |
| `complexity_trajectory.json` | Complexity distribution by month and domain |
| `session_patterns.json` | Day-of-week/hour-of-day activity + goal rate analysis |
| `domain_flow.json` | Same-day domain transition sequences (tangent structure) |
| `orphaned_skills.json` | Skills learned once and never revisited |
| `dashboard.html` | Single-page HTML dashboard with Chart.js visualizations combining all 11 analyses |
