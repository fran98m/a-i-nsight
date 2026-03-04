# Prompts

Raw text files loaded as system prompts via `Path("prompts/<name>.xml").read_text()`.

The `.xml` extension is for syntax highlighting — these are **not** parsed as XML by Python.
They contain literal `<analysis>`, `<step>`, etc. tags that the LLM sees as-is.

To iterate on a prompt: edit the file, re-run the spike, inspect output. No code changes needed.
