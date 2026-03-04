"""Pipeline: Process all parsed conversations through Qwen and save structured JSON.

Usage:
    python process_all.py              # skip existing output files (resume)
    python process_all.py --force      # reprocess everything

Requires llama-server running on port 8080.
"""

import json
import re
import sys
import time
from pathlib import Path

from openai import OpenAI

from parse_xml import parse_analysis_xml

# --- Config ---
API_BASE = "http://localhost:8080/v1"
MODEL = "qwen3.5-27b"
TEMPERATURE = 0.1
MAX_TOKENS = 2500
PROMPT_FILE = "prompts/qwen_analyst.xml"
DELAY_SECONDS = 0  # configurable delay between API calls

# Input files: (file_path, source_label)
INPUTS = [
    ("parsed_claude.json", "claude"),
    ("parsed_gemini_work.json", "gemini_work"),
    ("parsed_gemini_personal.json", "gemini_personal"),
    ("parsed_openai.json", "openai"),
]

OUTPUT_DIR = Path("output")
FAILURES_FILE = OUTPUT_DIR / "failures.json"
INDEX_FILE = OUTPUT_DIR / "index.md"


def slugify(name: str, max_len: int = 60) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:max_len]


def output_path(source: str, date: str, name: str, conv_id: str = "") -> Path:
    date_prefix = date[:10] if date else "unknown"
    slug = slugify(name)
    if not slug:
        slug = conv_id[:8]
    base = OUTPUT_DIR / source / f"{date_prefix}_{slug}.json"
    # Deduplicate: append _2, _3, etc. if file already exists with a different conv_id
    if base.exists():
        existing = json.loads(base.read_text())
        if existing.get("_source_id") != conv_id:
            counter = 2
            while True:
                candidate = OUTPUT_DIR / source / f"{date_prefix}_{slug}_{counter}.json"
                if not candidate.exists():
                    return candidate
                existing_c = json.loads(candidate.read_text())
                if existing_c.get("_source_id") == conv_id:
                    return candidate
                counter += 1
    return base


def load_conversations() -> list[dict]:
    """Load all parsed conversation files and tag with source."""
    all_convos = []
    for file_path, source in INPUTS:
        p = Path(file_path)
        if not p.exists():
            print(f"WARNING: {file_path} not found, skipping")
            continue
        convos = json.loads(p.read_text())
        for conv in convos:
            conv["_source"] = source
        all_convos.extend(convos)
        print(f"Loaded {len(convos)} conversations from {file_path}")
    return all_convos


def main():
    force = "--force" in sys.argv

    # Setup
    system_prompt = Path(PROMPT_FILE).read_text().strip()
    client = OpenAI(base_url=API_BASE, api_key="not-needed")

    # Create output dirs
    for _, source in INPUTS:
        (OUTPUT_DIR / source).mkdir(parents=True, exist_ok=True)

    # Load all conversations
    conversations = load_conversations()
    total = len(conversations)
    print(f"\nTotal conversations to process: {total}")

    # On resume: keep only failures for conversations that still have no output file
    # (i.e. permanent failures like context overflow). Transient failures (connection
    # errors) get cleared so they can be retried.
    old_failures = []
    if FAILURES_FILE.exists() and not force:
        old_failures = json.loads(FAILURES_FILE.read_text())

    # Build set of permanently failed IDs (context overflow — no point retrying)
    permanent_fail_ids = set()
    permanent_failures = []
    for f in old_failures:
        if "exceeds the available context" in f.get("error", ""):
            permanent_fail_ids.add((f["source"], f["id"]))
            permanent_failures.append(f)

    failures = list(permanent_failures)

    # Initialize index file
    if force or not INDEX_FILE.exists():
        INDEX_FILE.write_text("# Conversation Index\n\n| Date | Name | Source | Domain | Complexity |\n|------|------|--------|--------|------------|\n")

    processed = 0
    skipped_existing = 0
    skipped_permanent = 0
    failed = 0

    for i, conv in enumerate(conversations, 1):
        source = conv["_source"]
        name = conv.get("name", "untitled")
        date = conv.get("date", "")
        conv_id = conv.get("id", "")
        out_path = output_path(source, date, name, conv_id)

        # Resume: skip existing successful output
        if out_path.exists() and not force:
            skipped_existing += 1
            continue

        # Skip permanently failed (context overflow)
        if (source, conv["id"]) in permanent_fail_ids and not force:
            skipped_permanent += 1
            continue

        print(f"Processing {i}/{total}: {name}")

        try:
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
            result = parse_analysis_xml(raw_content)

            # Merge metadata
            result["_source"] = source
            result["_source_id"] = conv["id"]
            result["_source_name"] = name
            result["_source_date"] = date
            result["_message_count"] = conv["message_count"]
            result["_approx_tokens"] = conv["approx_tokens"]

            # Save
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False))

            # Append to index
            with open(INDEX_FILE, "a") as f:
                domain = result.get("domain", "?")
                complexity = result.get("complexity", "?")
                f.write(f"| {date[:10]} | {name} | {source} | {domain} | {complexity} |\n")

            processed += 1

        except Exception as e:
            
            failed += 1
            try:
                raw = raw_content
            except NameError:
                raw = ""

            failures.append({
                "id": conv["id"],
                "name": name,
                "source": source,
                "error": str(e),
                "raw_response": raw if isinstance(raw, str) else "",
            })
            print(f"  FAILED: {e}")

        # Rate limiting
        if DELAY_SECONDS > 0:
            time.sleep(DELAY_SECONDS)

    # Save failures
    FAILURES_FILE.write_text(json.dumps(failures, indent=2, ensure_ascii=False))

    # Summary
    print(f"\n{'='*50}")
    print(f"Processed: {processed}")
    print(f"Skipped (existing): {skipped_existing}")
    print(f"Skipped (permanent fail): {skipped_permanent}")
    print(f"Failed: {failed}")
    print(f"Total failures logged: {len(failures)} ({len(permanent_failures)} permanent)")
    print(f"Output: {OUTPUT_DIR}/")


if __name__ == "__main__":
    main()
