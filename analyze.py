"""Cross-source analysis of all processed conversation summaries.

Reads output/{claude,gemini_work,gemini_personal,openai}/*.json and generates
11 analysis files plus a combined HTML dashboard.

Usage:
    python analyze.py

Outputs (all written to output/):
    repeated_topics.json        — tool/concept frequency with first/last seen
    timeline.md                 — monthly progression narrative
    unresolved.md               — open questions grouped by domain
    skills_progression.json     — skills_learned → skills_demonstrated tracking
    traversal_analysis.json     — deviation/return patterns (ADHD quantified)
    goal_completion.json        — goal_achieved rates by source/domain/complexity/month
    cross_platform_topics.json  — topics appearing across multiple sources
    complexity_trajectory.json  — complexity distribution by month and domain
    session_patterns.json       — day-of-week / hour-of-day analysis
    domain_flow.json            — same-day domain sequences
    orphaned_skills.json        — skills_learned appearing only once
    dashboard.html              — combined visual dashboard
"""

import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

# --- Config ---
OUTPUT_DIR = Path("output")
SOURCES = ["claude", "gemini_work", "gemini_personal", "openai"]


# ---------------------------------------------------------------------------
# Data Loading
# ---------------------------------------------------------------------------

def load_all_conversations() -> list[dict]:
    """Load all processed JSON files from output subdirectories."""
    conversations = []
    for source in SOURCES:
        source_dir = OUTPUT_DIR / source
        if not source_dir.exists():
            continue
        for f in sorted(source_dir.iterdir()):
            if f.suffix == ".json":
                try:
                    data = json.loads(f.read_text())
                    conversations.append(data)
                except (json.JSONDecodeError, OSError) as e:
                    print(f"  WARN: Could not read {f}: {e}")
    return conversations


def parse_date(date_str: str) -> datetime | None:
    """Parse ISO date string to datetime, handling multiple formats."""
    if not date_str:
        return None
    try:
        # Strip timezone info for uniform handling
        clean = date_str.replace("Z", "+00:00")
        # Handle both offset-aware and naive formats
        if "+" in clean[10:] or clean.endswith("+00:00"):
            clean = clean[:19]  # Just take YYYY-MM-DDTHH:MM:SS
        return datetime.fromisoformat(clean)
    except (ValueError, TypeError):
        return None


def month_key(dt: datetime | None) -> str:
    """Return YYYY-MM string from datetime."""
    return dt.strftime("%Y-%m") if dt else "unknown"


def safe_list(val) -> list:
    """Ensure a value is a list."""
    if isinstance(val, list):
        return val
    return []


# ---------------------------------------------------------------------------
# 1. Repeated Topics
# ---------------------------------------------------------------------------

def analyze_repeated_topics(convos: list[dict]) -> dict:
    """Frequency counts for tools_and_concepts with first/last seen dates."""
    topic_data: dict[str, dict] = {}

    for c in convos:
        date = c.get("_source_date", "")
        source = c.get("_source", "")
        for item in safe_list(c.get("tools_and_concepts")):
            item_lower = item.strip().lower()
            if not item_lower:
                continue
            if item_lower not in topic_data:
                topic_data[item_lower] = {
                    "topic": item.strip(),
                    "count": 0,
                    "first_seen": date,
                    "last_seen": date,
                    "sources": set(),
                }
            entry = topic_data[item_lower]
            entry["count"] += 1
            entry["sources"].add(source)
            if date and (not entry["first_seen"] or date < entry["first_seen"]):
                entry["first_seen"] = date
            if date and (not entry["last_seen"] or date > entry["last_seen"]):
                entry["last_seen"] = date

    # Convert sets to lists and sort by frequency
    result = []
    for key in sorted(topic_data, key=lambda k: topic_data[k]["count"], reverse=True):
        entry = topic_data[key]
        result.append({
            "topic": entry["topic"],
            "count": entry["count"],
            "first_seen": entry["first_seen"][:10],
            "last_seen": entry["last_seen"][:10],
            "sources": sorted(entry["sources"]),
        })

    return {"total_unique_topics": len(result), "topics": result}


# ---------------------------------------------------------------------------
# 2. Timeline
# ---------------------------------------------------------------------------

def analyze_timeline(convos: list[dict]) -> str:
    """Monthly progression as markdown."""
    monthly: dict[str, dict] = defaultdict(lambda: {
        "count": 0, "sources": Counter(), "domains": Counter(),
        "goals_achieved": 0, "complexity": Counter(),
    })

    for c in convos:
        dt = parse_date(c.get("_source_date", ""))
        mk = month_key(dt)
        m = monthly[mk]
        m["count"] += 1
        m["sources"][c.get("_source", "unknown")] += 1
        m["domains"][c.get("domain", "unknown")] += 1
        m["complexity"][c.get("complexity", "unknown")] += 1
        if c.get("goal_achieved"):
            m["goals_achieved"] += 1

    lines = ["# Timeline — Monthly Progression\n"]
    lines.append(f"Total conversations analyzed: {len(convos)}\n")
    lines.append("| Month | Count | Sources | Top Domain | Goal Rate | Top Complexity |")
    lines.append("|-------|-------|---------|------------|-----------|----------------|")

    for mk in sorted(monthly):
        m = monthly[mk]
        count = m["count"]
        sources = ", ".join(f"{s}:{n}" for s, n in m["sources"].most_common())
        top_domain = m["domains"].most_common(1)[0][0] if m["domains"] else "—"
        rate = f"{m['goals_achieved'] * 100 // count}%" if count else "—"
        top_cx = m["complexity"].most_common(1)[0][0] if m["complexity"] else "—"
        lines.append(f"| {mk} | {count} | {sources} | {top_domain} | {rate} | {top_cx} |")

    lines.append("")
    lines.append("## Monthly Narrative\n")
    for mk in sorted(monthly):
        m = monthly[mk]
        domains_str = ", ".join(f"{d} ({n})" for d, n in m["domains"].most_common(3))
        lines.append(f"### {mk}")
        lines.append(f"- **{m['count']}** conversations, **{m['goals_achieved']}** goals achieved ({m['goals_achieved']*100//m['count'] if m['count'] else 0}%)")
        lines.append(f"- Domains: {domains_str}")
        lines.append(f"- Sources: {', '.join(f'{s} ({n})' for s, n in m['sources'].most_common())}")
        lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 3. Unresolved
