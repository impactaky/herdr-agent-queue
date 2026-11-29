# エージェントへの対応を後回しにする

[English](snooze.md)

## 始める前に

- [プラグインをインストールします](start.ja.md)。

## スヌーズの設定と使い方

1. スヌーズキーを `config.toml` に追加します。

   ```toml
   [[keys.command]]
   key = "prefix+m"
   type = "plugin_action"
   command = "agent-queue.snooze"
   ```

2. サイドバーに解除時刻を表示するには、`[ui.sidebar.agents]` の行に `$agent_queue_snoozed` トークンを追加します。

   ```toml
   rows = [["state_icon", "tab", { token = "$agent_queue_snoozed", fg = "#7a716a" }], ["workspace"]]
   ```

3. キー設定と表示設定を読み込みます。

   ```sh
   herdr server reload-config
   ```

4. 後回しにしたいエージェントにフォーカスを移し、スヌーズキーを押します。そのエージェントは[スヌーズが終わるまで](how-it-works.ja.md#snooze)末尾に下がり、新しい先頭にフォーカスが移ります。
5. スヌーズした行に `z 14:35` のように `z` と解除時刻が並ぶことを確認します。

## 早めに解除するには？　次回から長くするには？

1. 今すぐ解除するには、そのエージェントにフォーカスを移し、もう一度スヌーズキーを押します。
2. 時間を延ばすには、[プラグインの設定](reference.ja.md#settings)に `snooze_minutes = 60` と書きます。次のスヌーズから有効です。
