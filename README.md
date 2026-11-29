# herdr-agent-queue

[日本語](README.ja.md)

A Herdr plugin that orders the Agents sidebar as a queue of what to look at next, and gives you keys to walk it.

Default order:

1. **blocked**: the agent is waiting for an approval or an answer.
2. **done**: it finished a turn you have not looked at yet.
3. **idle**: it finished and you have already looked at it. Focusing a done agent turns it idle.
4. **working**
5. **unknown**: Herdr cannot tell the agent's state.

Within each status, agents follow the space order, then the tab's current left-to-right position, then the most recent state change.

- Pure Python 3.11+ standard library.
- Linux, Herdr 0.9.5 or later.

## Install

```bash
herdr plugin install impactaky/herdr-agent-queue
# or from a local checkout
herdr plugin link /absolute/path/to/herdr-agent-queue --enabled
```

The plugin installs its order on every Herdr start. It replaces `ui.agent_panel_sort` while it is enabled.

## Keys

The plugin ships three navigation actions, plus `apply` (see Configuration). Bind the ones you want in Herdr's `config.toml`:

```toml
[[keys.command]]
key = "ctrl+shift+option+right"
type = "plugin_action"
command = "agent-queue.top"
description = "focus the top agent"

[[keys.command]]
key = "ctrl+shift+option+down"
type = "plugin_action"
command = "agent-queue.next"

[[keys.command]]
key = "ctrl+shift+option+up"
type = "plugin_action"
command = "agent-queue.prev"
```

| Action | What it does |
|---|---|
| `top` | Focus the first agent. Press it again and again to work through the queue: each done agent you open turns idle and drops down. |
| `next` / `prev` | Focus the agent after or before the current one, wrapping around. |

| `snooze` | Put the focused agent aside, then focus the new top. Run it on a snoozed agent to wake it. |

When you focus a done agent, it turns idle and moves down the queue. If `next` re-sorted on every press, it could skip an agent or show the same one twice. So while the focus is still where the last `top`/`next`/`prev` put it, the next step reuses the order from that press. Once you focus anything else, the next press sorts afresh.

## Snooze

Use `snooze` when an agent needs you but you cannot act on it yet: you are waiting for someone, or it is not the time. The agent moves to the end of the queue, below every other agent, and stays there until either:

- `snooze_minutes` pass (30 by default), or
- the agent's situation changes: it finishes, asks something, gets new work, or completes another turn. Turning from done to idle because you viewed it does not count.

So a snoozed agent comes back on its own when there is something new to look at.

To show when each snoozed agent wakes, add the `$agent_queue_snoozed` token to a sidebar row. It is set only while the agent is snoozed (for example `z 14:35`):

```toml
[ui.sidebar.agents]
rows = [
  ["state_icon", "tab", { token = "$agent_queue_snoozed", fg = "#7a716a" }],
  ["workspace"],
]
```

Snoozes are kept in the plugin state directory, so they survive a Herdr restart.

## Configuration

Create `config.toml` in the plugin's config directory (`$HERDR_PLUGIN_CONFIG_DIR`, usually `~/.config/herdr/plugins/config/agent-queue/`). Every key is optional. [`config.example.toml`](config.example.toml) shows the defaults.

```toml
# Each of the five statuses once. done and idle must stay next to each other.
status_order = ["blocked", "done", "idle", "working", "unknown"]

# Tie-breakers after the status, in priority order. Any of:
#   workspace  the space order in the sidebar
#   tab        the tab's current left-to-right position in its space
#   recent     most recent state change first
#   oldest     oldest state change first
then = ["workspace", "tab", "recent"]

# How long snooze puts an agent aside, in minutes (1 to 1440).
snooze_minutes = 30

# The $agent_queue_snoozed label, as a strftime string of the wake time.
snooze_label = "z %H:%M"
```

To apply a change, run the `apply` action (`herdr plugin action invoke agent-queue.apply`) or restart Herdr. Re-enabling the plugin does not run its startup command. If the file is invalid, the plugin logs the error and changes nothing.

## How it works

Herdr's `agent.view.set` can sort on built-in fields and on pane tokens. Three of the sort values are not built in, so the plugin keeps them as tokens (source `agent-queue`) and updates them on pane and tab events:

- `agent_queue_snooze`: `1` while snoozed, else `0`. It is sorted first. When a snooze runs out, a background process wakes up and syncs. Every other sync also checks whether a snooze has expired.
- `agent_queue_status`: the rank of the status group. The built-in `status` field sorts by name, which cannot express an arbitrary order. done and idle share one group because the sidebar tracks "seen" for each client. Inside that group the built-in `status` field decides, so each client still sees its own done/idle split.
- `agent_queue_tab`: the tab's position in its space. The built-in `tab_order` uses the tab number fixed at creation, so it would not follow a moved tab.

`agent.list` ignores the view. `top`, `next` and `prev` rebuild the same order from live data, using the same key table that produces the view's sort.

Limitations:

- A token updates a moment after the event that changed it. An agent whose state just changed can sit in its old place for a moment.
- `top`, `next` and `prev` read done/idle from the server, while the sidebar's done/idle is tracked for each client. If you view an agent in a second client, the two can disagree.

## Development

```bash
python3 -B -m unittest discover -s tests
```

The tests use a fake host and never connect to a real Herdr socket.

## License

MIT
