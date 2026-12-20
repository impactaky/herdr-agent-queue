# Clear the queue

[日本語](clear-the-queue.ja.md)

Use this page to go through the agents that need you, one after another ([why the walk stays steady](how-it-works.md#steady)).

## Before you start

- [The plugin is installed and top is bound](start.md).

## Bind the dismiss key

Add the dismiss key to `config.toml`:
```toml
[[keys.command]]
key = "prefix+d"
type = "plugin_action"
command = "agent-queue.dismiss"
```
Load it:
```sh
herdr server reload-config
```

## Take the top agent, again and again

1. Press the top key. The focus moves to the first agent.
2. Reply, dismiss, or snooze it:
   - Reply to it (send a prompt): it becomes working and leaves the top.
   - Dismiss it: press the dismiss key. It moves to the dismissed group, and the focus moves to the new top.
   - Put it aside: press the snooze key. It moves to the end, and the focus moves to the new top.
3. Press the top key again. You are done when the top agent is one you have already handled.

Opening an agent alone does not move it down. Reply or dismiss it before moving on.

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
