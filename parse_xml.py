"""Shared XML parser for Qwen analysis output.

Parses the <analysis>...</analysis> XML returned by Qwen into a flat Python dict.
Falls back to regex extraction if XML is malformed.
"""

import re
import xml.etree.ElementTree as ET

# Single-value tags
SCALAR_TAGS = [
    "primary_goal",
    "goal_achieved",
    "summary",
    "code_artifacts",
    "domain",
    "complexity",
]

# Tags that contain <item> children
LIST_TAGS = [
    "tools_and_concepts",
    "skills_demonstrated",
    "skills_learned",
    "unresolved",
]

BOOL_TAGS = {"goal_achieved", "code_artifacts"}


def _strip_markdown_fences(text: str) -> str:
    """Remove ```xml ... ``` or ``` ... ``` wrapping if present."""
    text = text.strip()
    if text.startswith("```"):
        # Remove opening fence (possibly with language tag)
        text = re.sub(r"^```\w*\n?", "", text)
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()


def _to_bool(value: str) -> bool:
    return value.strip().lower() == "true"


def _parse_with_etree(xml_string: str) -> dict | None:
    """Try parsing with ElementTree. Returns dict or None on failure."""
    try:
        root = ET.fromstring(xml_string)
    except ET.ParseError:
        return None

    result = {}

    # Scalar tags
    for tag in SCALAR_TAGS:
        el = root.find(tag)
        result[tag] = (el.text or "").strip() if el is not None else ""

    # List tags (each has <item> children)
    for tag in LIST_TAGS:
        parent = root.find(tag)
        if parent is not None:
            result[tag] = [item.text.strip() for item in parent.findall("item") if item.text]
        else:
            result[tag] = []

    # Traversal path (has <step> children)
    tp = root.find("traversal_path")
    if tp is not None:
        result["traversal_path"] = [step.text.strip() for step in tp.findall("step") if step.text]
    else:
        result["traversal_path"] = []

    # Cast booleans
    for tag in BOOL_TAGS:
        result[tag] = _to_bool(result[tag]) if isinstance(result[tag], str) else result[tag]

    return result


def _parse_with_regex(xml_string: str) -> dict | None:
    """Regex fallback: extract tag contents when XML is malformed."""
    result = {}

    for tag in SCALAR_TAGS:
        m = re.search(rf"<{tag}>(.*?)</{tag}>", xml_string, re.DOTALL)
        result[tag] = m.group(1).strip() if m else ""

    for tag in LIST_TAGS:
        m = re.search(rf"<{tag}>(.*?)</{tag}>", xml_string, re.DOTALL)
        if m:
            items = re.findall(r"<item>(.*?)</item>", m.group(1), re.DOTALL)
            result[tag] = [i.strip() for i in items if i.strip()]
        else:
            result[tag] = []

    m = re.search(r"<traversal_path>(.*?)</traversal_path>", xml_string, re.DOTALL)
    if m:
        steps = re.findall(r"<step>(.*?)</step>", m.group(1), re.DOTALL)
        result["traversal_path"] = [s.strip() for s in steps if s.strip()]
    else:
        result["traversal_path"] = []

    for tag in BOOL_TAGS:
        result[tag] = _to_bool(result[tag]) if isinstance(result[tag], str) else result[tag]

    # Check we got at least a summary — otherwise this is garbage
    if not result.get("summary") and not result.get("primary_goal"):
        return None

    return result


def parse_analysis_xml(raw_response: str) -> dict:
    """Parse Qwen's XML analysis response into a flat dict.

    Tries ElementTree first, falls back to regex.
    Raises ValueError if both methods fail.
    """
    cleaned = _strip_markdown_fences(raw_response)

    # Try ElementTree
    result = _parse_with_etree(cleaned)
    if result is not None:
        return result

    # Try regex fallback
    result = _parse_with_regex(cleaned)
    if result is not None:
        return result

    raise ValueError("Failed to parse XML response with both ElementTree and regex fallback")
