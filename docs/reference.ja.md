# リファレンス

[English](reference.md)

## キーに割り当てる操作

Herdr の `config.toml` で `type = "plugin_action"` と `command = "agent-queue.<id>"` を指定します。`<id>` には次の操作名が入ります。

- `top` は毎回並べ直し、先頭のエージェントにフォーカスを移します。すべてスヌーズ中なら、その中の先頭に移ります。
- `next` は次のエージェントに移り、末尾からは先頭に戻ります。直前の操作で移った先にフォーカスがある間は、そのときの順序を保ちます。
- `prev` は `next` と同じ順序を逆向きにたどります。
- `snooze` はフォーカス中のエージェントをスヌーズし、新しい先頭に移ります。すでにスヌーズ中なら解除します。
- `dismiss` はフォーカス中の done または idle のエージェントを片付け済みにし、新しい先頭に移ります。すでに片付け済みなら、フォーカスを動かさずに未処理へ戻します。フォーカス中のペインにエージェントがいない、done でも idle でもない、`completion_seq` がないときは、何も変えず終了 status 1 で終わります。
- `apply` は並び順を適用し、トークンを更新します。`status_order` または `then` を変えたら実行してください。プラグインを有効にし直すだけでは反映されません。初回を除き、idle のエージェントを片付け済みにはしません。

<a id="pending"></a>

## 未処理と片付け済み

状態が done または idle で `completion_seq` を持つエージェントは、プラグインの状態ディレクトリの `dismissed.json` に現在の `completion_seq` と一致する `{pane_id: completion_seq}` が記録されていなければ未処理です。次のターンが終わると `completion_seq` が進むので、自動的にまた未処理になります。未処理は片付け済みより先に並び、それぞれの中では done が idle より先です。存在しないペインの記録は捨てます。

Herdr の server が起動するたびに、プラグインの `startup` コマンドが並び順の適用とトークンの更新を行い、`completion_seq` を持つ idle のエージェントを片付け済みとして記録します。done のエージェントは未処理のまま残ります。`dismissed.json` がまだ存在しないときの初回実行でも同じ初期化を行います。それ以降の `apply` は、未処理の idle エージェントを片付け済みにしません。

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
- `agent_queue_pending` は done または idle で未処理なら `0`、それ以外なら `1` です。状態グループの後、組み込みの状態の前に並べるので、未処理が片付け済みより先になります。
- `agent_queue_tab` はスペース内のタブの位置を先頭ゼロ埋めで表します。

## 制約

- プラグインを有効にしている間は、プラグインの並び順が `ui.agent_panel_sort` に優先します。
- サイドバーの表示は状態の変化から少し遅れて更新されます。
- Herdr はクライアントごとに done と idle を区別します。`top`、`next`、`prev` はサーバー側の状態に従うため、別のクライアントでの表示とずれることがあります。
- スヌーズの状態はプラグインの状態ディレクトリに保存され、再起動後も続きます。片付け済みの記録も同じディレクトリの `dismissed.json` に保存します。
- 対応 OS は Linux のみです。
