# How the order is decided

[日本語](how-it-works.ja.md)

herdr-agent-queue has two goals:

- Show agents in the order you should look at them.
- Let you work through that order with a key or two.

Four ideas make this work.

## The whole order in one picture

The plugin compares two agents key by key and stops at the first key that differs.

```mermaid
flowchart TD
  A["Two agents to compare"] --> S{"1. Snoozed?"}
  S -- "only one is" --> S1["The one not snoozed comes first"]
  S -- "same" --> G{"2. Status group<br/>blocked · done/idle · working · unknown"}
  G -- "differs" --> G1["Earlier group first"]
  G -- "same" --> P{"3. Pending?<br/>(only inside the done/idle group)"}
  P -- "differs" --> P1["Pending before dismissed"]
  P -- "same" --> DI{"4. done or idle?<br/>(only inside the done/idle group)"}
  DI -- "differs" --> DI1["done first"]
  DI -- "same" --> WS{"5. Space"}
  WS -- "differs" --> WS1["Higher space in the sidebar first"]
  WS -- "same" --> T{"6. Tab position"}
  T -- "differs" --> T1["Left tab first"]
  T -- "same" --> R["7. Newest state change first"]
```

Keys 5 to 7 are the default tie-breakers. You can [change them](change-the-order.md).

An example with seven agents in two spaces:

| # | Agent | Status | Space | Tab | Why it is here |
|---|---|---|---|---|---|
| 1 | reviewer | blocked | api | 2 | It waits for your approval. That beats everything else. |
| 2 | fixer | done | api | 1 | Its result is pending. Tab 1 is left of tab 3. |
| 3 | docs | done | api | 3 | Its result is pending too, but its tab is further right. |
| 4 | planner | idle | web | 1 | You opened its result but have not dismissed it, so it is still pending. |
| 5 | designer | idle | api | 1 | You dismissed its result, so it sits below every pending agent. |
| 6 | builder | working | api | 1 | It is still running. Nothing to do yet. |
| 7 | tester | done, snoozed | web | 2 | Snoozed, so it sits below everything until it wakes. |

<a id="status"></a>
## 1. Status first, everything else breaks ties

**Constraint**: A list sorted by space or by tab number makes you scan every row to find the one that needs you. Herdr's own status sort goes by the status name, so `unknown` lands above `working`.

**Idea**: The plugin ranks each status explicitly and sorts by that rank first. Within the finished group, pending agents come before dismissed ones. Space, tab and time only order agents that share a status and queue state. The tab key uses the tab's position now, not the number it got when it was created, so moving a tab moves its agents.

<a id="seen"></a>
## 2. It stays in place until you reply or dismiss

**Constraint**: Finishing a turn does not mean you have handled the result. Herdr's done and idle only record whether you opened the result, and opening it can be accidental.

**Idea**: An agent is pending when its status is done or idle, it has a `completion_seq`, and `dismissed.json` does not record that same `completion_seq`. Focusing a done agent turns it idle, but it stays pending and above dismissed agents. Press dismiss to record the current `completion_seq` and move the agent to the dismissed group; a new completed turn advances `completion_seq`, so the agent becomes pending again on its own. Press dismiss on a dismissed agent to clear the record and make it pending again. Within pending and within dismissed, done still comes before idle.

```mermaid
flowchart LR
  W["working"] -- "turn ends<br/>completion_seq advances" --> D["done<br/>pending"]
  W -- "asks for approval" --> B["blocked"]
  B -- "you answer" --> W
  D -- "you focus it" --> I["idle<br/>pending"]
  D -- "you send a prompt" --> W
  I -- "you send a prompt" --> W
  D -- "dismiss" --> XD["done<br/>dismissed"]
  I -- "dismiss" --> XI["idle<br/>dismissed"]
  XD -- "dismiss again" --> D
  XI -- "dismiss again" --> I
  XD -- "you send a prompt" --> W
  XI -- "you send a prompt" --> W
```

**Limit**: Each Herdr client tracks what it has seen. With two clients open, they can disagree about done and idle.

<a id="snooze"></a>
## 3. Snooze moves an agent aside until something changes

**Constraint**: Some agents wait on you, but you cannot act yet. Maybe you need someone's answer first. They stay at the top and hide the agents you could act on.

**Idea**: Snooze moves the agent below every other agent. It comes back after `snooze_minutes` (30 by default). It also comes back as soon as it changes group or finishes another turn, because then it has something new for you. Viewing it or dismissing it does not wake it.

```mermaid
flowchart LR
  N["In the queue"] -- "snooze" --> Z["At the bottom<br/>label: z 14:35"]
  Z -- "30 minutes pass" --> N
  Z -- "it finishes, asks, or gets new work" --> N
  Z -- "snooze again" --> N
```

<a id="steady"></a>
## 4. Next and prev walk a steady list

**Constraint**: Focusing a done agent turns it idle. It stays pending, but it moves below pending done agents within the pending group. If every key press sorted again, you would skip agents or see one twice.

**Idea**: While the focus is where the last top, next or prev left it, next and prev keep the order from that moment. Focus anything else, and the next press sorts again. Top always sorts again, so pressing it again and again clears the queue.

```text
Queue when you press top:  A(done)  B(done)  C(idle, pending)
top   -> A   A turns idle, so a fresh sort would give B A C
next  -> B   the walk keeps A B C, so B comes after A
next  -> C
```

**Limit**: The sidebar updates a moment after a status change, so an agent can sit in its old row briefly.
