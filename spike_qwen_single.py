"""Spike: Send a single conversation to Qwen via llama.cpp and parse the XML response.

Usage:
    python spike_qwen_single.py <parsed_file> [index]
    python spike_qwen_single.py parsed_claude.json 0
    python spike_qwen_single.py parsed_gemini_work.json 5

Requires llama-server running on port 8080.
"""

import json
import sys
from pathlib import Path

from openai import OpenAI

from parse_xml import parse_analysis_xml

# --- Config ---
API_BASE = "http://localhost:8080/v1"
MODEL = "qwen3.5-27b"
TEMPERATURE = 0.1
MAX_TOKENS = 1000
PROMPT_FILE = "prompts/qwen_analyst.xml"
OUTPUT_FILE = "single_test_output.json"
FAILED_FILE = "failed_xml_output.txt"


def main():
    if len(sys.argv) < 2:
        print(f"Usage: python {sys.argv[0]} <parsed_file> [index]")
        sys.exit(1)

    parsed_file = sys.argv[1]
    index = int(sys.argv[2]) if len(sys.argv) > 2 else 0

    # Load conversation
    conversations = json.loads(Path(parsed_file).read_text())
    if index >= len(conversations):
        print(f"Index {index} out of range (file has {len(conversations)} conversations)")
        sys.exit(1)

    conv = conversations[index]
    print(f"Conversation: {conv['name']}")
    print(f"Messages: {conv['message_count']}, Approx tokens: {conv['approx_tokens']}")

    # Load system prompt
    system_prompt = Path(PROMPT_FILE).read_text().strip()

    # Call Qwen
    client = OpenAI(base_url=API_BASE, api_key="not-needed")
    print("Sending to Qwen...")

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Analyze this conversation:\n\n{conv['conversation_text']}"},
        ],
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
    )

    raw_content = response.choices[0].message.content
    print(f"Response length: {len(raw_content)} chars")

    # Parse XML
    try:
        result = parse_analysis_xml(raw_content)
    except ValueError as e:
        print(f"PARSE FAILED: {e}")
        Path(FAILED_FILE).write_text(raw_content)
        print(f"Raw response saved to {FAILED_FILE}")
        sys.exit(1)

    # Merge metadata
    result["_source_id"] = conv["id"]
    result["_source_name"] = conv["name"]
    result["_source_date"] = conv["date"]
    result["_message_count"] = conv["message_count"]
    result["_approx_tokens"] = conv["approx_tokens"]

    # Save and print
    Path(OUTPUT_FILE).write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"\nSaved to {OUTPUT_FILE}")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
