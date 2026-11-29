# Clear the queue

[日本語](clear-the-queue.ja.md)

Use this page to go through the agents that need you, one after another ([why the walk stays steady](how-it-works.md#steady)).

## Before you start

- [The plugin is installed and top is bound](start.md).

## Take the top agent, again and again

1. Press the top key. The focus moves to the first agent.
2. Answer it or read its result, then press the top key again. You are done when the top agent is one you have already handled.

## Step through the list

1. Add next and prev keys to `config.toml`:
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
2. Load them:
   ```sh
   herdr server reload-config
   ```
3. Press next. The focus moves to the agent after the current one, and wraps from the last agent to the first.
4. Check: pressing next several times visits each agent once, even when done agents turn idle on the way.
