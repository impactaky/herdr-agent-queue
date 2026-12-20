# 待ち行列を順に片付ける

[English](clear-the-queue.md)

## 始める前に

- [プラグインをインストールし、top キーを設定します](start.ja.md)。

## dismiss キーを設定する

dismiss キーを `config.toml` に追加します。

```toml
[[keys.command]]
key = "prefix+d"
type = "plugin_action"
command = "agent-queue.dismiss"
```

キー設定を読み込みます。

```sh
herdr server reload-config
```

## 先頭のエージェントに繰り返し移る

1. top キーを押して先頭のエージェントに移ります。
2. 返信・dismiss・スヌーズのどれかをします。
   - 返信する（プロンプトを送る）と、作業中になって先頭から外れます。
   - dismiss キーを押すと片付け済みのグループに移り、新しい先頭にフォーカスが移ります。
   - スヌーズキーを押すと末尾に移り、新しい先頭にフォーカスが移ります。
3. もう一度 top キーを押します。対応済みのエージェントが先頭に来たら完了です。

開いただけでは順位は下がりません。次に進む前に返信するか dismiss します。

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
