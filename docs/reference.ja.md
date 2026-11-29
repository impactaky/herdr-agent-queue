# リファレンス

[English](reference.md)

## キーに割り当てる操作

Herdr の `config.toml` で `type = "plugin_action"` と `command = "agent-queue.<id>"` を指定します。`<id>` には次の操作名が入ります。

- `top` は毎回並べ直し、先頭のエージェントにフォーカスを移します。すべてスヌーズ中なら、その中の先頭に移ります。
- `next` は次のエージェントに移り、末尾からは先頭に戻ります。直前の操作で移った先にフォーカスがある間は、そのときの順序を保ちます。
- `prev` は `next` と同じ順序を逆向きにたどります。
- `snooze` はフォーカス中のエージェントをスヌーズし、新しい先頭に移ります。すでにスヌーズ中なら解除します。
- `apply` は並び順を適用し、トークンを更新します。`status_order` または `then` を変えたら実行してください。プラグインを有効にし直すだけでは反映されません。

<a id="settings"></a>

## プラグインの設定

`herdr plugin config-dir agent-queue` が表示するディレクトリの `config.toml` に書きます。どの項目も省略できます。スヌーズの設定は次のスヌーズから有効です。それ以外の設定は `apply` で反映します。

- `status_order`（既定は `["blocked", "done", "idle", "working", "unknown"]`）は状態の優先順位です。各状態を1回ずつ指定し、done と idle は隣り合わせにします。
- `then`（既定は `["workspace", "tab", "recent"]`）は状態が同じときに比べる項目を優先順に並べます。`workspace` はスペース順、`tab` は現在のタブの位置、`recent` は状態の変化が新しい順、`oldest` は古い順です。`recent` と `oldest` はどちらか一方だけを指定できます。
- `snooze_minutes`（既定は `30`）はスヌーズする時間です。1〜1440分の範囲で指定します。
- `snooze_label`（既定は `"z %H:%M"`）は `$agent_queue_snoozed` に表示する解除時刻の strftime 書式です。

## ペインのトークン

プラグインは次のトークンに値を書き込みます。source は `agent-queue` です。表示用のトークンは `agent_queue_snoozed` だけです。

- `agent_queue_snoozed` はスヌーズ中に解除時刻を示します。それ以外のときは値を持ちません。
- `agent_queue_snooze` はスヌーズ中なら `1`、それ以外なら `0` です。
- `agent_queue_status` は状態グループの順位を先頭ゼロ埋めで表します。
- `agent_queue_tab` はスペース内のタブの位置を先頭ゼロ埋めで表します。

## 制約

- プラグインを有効にしている間は、プラグインの並び順が `ui.agent_panel_sort` に優先します。
- サイドバーの表示は状態の変化から少し遅れて更新されます。
- Herdr はクライアントごとに done と idle を区別します。`top`、`next`、`prev` はサーバー側の状態に従うため、別のクライアントでの表示とずれることがあります。
- プラグインはスヌーズの状態をプラグインの状態ディレクトリに保存します。スヌーズは再起動後も続きます。
- 対応 OS は Linux のみです。
