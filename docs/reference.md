# Reference

[日本語](reference.ja.md)

## Actions

Bind these in `config.toml` as `type = "plugin_action"`, `command = "agent-queue.<id>"`.

- `top`: focus the first agent. Always sorts again. If every agent is snoozed, it focuses the first snoozed one.
- `next`: focus the agent after the current one, wrapping around. Keeps the order of the last step while the focus is where that step left it.
- `prev`: the same as `next`, backwards.
- `snooze`: snooze the focused agent and focus the new top. On a snoozed agent, wake it instead.
- `dismiss`: mark the focused done or idle agent dismissed and focus the new top. On a dismissed agent, make it pending again without moving the focus. Exits with status 1 without changing anything when the focused pane has no agent, the agent is not done or idle, or it has no `completion_seq`.
- `apply`: install the order and refresh the tokens. Run it after changing `status_order` or `then`. Re-enabling the plugin does not do this. Except on the first run, it does not mark idle agents as dismissed.

<a id="pending"></a>
## Pending and dismissed

A done or idle agent with a `completion_seq` is pending unless `dismissed.json` in the plugin state directory records `{pane_id: completion_seq}` matching its current `completion_seq`. A new completed turn advances `completion_seq`, so the agent becomes pending again on its own. Pending agents sort above dismissed ones; within each, done comes before idle. Records for panes that no longer exist are dropped.

On every Herdr server start, the plugin's `startup` command installs the order, refreshes the tokens, and records idle agents with a `completion_seq` as dismissed. Done agents stay pending. The same initialization runs on the first run when `dismissed.json` does not exist yet. Later `apply` runs leave idle pending agents pending.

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
- `agent_queue_pending`: `0` while done or idle and pending, else `1`. Sorted after the status group and before the built-in status, so pending agents stay above dismissed ones.
- `agent_queue_tab`: the tab's position in its space, zero-padded.

## Limits

- The plugin replaces `ui.agent_panel_sort` while it is enabled.
- The sidebar updates a moment after a status change.
- Each Herdr client tracks done and idle on its own. `top`, `next` and `prev` follow the server's view, so a second client can disagree with them.
- Snoozes are stored in the plugin state directory and survive a restart. Dismissals are stored in `dismissed.json` in the same directory.
- Linux only.
