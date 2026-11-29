# herdr-agent-queue

[English](README.md)

Herdr の Agents サイドバーを「次に見る agent の待ち行列」の順に並べる plugin です。並びを順にたどるキー操作も付きます。

既定の並び:

1. **blocked**: 承認や質問への回答を待っている
2. **done**: ターンが終わったが、まだ見ていない
3. **idle**: 終わった結果をもう見た。done の agent に focus すると idle になる
4. **working**
5. **unknown**: herdr が状態を判定できない

同じ status の中では、space の順、tab の今の左右の位置、状態が変わった新しい順に並びます。

- Python 3.11 以上の標準ライブラリだけで動きます。
- Linux と Herdr 0.9.5 以降が必要です。

## インストール

```bash
herdr plugin install impactaky/herdr-agent-queue
# ローカルの checkout から入れる場合
herdr plugin link /absolute/path/to/herdr-agent-queue --enabled
```

plugin は herdr の起動のたびに並びを設定します。有効になっている間は `ui.agent_panel_sort` の代わりにこの並びが使われます。

## キー

移動の操作が 3 つあります（ほかに設定を反映する `apply` があります）。使うものを Herdr の `config.toml` でキーに割り当ててください。

```toml
[[keys.command]]
key = "ctrl+shift+option+right"
type = "plugin_action"
command = "agent-queue.top"
description = "focus the top agent"

[[keys.command]]
key = "ctrl+shift+option+down"
type = "plugin_action"
command = "agent-queue.next"

[[keys.command]]
key = "ctrl+shift+option+up"
type = "plugin_action"
command = "agent-queue.prev"
```

| 操作 | 動き |
|---|---|
| `top` | 先頭の agent に focus します。押し続けると待ち行列を順に片付けられます。開いた done の agent は idle になって下へ移るからです |
| `next` / `prev` | 今の agent の次・前の agent に focus します。端まで行くと反対の端に戻ります |

| `snooze` | focus している agent を脇へ置き、新しい先頭に focus します。snooze 中の agent で実行すると snooze を解きます |

done の agent に focus するとその agent は idle になり、並びの下へ移ります。`next` を押すたびに並べ直すと、agent を飛ばしたり同じ agent を 2 回出したりします。そこで、focus が直前の `top`/`next`/`prev` で移した先にある間は、その時の並びを使い続けます。ほかの場所に focus したら、次に押したときに並べ直します。

## snooze

agent があなたの対応を待っているのに今は手を付けられない、というときに使います。人の返事待ちや、今は時間が取れない場合です。agent は並びの最後、ほかのどの agent よりも下に移り、次のどちらかが起きるまでそこにいます。

- `snooze_minutes`（既定 30 分）が経つ
- agent の状況が変わる。終わった、質問してきた、新しい仕事が来た、別のターンが完了した、などです。見たことで done から idle に変わるのは含みません

つまり snooze した agent は、新しく見るものができたら自分で戻ってきます。

いつ戻るかを表示したいときは、サイドバーの行に `$agent_queue_snoozed` トークンを足します。snooze 中だけ値が入ります（例: `z 14:35`）。

```toml
[ui.sidebar.agents]
rows = [
  ["state_icon", "tab", { token = "$agent_queue_snoozed", fg = "#7a716a" }],
  ["workspace"],
]
```

snooze の状態は plugin の state ディレクトリに保存されるので、herdr を再起動しても残ります。

## 設定

plugin の設定ディレクトリ（`$HERDR_PLUGIN_CONFIG_DIR`。通常は `~/.config/herdr/plugins/config/agent-queue/`）に `config.toml` を置きます。どのキーも省略できます。既定値は [`config.example.toml`](config.example.toml) にあります。

```toml
# 5 つの status を 1 回ずつ並べる。done と idle は隣り合わせにする。
status_order = ["blocked", "done", "idle", "working", "unknown"]

# status が同じときの並べ方。優先度の高い順に書く。使える値:
#   workspace  サイドバーの space の順
#   tab        space の中での tab の今の左右の位置
#   recent     状態が変わった新しい順
#   oldest     状態が変わった古い順
then = ["workspace", "tab", "recent"]

# snooze で脇へ置く時間（分、1〜1440）
snooze_minutes = 30

# $agent_queue_snoozed の表示。戻る時刻を strftime の書式で書く
snooze_label = "z %H:%M"
```

変更を反映するには、`apply` 操作（`herdr plugin action invoke agent-queue.apply`）を実行するか、herdr を再起動してください。plugin を無効にしてから有効に戻しても startup は走りません。ファイルの内容が不正な場合は、エラーをログに出して何も変えません。

## 仕組み

Herdr の `agent.view.set` は、組み込みのフィールドと pane のトークンで並べ替えられます。並べ替えに使う値のうち 3 つは組み込みにないので、plugin がトークン（source `agent-queue`）として持ち、pane と tab のイベントのたびに更新します。

- `agent_queue_snooze`: snooze 中は `1`、それ以外は `0` です。最初に並べ替えます。期限が来ると裏のプロセスが起きて sync します。ほかの sync のたびにも、期限が切れていないかを確かめます。
- `agent_queue_status`: status のグループの順位です。組み込みの `status` は名前順にしか並ばないので、好きな順序を表せません。done と idle は同じグループにしています。サイドバーは「見たかどうか」をクライアントごとに持つからです。グループの中は組み込みの `status` で並べるので、done と idle の分かれ方はクライアントごとに正しく出ます。
- `agent_queue_tab`: space の中での tab の位置です。組み込みの `tab_order` は作成時に決まった tab 番号を使うので、tab を動かしても並びが変わりません。

`agent.list` は view の並びを無視します。そこで `top`、`next`、`prev` は、view の並べ替えを作るのと同じキー表を使い、今の状態から同じ並びを組み直します。

制約:

- トークンは、変化のきっかけになったイベントから少し遅れて更新されます。状態が変わった直前の agent が、少しの間だけ元の位置に残ることがあります。
- `top`、`next`、`prev` はサーバーが持つ done/idle を見ます。サイドバーの done/idle はクライアントごとです。2 つ目のクライアントで agent を見ると、両者がずれることがあります。

## 開発

```bash
python3 -B -m unittest discover -s tests
```

テストは偽の host を使います。本物の Herdr の socket には接続しません。

## ライセンス

MIT
