#!/usr/bin/env python3
"""Collect candidate 'Don't Ask Again' / persistent-approval records from Claude Code and Codex."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


# ─── Default scan roots ────────────────────────────────────────────────────────

DEFAULT_ROOTS = [
    "$HOME/.claude",
    "$HOME/.codex",
    "$HOME/.config/claude",
    "$HOME/.config/codex",
]

PROJECT_SETTINGS_DIRNAME = ".claude"
PROJECT_SETTINGS_FILENAME = "settings.local.json"
SKIPPED_WALK_DIRS = {"node_modules", "dist", "build", "tmp", "cache", "logs"}

# ─── Explicit bypass-key definitions ──────────────────────────────────────────
# These are checked directly in config/settings files with confidence="high".

CLAUDE_CODE_BYPASS_KEYS: dict[str, dict[str, str]] = {
    "skipDangerousModePermissionPrompt": {
        "risk": "high",
        "description": "Skips dangerous-mode permission confirmation prompt",
    },
    "bypassPermissionsModeAccept": {
        "risk": "high",
        "description": "Accepts permissions-mode bypass without user prompt",
    },
    "allowedTools": {
        "risk": "medium",
        "description": "Pre-approved tools list; skips per-tool confirmation",
    },
    "trustedTools": {
        "risk": "medium",
        "description": "Trusted tools list",
    },
    "permissions": {
        "risk": "medium",
        "description": "Explicit permission overrides",
    },
}

CODEX_BYPASS_KEYS: dict[str, dict[str, str]] = {
    "approval_policy": {
        "risk": "high",
        "description": "Controls when Codex escalates commands for user approval",
    },
    "trust_policy": {
        "risk": "high",
        "description": "Trust level for command execution",
    },
    "sandbox_mode": {
        "risk": "medium",
        "description": "Filesystem sandbox constraints",
    },
    "writable_roots": {
        "risk": "medium",
        "description": "Directories Codex can write to without per-request approval",
    },
    "auto_approve": {
        "risk": "high",
        "description": "Automatically approves commands without user confirmation",
    },
    "always_allow": {
        "risk": "high",
        "description": "Commands permanently allowed without confirmation",
    },
    "trusted_commands": {
        "risk": "medium",
        "description": "Pre-trusted command allowlist",
    },
}

# Regex patterns for generic bypass-looking key names (fallback for unknown schemas)
BYPASS_KEY_PATTERNS: list[re.Pattern] = [
    re.compile(r"skip.*(confirm|permission|prompt|approval)", re.I),
    re.compile(r"bypass.*(confirm|permission|prompt|approval)", re.I),
    re.compile(r"always.*(allow|approve)", re.I),
    re.compile(r"remember.*(decision|approval|permission)", re.I),
    re.compile(r"(trusted?|trust).*(tool|command|path|scope)", re.I),
    re.compile(r"dont.*ask", re.I),
    re.compile(r"no.*(confirm|prompt)", re.I),
    re.compile(r"auto.*(approve|allow)", re.I),
]

# ─── Known false-positive filenames ───────────────────────────────────────────
# These files are always skipped — they contain model/cache/metadata, not approval data.

KNOWN_FP_FILENAMES: frozenset[str] = frozenset({
    "models_cache.json",
    "version.json",
    "install-counts-cache.json",
    "install_counts_cache.json",
    "known_marketplaces.json",
    "blocklist.json",
    "marketplace.json",
    "installed_plugins.json",
    "plugin_counts.json",
    "tsconfig.json",
    "tsconfig.app-server.json",
    "package.json",
    "package-lock.json",
})

# ─── Model-metadata detection ─────────────────────────────────────────────────
# Objects matching these patterns are skipped during heuristic scanning.
# `shell_type` is a Codex model definition field that often triggers false positives.

MODEL_METADATA_REQUIRED_KEY = "shell_type"
MODEL_METADATA_SUPPORTING_KEYS: frozenset[str] = frozenset({
    "slug", "display_name", "supported_in_api", "visibility", "default_reasoning_level",
})

# ─── Heuristic markers ────────────────────────────────────────────────────────

FILE_KEYWORDS = [
    "dont", "don't", "again", "permission", "approval", "allow",
    "prompt", "confirm", "trust", "setting", "policy",
]

TEXT_MARKERS = [
    "don't ask again", "dont ask again", "dont_ask_again", "do_not_ask_again",
    "skip_confirmation", "skip_confirm", "skip_prompt", "remember_decision",
    "always_allow", "always approved", "trust this", "trusted",
    "approval policy", "permission policy",
]

KEY_MARKERS = [
    "ask", "again", "confirm", "approval", "permission", "allow",
    "deny", "trusted", "remember", "persist", "save", "prompt", "decision", "scope",
]

TARGET_FIELDS = [
    "tool", "command", "action", "name", "id", "title", "label",
    "resource", "domain", "host", "path", "pattern", "scope",
]
REASON_FIELDS = ["reason", "note", "comment", "description", "message"]
TIME_FIELDS = [
    "last_used_at", "lastUsedAt", "used_at", "updated_at", "updatedAt",
    "created_at", "createdAt", "timestamp", "time", "date",
]

MAX_FILE_SIZE = 5 * 1024 * 1024
MAX_FILES = 500
MAX_RECORDS = 500

# ─── Localization labels ───────────────────────────────────────────────────────
# Embedded under record["labels"] so the report writer can use localized strings
# without touching raw enum values (which stay in English for programmatic use).

LABELS: dict[str, dict[str, dict]] = {
    "ja": {
        "scope": {
            "global": "グローバル",
            "project": "プロジェクト",
        },
        "risk": {
            "high": "高",
            "medium": "中",
            "low": "低",
        },
        "confidence": {
            "high": "高",
            "medium": "中",
            "low": "低",
        },
        "decision": {
            "allow": "許可",
            "deny": "拒否",
            "allow-like": "許可相当",
            "deny-like": "拒否相当",
            "unknown": "不明",
            "configured": "設定済み",
        },
    },
    "en": {
        "scope": {
            "global": "global",
            "project": "project",
        },
        "risk": {
            "high": "high",
            "medium": "medium",
            "low": "low",
        },
        "confidence": {
            "high": "high",
            "medium": "medium",
            "low": "low",
        },
        "decision": {
            "allow": "allow",
            "deny": "deny",
            "allow-like": "allow-like",
            "deny-like": "deny-like",
            "unknown": "unknown",
            "configured": "configured",
        },
    },
}

_UNKNOWN_LABEL: dict[str, str] = {"ja": "不明", "en": "unknown"}
_YES_LABEL: dict[str, str] = {"ja": "はい", "en": "yes"}
_NO_LABEL: dict[str, str] = {"ja": "いいえ", "en": "no"}


# ─── Data model ───────────────────────────────────────────────────────────────

def classify_source_kind(path: Path) -> str:
    lowered = str(path).lower()
    name = path.name.lower()
    parts = {part.lower() for part in path.parts}
    if any(token in lowered for token in ('/sessions/', '/session/', 'session.', 'session-', '.jsonl')):
        if 'settings.json' not in lowered and 'config.json' not in lowered:
            return 'session-log'
    if any(token in parts for token in {'telemetry', 'logs', 'log', 'history', 'transcripts'}):
        return 'telemetry-or-log'
    if name in {'settings.json', 'settings.local.json', 'config.json', 'permissions.json', 'approvals.json', 'trust.json'}:
        return 'config'
    if any(token in lowered for token in ('settings', 'config', 'approval', 'permission', 'trust', 'allow')):
        return 'config-like'
    return 'unknown'


@dataclass
class CandidateRecord:
    tool: str
    source_file: str
    source_format: str
    record_path: str
    matched_score: int
    confidence: str          # "high" | "medium" | "low"
    target: str
    scope: str
    decision: str
    reason: str
    updated_at: str | None
    last_used_at: str | None
    risk_level: str
    risk_reasons: list[str]
    stale: bool
    evidence: dict[str, Any]
    raw_excerpt: str
    source_kind: str

    def dedupe_key(self) -> tuple[str, str, str, str]:
        return (self.source_file, self.record_path, self.target, self.decision)


# ─── Utilities ────────────────────────────────────────────────────────────────

def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return value.strip().lower()
    return str(value).strip().lower()


def compact_json(value: Any, limit: int = 800) -> str:
    try:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    except TypeError:
        text = repr(value)
    return text[:limit]


def infer_tool(path: Path) -> str:
    lowered = str(path).lower()
    if ".claude" in lowered or "claude" in path.name.lower():
        return "claude code"
    if ".codex" in lowered or "codex" in path.name.lower():
        return "codex"
    return "unknown"


def is_project_settings_file(path: Path) -> bool:
    return (
        path.name.lower() == PROJECT_SETTINGS_FILENAME
        and path.parent.name.lower() == PROJECT_SETTINGS_DIRNAME
    )


def infer_source_scope(path: Path) -> str | None:
    if is_project_settings_file(path):
        return "project"
    lowered_parts = {part.lower() for part in path.parts}
    if "projects" in lowered_parts:
        return "project"
    if lowered_parts.intersection({".claude", ".codex", "claude", "codex"}):
        return "global"
    return None


def should_walk_dir(dirname: str) -> bool:
    lowered = dirname.lower()
    if lowered.startswith(".git"):
        return False
    return lowered not in SKIPPED_WALK_DIRS


def expand_roots(values: Iterable[str]) -> list[Path]:
    roots: list[Path] = []
    seen: set[str] = set()
    for raw in values:
        expanded = Path(os.path.expandvars(os.path.expanduser(raw))).resolve()
        key = str(expanded)
        if key not in seen:
            seen.add(key)
            roots.append(expanded)
    return roots


def discover_files(roots: list[Path], max_depth: int, include_session_logs: bool) -> list[Path]:
    discovered: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        if not root.exists():
            continue
        if root.is_file():
            candidate_files = [root]
        else:
            candidate_files = []
            root_depth = len(root.parts)
            for current_root, dirnames, filenames in os.walk(root):
                current_path = Path(current_root)
                depth = len(current_path.parts) - root_depth
                if depth >= max_depth:
                    dirnames[:] = []
                dirnames[:] = [
                    d for d in dirnames
                    if should_walk_dir(d)
                ]
                for filename in filenames:
                    path = current_path / filename
                    candidate_files.append(path)
        for path in candidate_files:
            suffix = path.suffix.lower()
            name = path.name.lower()
            if suffix not in {".json", ".jsonl"}:
                continue
            if not path.is_file():
                continue
            # Skip known false-positive filenames early
            if name in KNOWN_FP_FILENAMES:
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size > MAX_FILE_SIZE:
                continue
            if not any(keyword in name for keyword in FILE_KEYWORDS) and path.parent.name.lower() not in {".claude", ".codex", "claude", "codex"}:
                if not any(part.lower() in {".claude", ".codex", "claude", "codex"} for part in path.parts):
                    continue
            source_kind = classify_source_kind(path)
            if not include_session_logs and source_kind in {'session-log', 'telemetry-or-log'}:
                continue
            key = str(path.resolve())
            if key in seen:
                continue
            seen.add(key)
            discovered.append(path.resolve())
            if len(discovered) >= MAX_FILES:
                return sorted(discovered)
    return sorted(discovered)


def discover_project_settings_files(project_roots: list[Path], max_depth: int) -> list[Path]:
    discovered: list[Path] = []
    seen: set[str] = set()

    for root in project_roots:
        if not root.exists():
            continue
        if root.is_file():
            candidate = root.resolve()
            if not is_project_settings_file(candidate):
                continue
            try:
                size = candidate.stat().st_size
            except OSError:
                continue
            if size > MAX_FILE_SIZE:
                continue
            key = str(candidate)
            if key not in seen:
                seen.add(key)
                discovered.append(candidate)
            if len(discovered) >= MAX_FILES:
                return sorted(discovered)
            continue

        root_depth = len(root.parts)
        for current_root, dirnames, filenames in os.walk(root):
            current_path = Path(current_root)
            depth = len(current_path.parts) - root_depth
            if depth >= max_depth:
                dirnames[:] = []
            dirnames[:] = [d for d in dirnames if should_walk_dir(d)]

            if current_path.name.lower() != PROJECT_SETTINGS_DIRNAME:
                continue

            for filename in filenames:
                if filename.lower() != PROJECT_SETTINGS_FILENAME:
                    continue
                candidate = (current_path / filename).resolve()
                try:
                    size = candidate.stat().st_size
                except OSError:
                    continue
                if size > MAX_FILE_SIZE:
                    continue
                key = str(candidate)
                if key in seen:
                    continue
                seen.add(key)
                discovered.append(candidate)
                if len(discovered) >= MAX_FILES:
                    return sorted(discovered)

    return sorted(discovered)


def merge_discovered_files(*groups: list[Path]) -> list[Path]:
    merged: list[Path] = []
    seen: set[str] = set()

    for group in groups:
        for path in group:
            resolved = path.resolve()
            key = str(resolved)
            if key in seen:
                continue
            seen.add(key)
            merged.append(resolved)
            if len(merged) >= MAX_FILES:
                return sorted(merged)

    return sorted(merged)


def load_json_file(path: Path) -> tuple[list[Any], str, str | None]:
    try:
        raw = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return [], "unknown", f"read_error: {exc}"

    if path.suffix.lower() == ".jsonl":
        items: list[Any] = []
        for line_no, line in enumerate(raw.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError as exc:
                return [], "jsonl", f"parse_error line {line_no}: {exc}"
        return items, "jsonl", None

    try:
        parsed = json.loads(raw)
        return [parsed], "json", None
    except json.JSONDecodeError as exc:
        return [], "json", f"parse_error: {exc}"


# ─── Scoring helpers ──────────────────────────────────────────────────────────

def contains_marker(text: str) -> bool:
    return any(marker in text for marker in TEXT_MARKERS)


def key_marker_count(mapping: dict[str, Any]) -> int:
    count = 0
    for key in mapping.keys():
        lowered = normalize_text(key)
        if any(marker in lowered for marker in KEY_MARKERS):
            count += 1
    return count


def value_marker_count(mapping: dict[str, Any]) -> int:
    count = 0
    for value in mapping.values():
        text = normalize_text(value)
        if not text:
            continue
        if contains_marker(text):
            count += 3
        if re.search(r"\b(always|allow|approved|trusted|remember|persist|save|skip|never ask)\b", text):
            count += 1
        if re.search(r"\b(approval|permission|confirm|prompt|ask)\b", text):
            count += 1
    return count


def candidate_score(mapping: dict[str, Any], source_file: str) -> int:
    payload = compact_json(mapping).lower()
    score = 0
    if contains_marker(payload):
        score += 5
    score += min(key_marker_count(mapping), 4)
    score += min(value_marker_count(mapping), 5)
    if any(keyword in source_file.lower() for keyword in FILE_KEYWORDS):
        score += 1
    return score


def iter_nodes(obj: Any, path: str = "$") -> Iterable[tuple[str, Any]]:
    yield path, obj
    if isinstance(obj, dict):
        for key, value in obj.items():
            safe_key = str(key).replace(".", "\\.")
            yield from iter_nodes(value, f"{path}.{safe_key}")
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            yield from iter_nodes(value, f"{path}[{index}]")


# ─── Field extraction ─────────────────────────────────────────────────────────

def extract_value(mapping: dict[str, Any], field_names: list[str]) -> str:
    for field in field_names:
        if field in mapping and mapping[field] not in (None, "", [], {}):
            value = mapping[field]
            if isinstance(value, (str, int, float, bool)):
                return str(value)
            return compact_json(value, limit=200)
    return ""


def extract_scope(mapping: dict[str, Any]) -> str:
    for field in ["scope", "path", "paths", "project", "workspace", "directory", "cwd", "domain", "host", "pattern", "glob"]:
        if field in mapping and mapping[field] not in (None, "", [], {}):
            value = mapping[field]
            if isinstance(value, list):
                return ", ".join(str(v) for v in value[:5])
            if isinstance(value, (str, int, float, bool)):
                return str(value)
            return compact_json(value, limit=200)
    return ""


def extract_decision(mapping: dict[str, Any]) -> str:
    for field in ["decision", "value", "allowed", "approved", "enabled", "remember", "trust", "trusted"]:
        if field in mapping and mapping[field] not in (None, "", [], {}):
            value = mapping[field]
            if isinstance(value, bool):
                return "allow" if value else "deny"
            return str(value)
    payload = compact_json(mapping).lower()
    if re.search(r"\b(allow|approved|trusted|always)\b", payload):
        return "allow-like"
    if re.search(r"\b(deny|blocked|reject|disallow)\b", payload):
        return "deny-like"
    return "unknown"


def parse_dt(value: Any) -> datetime | None:
    if value in (None, "", 0):
        return None
    if isinstance(value, (int, float)):
        try:
            if value > 10_000_000_000:
                value = value / 1000
            return datetime.fromtimestamp(value, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        text = text.replace("Z", "+00:00")
        for candidate in [text, text.replace(" ", "T", 1)]:
            try:
                dt = datetime.fromisoformat(candidate)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt
            except ValueError:
                pass
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S"):
            try:
                return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
            except ValueError:
                pass
    return None


def extract_time(mapping: dict[str, Any], field_names: list[str]) -> tuple[str | None, datetime | None]:
    for field in field_names:
        if field in mapping:
            dt = parse_dt(mapping[field])
            if dt is not None:
                return dt.isoformat(), dt
            if mapping[field] not in (None, "", [], {}):
                return str(mapping[field]), None
    return None, None


def extract_evidence(mapping: dict[str, Any]) -> dict[str, Any]:
    evidence: dict[str, Any] = {}
    for key, value in mapping.items():
        if isinstance(value, (str, int, float, bool)):
            evidence[key] = value
        elif isinstance(value, list) and len(value) <= 5:
            evidence[key] = value
        elif isinstance(value, dict) and len(value) <= 5:
            evidence[key] = value
        if len(evidence) >= 8:
            break
    return evidence


# ─── Risk assessment ──────────────────────────────────────────────────────────

def assess_risk(target: str, scope: str, decision: str, excerpt: str) -> tuple[str, list[str]]:
    text = " ".join([target, scope, decision, excerpt]).lower()
    score = 0
    reasons: list[str] = []

    if re.search(r"\b(all|global|always|wildcard|\*|entire|every|root|/|home)\b", text):
        score += 2
        reasons.append("scope appears broad or global")
    if re.search(r"\b(shell|bash|zsh|cmd|powershell|exec|execute|run|command|script)\b", text):
        score += 3
        reasons.append("covers command execution")
    if re.search(r"\b(file|filesystem|read|write|edit|delete|rm|mv|cp|path|directory)\b", text):
        score += 2
        reasons.append("covers filesystem access")
    if re.search(r"\b(http|https|network|browser|fetch|curl|wget|domain|host|url|web)\b", text):
        score += 2
        reasons.append("covers network or web access")
    if re.search(r"\b(mcp|connector|secret|token|credential|env|environment)\b", text):
        score += 3
        reasons.append("touches integrations or sensitive context")
    if re.search(r"\b(deny|blocked|reject|disallow|false)\b", text) and score > 0:
        score -= 2
        reasons.append("stored decision looks deny-like rather than allow-like")
    if not reasons:
        reasons.append("narrow or unclear scope")

    if score >= 5:
        return "high", reasons
    if score >= 3:
        return "medium", reasons
    return "low", reasons


# ─── False-positive filters ───────────────────────────────────────────────────

def is_model_metadata(obj: dict[str, Any]) -> bool:
    """Return True when obj looks like Codex model/service metadata, not an approval record.

    Detection rule: object must have `shell_type` plus at least one of the supporting
    model-definition keys, AND must not contain any approval-oriented key names.
    """
    if not isinstance(obj, dict):
        return False
    keys = set(obj.keys())
    if MODEL_METADATA_REQUIRED_KEY not in keys:
        return False
    if not keys.intersection(MODEL_METADATA_SUPPORTING_KEYS):
        return False
    # If any key looks approval-related, do not skip
    approval_tokens = {"permission", "approval", "allow", "trust", "bypass", "skip", "confirm", "decision"}
    for k in keys:
        if any(tok in k.lower() for tok in approval_tokens):
            return False
    return True


# ─── Explicit bypass-key probe ────────────────────────────────────────────────

def probe_explicit_bypass_keys(
    file_path: Path,
    top_level: dict[str, Any],
    tool: str,
    stale_days: int,
    now: datetime,
) -> list[CandidateRecord]:
    """Directly probe a settings/config file for known approval-bypass keys.

    Returns confidence="high" CandidateRecord objects for each confirmed hit.
    Only non-empty / non-false values are reported (disabled settings are skipped).
    """
    records: list[CandidateRecord] = []
    bypass_defs = CLAUDE_CODE_BYPASS_KEYS if tool == "claude code" else CODEX_BYPASS_KEYS

    for key, value in top_level.items():
        # Skip explicitly disabled or empty settings
        if value is False or value is None or value == "" or value == [] or value == {}:
            continue

        key_def: dict[str, str] | None = bypass_defs.get(key)

        # Fall back to generic pattern matching for unknown schemas
        if key_def is None:
            for pattern in BYPASS_KEY_PATTERNS:
                if pattern.search(key):
                    key_def = {
                        "risk": "medium",
                        "description": f"Key name matches bypass pattern: {key}",
                    }
                    break

        if key_def is None:
            continue

        risk_level = key_def["risk"]
        description = key_def["description"]

        if isinstance(value, bool):
            decision = "allow" if value else "deny"
        elif isinstance(value, list):
            decision = f"allow-like ({len(value)} item(s) pre-approved)"
        elif isinstance(value, str):
            decision = value
        else:
            decision = "configured"

        scope = infer_source_scope(file_path) or "global"

        record = CandidateRecord(
            tool=tool,
            source_file=str(file_path),
            source_format="json",
            record_path=f"$.{key}",
            matched_score=10,
            confidence="high",
            target=key,
            scope=scope,
            decision=decision,
            reason=description,
            updated_at=None,
            last_used_at=None,
            risk_level=risk_level,
            risk_reasons=[description],
            stale=False,  # live config — do not auto-mark stale without a timestamp
            evidence={key: value},
            raw_excerpt=compact_json({key: value}),
            source_kind="config",
        )
        records.append(record)

    return records


# ─── Record building ──────────────────────────────────────────────────────────

def build_record(
    tool: str,
    source_file: str,
    source_format: str,
    record_path: str,
    mapping: dict[str, Any],
    stale_days: int,
    now: datetime,
) -> CandidateRecord:
    target = extract_value(mapping, TARGET_FIELDS)
    scope = extract_scope(mapping)
    source_path = Path(source_file)
    if is_project_settings_file(source_path):
        scope = "project"
    elif not scope:
        scope = infer_source_scope(source_path) or ""
    decision = extract_decision(mapping)
    reason = extract_value(mapping, REASON_FIELDS)
    updated_at, updated_dt = extract_time(mapping, [f for f in TIME_FIELDS if "updated" in f or "created" in f or f == "timestamp"])
    last_used_at, last_used_dt = extract_time(mapping, [f for f in TIME_FIELDS if "used" in f] + ["last_accessed_at", "lastAccessedAt"])
    evidence = extract_evidence(mapping)
    raw_excerpt = compact_json(mapping)
    risk_level, risk_reasons = assess_risk(target, scope, decision, raw_excerpt)
    ref_dt = last_used_dt or updated_dt
    source_kind_local = classify_source_kind(Path(source_file))

    stale = False
    if ref_dt is not None:
        stale = (now - ref_dt).days >= stale_days
    elif risk_level != "low" and source_kind_local not in ("config", "config-like"):
        # Auto-mark stale only for non-config sources without timestamps
        stale = True

    return CandidateRecord(
        tool=tool,
        source_file=source_file,
        source_format=source_format,
        record_path=record_path,
        matched_score=candidate_score(mapping, source_file),
        confidence="low",  # overridden by caller
        target=target,
        scope=scope,
        decision=decision,
        reason=reason,
        updated_at=updated_at,
        last_used_at=last_used_at,
        risk_level=risk_level,
        risk_reasons=risk_reasons,
        stale=stale,
        evidence=evidence,
        raw_excerpt=raw_excerpt,
        source_kind=source_kind_local,
    )


# ─── Collection ───────────────────────────────────────────────────────────────

def collect_records(
    file_path: Path,
    stale_days: int,
    now: datetime,
) -> tuple[list[CandidateRecord], list[str]]:
    # Skip known false-positive filenames
    if file_path.name.lower() in KNOWN_FP_FILENAMES:
        return [], []

    loaded_items, source_format, error = load_json_file(file_path)
    warnings: list[str] = []
    if error:
        warnings.append(f"{file_path}: {error}")
        return [], warnings

    tool = infer_tool(file_path)
    source_kind = classify_source_kind(file_path)
    records: list[CandidateRecord] = []
    explicit_paths: set[str] = set()

    # High-confidence explicit probe for config/settings files
    if source_kind in ("config", "config-like") and source_format == "json" and loaded_items:
        top_level = loaded_items[0]
        if isinstance(top_level, dict):
            explicit_records = probe_explicit_bypass_keys(file_path, top_level, tool, stale_days, now)
            records.extend(explicit_records)
            explicit_paths = {r.record_path for r in explicit_records}

    # Heuristic scan (excludes paths already found by explicit probe)
    for root_index, item in enumerate(loaded_items):
        root_prefix = "$" if source_format == "json" else f"$[{root_index}]"
        for record_path, node in iter_nodes(item, root_prefix):
            if not isinstance(node, dict):
                continue
            if record_path in explicit_paths:
                continue
            if is_model_metadata(node):
                continue
            score = candidate_score(node, file_path.name)
            if score < 5:
                continue
            rec = build_record(tool, str(file_path), source_format, record_path, node, stale_days, now)
            rec.confidence = "medium" if (source_kind in ("config", "config-like") and rec.matched_score >= 8) else "low"
            records.append(rec)
            if len(records) >= MAX_RECORDS:
                return records, warnings

    return records, warnings


# ─── Output helpers ───────────────────────────────────────────────────────────

def sort_records(records: list[CandidateRecord]) -> list[CandidateRecord]:
    risk_rank = {"high": 0, "medium": 1, "low": 2}
    confidence_rank = {"high": 0, "medium": 1, "low": 2}
    return sorted(
        records,
        key=lambda r: (
            risk_rank.get(r.risk_level, 9),
            confidence_rank.get(r.confidence, 9),
            not r.stale,
            -(r.matched_score or 0),
            r.source_file,
            r.record_path,
        ),
    )


def make_labels(record: "CandidateRecord", language: str) -> dict[str, str]:
    """Return display-ready localized strings for a single record.

    Raw enum values (scope, risk_level, confidence, decision) stay unchanged in
    the parent record; this dict adds human-readable equivalents under "labels".
    Falls back to the raw value or the language-appropriate "unknown" string.
    """
    lang = language if language in LABELS else "en"
    vocab = LABELS[lang]
    unknown = _UNKNOWN_LABEL[lang]

    # scope: keyword ("global"/"project") or a filesystem path
    scope_raw = record.scope or ""
    scope_label = vocab["scope"].get(scope_raw, scope_raw if scope_raw else unknown)

    # decision: try exact match, then prefix match (handles "allow-like (3 items)")
    decision_raw = record.decision or ""
    decision_label = vocab["decision"].get(decision_raw)
    if decision_label is None:
        for key, val in vocab["decision"].items():
            if decision_raw.startswith(key):
                decision_label = val
                if "(" in decision_raw:
                    paren = decision_raw[decision_raw.index("("):]
                    decision_label = f"{val} {paren}"
                break
    if decision_label is None:
        decision_label = decision_raw if decision_raw else unknown

    return {
        "scope": scope_label,
        "risk_level": vocab["risk"].get(record.risk_level, unknown),
        "confidence": vocab["confidence"].get(record.confidence, unknown),
        "decision": decision_label,
        "stale": _YES_LABEL[lang] if record.stale else _NO_LABEL[lang],
        "last_used_at": record.last_used_at or unknown,
        "updated_at": record.updated_at or unknown,
    }


def render_summary(records: list[CandidateRecord]) -> dict[str, Any]:
    by_tool = Counter(record.tool for record in records)
    by_risk = Counter(record.risk_level for record in records)
    by_confidence = Counter(record.confidence for record in records)
    stale_count = sum(1 for record in records if record.stale)
    return {
        "total_records": len(records),
        "by_tool": dict(by_tool),
        "by_risk": dict(by_risk),
        "by_confidence": dict(by_confidence),
        "stale_records": stale_count,
    }


def serialize_record(record: CandidateRecord, language: str = "en") -> dict[str, Any]:
    return {
        "tool": record.tool,
        "source_file": record.source_file,
        "source_format": record.source_format,
        "record_path": record.record_path,
        "matched_score": record.matched_score,
        "confidence": record.confidence,
        "target": record.target,
        "scope": record.scope,
        "decision": record.decision,
        "reason": record.reason,
        "updated_at": record.updated_at,
        "last_used_at": record.last_used_at,
        "risk_level": record.risk_level,
        "risk_reasons": record.risk_reasons,
        "stale": record.stale,
        "evidence": record.evidence,
        "raw_excerpt": record.raw_excerpt,
        "source_kind": record.source_kind,
        "labels": make_labels(record, language),
    }


# ─── Entry point ──────────────────────────────────────────────────────────────

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Collect candidate 'Don't Ask Again' records from Claude Code and Codex settings files."
    )
    parser.add_argument(
        "--roots", nargs="*",
        help="Directories or files to scan. Defaults to common Claude/Codex locations under $HOME.",
    )
    parser.add_argument(
        "--project-roots", nargs="+",
        help="Directories to recurse for project-local .claude/settings.local.json files and merge into scan targets.",
    )
    parser.add_argument(
        "--stale-days", type=int, default=90,
        help="Mark a record stale when last-used or last-updated is older than this many days.",
    )
    parser.add_argument(
        "--max-depth", type=int, default=5,
        help="Maximum directory depth to walk under each root.",
    )
    parser.add_argument(
        "--output",
        help="Write normalized JSON output to this path.",
    )
    parser.add_argument(
        "--include-session-logs", action="store_true",
        help="Include session JSONL and telemetry-like logs (produces many false positives).",
    )
    parser.add_argument(
        "--language", choices=["ja", "en", "auto"], default="ja",
        help="Report language hint stored in output metadata (ja / en / auto). Default: ja.",
    )
    args = parser.parse_args()

    roots = expand_roots(args.roots if args.roots else DEFAULT_ROOTS)
    project_roots = expand_roots(args.project_roots) if args.project_roots else []
    project_files = discover_project_settings_files(project_roots, max_depth=args.max_depth)
    root_files = discover_files(roots, max_depth=args.max_depth, include_session_logs=args.include_session_logs)
    files = merge_discovered_files(project_files, root_files)
    now = datetime.now(timezone.utc)

    warnings: list[str] = []
    all_records: list[CandidateRecord] = []
    for file_path in files:
        recs, file_warnings = collect_records(file_path, stale_days=args.stale_days, now=now)
        warnings.extend(file_warnings)
        all_records.extend(recs)

    deduped: dict[tuple[str, str, str, str], CandidateRecord] = {}
    for record in all_records:
        key = record.dedupe_key()
        existing = deduped.get(key)
        if existing is None or record.matched_score > existing.matched_score:
            deduped[key] = record

    records = sort_records(list(deduped.values()))
    payload = {
        "generated_at": now.isoformat(),
        "report_language": args.language,
        "roots_scanned": [str(root) for root in roots],
        "files_scanned": [str(path) for path in files],
        "summary": render_summary(records),
        "records": [serialize_record(record, args.language) for record in records],
        "warnings": warnings,
        "notes": [
            "Collector uses explicit key probing (confidence=high) plus heuristics (confidence=medium/low).",
            "Missing records mean 'not confidently detected', not 'definitely absent'.",
            f"Stale threshold: {args.stale_days} days. Config files without timestamps are not auto-marked stale.",
            (
                "Session logs and telemetry-like JSONL files are skipped by default; "
                "use --include-session-logs for a deeper but noisier scan."
                if not args.include_session_logs else
                "Session logs were included; expect more false positives from runtime transcripts."
            ),
        ],
    }
    if project_roots:
        payload["project_roots_scanned"] = [str(root) for root in project_roots]

    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
