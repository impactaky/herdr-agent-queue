# herdr-agent-queue

[日本語](README.ja.md)

- If you run many coding agents in Herdr, the Agents sidebar lists them in the order you should look at them: approvals first, then results still pending, then results you have dismissed, then the rest.
- Opening a result does not bury it. It stays pending, and above dismissed agents, until you reply or dismiss it.
- One key takes you to the top agent, so you can clear the queue without scanning the list.
- Herdr's built-in sidebar orders are fixed. This order follows a tab you move, can be configured, and lets you snooze an agent you cannot act on yet.

```mermaid
flowchart LR
  B["blocked<br/>needs an answer"] --> P["pending<br/>done or idle, not dismissed"] --> X["dismissed<br/>handled"] --> W["working"] --> U["unknown"] --> Z["snoozed<br/>any status"]
```

## How it works

1. **Status first, everything else breaks ties.** Apart from snoozed agents, which always go last, the status decides the group. Finished results are split into pending and dismissed, with pending first; within each, done comes before idle. Ties break by space, then by the tab's current position, then by the newest change.
2. **Opening an agent keeps it pending.** Focusing a done agent turns it idle in Herdr, but it stays pending and above dismissed agents. It moves to the dismissed group only when you press dismiss. Reply to it and finish another turn, and it becomes pending again; press dismiss again on a dismissed agent to bring it back.
3. **Snooze moves an agent aside until something changes.** It comes back after 30 minutes, or sooner when the agent has something new.
4. **Next and prev walk a steady list.** The queue can reorder as you look, but your walk through it keeps its order.

More: [How the order is decided](docs/how-it-works.md)

## What do you want to do?

**Start**
- [Install and see the queue](docs/start.md): install the plugin and bind the top key.

**Work through agents**
- [Clear the queue](docs/clear-the-queue.md): jump to the top agent again and again, reply, dismiss or snooze, or step with next and prev.
- [Put an agent aside](docs/snooze.md): snooze an agent you cannot act on yet, and see when it comes back.

**Adjust**
- [Change the order](docs/change-the-order.md): reorder the statuses or the tie-breakers in `config.toml`.

Reference: [actions, settings, tokens, limits](docs/reference.md)

## License

MIT
