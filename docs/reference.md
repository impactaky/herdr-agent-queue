# Reference

[日本語](reference.ja.md)

## Actions

Bind these in `config.toml` as `type = "plugin_action"`, `command = "agent-queue.<id>"`.

- `top`: focus the first agent. Always sorts again. If every agent is snoozed, it focuses the first snoozed one.
- `next`: focus the agent after the current one, wrapping around. Keeps the order of the last step while the focus is where that step left it.
- `prev`: the same as `next`, backwards.
- `snooze`: snooze the focused agent and focus the new top. On a snoozed agent, wake it instead.
- `apply`: install the order and refresh the tokens. Run it after changing `status_order` or `then`. Re-enabling the plugin does not do this.

<a id="settings"></a>
## Settings

`config.toml` in `herdr plugin config-dir agent-queue`. Every key is optional. The snooze settings take effect at the next snooze; the others need `apply`.

- `status_order` (default `["blocked", "done", "idle", "working", "unknown"]`): the status ranking. Each status once, with done and idle adjacent.
- `then` (default `["workspace", "tab", "recent"]`): tie-breakers in priority order. Values: `workspace` (space order), `tab` (current tab position), `recent` (newest change first), `oldest` (oldest change first). Not both `recent` and `oldest`.
- `snooze_minutes` (default `30`): how long snooze lasts, from 1 to 1440.
- `snooze_label` (default `"z %H:%M"`): the strftime format of the wake time in `$agent_queue_snoozed`.

## Pane tokens

The plugin writes these with source `agent-queue`. Only `agent_queue_snoozed` is meant for display.

- `agent_queue_snoozed`: the wake time label while snoozed. Not set otherwise.
- `agent_queue_snooze`: `1` while snoozed, else `0`.
- `agent_queue_status`: the status group rank, zero-padded.
- `agent_queue_tab`: the tab's position in its space, zero-padded.

## Limits

- The plugin replaces `ui.agent_panel_sort` while it is enabled.
- The sidebar updates a moment after a status change.
- Each Herdr client tracks done and idle on its own. `top`, `next` and `prev` follow the server's view, so a second client can disagree with them.
- Snoozes are stored in the plugin state directory and survive a restart.
- Linux only.
