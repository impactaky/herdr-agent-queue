# Put an agent aside

[日本語](snooze.ja.md)

Use this page when an agent waits on you but you cannot act yet ([how snooze ends](how-it-works.md#snooze)).

## Before you start

- [The plugin is installed](start.md).

## Steps

1. Add a snooze key to `config.toml`:
   ```toml
   [[keys.command]]
   key = "prefix+m"
   type = "plugin_action"
   command = "agent-queue.snooze"
   ```
2. Show the wake time in the sidebar. Add the `$agent_queue_snoozed` token to a row in `[ui.sidebar.agents]`:
   ```toml
   rows = [["state_icon", "tab", { token = "$agent_queue_snoozed", fg = "#7a716a" }], ["workspace"]]
   ```
3. Load both:
   ```sh
   herdr server reload-config
   ```
4. Focus the agent and press the snooze key. It moves to the bottom, and the focus moves to the new top agent.
5. Check: its row shows `z` and the time it comes back, such as `z 14:35`.

## Bring it back early, or keep it longer

1. To bring it back now, focus it and press the snooze key again.
2. To snooze longer, set `snooze_minutes = 60` in the [plugin config](reference.md#settings). It applies from the next snooze.
