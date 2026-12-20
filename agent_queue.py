#!/usr/bin/env python3
"""Order the Herdr Agents sidebar as a queue of what to look at next.

Commands:
  startup install the sort through agent.view.set, then sync tokens, and
          treat idle agents as already dismissed (handled). Run at every
          Herdr start, so a server restart does not bring read agents back
          as pending.
  (none)  install the sort through agent.view.set, then sync tokens.
          Run by the apply action after config.toml changes. On the very
          first run, when dismissed.json does not exist yet, this also
          treats idle agents as dismissed; later runs do not.
  sync    write the tokens the view sorts on to every pane.
  top     focus the first agent in the queue.
  next    focus the agent after the current one (wraps around).
  prev    focus the agent before the current one (wraps around).
  snooze  move the focused agent to the end of the queue for snooze_minutes,
          or until its state changes; then focus the new top. Run it on a
          snoozed agent to wake it.
  dismiss mark the focused agent dismissed (handled) and focus the new top.
          Run it on a dismissed agent to make it pending again.
  wake T  wait until epoch second T, then sync (spawned by snooze).

An agent is pending when its status is done or idle, it has a
completion_seq, and dismissed.json does not record that same completion_seq.
A new completed turn advances completion_seq, so the agent becomes pending
again on its own.

The values the view needs that are not built in are kept as pane tokens:
  agent_queue_snooze  "1" while snoozed, else "0". Sorted first.
  agent_queue_status  rank of the status group. done and idle share a group;
                      within it the built-in status field decides, because the
                      sidebar's done/idle is tracked per client (done = finished
                      and not yet viewed, idle = finished and viewed).
  agent_queue_pending "0" while pending, else "1". Sorted after the status
                      group and before the built-in status, so pending agents
                      stay above dismissed ones; within each, done still comes
                      before idle.
  agent_queue_tab     left-to-right tab position in its space. The built-in
                      tab_order uses the tab number fixed at creation, so it
                      would not follow a moved tab.
Another token, agent_queue_snoozed, holds a label such as "z 14:35" while
snoozed and is cleared otherwise, for display in [ui.sidebar.agents].rows.

Dismissed agents are recorded as {pane_id: completion_seq} in
dismissed.json in the plugin state directory.

agent.list ignores the view, so top/next/prev rebuild the same order from
live data using the same table that produces the view's sort.
"""
import fcntl
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import tomllib

SOURCE = "agent-queue"
SNOOZE_TOKEN = "agent_queue_snooze"
LABEL_TOKEN = "agent_queue_snoozed"
STATUS_TOKEN = "agent_queue_status"
PENDING_TOKEN = "agent_queue_pending"
TAB_TOKEN = "agent_queue_tab"
DISMISSED_FILE = "dismissed.json"
STATUSES = ("blocked", "done", "idle", "working", "unknown")
DEFAULTS = {
    "status_order": ["blocked", "done", "idle", "working", "unknown"],
    "then": ["workspace", "tab", "recent"],
    "snooze_minutes": 30,
    "snooze_label": "z %H:%M",
}


class ConfigError(Exception):
    pass


# --- socket -----------------------------------------------------------------

def call(method: str, params: dict | None = None) -> dict:
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(10)
        sock.connect(os.environ["HERDR_SOCKET_PATH"])
        request = {"id": SOURCE, "method": method, "params": params or {}}
        sock.sendall(json.dumps(request).encode() + b"\n")
        response = json.loads(sock.makefile().readline())
    if "error" in response:
        raise RuntimeError(f"{method}: {json.dumps(response['error'])}")
    return response["result"]


# --- configuration ------------------------------------------------------------

def load_config(path: str | None = None) -> dict:
    """Read config.toml from the plugin config dir; missing keys use DEFAULTS."""
    if path is None:
        base = os.environ.get("HERDR_PLUGIN_CONFIG_DIR")
        path = os.path.join(base, "config.toml") if base else None
    raw = {}
    if path and os.path.exists(path):
        with open(path, "rb") as f:
            raw = tomllib.load(f)
    unknown = raw.keys() - DEFAULTS.keys()
    if unknown:
        raise ConfigError(f"unknown config keys: {sorted(unknown)}")
    config = {**DEFAULTS, **raw}

    order = config["status_order"]
    if sorted(order) != sorted(STATUSES):
        raise ConfigError(f"status_order must list each of {list(STATUSES)} once")
    if abs(order.index("done") - order.index("idle")) != 1:
        raise ConfigError("status_order must keep done and idle next to each other")

    then = config["then"]
    bad = [key for key in then if key not in KEYS]
    if bad or len(set(then)) != len(then):
        raise ConfigError(f"then accepts distinct values from {sorted(KEYS)}, got {then}")
    if "recent" in then and "oldest" in then:
        raise ConfigError("then cannot hold both recent and oldest")

    minutes = config["snooze_minutes"]
    if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or not 0 < minutes <= 1440:
        raise ConfigError("snooze_minutes must be a number of minutes from 1 to 1440")
    if not isinstance(config["snooze_label"], str):
        raise ConfigError("snooze_label must be a strftime string")
    return config


