# 待ち行列を順に片付ける

[English](clear-the-queue.md)

## 始める前に

- [プラグインをインストールし、top キーを設定します](start.ja.md)。

## 先頭のエージェントに繰り返し移る

1. top キーを押して先頭のエージェントに移ります。
2. 質問に答えるか結果を読んでから、もう一度 top キーを押します。対応済みのエージェントが先頭に来たら完了です。

## 一覧を順にたどる

1. next キーと prev キーを `config.toml` に追加します。

   ```toml
   [[keys.command]]
   key = "prefix+]"
   type = "plugin_action"
   command = "agent-queue.next"

   [[keys.command]]
   key = "prefix+["
   type = "plugin_action"
   command = "agent-queue.prev"
   ```

2. キー設定を読み込みます。

   ```sh
   herdr server reload-config
   ```

3. next キーを押すと次のエージェントに移ります。末尾で押すと先頭に戻ります。
4. next キーを繰り返し押し、途中で done が idle に変わっても[各エージェントを1回ずつ開ける](how-it-works.ja.md#steady)ことを確認します。
