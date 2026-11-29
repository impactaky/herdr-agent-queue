#!/usr/bin/env python3
"""Order the Herdr Agents sidebar as a queue of what to look at next.

Commands:
  (none)  install the sort through agent.view.set, then sync tokens.
          Run at startup (the view is lost when the server exits) and by
          the apply action after config.toml changes.
  sync    write the two tokens the view sorts on to every pane.
  top     focus the first agent in the queue.
  next    focus the agent after the current one (wraps around).
  prev    focus the agent before the current one (wraps around).

Two values the view needs are not built in, so they are kept as pane tokens:
  agent_queue_status  rank of the status group. done and idle share a group;
                      within it the built-in status field decides, because the
                      sidebar's done/idle is tracked per client (done = finished
                      and not yet viewed, idle = finished and viewed).
  agent_queue_tab     left-to-right tab position in its space. The built-in
                      tab_order uses the tab number fixed at creation, so it
                      would not follow a moved tab.

agent.list ignores the view, so top/next/prev rebuild the same order from
live data using the same KEYS table that produces the view's sort.
"""
import fcntl
import json
import os
import socket
import sys
import tempfile
import tomllib

SOURCE = "agent-queue"
STATUS_TOKEN = "agent_queue_status"
TAB_TOKEN = "agent_queue_tab"
STATUSES = ("blocked", "done", "idle", "working", "unknown")
DEFAULTS = {
    "status_order": ["blocked", "done", "idle", "working", "unknown"],
    "then": ["workspace", "tab", "recent"],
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
        ({"field": {"token": STATUS_TOKEN}, "order": "asc"},
         lambda agent, live: groups.get(agent.get("agent_status"), groups["unknown"]), False),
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


# --- live state ---------------------------------------------------------------

def tab_positions() -> dict:
    """Map tab_id to its left-to-right position within its space."""
    positions, seen = {}, {}
    for tab in call("tab.list")["tabs"]:
        index = seen.get(tab["workspace_id"], 0)
        positions[tab["tab_id"]] = index
        seen[tab["workspace_id"]] = index + 1
    return positions


def live_state() -> dict:
    spaces = call("workspace.list")["workspaces"]
    return {"spaces": {s["workspace_id"]: i for i, s in enumerate(spaces)},
            "tabs": tab_positions()}


def lock(name: str):
    state_dir = os.environ.get("HERDR_PLUGIN_STATE_DIR") or tempfile.gettempdir()
    handle = open(os.path.join(state_dir, name), "a+")
    fcntl.flock(handle, fcntl.LOCK_EX)
    return handle


# --- commands -----------------------------------------------------------------

def sync(config: dict) -> int:
    # Serialize runs so the last one to report has read the newest state.
    with lock("sync.lock"):
        return _sync(config)


def _sync(config: dict) -> int:
    groups = status_groups(config["status_order"])
    positions = tab_positions()
    ok = True
    for pane in call("pane.list")["panes"]:
        if pane["tab_id"] not in positions:
            continue
        status = pane.get("agent_status") or "unknown"
        want = {STATUS_TOKEN: _rank(groups.get(status, groups["unknown"])),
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

    Focusing a done agent turns it idle, which moves it in the queue. To keep
    next/prev walking a steady list, the order shown at the previous step is
    reused while the focus is still where that step put it.
    """
    with lock("navigate.json") as state:
        return _navigate(config, command, state)


def _navigate(config: dict, command: str, state) -> int:
    state.seek(0)
    try:
        saved = json.loads(state.read() or "{}")
    except json.JSONDecodeError:
        saved = {}

    agents = call("agent.list")["agents"]
    alive = {agent["pane_id"] for agent in agents}
    current = current_pane()
    if command != "top" and saved.get("focused") == current and current in alive:
        order = [pane for pane in saved.get("order", []) if pane in alive]
    else:
        order = [agent["pane_id"] for agent in queue(agents, live_state(), config)]

    target = step(order, None if command == "top" else current,
                  {"top": 0, "next": 1, "prev": -1}[command])
    if target is None:
        return 0
    call("agent.focus", {"target": target})
    state.seek(0)
    state.truncate()
    state.write(json.dumps({"order": order, "focused": target}))
    return 0


def main(argv: list) -> int:
    try:
        config = load_config()
    except (ConfigError, tomllib.TOMLDecodeError) as err:
        print(f"agent-queue: {err}", file=sys.stderr)
        return 2
    if argv in (["top"], ["next"], ["prev"]):
        return navigate(config, argv[0])
    if argv == ["sync"]:
        return sync(config)
    if argv:
        print("usage: agent_queue.py [sync|top|next|prev]", file=sys.stderr)
        return 2
    call("agent.view.set", {"source": "plugin:" + SOURCE, "label": "queue",
                            "sort": view_sort(config)})
    return sync(config)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