def status_groups(order: list) -> dict:
    """Map each status to its group rank; done and idle share one."""
    groups, rank = {}, -1
    for status in order:
        if not (status == "idle" and groups.get("done") == rank
                or status == "done" and groups.get("idle") == rank):
            rank += 1
        groups[status] = rank
    return groups


def group_of(status: str | None, groups: dict) -> int:
    return groups.get(status or "unknown", groups["unknown"])


# --- the one sort definition --------------------------------------------------
# Each key: (view sort rule, function(agent, live) -> comparable, reverse).

def _rank(value: int) -> str:
    # Token values compare as strings, so ranks are zero-padded.
    return f"{value:04d}"


KEYS = {
    "workspace": ({"field": "workspace_order", "order": "asc"},
                  lambda agent, live: live["spaces"].get(agent["workspace_id"], 0), False),
    "tab": ({"field": {"token": TAB_TOKEN}, "order": "asc"},
            lambda agent, live: live["tabs"].get(agent["tab_id"], 0), False),
    "recent": ({"field": "state_change_seq", "order": "desc"},
               lambda agent, live: agent.get("state_change_seq", 0), True),
    "oldest": ({"field": "state_change_seq", "order": "asc"},
               lambda agent, live: agent.get("state_change_seq", 0), False),
}


def sort_plan(config: dict) -> list:
    """Return [(view rule, key function, reverse)] in priority order."""
    groups = status_groups(config["status_order"])
    order = config["status_order"]
    done_first = order.index("done") < order.index("idle")
    plan = [
        ({"field": {"token": SNOOZE_TOKEN}, "order": "asc"},
         lambda agent, live: agent["pane_id"] in live["snoozed"], False),
        ({"field": {"token": STATUS_TOKEN}, "order": "asc"},
         lambda agent, live: group_of(agent.get("agent_status"), groups), False),
        ({"field": {"token": PENDING_TOKEN}, "order": "asc"},
         lambda agent, live: not is_pending(agent, live["dismissed"]), False),
        # Built-in status sorts by name: done before idle when asc.
        ({"field": "status", "order": "asc" if done_first else "desc"},
         lambda agent, live: (agent.get("agent_status") == "idle") == done_first, False),
    ]
    plan += [KEYS[key] for key in config["then"]]
    return plan


def view_sort(config: dict) -> list:
    return [rule for rule, _, _ in sort_plan(config)]


def queue(agents: list, live: dict, config: dict) -> list:
    """Order agents as the view does. Stable sorts from the last key to the first."""
    agents = list(agents)
    for _, key, reverse in reversed(sort_plan(config)):
        agents.sort(key=lambda agent: key(agent, live), reverse=reverse)
    return agents


# --- plugin state -------------------------------------------------------------

def state_path(name: str) -> str:
    state_dir = os.environ.get("HERDR_PLUGIN_STATE_DIR") or tempfile.gettempdir()
    return os.path.join(state_dir, name)


def lock(name: str):
    """Open a file in the plugin state dir and hold an exclusive lock on it."""
    handle = open(state_path(name), "a+")
    fcntl.flock(handle, fcntl.LOCK_EX)
    return handle


def read_json(handle) -> dict:
    handle.seek(0)
    try:
        value = json.loads(handle.read() or "{}")
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def write_json(handle, value: dict) -> None:
    handle.seek(0)
    handle.truncate()
    handle.write(json.dumps(value))
    handle.flush()


def is_pending(agent: dict, dismissed: dict) -> bool:
    """Finished (done/idle) and not dismissed for this completion."""
    seq = agent.get("completion_seq")
    return (agent.get("agent_status") in ("done", "idle") and seq is not None
            and dismissed.get(agent["pane_id"]) != seq)


def snapshot(agent: dict, groups: dict) -> dict:
    """What must stay the same for a snooze to hold."""
    return {"group": group_of(agent.get("agent_status"), groups),
            "completion_seq": agent.get("completion_seq")}


