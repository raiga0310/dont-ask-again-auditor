# audit rules

Use these defaults unless the user asks for a stricter or looser audit.

## what counts as a candidate record

Two detection tracks are used:

### track 1: explicit key probe (confidence = high)

Scan `settings.json` and config-like files directly for known bypass keys.
These are checked first and are not subject to heuristic scoring.

**Claude Code keys** (in `~/.claude/settings.json` or project settings):
- `skipDangerousModePermissionPrompt: true` — skips dangerous-mode confirmation prompt
- `bypassPermissionsModeAccept: true` — bypasses permissions-mode acceptance
- `allowedTools: [...]` — pre-approved tool list, skips per-tool confirmation
- `trustedTools: [...]` — trusted tools list
- `permissions: {...}` — explicit permission overrides
- Project-local `.claude/settings.local.json` can be added to the scan with `--project-roots ...`; findings from that file should be treated as `scope=project`

**Codex keys** (in `~/.codex/config.json` or equivalent):
- `approval_policy` — controls escalation policy
- `trust_policy` — trust level for command execution
- `auto_approve: true` — auto-approves commands
- `always_allow: [...]` — permanently allowed commands
- `sandbox_mode` — filesystem sandbox mode
- `writable_roots: [...]` — pre-approved writable directories

### track 2: heuristic scoring (confidence = medium or low)

Treat a JSON object as a candidate when at least one of the following is true:
- it contains phrases like `don't ask again`, `always_allow`, `skip_confirmation`, `remember_decision`
- it combines persistence-like fields with approval-like fields
- it stores an allow-like or trust-like decision for a reusable scope

Score 8+ in a config file → `confidence=medium`.
Score 5–7 in any file → `confidence=low`.

If the schema is unclear, say so. Do not claim certainty from a weak heuristic match.

## confidence levels

| Level | Meaning |
|---|---|
| `high` | Explicit known bypass key found in a config/settings file. Reliable. |
| `medium` | Strong heuristic match in a config-like file. Likely but not certain. |
| `low` | Weak heuristic match or match in a non-config file. Reference only. |

## source preference

Prefer persistent configuration files over runtime transcripts.

### stronger evidence (prefer these)
- `settings.json` / `config.json`
- Project-local `.claude/settings.local.json` discovered via `--project-roots`
- Project-level settings under `.claude/projects/` or equivalent
- Explicit trust, approval, permission, or allow-list stores

### weaker evidence (deprioritize unless user asks for deep scan)
- Session JSONL files (confidence will be low)
- Conversation transcripts
- Telemetry artifacts

## known false positives (excluded by default)

The following are skipped entirely — they contain metadata, not approval data:
- `models_cache.json` — Codex model definitions (triggers on `shell_type` field)
- `version.json`, `install-counts-cache.json`, `known_marketplaces.json`
- `blocklist.json`, `marketplace.json`, `installed_plugins.json`
- Any object with `shell_type` + model-like keys but no approval-related keys

## risk levels

### high
- Stored decision covers command execution or shell access
- Broad filesystem access
- Network, browser, connector, MCP, secret, token, or environment access
- Scope is broad, global, wildcard-like, or unconstrained

### medium
- Narrower but reusable access grant, or ambiguous scope that warrants review

### low
- Narrow and specific, or decision is deny-like rather than allow-like

## stale rule

Default threshold: 90 days.

Mark stale when the last-used timestamp is older than the threshold.
Fall back to updated-at or created-at if last-used is absent.
If no usable timestamp exists: say `unknown`.

**Config files without timestamps are NOT auto-marked stale.** A setting that is
currently present in a config file is live by definition.

## recommendations

| Risk + Stale | Recommendation |
|---|---|
| high + stale | reconfirm or remove soon |
| high + not stale | review scope, add owner note |
| medium + stale | reconfirm on next use |
| medium + not stale | keep if justified, document reason |
| low | keep under observation |

## report tone

Be precise, sober, and explicit about uncertainty.
Avoid alarmist language.
Separate high-confidence config findings from heuristic matches.
Focus on what a human should review next.
