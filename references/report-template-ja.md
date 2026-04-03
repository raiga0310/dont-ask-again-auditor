# 日本語レポートテンプレート

必要に応じて表現は調整してよいが、構成はできるだけ維持する。

## ローカライズされた列挙値の使い方

collector スクリプトが出力する JSON の各レコードには `labels` オブジェクトが含まれる。
表のセル値・本文・優先確認リストでは、生の英語値（`global`、`high` 等）ではなく
`labels.*` フィールドを使うこと。

| JSONフィールド | 使う表示値 | 例 |
|---|---|---|
| `scope` | `labels.scope` | グローバル / プロジェクト / （パス文字列） |
| `risk_level` | `labels.risk_level` | 高 / 中 / 低 |
| `confidence` | `labels.confidence` | 高 / 中 / 低 |
| `decision` | `labels.decision` | 許可 / 拒否 / 許可相当 / 拒否相当 / 設定済み |
| `stale` | `labels.stale` | はい / いいえ |
| `last_used_at` | `labels.last_used_at` | タイムスタンプ文字列 または 不明 |

---

# Don't Ask Again 監査レポート

## サマリー

- 走査対象ルート: [...]
- 走査ファイル数: N
- 検出レコード数: N（信頼度 高 / 中 / 低）
- ツール別件数: Claude Code: N / Codex: N
- リスク別件数: 高: N / 中: N / 低: N
- stale 件数: N

## 対象範囲と方法

- 既定ルートを使ったか、ユーザー指定のルートを使ったかを書く
- 検出は2トラック: 明示的キープローブ（信頼度 高）+ ヒューリスティック（中 / 低）
- session log は既定で除外。深掘り時は `--include-session-logs` で追加可能
- stale 判定しきい値を日数で書く（設定ファイルはタイムスタンプ不在でも stale 扱いにしない）
- 信頼度に影響する警告や parse failure があれば書く

## 検出結果（永続設定）

信頼度 高 の項目を最優先で載せる。

| ツール | キー / 対象 | スコープ | 決定 | 最終利用 | リスク | 信頼度 | 推奨対応 | 根拠 |
|---|---|---|---|---|---|---|---|---|

ガイド:
- 各セルの値は `labels.*` から取る（グローバル / 許可 / 高 など）
- `根拠` は短く保つ（ソースファイルとキー名のみ）
- `labels.*` に値がない場合のみ `不明` を使う
- config 由来か session log 由来かが分かるなら添える

## 検出結果（ヒューリスティック）

信頼度 中 / 低 の項目をここに分けて載せる。
件数が少なければ上のテーブルに信頼度列を追加して一本化してよい。

## 除外済み / 誤検知候補

collector が自動除外したファイルや、明らかに誤検知と判断された項目を書く。

例:
- `~/.codex/models_cache.json` — Codex モデル定義（`shell_type` フィールドが偽陽性を引き起こすため既定除外）
- session JSONL — ランタイムの会話履歴（永続設定ではない）

## 優先確認リスト

次のいずれかに当てはまる項目だけを載せる:
- リスク 高、または
- stale（はい）、または
- スコープや理由が不明瞭

各項目について、なぜここに入ったかを 1 行で書く。

## 推奨アクション

### 早めに解除または再確認

### owner や理由を記録

### 維持して後で見直し

### 修正スニペット

変更が必要な項目について、**対象キーだけを書き換える最小コマンド**を示す。
設定ファイル全体を貼り直すのは避け、jq / python3 による差分適用を優先する。

まず安全のためバックアップを取ること:

```bash
cp ~/.claude/settings.json ~/.claude/settings.json.bak
```

**jq がある場合（推奨）**

キーを `false` に変更:

```bash
jq '.skipDangerousModePermissionPrompt = false' \
  ~/.claude/settings.json > /tmp/_s.json \
  && mv /tmp/_s.json ~/.claude/settings.json
```

キーを削除（デフォルト動作に戻す）:

```bash
jq 'del(.skipDangerousModePermissionPrompt)' \
  ~/.claude/settings.json > /tmp/_s.json \
  && mv /tmp/_s.json ~/.claude/settings.json
```

**jq がない場合（python3 フォールバック）**

```bash
python3 - <<'EOF'
import json, pathlib
p = pathlib.Path("~/.claude/settings.json").expanduser()
d = json.loads(p.read_text())
d.pop("skipDangerousModePermissionPrompt", None)
p.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
EOF
```

上記の `skipDangerousModePermissionPrompt` を実際の対象キー名に置き換えて使う。
`= false` か `del(...)` かは対象設定の意味に合わせて選択する。

## 付録

- warnings / parse failures
- collector が検出できなかった可能性（スキーマバージョン差異など）
- 誤検知や見逃しの可能性
- 手動確認コマンド（必要な場合）