def active_snoozes(agents: list, groups: dict, now: float) -> dict:
    """Return {pane_id: until} still in force, dropping expired or changed ones.

    A snooze ends at its time, or as soon as the agent moves to another
    status group (it finished, asked something, or got new work) or reports
    another completion. done -> idle from viewing it does not count.
    """
    by_pane = {agent["pane_id"]: agent for agent in agents}
    with lock("snooze.json") as handle:
        saved = read_json(handle)
        keep = {pane: entry for pane, entry in saved.items()
                if pane in by_pane and entry.get("until", 0) > now
                and entry.get("at") == snapshot(by_pane[pane], groups)}
        if keep != saved:
            write_json(handle, keep)
    return {pane: entry["until"] for pane, entry in keep.items()}


def dismissed_records(agents: list, initialize: bool = False) -> dict:
    """Return {pane_id: completion_seq} dismissed, dropping gone panes.

    When initialize is true (startup), or when dismissed.json does not exist
    yet (the first run after installing 0.2.0), idle agents with a
    completion_seq are recorded as dismissed. Done agents stay pending.
    """
    path = state_path(DISMISSED_FILE)
    first_run = not os.path.exists(path)
    by_pane = {agent["pane_id"] for agent in agents}
    with lock(DISMISSED_FILE) as handle:
        saved = read_json(handle)
        keep = {pane: seq for pane, seq in saved.items() if pane in by_pane}
        if initialize or first_run:
            for agent in agents:
                seq = agent.get("completion_seq")
                if agent.get("agent_status") == "idle" and seq is not None:
                    keep[agent["pane_id"]] = seq
        if keep != saved or first_run:
            write_json(handle, keep)
    return keep


# --- live state ---------------------------------------------------------------

def tab_positions() -> dict:
    """Map tab_id to its left-to-right position within its space."""
    positions, seen = {}, {}
    for tab in call("tab.list")["tabs"]:
        index = seen.get(tab["workspace_id"], 0)
        positions[tab["tab_id"]] = index
        seen[tab["workspace_id"]] = index + 1
    return positions


def live_state(agents: list, config: dict) -> dict:
    spaces = call("workspace.list")["workspaces"]
    groups = status_groups(config["status_order"])
    return {"spaces": {s["workspace_id"]: i for i, s in enumerate(spaces)},
            "tabs": tab_positions(),
            "snoozed": active_snoozes(agents, groups, time.time()),
            "dismissed": dismissed_records(agents)}


# --- commands -----------------------------------------------------------------

def sync(config: dict, initialize: bool = False) -> int:
    # Serialize runs so the last one to report has read the newest state.
    with lock("sync.lock"):
        return _sync(config, initialize)


def _sync(config: dict, initialize: bool = False) -> int:
    groups = status_groups(config["status_order"])
    positions = tab_positions()
    agents = call("agent.list")["agents"]
    snoozed = active_snoozes(agents, groups, time.time())
    dismissed = dismissed_records(agents, initialize)
    by_pane = {agent["pane_id"]: agent for agent in agents}
    ok = True
    for pane in call("pane.list")["panes"]:
        if pane["tab_id"] not in positions:
            continue
        until = snoozed.get(pane["pane_id"])
        agent = by_pane.get(pane["pane_id"], pane)
        want = {SNOOZE_TOKEN: "1" if until else "0",
                LABEL_TOKEN: (time.strftime(config["snooze_label"], time.localtime(until))
                              if until else None),
                STATUS_TOKEN: _rank(group_of(pane.get("agent_status"), groups)),
                PENDING_TOKEN: "0" if is_pending(agent, dismissed) else "1",
                TAB_TOKEN: _rank(positions[pane["tab_id"]])}
        have = pane.get("tokens") or {}
        if all(have.get(k) == v for k, v in want.items()):
            continue
        try:
            call("pane.report_metadata",
                 {"pane_id": pane["pane_id"], "source": SOURCE, "tokens": want})
        except (OSError, RuntimeError) as err:
            print(f"{pane['pane_id']}: {err}", file=sys.stderr)
            ok = False
    return 0 if ok else 1


def current_pane() -> str | None:
    """The pane focused when the action fired, from the action context."""
    try:
        context = json.loads(os.environ.get("HERDR_PLUGIN_CONTEXT_JSON") or "{}")
    except json.JSONDecodeError:
        context = {}
    pane = context.get("focused_pane_id") or os.environ.get("HERDR_PANE_ID")
    if pane:
        return pane
    try:
        return call("pane.current")["pane"]["pane_id"]
    except (OSError, RuntimeError, KeyError):
        return None