# ---------------------------------------------------------------------------

def analyze_unresolved(convos: list[dict]) -> str:
    """Open questions grouped by domain."""
    by_domain: dict[str, list] = defaultdict(list)

    for c in convos:
        domain = c.get("domain", "unknown")
        name = c.get("_source_name", "untitled")
        date = c.get("_source_date", "")[:10]
        source = c.get("_source", "")
        for item in safe_list(c.get("unresolved")):
            text = item.strip()
            if not text or text.lower() in ("none", "none.", "n/a", "none; the final code request was fulfilled."):
                continue
            by_domain[domain].append({
                "question": text, "conversation": name,
                "date": date, "source": source,
            })

    lines = ["# Unresolved Questions by Domain\n"]
    total = sum(len(v) for v in by_domain.values())
    lines.append(f"Total unresolved items: {total}\n")

    for domain in sorted(by_domain, key=lambda d: len(by_domain[d]), reverse=True):
        items = by_domain[domain]
        lines.append(f"## {domain} ({len(items)} items)\n")
        for it in sorted(items, key=lambda x: x["date"], reverse=True)[:50]:
            lines.append(f"- **[{it['date']}]** {it['question']}")
            lines.append(f"  - _from: {it['conversation']}_ ({it['source']})")
        if len(items) > 50:
            lines.append(f"\n_...and {len(items) - 50} more_\n")
        lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 4. Skills Progression
# ---------------------------------------------------------------------------

def _tokenize_skill(text: str) -> set[str]:
    """Extract meaningful words from a skill phrase for fuzzy matching."""
    STOP_WORDS = {
        "a", "an", "the", "and", "or", "of", "to", "in", "for", "on", "is",
        "by", "with", "from", "as", "at", "that", "this", "it", "its", "be",
        "are", "was", "were", "been", "being", "have", "has", "had", "do",
        "does", "did", "will", "would", "could", "should", "may", "might",
        "can", "not", "no", "but", "if", "how", "what", "when", "where",
        "which", "who", "whom", "than", "then", "so", "vs", "via", "using",
        "understanding", "ability", "knowledge", "specific", "between",
        "different", "various", "multiple", "none", "explicitly", "demonstrated",
        "user", "their", "they", "about", "into", "over", "such", "more",
    }
    words = set(re.findall(r"[a-z0-9]+", text.lower()))
    return words - STOP_WORDS


def _skill_similarity(tokens_a: set[str], tokens_b: set[str]) -> float:
    """Jaccard-like similarity between two skill token sets."""
    if not tokens_a or not tokens_b:
        return 0.0
    intersection = tokens_a & tokens_b
    union = tokens_a | tokens_b
    return len(intersection) / len(union) if union else 0.0


SKILL_MATCH_THRESHOLD = 0.35  # 35% word overlap = match


def analyze_skills_progression(convos: list[dict]) -> dict:
    """Track skills_learned → skills_demonstrated internalization via fuzzy matching."""
    # Sort by date
    dated = []
    for c in convos:
        dt = parse_date(c.get("_source_date", ""))
        if dt:
            dated.append((dt, c))
    dated.sort(key=lambda x: x[0])

    # Build timeline of skills_learned with their first appearance date
    learned_entries: list[dict] = []
    seen_tokens: set[frozenset] = set()

    for dt, c in dated:
        date_str = dt.isoformat()[:10]
        source = c.get("_source", "")
        for skill in safe_list(c.get("skills_learned")):
            tokens = _tokenize_skill(skill)
            if len(tokens) < 2:
                continue  # skip trivial entries like "None"
            frozen = frozenset(tokens)
            if frozen in seen_tokens:
                continue
            seen_tokens.add(frozen)
            learned_entries.append({
                "skill": skill.strip(),
                "tokens": tokens,
                "learned_date": date_str,
                "learned_source": source,
                "later_demonstrated": False,
                "demonstrated_date": None,
                "demonstrated_source": None,
                "demonstrated_as": None,
            })

    # Collect all skills_demonstrated with dates for matching
    demonstrated_list: list[tuple[str, set[str], str, str]] = []  # (original, tokens, date, source)
    for dt, c in dated:
        date_str = dt.isoformat()[:10]
        source = c.get("_source", "")
        for skill in safe_list(c.get("skills_demonstrated")):
            tokens = _tokenize_skill(skill)
            if len(tokens) < 2:
                continue
            demonstrated_list.append((skill.strip(), tokens, date_str, source))

    # Match: for each learned skill, check if any demonstrated skill
    # in a LATER conversation has sufficient word overlap
    for entry in learned_entries:
        if entry["later_demonstrated"]:
            continue
        for d_skill, d_tokens, d_date, d_source in demonstrated_list:
            if d_date <= entry["learned_date"]:
                continue
            sim = _skill_similarity(entry["tokens"], d_tokens)
            if sim >= SKILL_MATCH_THRESHOLD:
                entry["later_demonstrated"] = True
                entry["demonstrated_date"] = d_date
                entry["demonstrated_source"] = d_source
                entry["demonstrated_as"] = d_skill
                break

    internalized = [{k: v for k, v in e.items() if k != "tokens"} for e in learned_entries if e["later_demonstrated"]]
    not_retained = [{k: v for k, v in e.items() if k != "tokens"} for e in learned_entries if not e["later_demonstrated"]]

    return {
        "total_skills_learned": len(learned_entries),
        "internalized_count": len(internalized),
        "not_retained_count": len(not_retained),
        "internalization_rate": f"{len(internalized)*100//len(learned_entries)}%" if learned_entries else "0%",
        "match_threshold": SKILL_MATCH_THRESHOLD,
        "internalized": sorted(internalized, key=lambda x: x["learned_date"]),
        "not_retained": sorted(not_retained, key=lambda x: x["learned_date"]),
    }


