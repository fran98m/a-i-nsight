"""Spike: Parse OpenAI ChatGPT conversation exports into normalized conversation dicts.

Reads data/openai/conversations-000.json through conversations-005.json.
Skips shared_conversations.json (metadata-only, all 6 reference convos already in main files).

Each conversation has a tree structure (mapping). We walk from current_node
back to root via parent pointers to extract the active conversation path,
keeping only user and assistant messages with text content.

Usage:
    python spike_openai_parser.py
"""

import json
from datetime import datetime, timezone
from pathlib import Path

# --- Config ---
INPUT_DIR = Path("data/openai")
INPUT_PATTERN = "conversations-*.json"
OUTPUT_FILE = "parsed_openai.json"
SKIPPED_FILE = "skipped_openai.json"
MAX_CHARS = 100_000


def iso_from_epoch(ts) -> str:
    """Convert epoch timestamp to ISO 8601 string."""
    if not ts:
        return ""
    try:
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    except (ValueError, TypeError, OSError):
        return ""


def extract_conversation_text(mapping: dict, current_node: str) -> tuple[str, int]:
    """Walk from current_node to root, collect user/assistant messages.

    Returns (conversation_text, message_count).
    """
    path = []
    node_id = current_node

    while node_id:
        node = mapping.get(node_id)
        if not node:
            break

        msg = node.get("message")
        if msg:
            role = msg.get("author", {}).get("role", "")
            if role in ("user", "assistant"):
                parts = msg.get("content", {}).get("parts", [])
                # Only keep string parts (skip image dicts, etc.)
                text = "".join(p for p in parts if isinstance(p, str)).strip()
                if text:
                    label = "Human" if role == "user" else "Assistant"
                    path.append(f"{label}: {text}")

        node_id = node.get("parent")

    path.reverse()
    return "\n".join(path), len(path)


def main():
    # Load all conversation files
    input_files = sorted(INPUT_DIR.glob(INPUT_PATTERN))
    if not input_files:
        print(f"ERROR: No files matching {INPUT_DIR / INPUT_PATTERN}")
        return

    all_raw = []
    for f in input_files:
        convos = json.loads(f.read_text())
        all_raw.extend(convos)
        print(f"Loaded {len(convos)} conversations from {f.name}")

    print(f"Total raw conversations: {len(all_raw)}")

    parsed = []
    skipped = []

    for conv in all_raw:
        cid = conv.get("id", conv.get("conversation_id", ""))
        title = conv.get("title", "") or ""
        create_time = conv.get("create_time")
        date = iso_from_epoch(create_time)
        mapping = conv.get("mapping", {})
        current_node = conv.get("current_node", "")

        if not mapping or not current_node:
            skipped.append({
                "id": cid, "name": title,
                "reason": "no_messages", "char_count": 0,
            })
            continue

        conversation_text, message_count = extract_conversation_text(mapping, current_node)

        if message_count == 0:
            skipped.append({
                "id": cid, "name": title,
                "reason": "no_messages", "char_count": 0,
            })
            continue

        char_count = len(conversation_text)
        if char_count > MAX_CHARS:
            skipped.append({
                "id": cid, "name": title,
                "reason": "too_long", "char_count": char_count,
            })
            continue

        parsed.append({
            "id": cid,
            "name": title,
            "date": date,
            "message_count": message_count,
            "approx_tokens": char_count // 4,
            "conversation_text": conversation_text,
        })

    # Write output
    Path(OUTPUT_FILE).write_text(json.dumps(parsed, indent=2, ensure_ascii=False))
    Path(SKIPPED_FILE).write_text(json.dumps(skipped, indent=2, ensure_ascii=False))

    # Summary
    token_counts = [c["approx_tokens"] for c in parsed]
    print(f"\nParsed: {len(parsed)} conversations")
    print(f"Skipped: {len(skipped)} conversations")
    if token_counts:
        print(f"Tokens — min: {min(token_counts)}, max: {max(token_counts)}, avg: {sum(token_counts) // len(token_counts)}")

    # Breakdown of skip reasons
    reasons = {}
    for s in skipped:
        reasons[s["reason"]] = reasons.get(s["reason"], 0) + 1
    for reason, count in reasons.items():
        print(f"  Skipped [{reason}]: {count}")


if __name__ == "__main__":
    main()