def step(order: list, current: str | None, move: int) -> str | None:
    """Pick the pane `move` places from current in order, wrapping around."""
    if not order:
        return None
    if current not in order:
        return order[0] if move >= 0 else order[-1]
    return order[(order.index(current) + move) % len(order)]


def navigate(config: dict, command: str) -> int:
    """top / next / prev.

    Focusing a done agent turns it idle, which can move it within the pending
    group. To keep next/prev walking a steady list, the order shown at the
    previous step is reused while the focus is still where that step put it.
    """
    with lock("navigate.json") as handle:
        saved = read_json(handle)
        agents = call("agent.list")["agents"]
        alive = {agent["pane_id"] for agent in agents}
        current = current_pane()
        if command != "top" and saved.get("focused") == current and current in alive:
            order = [pane for pane in saved.get("order", []) if pane in alive]
        else:
            order = [a["pane_id"] for a in queue(agents, live_state(agents, config), config)]

        target = step(order, None if command == "top" else current,
                      {"top": 0, "next": 1, "prev": -1}[command])
        if target is None:
            return 0
        call("agent.focus", {"target": target})
        write_json(handle, {"order": order, "focused": target})
    return 0


def spawn_wake(until: float) -> None:
    """Re-sync when the snooze ends, so the agent comes back without an event."""
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "wake", str(int(until) + 1)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def snooze(config: dict) -> int:
    pane = current_pane()
    agents = {agent["pane_id"]: agent for agent in call("agent.list")["agents"]}
    if pane not in agents:
        print("agent-queue: the focused pane has no agent to snooze", file=sys.stderr)
        return 1
    groups = status_groups(config["status_order"])
    with lock("snooze.json") as handle:
        saved = read_json(handle)
        waking = pane in saved and saved[pane].get("until", 0) > time.time()
        if waking:
            del saved[pane]
        else:
            until = time.time() + config["snooze_minutes"] * 60
            saved[pane] = {"until": until, "at": snapshot(agents[pane], groups)}
        write_json(handle, saved)
    if not waking:
        spawn_wake(until)
    result = sync(config)
    if not waking:
        navigate(config, "top")
    return result


def dismiss(config: dict) -> int:
    pane = current_pane()
    agents = call("agent.list")["agents"]
    by_pane = {agent["pane_id"]: agent for agent in agents}
    agent = by_pane.get(pane)
    if agent is None:
        print("agent-queue: the focused pane has no agent to dismiss", file=sys.stderr)
        return 1
    status = agent.get("agent_status")
    if status not in ("done", "idle"):
        print(f"agent-queue: only done or idle agents can be dismissed (status: {status})",
              file=sys.stderr)
        return 1
    seq = agent.get("completion_seq")
    if seq is None:
        print("agent-queue: the focused agent has no completion_seq to dismiss",
              file=sys.stderr)
        return 1
    dismissed = dismissed_records(agents)
    restoring = dismissed.get(pane) == seq
    with lock(DISMISSED_FILE) as handle:
        saved = read_json(handle)
        if restoring:
            saved.pop(pane, None)
        else:
            saved[pane] = seq
        write_json(handle, saved)
    result = sync(config)
    if not restoring:
        navigate(config, "top")
    return result


def wake(config: dict, at: str) -> int:
    time.sleep(max(0.0, float(at) - time.time()))
    return sync(config)


def main(argv: list) -> int:
    try:
        config = load_config()
    except (ConfigError, tomllib.TOMLDecodeError) as err:
        print(f"agent-queue: {err}", file=sys.stderr)
        return 2
    if argv == ["startup"]:
        call("agent.view.set", {"source": "plugin:" + SOURCE, "label": "queue",
                                "sort": view_sort(config)})
        return sync(config, initialize=True)
    if argv in (["top"], ["next"], ["prev"]):
        return navigate(config, argv[0])
    if argv == ["sync"]:
        return sync(config)
    if argv == ["snooze"]:
        return snooze(config)
    if argv == ["dismiss"]:
        return dismiss(config)
    if len(argv) == 2 and argv[0] == "wake":
        return wake(config, argv[1])
    if argv:
        print("usage: agent_queue.py [startup|sync|top|next|prev|snooze|dismiss|wake EPOCH]",
              file=sys.stderr)
        return 2
    call("agent.view.set", {"source": "plugin:" + SOURCE, "label": "queue",
                            "sort": view_sort(config)})
    return sync(config)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
