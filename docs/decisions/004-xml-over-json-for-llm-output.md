# 004: XML output from LLM, JSON for everything else

## Context
LLMs are unreliable at producing valid JSON — unescaped quotes, trailing commas, etc.
XML is more forgiving to generate and easier to regex-fallback when malformed.

## Decision
Qwen outputs XML (`<analysis>...</analysis>`). Python parses it with `xml.etree.ElementTree`,
converts to a dict, saves as JSON. The LLM speaks XML; everything downstream speaks JSON.

## Consequence
Need a shared `parse_xml.py` module with regex fallback. Extra parsing step, but avoids
the fragility of asking an LLM to produce syntactically perfect JSON.
