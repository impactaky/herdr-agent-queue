# 並び順を変える

[English](change-the-order.md)

状態の優先順位や、[同じ状態のときに何を先に比べるか](how-it-works.ja.md#status)を変更できます。

## 始める前に

- [プラグインをインストールします](start.ja.md)。

## 設定と確認の手順

1. プラグインの設定ディレクトリを確認します。

   ```sh
   herdr plugin config-dir agent-queue
   ```

2. そのディレクトリの `config.toml` に並び順を書きます。この例では作業中のエージェントを作業が終わったものより上に置き、比較項目からスペースを外します。

   ```toml
   status_order = ["blocked", "working", "done", "idle", "unknown"]
   then = ["tab", "recent"]
   ```

3. 並び順を適用します。

   ```sh
   herdr plugin action invoke agent-queue.apply
   ```

4. ログで結果を確認します。

   ```sh
   herdr plugin log list --plugin agent-queue
   ```

   最新の `apply` に `succeeded` と表示されれば完了です。設定ファイルに誤りがあると、ログにエラーが出て元の並び順が続きます。[設定項目ごとの指定方法](reference.ja.md#settings)も参照してください。