# ---------------------------------------------------------------------------
# 5. Traversal Analysis
# ---------------------------------------------------------------------------

def analyze_traversals(convos: list[dict]) -> dict:
    """Parse traversal_paths for deviation/return patterns."""
    by_source: dict[str, dict] = defaultdict(lambda: {
        "total_steps": 0, "deviations": 0, "resolved_yes": 0,
        "resolved_no": 0, "returned": 0, "never_returned": 0,
    })
    by_month: dict[str, dict] = defaultdict(lambda: {
        "deviations": 0, "resolved_yes": 0, "resolved_no": 0,
        "returned": 0, "never_returned": 0,
    })

    total_convos_with_deviations = 0

    for c in convos:
        source = c.get("_source", "unknown")
        dt = parse_date(c.get("_source_date", ""))
        mk = month_key(dt)
        path = safe_list(c.get("traversal_path"))

        has_deviation = False
        for step in path:
            step_lower = step.lower().strip()
            by_source[source]["total_steps"] += 1

            if step_lower.startswith("deviated to"):
                by_source[source]["deviations"] += 1
                by_month[mk]["deviations"] += 1
                has_deviation = True
            elif step_lower.startswith("resolved deviation"):
                if "yes" in step_lower:
                    by_source[source]["resolved_yes"] += 1
                    by_month[mk]["resolved_yes"] += 1
                elif "no" in step_lower:
                    by_source[source]["resolved_no"] += 1
                    by_month[mk]["resolved_no"] += 1
            elif step_lower.startswith("returned to"):
                by_source[source]["returned"] += 1
                by_month[mk]["returned"] += 1
            elif step_lower.startswith("never returned"):
                by_source[source]["never_returned"] += 1
                by_month[mk]["never_returned"] += 1

        if has_deviation:
            total_convos_with_deviations += 1

    # Calculate return rates
    def return_rate(d: dict) -> str:
        total = d["returned"] + d["never_returned"]
        if total == 0:
            # Fall back to resolved yes/no
            total = d["resolved_yes"] + d["resolved_no"]
            if total == 0:
                return "N/A"
            return f"{d['resolved_yes']*100//total}%"
        return f"{d['returned']*100//total}%"

    return {
        "total_conversations_with_deviations": total_convos_with_deviations,
        "by_source": {
            s: {**d, "return_rate": return_rate(d)}
            for s, d in sorted(by_source.items())
        },
        "by_month": {
            mk: {**d, "return_rate": return_rate(d)}
            for mk, d in sorted(by_month.items())
        },
    }


# ---------------------------------------------------------------------------
# 6. Goal Completion
# ---------------------------------------------------------------------------

def analyze_goal_completion(convos: list[dict]) -> dict:
    """Goal_achieved rates by source, domain, complexity, month."""
    def rate_dict() -> dict:
        return {"achieved": 0, "not_achieved": 0}

    by_source: dict[str, dict] = defaultdict(rate_dict)
    by_domain: dict[str, dict] = defaultdict(rate_dict)
    by_complexity: dict[str, dict] = defaultdict(rate_dict)
    by_month: dict[str, dict] = defaultdict(rate_dict)
    by_source_month: dict[str, dict] = defaultdict(rate_dict)

    for c in convos:
        achieved = c.get("goal_achieved", False)
        key = "achieved" if achieved else "not_achieved"
        source = c.get("_source", "unknown")
        domain = c.get("domain", "unknown")
        complexity = c.get("complexity", "unknown")
        dt = parse_date(c.get("_source_date", ""))
        mk = month_key(dt)

        by_source[source][key] += 1
        by_domain[domain][key] += 1
        by_complexity[complexity][key] += 1
        by_month[mk][key] += 1
        by_source_month[f"{source}|{mk}"][key] += 1

    def with_rate(d: dict) -> dict:
        total = d["achieved"] + d["not_achieved"]
        return {**d, "total": total, "rate": f"{d['achieved']*100//total}%" if total else "0%"}

    return {
        "overall": with_rate({
            "achieved": sum(d["achieved"] for d in by_source.values()),
            "not_achieved": sum(d["not_achieved"] for d in by_source.values()),
        }),
        "by_source": {k: with_rate(v) for k, v in sorted(by_source.items())},
        "by_domain": {k: with_rate(v) for k, v in sorted(by_domain.items(), key=lambda x: x[1]["achieved"], reverse=True)},
        "by_complexity": {k: with_rate(v) for k, v in sorted(by_complexity.items())},
        "by_month": {k: with_rate(v) for k, v in sorted(by_month.items())},
    }


# ---------------------------------------------------------------------------
# 7. Cross-Platform Topics
# ---------------------------------------------------------------------------

