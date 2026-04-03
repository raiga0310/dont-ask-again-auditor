---
name: dont-ask-again-auditor
description: audit stored "don't ask again" or reusable approval decisions for claude code and codex by scanning local json/jsonl files under home directories such as .claude or .codex plus optional project-local .claude/settings.local.json files, normalizing candidate records, and turning them into a markdown audit report in japanese or english. use when the user wants to review remembered approvals, trust decisions, confirmation bypasses, stale allow-like settings, or broad persistent approvals for ai coding agents, especially for manual periodic audits.
---

# Don't Ask Again Auditor

Audit remembered approval or trust decisions for Claude Code and Codex, then produce a Markdown report that is explicit about scope, risk, and uncertainty.

## Workflow

1. Determine scan roots.
   - Default roots: `$HOME/.claude`, `$HOME/.codex`, `$HOME/.config/claude`, `$HOME/.config/codex`
   - If the user provides specific files or directories, use those instead.
   - Project-local Claude settings can be added with `--project-roots ...`, which recursively collects `.claude/settings.local.json` under repo/worktree roots.
   - Prefer local filesystem scanning over guessing schemas from memory.

2. Determine report language before writing the report.
   - If the user explicitly asks for Japanese, write the full report in Japanese.
   - If the user explicitly asks for English, write the full report in English.
   - If no explicit language is specified, **default to Japanese (ja)**.
   - Keep the entire report in one language, including headings, risk labels, confidence labels, recommendations, and caveats.
   - Use `references/report-template-ja.md` for Japanese reports and `references/report-template-en.md` for English reports.

3. Run the collector script.
   - Use `scripts/collect_audit_targets.py`.
   - Default command (Japanese report):
     ```bash
     python3 scripts/collect_audit_targets.py --output /tmp/dont-ask-again-audit.json --language ja
     ```
   - For English:
     ```bash
     python3 scripts/collect_audit_targets.py --output /tmp/dont-ask-again-audit.json --language en
     ```
   - With custom roots:
     ```bash
     python3 scripts/collect_audit_targets.py --roots "$HOME/.claude" "$HOME/.codex" --output /tmp/dont-ask-again-audit.json --language ja
     ```
   - With project-local settings:
     ```bash
     python3 scripts/collect_audit_targets.py --project-roots ~/dev ~/work --output /tmp/dont-ask-again-audit.json --language ja
     ```
   - If the user wants a different staleness threshold, pass `--stale-days <N>`.
   - **Session logs are skipped by default** (they are runtime transcripts, not persistent approval storage).
   - If the user explicitly asks for a deeper forensic scan, add `--include-session-logs` (expect many false positives).

4. Read the normalized JSON output and write the final Markdown report yourself.
   - Use the structure in the language-specific report template.
   - Apply the default heuristics in `references/audit-rules.md` unless the user overrides them.
   - Do not dump raw JSON into the final answer.
   - The JSON output includes a `confidence` field on each record:
     - `high` = explicit known bypass key found in config file (reliable)
     - `medium` = strong heuristic match in a config-like file
     - `low` = weak match; reference only
   - **Separate Findings into two sections**: persistent-config findings (confidence=high/medium) and heuristic findings (confidence=low). If the total count is small, a single table with a Confidence column is fine.
   - **Excluded files** (e.g. `models_cache.json`) go in a dedicated "Excluded / 除外済み" section, not in Findings.

5. Call out uncertainty.
   - The collector uses heuristics because local storage schemas can vary by version and by person.
   - If no candidate records are found, say that nothing was confidently detected. Do not say that no remembered approvals exist.
   - If there are parse failures or ambiguous matches, surface them in `Scope and method` or `Appendix`.
   - Always state that session logs were skipped by default.

## Reporting rules

- Keep the report in Markdown.
- Sort findings by confidence first (high → medium → low), then by risk, then stale items.
- Use `unknown` for missing fields.
- Keep evidence concise: source file + key name or a short excerpt only.
- Make recommendations actionable and low-drama.
- Include a remediation snippet for any setting that should be changed.
- Prefer configuration-like files such as `settings.json`, project settings, or trust/approval stores over transcripts or telemetry.

## Manual audit defaults

- Default stale threshold: `90 days`
- Default focus: allow-like, trust-like, or confirmation-bypass decisions
- Default scope: Claude Code and Codex only
- **Default report language: Japanese (ja)**
- Default depth: config-focused, not transcript-focused

## Resources

- `scripts/collect_audit_targets.py`: discovers likely JSON/JSONL sources and normalizes candidate records
- `references/audit-rules.md`: candidate detection, confidence levels, risk heuristics, false-positive rules
- `references/report-template-ja.md`: Japanese Markdown structure and phrasing
- `references/report-template-en.md`: English Markdown structure and phrasing
