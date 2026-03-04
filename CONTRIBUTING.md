# Contributing

Contributions are welcome! Please follow these guidelines.

## Development Setup

```bash
# Clone the repository
git clone https://github.com/your-username/chat-distillation-pipeline.git
cd chat-distillation-pipeline

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows

# Install dependencies with UV (recommended)
uv pip install -e .

# Or with pip
pip install -e .
```

## Running Tests

```bash
# Test parsing (single file from each source)
python spike_claude_parser.py > /tmp/test_claude.json
python spike_gemini_parser.py data/MyActivity.html test > /tmp/test_gemini.json
python spike_openai_parser.py > /tmp/test_openai.json

# Verify JSON is valid
python -c "import json; json.load(open('/tmp/test_claude.json'))"
```

## Code Style

- **Python 3.10+** compatibility
- No external frameworks (no async/await, no multiprocessing in v1)
- Type hints encouraged but not required
- Docstrings for all functions
- Variable names clear and descriptive

Example:
```python
def safe_list(val) -> list:
    """Ensure a value is a list, returning empty list if falsy."""
    if isinstance(val, list):
        return val
    return []

def analyze_something(data: dict) -> dict:
    """Analyze something and return insights."""
    result = {}
    # ... implementation
    return result
```

## Adding a New Source

1. **Create parser**: `spike_{source}_parser.py`
   - Implement `read_raw_file(path) → list[dict]`
   - Output format: `{"id", "name", "messages": [{"role", "text"}], "date"}`

2. **Add to pipeline**: Edit `process_all.py` INPUTS list

3. **Test**:
   ```bash
   python spike_{source}_parser.py > parsed_{source}.json
   python spike_qwen_single.py parsed_{source}.json
   ```

4. **Update docs**: 
   - Add to DATA_EXPORT_GUIDE.md
   - Update ARCHITECTURE.md file map

## Customizing Summarization

Edit `prompts/qwen_analyst.xml` to change:
- Analysis focus
- Output schema fields
- Temperature / inference settings

Then re-run pipeline (idempotent).

## Performance Tips

- **Batch processing**: Qwen inference is the bottleneck (~30 sec/conversation)
  - Use `process_all.py` which streams results, not `spike_qwen_single.py`
- **Reduce verbosity**: Lower `max_tokens` in prompts for faster inference
- **GPU memory**: Monitor VRAM during `process_all.py`; reduce context if needed
- **Profiling**: Add `time.time()` markers around LLM calls

## Submitting Changes

1. Fork and create a feature branch: `git checkout -b feature/my-feature`
2. Make changes, test locally
3. Commit with clear messages: `git commit -m "Add feature: X"`
4. Push: `git push origin feature/my-feature`
5. Open a Pull Request describing the change

## Reporting Issues

Include:
- Python version (`python --version`)
- Error message and traceback
- Reproducible steps
- Your platform (Linux/Mac/Windows)
- Hardware (GPU model, VRAM, etc.)

## Guidelines

- Keep changes focused (one feature per PR)
- Document significant changes in commit messages
- No breaking changes without discussion
- Tests preferred (but not required for v1)

## License

By contributing, you agree your changes are licensed under MIT.
