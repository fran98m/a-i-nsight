"""Spike: Parse Gemini activity HTML into normalized conversation dicts.

Usage:
    python spike_gemini_parser.py <html_file> <source_label>
    python spike_gemini_parser.py data/MyActivity_Work.html work
    python spike_gemini_parser.py data/MyActivity_Personal.html personal
"""

import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

from bs4 import BeautifulSoup

# --- Config ---
MAX_CHARS = 100_000
GAP_MINUTES = 30

TIMESTAMP_RE = re.compile(
    r"([A-Z][a-z]{2} \d{1,2}, \d{4}, \d{1,2}:\d{2}:\d{2}\s*[AP]M)\s*GMT([+-]\d{2}:\d{2})"
)
TIMESTAMP_FMT = "%b %d, %Y, %I:%M:%S %p"


def parse_entry(cell):
    """Extract prompt, response, and timestamp from a single outer-cell div.
    Returns (prompt, response, timestamp_iso) or None if unparseable."""
    content = cell.find("div", class_="content-cell")
    if not content:
        return None

    text = content.get_text(separator=" ", strip=True)

    # Skip non-prompted entries (e.g. "Created Gemini Canvas...")
    if not text.startswith("Prompted"):
        return None

    text = text[len("Prompted"):].strip()

    match = TIMESTAMP_RE.search(text)
    if not match:
        return None

    prompt = text[: match.start()].strip()
    response = text[match.end():].strip()

    # Parse timestamp
    ts_str = match.group(1)
    try:
        dt = datetime.strptime(ts_str, TIMESTAMP_FMT)
    except ValueError:
        return None

    return prompt, response, dt.isoformat()


def group_conversations(entries, gap_minutes):
    """Group sorted entries into conversations based on time gap."""
    if not entries:
        return []

    conversations = []
    current = [entries[0]]

    for entry in entries[1:]:
        prev_dt = datetime.fromisoformat(current[-1][2])
        curr_dt = datetime.fromisoformat(entry[2])
        if abs(curr_dt - prev_dt) < timedelta(minutes=gap_minutes):
            current.append(entry)
        else:
            conversations.append(current)
            current = [entry]

    conversations.append(current)
    return conversations


def main():
    if len(sys.argv) != 3:
        print(f"Usage: python {sys.argv[0]} <html_file> <source_label>")
        sys.exit(1)

    html_file = sys.argv[1]
    label = sys.argv[2]
    output_file = f"parsed_gemini_{label}.json"
    skipped_file = f"skipped_gemini_{label}.json"

    print(f"Reading {html_file}...")
    html = Path(html_file).read_text()
    soup = BeautifulSoup(html, "lxml")
    cells = soup.find_all("div", class_="outer-cell")
    print(f"Found {len(cells)} outer-cell divs")

    # Parse individual entries
    entries = []
    skipped_entries = 0
    for cell in cells:
        result = parse_entry(cell)
        if result:
            entries.append(result)
        else:
            skipped_entries += 1

    print(f"Parsed {len(entries)} entries, skipped {skipped_entries} (non-prompted / malformed)")

    # Sort chronologically
    entries.sort(key=lambda e: e[2])

    # Group into conversations
    convos = group_conversations(entries, GAP_MINUTES)
    print(f"Grouped into {len(convos)} conversations")

    # Build output
    parsed = []
    skipped = []

    for idx, turns in enumerate(convos):
        parts = []
        for prompt, response, _ in turns:
            parts.append(f"Human: {prompt}")
            if response:
                parts.append(f"Assistant: {response}")
        conversation_text = "\n".join(parts)

        date = turns[0][2]
        name = f"gemini_{label}_{date[:10]}_{idx}"
        char_count = len(conversation_text)

        if char_count > MAX_CHARS:
            skipped.append({
                "id": idx,
                "name": name,
                "reason": "too_long",
                "char_count": char_count,
            })
            continue

        parsed.append({
            "id": idx,
            "name": name,
            "date": date,
            "message_count": len(turns),
            "approx_tokens": char_count // 4,
            "conversation_text": conversation_text,
        })

    Path(output_file).write_text(json.dumps(parsed, indent=2, ensure_ascii=False))
    Path(skipped_file).write_text(json.dumps(skipped, indent=2, ensure_ascii=False))

    # Summary
    token_counts = [c["approx_tokens"] for c in parsed]
    print(f"\nParsed: {len(parsed)} conversations → {output_file}")
    print(f"Skipped: {len(skipped)} conversations → {skipped_file}")
    if token_counts:
        print(f"Tokens — min: {min(token_counts)}, max: {max(token_counts)}, avg: {sum(token_counts)//len(token_counts)}")
    for s in skipped:
        print(f"  SKIP [{s['reason']}] {s['name']} ({s['char_count']} chars)")


if __name__ == "__main__":
    main()