def analyze_cross_platform(convos: list[dict]) -> dict:
    """Topics appearing across multiple sources."""
    topic_sources: dict[str, set] = defaultdict(set)
    topic_counts: dict[str, int] = Counter()
    topic_canonical: dict[str, str] = {}

    for c in convos:
        source = c.get("_source", "")
        for item in safe_list(c.get("tools_and_concepts")):
            norm = item.strip().lower()
            if norm:
                topic_sources[norm].add(source)
                topic_counts[norm] += 1
                topic_canonical.setdefault(norm, item.strip())

    # Classify by number of sources
    cross_platform = []
    single_source = []
    for norm, sources in topic_sources.items():
        entry = {
            "topic": topic_canonical[norm],
            "count": topic_counts[norm],
            "sources": sorted(sources),
            "source_count": len(sources),
        }
        if len(sources) >= 2:
            cross_platform.append(entry)
        else:
            single_source.append(entry)

    cross_platform.sort(key=lambda x: (-x["source_count"], -x["count"]))
    single_source.sort(key=lambda x: -x["count"])

    return {
        "core_interests": [t for t in cross_platform if t["source_count"] >= 3],
        "cross_platform": cross_platform,
        "single_source_only": single_source[:100],
        "summary": {
            "total_topics": len(topic_sources),
            "cross_platform_count": len(cross_platform),
            "single_source_count": len(single_source),
            "topics_in_3plus_sources": sum(1 for t in cross_platform if t["source_count"] >= 3),
            "topics_in_all_4_sources": sum(1 for t in cross_platform if t["source_count"] == 4),
        },
    }


# ---------------------------------------------------------------------------
# 8. Complexity Trajectory
# ---------------------------------------------------------------------------

def analyze_complexity_trajectory(convos: list[dict]) -> dict:
    """Complexity distribution by month and domain."""
    by_month: dict[str, Counter] = defaultdict(Counter)
    by_domain_month: dict[str, dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))

    complexity_order = {"basic": 0, "intermediate": 1, "advanced": 2}

    for c in convos:
        dt = parse_date(c.get("_source_date", ""))
        mk = month_key(dt)
        cx = c.get("complexity", "unknown")
        domain = c.get("domain", "unknown")
        by_month[mk][cx] += 1
        by_domain_month[domain][mk][cx] += 1

    # Calculate weighted average complexity per month
    monthly = {}
    for mk in sorted(by_month):
        counts = by_month[mk]
        total = sum(counts.values())
        weighted = sum(complexity_order.get(cx, 0) * n for cx, n in counts.items())
        avg = weighted / total if total else 0
        monthly[mk] = {
            "basic": counts.get("basic", 0),
            "intermediate": counts.get("intermediate", 0),
            "advanced": counts.get("advanced", 0),
            "total": total,
            "avg_complexity": round(avg, 2),
            "avg_label": "basic" if avg < 0.5 else "intermediate" if avg < 1.5 else "advanced",
        }

    # Domain breakdown
    domains = {}
    for domain in sorted(by_domain_month):
        domain_months = {}
        for mk in sorted(by_domain_month[domain]):
            counts = by_domain_month[domain][mk]
            total = sum(counts.values())
            weighted = sum(complexity_order.get(cx, 0) * n for cx, n in counts.items())
            domain_months[mk] = {
                "basic": counts.get("basic", 0),
                "intermediate": counts.get("intermediate", 0),
                "advanced": counts.get("advanced", 0),
                "total": total,
                "avg_complexity": round(weighted / total, 2) if total else 0,
            }
        domains[domain] = domain_months

    return {"by_month": monthly, "by_domain": domains}


# ---------------------------------------------------------------------------
# 9. Session Patterns
# ---------------------------------------------------------------------------

def analyze_session_patterns(convos: list[dict]) -> dict:
    """Day of week / hour of day analysis with goal rates."""
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    by_day: dict[int, dict] = defaultdict(lambda: {"count": 0, "achieved": 0})
    by_hour: dict[int, dict] = defaultdict(lambda: {"count": 0, "achieved": 0})
    by_day_source: dict[str, Counter] = defaultdict(Counter)
    by_hour_source: dict[str, Counter] = defaultdict(Counter)

    for c in convos:
        dt = parse_date(c.get("_source_date", ""))
        if not dt:
            continue
        source = c.get("_source", "")
        achieved = c.get("goal_achieved", False)

        by_day[dt.weekday()]["count"] += 1
        by_hour[dt.hour]["count"] += 1
        if achieved:
            by_day[dt.weekday()]["achieved"] += 1
            by_hour[dt.hour]["achieved"] += 1
        by_day_source[days[dt.weekday()]][source] += 1
        by_hour_source[f"{dt.hour:02d}:00"][source] += 1

    day_stats = {}
    for i, name in enumerate(days):
        d = by_day[i]
        rate = f"{d['achieved']*100//d['count']}%" if d["count"] else "0%"
        day_stats[name] = {"count": d["count"], "achieved": d["achieved"],
                           "goal_rate": rate, "by_source": dict(by_day_source[name])}

    hour_stats = {}
    for h in range(24):
        d = by_hour[h]
        label = f"{h:02d}:00"
        rate = f"{d['achieved']*100//d['count']}%" if d["count"] else "0%"
        hour_stats[label] = {"count": d["count"], "achieved": d["achieved"],
                             "goal_rate": rate, "by_source": dict(by_hour_source[label])}

    # Find peak times
    peak_day = max(day_stats, key=lambda k: day_stats[k]["count"])
    peak_hour = max(hour_stats, key=lambda k: hour_stats[k]["count"])
    best_goal_day = max(day_stats, key=lambda k: day_stats[k]["achieved"] / max(day_stats[k]["count"], 1))
    productive_hours = sorted(
        [(h, hour_stats[h]) for h in hour_stats if hour_stats[h]["count"] >= 10],
        key=lambda x: x[1]["achieved"] / max(x[1]["count"], 1), reverse=True,
    )

    return {
        "by_day": day_stats,
        "by_hour": hour_stats,
        "insights": {
            "busiest_day": peak_day,
            "busiest_hour": peak_hour,
            "highest_goal_rate_day": best_goal_day,
            "most_productive_hours": [h for h, _ in productive_hours[:5]],
        },
    }


