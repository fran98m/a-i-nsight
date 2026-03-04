"""Spike: Parse Claude conversations.json into normalized conversation dicts."""

import json
from pathlib import Path

# --- Config ---
INPUT_FILE = "data/conversations.json"
OUTPUT_FILE = "parsed_claude.json"
SKIPPED_FILE = "skipped_claude.json"
MAX_CHARS = 100_000


def main():
    raw = json.loads(Path(INPUT_FILE).read_text())
    parsed = []
    skipped = []

    for conv in raw:
        cid = conv["uuid"]
        name = conv.get("name", "Untitled")
        date = conv.get("created_at", "")
        messages = conv.get("chat_messages", [])

        if not messages:
            skipped.append({"id": cid, "name": name, "reason": "no_messages", "char_count": 0})
            continue

        # Build conversation text
        parts = []
        for msg in messages:
            sender = "Human" if msg["sender"] == "human" else "Assistant"
            text = msg.get("text") or ""
            parts.append(f"{sender}: {text}")
        conversation_text = "\n".join(parts)

        char_count = len(conversation_text)
        if char_count > MAX_CHARS:
            skipped.append({"id": cid, "name": name, "reason": "too_long", "char_count": char_count})
            continue

        parsed.append({
            "id": cid,
            "name": name,
            "date": date,
            "message_count": len(messages),
            "approx_tokens": char_count // 4,
            "conversation_text": conversation_text,
        })

    Path(OUTPUT_FILE).write_text(json.dumps(parsed, indent=2, ensure_ascii=False))
    Path(SKIPPED_FILE).write_text(json.dumps(skipped, indent=2, ensure_ascii=False))

    # Summary
    token_counts = [c["approx_tokens"] for c in parsed]
    print(f"Parsed: {len(parsed)} conversations")
    print(f"Skipped: {len(skipped)} conversations")
    if token_counts:
        print(f"Tokens — min: {min(token_counts)}, max: {max(token_counts)}, avg: {sum(token_counts)//len(token_counts)}")
    for s in skipped:
        print(f"  SKIP [{s['reason']}] {s['name']} ({s['char_count']} chars)")


if __name__ == "__main__":
    main()
