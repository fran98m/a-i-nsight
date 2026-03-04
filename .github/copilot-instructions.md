# Chat Distillation Pipeline — Copilot Context

## What This Is
Parse exported AI chat history (Claude JSON + Gemini HTML + OpenAI/ChatGPT JSON), summarize each conversation
via local Qwen 3.5 27B (llama.cpp), save structured JSON. Layer 1: parse → summarize → save.

## Hardware & Inference
- RTX 3090 24GB, 32GB DDR5, i7 12-core, Ubuntu
- llama.cpp server (NOT Ollama): `./llama-server -m models/qwen3.5-27b-q4_k_m.gguf -c 32768 --port 8080`
- API: `http://localhost:8080/v1/chat/completions` (OpenAI-compatible)
- Model name for API calls: `"qwen3.5-27b"`
- Package manager: UV

## Data Sources
| Source | File | Format | Parsing |
|--------|------|--------|---------|
| claude | `data/conversations.json` | JSON array, 162 convos | Loop `chat_messages[]`, concat `"Human: {text}\nAssistant: {text}\n"` |
| gemini_work | `data/MyActivity_Work.html` | Flat HTML → 506 convos | BS4 `div.outer-cell`, split on "Prompted" + timestamp regex, group <30min gap |
| gemini_personal | `data/MyActivity_Personal.html` | Flat HTML → 728 convos | Same as gemini_work |
| openai | `data/openai/conversations-*.json` | JSON array (6 files, 549 convos) | Tree walk from `current_node` via parent pointers, concat user/assistant text parts |

## Filters
- Skip conversations with 0 messages
- Skip conversations > 100,000 chars (~25k tokens)
- Log skipped to `skipped_*.json` with id, name, reason, char_count

## LLM Prompt
- System prompt lives in `prompts/qwen_analyst.xml` — raw text file loaded via `Path.read_text()`
- Contains literal `<analysis>`, `<step>` etc. XML tags (NOT escaped)
- temperature=0.1, max_tokens=2500

## Output Schema (Qwen XML → Python dict → JSON)
Tags: `primary_goal`, `goal_achieved` (bool), `traversal_path/step` (list), `summary`,
`tools_and_concepts/item` (list), `skills_demonstrated/item` (list),
`skills_learned/item` (list), `unresolved/item` (list), `code_artifacts` (bool),
`domain`, `complexity`

## File Map
| Script | Reads | Writes | Deps |
|--------|-------|--------|------|
| `spike_claude_parser.py` | `data/conversations.json` | `parsed_claude.json`, `skipped_claude.json` | stdlib |
| `spike_gemini_parser.py` | `data/MyActivity_*.html` (CLI arg) | `parsed_gemini_{label}.json`, `skipped_gemini_{label}.json` | bs4 |
| `spike_openai_parser.py` | `data/openai/conversations-*.json` | `parsed_openai.json`, `skipped_openai.json` | stdlib |
| `parse_xml.py` | — | — | stdlib |
| `spike_qwen_single.py` | any `parsed_*.json` + `prompts/qwen_analyst.xml` | `single_test_output.json` | openai, parse_xml |
| `process_all.py` | `parsed_*.json` + `prompts/qwen_analyst.xml` | `output/{source}/*.json`, `output/index.md`, `output/failures.json` | openai, parse_xml |
| `analyze.py` | `output/**/*.json` (1,795 files) | 11 analysis outputs + `dashboard.html` | stdlib |

## Rules
- No async/threading/multiprocessing in v1
- No LangChain/CrewAI/orchestration frameworks
- No Ollama — llama.cpp only
- stdlib + openai + beautifulsoup4 + lxml only
- Every script runnable standalone: `python {script}.py`
- File paths as constants at top of each script
- Print progress: `"Processing {n}/{total}: {name}"`
- Spike-first: prove concepts before abstracting
- Don't process code blocks — just flag `code_artifacts: true/false`

## Workflow
- Spikes first (parse Claude, parse Gemini, parse OpenAI, test Qwen), then pipeline, then analysis
- After each spike: review output, adjust plan, then next spike
- ARCHITECTURE.md is the single ledger — update after every major feature
- Decision records in `docs/decisions/` — one short .md per decision
- Prompts in `prompts/*.xml` — raw text, loaded with read_text(), iterable without code changes

## Current Status
- ✅ All 4 sources parsed: 1,797/1,797 conversations (100%)
- ✅ Qwen 3.5 27B summarization complete: 1,795/1,795 processed
- ✅ Analysis complete: 11 outputs + dashboard generated
- Skip counts: 148 (141 too long >100k chars, 7 empty)
- Failures: 2 (context overflow >32k tokens — accepted)
- Output: `output/{claude,gemini_work,gemini_personal,openai}/*.json` + 12 analysis files