# ---------------------------------------------------------------------------
# 10. Domain Flow
# ---------------------------------------------------------------------------

def analyze_domain_flow(convos: list[dict]) -> dict:
    """Same-day domain sequences and transition patterns."""
    # Group conversations by date
    by_date: dict[str, list] = defaultdict(list)
    for c in convos:
        dt = parse_date(c.get("_source_date", ""))
        if dt:
            by_date[dt.strftime("%Y-%m-%d")].append((dt, c))

    # Sort within each day and extract transitions
    transitions: Counter = Counter()
    daily_sequences = []

    for date_str in sorted(by_date):
        day_convos = sorted(by_date[date_str], key=lambda x: x[0])
        domains = [c.get("domain", "unknown") for _, c in day_convos]

        if len(domains) >= 2:
            daily_sequences.append({
                "date": date_str,
                "sequence": domains,
                "count": len(domains),
            })
            for i in range(len(domains) - 1):
                transitions[(domains[i], domains[i + 1])] += 1

    # Self-loops (staying in same domain) vs switches
    self_loops = sum(v for (a, b), v in transitions.items() if a == b)
    switches = sum(v for (a, b), v in transitions.items() if a != b)

    transition_list = [
        {"from": a, "to": b, "count": n}
        for (a, b), n in transitions.most_common()
    ]

    # Days with most domain switches
    tangent_days = sorted(
        [d for d in daily_sequences if len(set(d["sequence"])) >= 3],
        key=lambda x: len(set(x["sequence"])), reverse=True,
    )

    return {
        "transitions": transition_list,
        "self_loops": self_loops,
        "switches": switches,
        "switch_rate": f"{switches*100//(self_loops+switches)}%" if (self_loops + switches) else "0%",
        "days_with_multiple_domains": len([d for d in daily_sequences if len(set(d["sequence"])) >= 2]),
        "most_tangential_days": tangent_days[:20],
        "total_multi_convo_days": len(daily_sequences),
    }


# ---------------------------------------------------------------------------
# 11. Orphaned Skills
# ---------------------------------------------------------------------------

def analyze_orphaned_skills(convos: list[dict]) -> dict:
    """Skills_learned appearing only once across the entire dataset."""
    skill_appearances: dict[str, list] = defaultdict(list)

    for c in convos:
        source = c.get("_source", "")
        date = c.get("_source_date", "")[:10]
        name = c.get("_source_name", "")
        domain = c.get("domain", "")

        for skill in safe_list(c.get("skills_learned")):
            norm = skill.strip().lower()
            if norm:
                skill_appearances[norm].append({
                    "skill": skill.strip(),
                    "date": date,
                    "source": source,
                    "conversation": name,
                    "domain": domain,
                })

    orphaned = []
    revisited = []
    for norm, appearances in skill_appearances.items():
        if len(appearances) == 1:
            orphaned.append(appearances[0])
        else:
            revisited.append({
                "skill": appearances[0]["skill"],
                "appearances": len(appearances),
                "first_seen": appearances[0]["date"],
                "last_seen": appearances[-1]["date"],
            })

    orphaned.sort(key=lambda x: x["date"], reverse=True)
    revisited.sort(key=lambda x: -x["appearances"])

    # Group orphaned by domain
    by_domain: dict[str, int] = Counter()
    for o in orphaned:
        by_domain[o["domain"]] += 1

    return {
        "total_unique_skills": len(skill_appearances),
        "orphaned_count": len(orphaned),
        "revisited_count": len(revisited),
        "orphaned_rate": f"{len(orphaned)*100//len(skill_appearances)}%" if skill_appearances else "0%",
        "orphaned_by_domain": dict(by_domain.most_common()),
        "orphaned": orphaned,
        "most_revisited": revisited[:30],
    }


# ---------------------------------------------------------------------------
# Dashboard (HTML)
# ---------------------------------------------------------------------------

