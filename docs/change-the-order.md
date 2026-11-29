# Change the order

[日本語](change-the-order.ja.md)

Use this page to put the statuses or the tie-breakers in another order ([what each key does](how-it-works.md#status)).

## Before you start

- [The plugin is installed](start.md).

## Steps

1. Open the config file. Its directory is printed by this command:
   ```sh
   herdr plugin config-dir agent-queue
   ```
2. Write `config.toml` there. This example puts working agents above finished ones and ignores the space:
   ```toml
   status_order = ["blocked", "working", "done", "idle", "unknown"]
   then = ["tab", "recent"]
   ```
3. Apply it:
   ```sh
   herdr plugin action invoke agent-queue.apply
   ```
4. Check that it applied:
   ```sh
   herdr plugin log list --plugin agent-queue
   ```
   The newest `apply` entry shows `succeeded`. A broken file shows an error instead, and the old order stays. The rules for each key are in the [reference](reference.md#settings).
