# インストールして待ち行列を表示する

[English](start.md)

プラグインを導入すると、Agents サイドバーに[対応したい順](how-it-works.ja.md#status)でエージェントが並びます。

## 必要な環境

- Linux、Herdr 0.9.5 以降、Python 3.11 以降。

## 設定と確認の手順

1. プラグインをインストールします。

   ```sh
   herdr plugin install impactaky/herdr-agent-queue -y
   ```

2. 今すぐ並び順を適用します。以後は Herdr が起動するたびに適用します。

   ```sh
   herdr plugin action invoke agent-queue.apply
   ```

3. 先頭に移る top キーを Herdr の `config.toml` に追加します。

   ```toml
   [[keys.command]]
   key = "ctrl+shift+option+right"
   type = "plugin_action"
   command = "agent-queue.top"
   ```

4. キー設定を読み込みます。

   ```sh
   herdr server reload-config
   ```

5. Agents サイドバーで blocked、done、idle の順に並ぶことを確認します。top キーを押すと先頭のエージェントにフォーカスが移ります。