def generate_dashboard(
    convos: list[dict],
    topics: dict,
    timeline_md: str,
    goal_completion: dict,
    skills_prog: dict,
    traversal: dict,
    cross_platform: dict,
    complexity: dict,
    session: dict,
    domain_flow: dict,
    orphaned: dict,
) -> str:
    """Generate a single-page HTML dashboard combining all analyses."""

    # Prepare chart data
    months = sorted(goal_completion["by_month"].keys())
    goal_rates_by_month = [
        goal_completion["by_month"][m]["achieved"] for m in months
    ]
    goal_totals_by_month = [
        goal_completion["by_month"][m]["total"] for m in months
    ]

    # Complexity by month
    cx_basic = [complexity["by_month"].get(m, {}).get("basic", 0) for m in months]
    cx_inter = [complexity["by_month"].get(m, {}).get("intermediate", 0) for m in months]
    cx_adv = [complexity["by_month"].get(m, {}).get("advanced", 0) for m in months]

    # Session hours
    hours = [f"{h:02d}" for h in range(24)]
    hour_counts = [session["by_hour"].get(f"{h:02d}:00", {}).get("count", 0) for h in range(24)]

    # Day counts
    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    day_counts = [session["by_day"].get(d, {}).get("count", 0) for d in day_names]
    day_rates = []
    for d in day_names:
        info = session["by_day"].get(d, {})
        total = info.get("count", 0)
        achieved = info.get("achieved", 0)
        day_rates.append(round(achieved * 100 / total, 1) if total else 0)

    # Top topics
    top_topics = topics["topics"][:20]
    topic_labels = [t["topic"][:30] for t in top_topics]
    topic_counts = [t["count"] for t in top_topics]

    # Goal by source
    source_labels = list(goal_completion["by_source"].keys())
    source_achieved = [goal_completion["by_source"][s]["achieved"] for s in source_labels]
    source_not = [goal_completion["by_source"][s]["not_achieved"] for s in source_labels]

    # Domain pie
    domain_labels = list(goal_completion["by_domain"].keys())
    domain_counts = [goal_completion["by_domain"][d]["total"] for d in domain_labels]

    # Traversal by source
    trav_sources = list(traversal["by_source"].keys())
    trav_deviations = [traversal["by_source"][s]["deviations"] for s in trav_sources]
    trav_resolved_yes = [traversal["by_source"][s]["resolved_yes"] for s in trav_sources]
    trav_resolved_no = [traversal["by_source"][s]["resolved_no"] for s in trav_sources]

    # Cross platform summary
    cp = cross_platform["summary"]

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Chat Distillation Dashboard</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<style>
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
           background: #0f1117; color: #e0e0e0; padding: 20px; }}
    h1 {{ text-align: center; color: #58a6ff; margin-bottom: 10px; font-size: 1.8em; }}
    .subtitle {{ text-align: center; color: #8b949e; margin-bottom: 30px; }}
    .kpi-row {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 15px; margin-bottom: 30px; }}
    .kpi {{ background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 18px; text-align: center; }}
    .kpi .value {{ font-size: 2em; font-weight: bold; color: #58a6ff; }}
    .kpi .label {{ font-size: 0.85em; color: #8b949e; margin-top: 4px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(500px, 1fr)); gap: 20px; margin-bottom: 30px; }}
    .card {{ background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 20px; }}
    .card h2 {{ font-size: 1.1em; color: #58a6ff; margin-bottom: 12px; }}
    .card canvas {{ max-height: 300px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.85em; }}
    th, td {{ padding: 6px 10px; border-bottom: 1px solid #21262d; text-align: left; }}
    th {{ color: #58a6ff; }}
    .badge {{ display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 0.8em; }}
    .badge-green {{ background: #1a3a2a; color: #3fb950; }}
    .badge-red {{ background: #3a1a1a; color: #f85149; }}
    .badge-blue {{ background: #1a2a3a; color: #58a6ff; }}
    .insights {{ background: #1c2128; border-left: 3px solid #58a6ff; padding: 12px 16px; margin: 10px 0; border-radius: 0 4px 4px 0; font-size: 0.9em; }}
    .insights p {{ margin: 4px 0; }}
</style>
</head>
<body>
<h1>Chat Distillation Dashboard</h1>
<p class="subtitle">{len(convos)} conversations across {len(SOURCES)} sources &mdash; {months[0] if months else '?'} to {months[-1] if months else '?'}</p>

<div class="kpi-row">
    <div class="kpi"><div class="value">{len(convos)}</div><div class="label">Total Conversations</div></div>
    <div class="kpi"><div class="value">{goal_completion['overall']['rate']}</div><div class="label">Goal Achievement Rate</div></div>
    <div class="kpi"><div class="value">{skills_prog['internalization_rate']}</div><div class="label">Skill Internalization</div></div>
    <div class="kpi"><div class="value">{traversal['total_conversations_with_deviations']}</div><div class="label">Conversations w/ Deviations</div></div>
    <div class="kpi"><div class="value">{cp['topics_in_all_4_sources']}</div><div class="label">Topics in All 4 Sources</div></div>
    <div class="kpi"><div class="value">{orphaned['orphaned_count']}</div><div class="label">Orphaned Skills</div></div>
    <div class="kpi"><div class="value">{domain_flow['switch_rate']}</div><div class="label">Domain Switch Rate</div></div>
    <div class="kpi"><div class="value">{topics['total_unique_topics']}</div><div class="label">Unique Topics</div></div>
</div>

<div class="grid">
    <!-- Goal Completion Over Time -->
    <div class="card">
        <h2>Goal Completion Over Time</h2>
        <canvas id="goalTimeline"></canvas>
    </div>

    <!-- Complexity Trajectory -->
    <div class="card">
        <h2>Complexity Trajectory</h2>
        <canvas id="complexityTimeline"></canvas>
    </div>

    <!-- Session Patterns: Hours -->
    <div class="card">
        <h2>Activity by Hour of Day</h2>
        <canvas id="hourChart"></canvas>
    </div>

    <!-- Session Patterns: Days -->
    <div class="card">
        <h2>Activity by Day of Week</h2>
        <canvas id="dayChart"></canvas>
    </div>

    <!-- Top Topics -->
    <div class="card">
        <h2>Top 20 Topics</h2>
        <canvas id="topicsChart"></canvas>
    </div>

    <!-- Goals by Source -->
    <div class="card">
        <h2>Goal Completion by Source</h2>
        <canvas id="goalSourceChart"></canvas>
    </div>

    <!-- Domains -->
    <div class="card">
        <h2>Domain Distribution</h2>
        <canvas id="domainPie"></canvas>
    </div>

    <!-- Traversal Patterns -->
    <div class="card">
        <h2>Deviation Patterns by Source</h2>
        <canvas id="traversalChart"></canvas>
    </div>
</div>

<!-- Insights Section -->
<div class="grid">
    <div class="card">
        <h2>Cross-Platform Topics</h2>
        <div class="insights">
            <p><strong>{cp['topics_in_all_4_sources']}</strong> topics appear in all 4 sources (core interests)</p>
            <p><strong>{cp['cross_platform_count']}</strong> topics span 2+ sources</p>
            <p><strong>{cp['single_source_count']}</strong> topics are single-source only</p>
        </div>
        <table>
            <tr><th>Topic</th><th>Count</th><th>Sources</th></tr>
            {''.join(f'<tr><td>{t["topic"]}</td><td>{t["count"]}</td><td>{", ".join(t["sources"])}</td></tr>' for t in cross_platform.get("core_interests", [])[:15])}
        </table>
    </div>

    <div class="card">
        <h2>Skills Progression</h2>
        <div class="insights">
            <p><strong>{skills_prog['total_skills_learned']}</strong> unique skills learned</p>
            <p><span class="badge badge-green">{skills_prog['internalized_count']} internalized</span>
               <span class="badge badge-red">{skills_prog['not_retained_count']} not retained</span></p>
            <p>Internalization rate: <strong>{skills_prog['internalization_rate']}</strong></p>
        </div>
        <h3 style="margin: 10px 0 5px; font-size: 0.9em; color: #8b949e;">Recently Internalized</h3>
        <table>
            <tr><th>Learned Skill</th><th>Learned</th><th>Demonstrated As</th><th>When</th></tr>
            {"".join('<tr><td>' + s["skill"][:45] + '</td><td>' + s["learned_date"] + '</td><td>' + (s.get("demonstrated_as") or "")[:45] + '</td><td>' + str(s["demonstrated_date"]) + '</td></tr>' for s in skills_prog.get("internalized", [])[-10:])}
        </table>
    </div>

    <div class="card">
        <h2>Session Insights</h2>
        <div class="insights">
            <p>Busiest day: <strong>{session['insights']['busiest_day']}</strong></p>
            <p>Busiest hour: <strong>{session['insights']['busiest_hour']}</strong></p>
            <p>Best goal rate day: <strong>{session['insights']['highest_goal_rate_day']}</strong></p>
            <p>Most productive hours: <strong>{', '.join(session['insights']['most_productive_hours'][:3])}</strong></p>
        </div>
    </div>

    <div class="card">
        <h2>Domain Flow (Tangent Structure)</h2>
        <div class="insights">
            <p><strong>{domain_flow['days_with_multiple_domains']}</strong> days with domain switches</p>
            <p>Switch rate: <strong>{domain_flow['switch_rate']}</strong> (of consecutive transitions)</p>
            <p><strong>{domain_flow['switches']}</strong> switches vs <strong>{domain_flow['self_loops']}</strong> same-domain continuations</p>
        </div>
        <h3 style="margin: 10px 0 5px; font-size: 0.9em; color: #8b949e;">Top Transitions</h3>
        <table>
            <tr><th>From</th><th>To</th><th>Count</th></tr>
            {''.join(f'<tr><td>{t["from"]}</td><td>{t["to"]}</td><td>{t["count"]}</td></tr>' for t in domain_flow.get("transitions", [])[:10])}
        </table>
    </div>

    <div class="card">
        <h2>Orphaned Skills</h2>
        <div class="insights">
            <p><strong>{orphaned['orphaned_count']}</strong> of <strong>{orphaned['total_unique_skills']}</strong> unique skills learned once and never revisited ({orphaned['orphaned_rate']})</p>
        </div>
        <h3 style="margin: 10px 0 5px; font-size: 0.9em; color: #8b949e;">By Domain</h3>
        <table>
            <tr><th>Domain</th><th>Orphaned Skills</th></tr>
            {''.join(f'<tr><td>{d}</td><td>{n}</td></tr>' for d, n in orphaned.get("orphaned_by_domain", {}).items())}
        </table>
    </div>

    <div class="card">
        <h2>Goal Completion by Domain</h2>
        <table>
            <tr><th>Domain</th><th>Achieved</th><th>Not</th><th>Rate</th></tr>
            {''.join(f'<tr><td>{d}</td><td>{v["achieved"]}</td><td>{v["not_achieved"]}</td><td>{v["rate"]}</td></tr>' for d, v in goal_completion.get("by_domain", {}).items())}
        </table>
    </div>
</div>

<script>
const chartDefaults = {{
    color: '#8b949e',
    borderColor: '#30363d',
}};
Chart.defaults.color = '#8b949e';
Chart.defaults.borderColor = '#21262d';

// Goal timeline
new Chart(document.getElementById('goalTimeline'), {{
    type: 'line',
    data: {{
        labels: {json.dumps(months)},
        datasets: [
            {{ label: 'Achieved', data: {json.dumps(goal_rates_by_month)}, borderColor: '#3fb950', backgroundColor: 'rgba(63,185,80,0.1)', fill: true, tension: 0.3 }},
            {{ label: 'Total', data: {json.dumps(goal_totals_by_month)}, borderColor: '#58a6ff', backgroundColor: 'rgba(88,166,255,0.1)', fill: true, tension: 0.3 }},
        ]
    }},
    options: {{ responsive: true, plugins: {{ legend: {{ position: 'top' }} }} }}
}});

// Complexity
new Chart(document.getElementById('complexityTimeline'), {{
    type: 'bar',
    data: {{
        labels: {json.dumps(months)},
        datasets: [
            {{ label: 'Basic', data: {json.dumps(cx_basic)}, backgroundColor: '#238636' }},
            {{ label: 'Intermediate', data: {json.dumps(cx_inter)}, backgroundColor: '#58a6ff' }},
            {{ label: 'Advanced', data: {json.dumps(cx_adv)}, backgroundColor: '#f85149' }},
        ]
    }},
    options: {{ responsive: true, scales: {{ x: {{ stacked: true }}, y: {{ stacked: true }} }}, plugins: {{ legend: {{ position: 'top' }} }} }}
}});

// Hours
new Chart(document.getElementById('hourChart'), {{
    type: 'bar',
    data: {{
        labels: {json.dumps(hours)},
        datasets: [{{ label: 'Conversations', data: {json.dumps(hour_counts)}, backgroundColor: '#58a6ff' }}]
    }},
    options: {{ responsive: true, plugins: {{ legend: {{ display: false }} }} }}
}});

// Days
new Chart(document.getElementById('dayChart'), {{
    type: 'bar',
    data: {{
        labels: {json.dumps(day_names)},
        datasets: [
            {{ label: 'Count', data: {json.dumps(day_counts)}, backgroundColor: '#58a6ff', yAxisID: 'y' }},
            {{ label: 'Goal Rate %', data: {json.dumps(day_rates)}, type: 'line', borderColor: '#3fb950', yAxisID: 'y1', tension: 0.3 }},
        ]
    }},
    options: {{ responsive: true, scales: {{ y: {{ position: 'left' }}, y1: {{ position: 'right', min: 0, max: 100, grid: {{ drawOnChartArea: false }} }} }} }}
}});

// Topics
new Chart(document.getElementById('topicsChart'), {{
    type: 'bar',
    data: {{
        labels: {json.dumps(topic_labels)},
        datasets: [{{ label: 'Mentions', data: {json.dumps(topic_counts)}, backgroundColor: '#58a6ff' }}]
    }},
    options: {{ responsive: true, indexAxis: 'y', plugins: {{ legend: {{ display: false }} }} }}
}});

// Goals by source
new Chart(document.getElementById('goalSourceChart'), {{
    type: 'bar',
    data: {{
        labels: {json.dumps(source_labels)},
        datasets: [
            {{ label: 'Achieved', data: {json.dumps(source_achieved)}, backgroundColor: '#3fb950' }},
            {{ label: 'Not Achieved', data: {json.dumps(source_not)}, backgroundColor: '#f85149' }},
        ]
    }},
    options: {{ responsive: true, scales: {{ x: {{ stacked: true }}, y: {{ stacked: true }} }} }}
}});

// Domain pie
new Chart(document.getElementById('domainPie'), {{
    type: 'doughnut',
    data: {{
        labels: {json.dumps(domain_labels)},
        datasets: [{{ data: {json.dumps(domain_counts)}, backgroundColor: ['#58a6ff','#3fb950','#f85149','#d29922','#a371f7','#f778ba','#79c0ff','#56d364','#ff7b72'] }}]
    }},
    options: {{ responsive: true }}
}});

// Traversal
new Chart(document.getElementById('traversalChart'), {{
    type: 'bar',
    data: {{
        labels: {json.dumps(trav_sources)},
        datasets: [
            {{ label: 'Deviations', data: {json.dumps(trav_deviations)}, backgroundColor: '#d29922' }},
            {{ label: 'Resolved (yes)', data: {json.dumps(trav_resolved_yes)}, backgroundColor: '#3fb950' }},
            {{ label: 'Resolved (no)', data: {json.dumps(trav_resolved_no)}, backgroundColor: '#f85149' }},
        ]
    }},
    options: {{ responsive: true }}
}});
</script>
</body>
</html>"""
    return html


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    print(f"  Wrote {path} ({path.stat().st_size:,} bytes)")


def write_text(path: Path, text: str) -> None:
    path.write_text(text)
    print(f"  Wrote {path} ({path.stat().st_size:,} bytes)")


def main():
    print("Loading conversations...")
    convos = load_all_conversations()
    print(f"Loaded {len(convos)} conversations\n")

    print("Running analyses...")

    print("  1/12 Repeated topics...")
    topics = analyze_repeated_topics(convos)
    write_json(OUTPUT_DIR / "repeated_topics.json", topics)

    print("  2/12 Timeline...")
    timeline_md = analyze_timeline(convos)
    write_text(OUTPUT_DIR / "timeline.md", timeline_md)

    print("  3/12 Unresolved questions...")
    unresolved_md = analyze_unresolved(convos)
    write_text(OUTPUT_DIR / "unresolved.md", unresolved_md)

    print("  4/12 Skills progression...")
    skills_prog = analyze_skills_progression(convos)
    write_json(OUTPUT_DIR / "skills_progression.json", skills_prog)

    print("  5/12 Traversal analysis...")
    traversal = analyze_traversals(convos)
    write_json(OUTPUT_DIR / "traversal_analysis.json", traversal)

    print("  6/12 Goal completion...")
    goal_completion = analyze_goal_completion(convos)
    write_json(OUTPUT_DIR / "goal_completion.json", goal_completion)

    print("  7/12 Cross-platform topics...")
    cross_platform = analyze_cross_platform(convos)
    write_json(OUTPUT_DIR / "cross_platform_topics.json", cross_platform)

    print("  8/12 Complexity trajectory...")
    complexity = analyze_complexity_trajectory(convos)
    write_json(OUTPUT_DIR / "complexity_trajectory.json", complexity)

    print("  9/12 Session patterns...")
    session = analyze_session_patterns(convos)
    write_json(OUTPUT_DIR / "session_patterns.json", session)

    print("  10/12 Domain flow...")
    domain_flow = analyze_domain_flow(convos)
    write_json(OUTPUT_DIR / "domain_flow.json", domain_flow)

    print("  11/12 Orphaned skills...")
    orphaned = analyze_orphaned_skills(convos)
    write_json(OUTPUT_DIR / "orphaned_skills.json", orphaned)

    print("  12/12 Dashboard...")
    dashboard_html = generate_dashboard(
        convos, topics, timeline_md, goal_completion, skills_prog,
        traversal, cross_platform, complexity, session, domain_flow, orphaned,
    )
    write_text(OUTPUT_DIR / "dashboard.html", dashboard_html)

    print(f"\nDone. All outputs in {OUTPUT_DIR}/")


if __name__ == "__main__":
    main()
