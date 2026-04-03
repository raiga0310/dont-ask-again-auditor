# Don't Ask Again Auditor / Don't Ask Again Auditor

## 日本語

### 概要

`dont-ask-again-auditor` は、Claude Code と Codex のローカル設定ファイルを走査し、`Don't Ask Again` 相当の永続的な承認・確認スキップ設定を監査する Skill です。
手動実行を前提とし、Markdown 形式の監査レポートを生成します。

この Skill は、次のような状況で使うことを想定しています。

* Claude Code や Codex で、確認ダイアログをスキップする設定が残っていないか確認したい
* `allowedTools`、`trustedTools`、`skipDangerousModePermissionPrompt` などの永続設定を見直したい
* session log ではなく、実際の設定ファイルに近い情報だけを優先的に監査したい
* チームや個人環境で、承認バイパス設定の棚卸しをしたい

### できること

* `~/.claude`、`~/.codex`、`~/.config/claude`、`~/.config/codex` などの既定ルートを走査
* `--project-roots` で指定したリポジトリ / 作業ディレクトリ配下を再帰走査し、`.claude/settings.local.json` を追加で収集
* Claude Code / Codex の設定ファイルから、承認バイパスや事前承認に関するキーを抽出
* 検出結果を `high / medium / low` の confidence 付きで整理
* 永続設定とヒューリスティック検出結果を分けてレポート
* `ja / en / auto` のレポート言語切替
* 既知の誤検知候補を除外して、ノイズを抑制

### 検出対象の例

* `skipDangerousModePermissionPrompt`
* `allowedTools`
* `trustedTools`
* `permissions`
* `bypass` / `skip` / `always_allow` / `remember` 系のキー

### 既定で除外するもの

* session JSONL
* telemetry
* `models_cache.json`
* 認証トークンファイル
* model metadata / cache / `etag` / `fetched_at` など、承認設定と無関係な情報

### 使い方

Claude Code で Skill を呼び出し、監査を依頼します。

例:

```text
Claude Code と Codex の Don't Ask Again 相当の設定を監査して、日本語で Markdown レポートにして
```

英語で出したい場合:

```text
Audit my Claude Code and Codex persistent approval bypass settings and write the report in English.
```

CLI で直接 collector を実行する場合:

```bash
python3 scripts/collect_audit_targets.py --output /tmp/dont-ask-again-audit.json --language ja
python3 scripts/collect_audit_targets.py --output /tmp/dont-ask-again-audit-en.json --language en
python3 scripts/collect_audit_targets.py --project-roots ~/dev ~/work --output /tmp/dont-ask-again-audit.json --language ja
```

`--project-roots` を指定すると、見つかった `.claude/settings.local.json` は監査対象に追加され、検出結果では project scope として扱います。

session log まで含めて深掘りしたい場合:

```bash
python3 scripts/collect_audit_targets.py --output /tmp/dont-ask-again-audit.json --language ja --include-session-logs
```

### 出力内容

レポートには通常、次のセクションが含まれます。

* サマリー
* 対象範囲と方法
* 検出結果（永続設定）
* 検出結果（ヒューリスティック）
* 除外済み / 誤検知候補
* 優先確認リスト
* 推奨アクション
* 付録

### 設計方針

* **false positive を減らすことを優先**します
* session log は既定で除外します
* ファイル名よりも、**キー名と値の組み合わせ**を重視します
* 明示的な設定キーは high confidence として扱います
* 未知スキーマへの対応はヒューリスティックで補完しますが、断定しすぎないようにします

### 注意

* `検出なし` は `設定が存在しない` ことを保証しません
* ツールやバージョン差分により、保存形式が変わる場合があります
* session log を含めると検出件数は増えますが、誤検知も大きく増えます
* 設定変更前にはバックアップを取ることを推奨します

### 推奨配置

Claude Code の個人用 Skill として使う場合:

```text
~/.claude/skills/dont-ask-again-auditor/
```

### ファイル構成

```text
 dont-ask-again-auditor/
 ├── SKILL.md
 ├── scripts/
 │   └── collect_audit_targets.py
 └── references/
     ├── audit-rules.md
     ├── report-template-ja.md
     └── report-template-en.md
```

---

## English

### Overview

`dont-ask-again-auditor` is a Skill for auditing persistent approval-bypass and confirmation-skip settings in local Claude Code and Codex configuration files.
It is designed for manual use and generates a Markdown audit report.

Use this Skill when you want to:

* check whether persistent "Don't Ask Again"-like settings are still present
* review settings such as `allowedTools`, `trustedTools`, `permissions`, or `skipDangerousModePermissionPrompt`
* focus on config-like files instead of noisy runtime session logs
* periodically review approval-bypass behavior in personal or team environments

### What it does

* scans default roots such as `~/.claude`, `~/.codex`, `~/.config/claude`, and `~/.config/codex`
* recursively walks repo / worktree roots passed with `--project-roots` and adds `.claude/settings.local.json` files to the scan
* inspects Claude Code / Codex config-like files for stored approval-bypass signals
* classifies findings with `high / medium / low` confidence
* separates persistent config findings from heuristic findings
* supports `ja / en / auto` report language selection
* suppresses known false positives by default

### Example signals it looks for

* `skipDangerousModePermissionPrompt`
* `allowedTools`
* `trustedTools`
* `permissions`
* approval-related keys such as `bypass`, `skip`, `always_allow`, and `remember`

### Excluded by default

* session JSONL logs
* telemetry artifacts
* `models_cache.json`
* auth token files
* model metadata / cache-like fields such as `etag` or `fetched_at`

### Usage

Invoke the Skill in Claude Code and ask it to audit your local configuration.

Example:

```text
Audit my Claude Code and Codex persistent approval bypass settings and write the report in English.
```

For Japanese output:

```text
Claude Code と Codex の Don't Ask Again 相当の設定を監査して、日本語で Markdown レポートにして
```

To run the collector directly:

```bash
python3 scripts/collect_audit_targets.py --output /tmp/dont-ask-again-audit.json --language ja
python3 scripts/collect_audit_targets.py --output /tmp/dont-ask-again-audit-en.json --language en
python3 scripts/collect_audit_targets.py --project-roots ~/dev ~/work --output /tmp/dont-ask-again-audit.json --language en
```

When `--project-roots` is provided, any discovered `.claude/settings.local.json` files are merged into the scan and treated as project-scoped findings.

To include session logs for deeper investigation:

```bash
python3 scripts/collect_audit_targets.py --output /tmp/dont-ask-again-audit.json --language en --include-session-logs
```

### Report structure

The report typically includes:

* Summary
* Scope and method
* Findings (Persistent Config)
* Findings (Heuristic)
* Excluded / Likely False Positives
* Priority review list
* Recommended actions
* Appendix

### Design principles

* **Prefer lower false positives over broader recall**
* exclude session logs by default
* rely more on **key + value combinations** than file names alone
* treat explicit config keys as high-confidence findings
* use heuristics only as a fallback for unknown schemas

### Notes

* `No findings` does not guarantee that no stored approvals exist
* storage formats may change across versions or environments
* including session logs increases recall, but also greatly increases false positives
* back up your settings before modifying them

### Recommended location

For personal Claude Code usage:

```text
~/.claude/skills/dont-ask-again-auditor/
```

### File layout

```text
 dont-ask-again-auditor/
 ├── SKILL.md
 ├── scripts/
 │   └── collect_audit_targets.py
 └── references/
     ├── audit-rules.md
     ├── report-template-ja.md
     └── report-template-en.md
```
