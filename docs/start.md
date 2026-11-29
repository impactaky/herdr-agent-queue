# Install and see the queue

[日本語](start.ja.md)

Use this page to install the plugin and get the queue in your sidebar ([why this order](how-it-works.md#status)).

## Before you start

- Linux, Herdr 0.9.5 or later, Python 3.11 or later.

## Steps

1. Install the plugin:
   ```sh
   herdr plugin install impactaky/herdr-agent-queue -y
   ```
2. Install the order now. It is also installed on every Herdr start:
   ```sh
   herdr plugin action invoke agent-queue.apply
   ```
3. Bind the top key. Add this to Herdr's `config.toml`:
   ```toml
   [[keys.command]]
   key = "ctrl+shift+option+right"
   type = "plugin_action"
   command = "agent-queue.top"
   ```
4. Load the new key:
   ```sh
   herdr server reload-config
   ```
5. Check: the Agents sidebar shows blocked agents first, then done, then idle. Press the key, and the focus moves to the agent at the top.
