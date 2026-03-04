# 005 — Filename Collision Fix

**Date:** 2026-03-04
**Status:** Implemented

## Problem

`process_all.py` generated output filenames as `{date}_{slugified_name}.json`. When multiple conversations shared the same date and name (or had no name), later ones silently overwrote earlier ones.

This caused 3 missing Claude output files:
- 3 unnamed conversations on 2025-03-20 → all mapped to `2025-03-20_.json`
- 2 conversations named "Evaluating AI-Suggested Responses for Customer Support" on 2025-03-23 → same file

## Solution

Updated `output_path()` in `process_all.py`:
1. When slug is empty (unnamed conversation), use first 8 chars of conversation ID instead
2. When a file already exists with a different `_source_id`, append `_2`, `_3`, etc.

## Cleanup

After the fix, 7 stale files (old collision victims with empty slugs like `2025-03-20_.json`) were removed. These contained data from whichever conversation happened to be processed last under the old code — the new correctly-named files contain the right data.

## Result

Claude: 142 → 145 output files (all accounted for).
