# English report template

Adjust phrasing as needed, but keep the overall structure whenever possible.

## How to use localized display values

The JSON output includes a `labels` object on each record with display-ready strings.
Use `labels.*` fields in table cells, body text, and priority lists — not the raw enum
values (`global`, `high`, etc.) directly.

| JSON field | Display value | Examples |
|---|---|---|
| `scope` | `labels.scope` | global / project / (path string) |
| `risk_level` | `labels.risk_level` | high / medium / low |
| `confidence` | `labels.confidence` | high / medium / low |
| `decision` | `labels.decision` | allow / deny / allow-like / deny-like / configured |
| `stale` | `labels.stale` | yes / no |
| `last_used_at` | `labels.last_used_at` | timestamp string or unknown |

---

# Don't Ask Again Audit Report

## Summary

- scanned roots: [...]
- files scanned: N
- records found: N (high confidence / medium / low)
- by tool: Claude Code: N / Codex: N
- by risk: high: N / medium: N / low: N
- stale records: N

## Scope and method

- state whether the scan used default roots or user-supplied roots
- note that detection uses two tracks: explicit key probe (confidence=high) + heuristics (medium/low)
- say explicitly that session logs were skipped by default; use --include-session-logs for a deeper scan
- mention the stale threshold in days (config files without timestamps are not auto-marked stale)
- mention any warnings or parse failures that affected confidence

## Findings — Persistent Config

List high-confidence items first.

| Tool | Key / Target | Scope | Decision | Last used | Risk | Confidence | Recommendation | Evidence |
|---|---|---|---|---|---|---|---|---|

Guidance:
- Use `labels.*` values in cells (e.g. "global", "allow", "high")
- Keep Evidence short: source file + key name or a concise excerpt only
- Use `unknown` (from `labels.last_used_at`) for fields not found confidently
- Note briefly whether evidence came from config vs session log when relevant

## Findings — Heuristic Matches

List medium / low confidence items here (or include in the table above with a Confidence column).
If the total count is small, a single table is fine.

## Excluded / Likely False Positives

List files or record types the collector auto-excluded and explain why.

Examples:
- `~/.codex/models_cache.json` — Codex model definitions (excluded because `shell_type` field triggers false positives)
- Session JSONL files — runtime conversation transcripts (not persistent config)

## Priority review list

Include only entries that are:
- high risk, or
- stale (yes), or
- missing clear scope or reason

For each item, explain in one short bullet why it landed here.

## Recommended actions

### Remove or reconfirm soon

### Document owner or reason

### Keep and revisit later

### Remediation snippets

For any item that needs a change, show **the minimal command that touches only the target key**.
Avoid pasting the whole config file. Prefer jq or python3 one-liners.

Take a backup first:

```bash
cp ~/.claude/settings.json ~/.claude/settings.json.bak
```

**With jq (recommended)**

Set key to false:

```bash
jq '.skipDangerousModePermissionPrompt = false' \
  ~/.claude/settings.json > /tmp/_s.json \
  && mv /tmp/_s.json ~/.claude/settings.json
```

Delete the key entirely (restores default behaviour):

```bash
jq 'del(.skipDangerousModePermissionPrompt)' \
  ~/.claude/settings.json > /tmp/_s.json \
  && mv /tmp/_s.json ~/.claude/settings.json
```

**Without jq (python3 fallback)**

```bash
python3 - <<'EOF'
import json, pathlib
p = pathlib.Path("~/.claude/settings.json").expanduser()
d = json.loads(p.read_text())
d.pop("skipDangerousModePermissionPrompt", None)
p.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
EOF
```

Replace `skipDangerousModePermissionPrompt` with the actual key name.
Choose `= false` or `del(...)` depending on whether disabling or removing is appropriate.

## Appendix

- warnings / parse failures
- gaps in collector coverage (schema version differences, etc.)
- notes on possible false positives or false negatives
- manual audit commands (if relevant)
