#!/usr/bin/env python3
"""Host-free checks; never connects to a real Herdr socket."""
import importlib.util
import io
import json
import os
from contextlib import redirect_stderr
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("agent_queue", ROOT / "agent_queue.py")
aq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(aq)


def agent(pane, status, seq, workspace="w1", tab="w1:t1", completion=None):
    value = {"pane_id": pane, "agent_status": status, "state_change_seq": seq,
             "workspace_id": workspace, "tab_id": tab}
    if completion is not None:
        value["completion_seq"] = completion
    return value


class FakeHost:
    """Answers the socket methods the plugin uses and records every call."""

    def __init__(self, agents, tabs, spaces=("w1", "w2"), focused=None):
        self.agents = agents
        self.tabs = tabs                    # tab.list order, left to right
        self.spaces = list(spaces)
        self.tokens = {}
        self.focused = focused
        self.calls = []

    def __call__(self, method, params=None):
        params = params or {}
        self.calls.append((method, params))
        if method == "agent.list":
            return {"agents": [dict(a) for a in self.agents]}
        if method == "pane.list":
            return {"panes": [dict(a, tokens=dict(self.tokens.get(a["pane_id"], {})))
                              for a in self.agents]}
        if method == "tab.list":
            return {"tabs": [{"tab_id": t, "workspace_id": t.split(":")[0]} for t in self.tabs]}
        if method == "workspace.list":
            return {"workspaces": [{"workspace_id": w} for w in self.spaces]}
        if method == "pane.current":
            return {"pane": {"pane_id": self.focused}}
        if method == "pane.report_metadata":
            self.tokens.setdefault(params["pane_id"], {}).update(params["tokens"])
            return {"type": "ok"}
        if method == "agent.focus":
            self.focused = params["target"]
            for a in self.agents:            # focusing marks a done agent seen
                if a["pane_id"] == params["target"] and a["agent_status"] == "done":
                    a["agent_status"] = "idle"
            return {"type": "ok"}
        if method == "agent.view.set":
            return {"type": "ok"}
        raise AssertionError(f"unexpected method {method}")

    def methods(self, name):
        return [p for m, p in self.calls if m == name]


class Env(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        env = {"HERDR_PLUGIN_STATE_DIR": self.dir.name,
               "HERDR_PLUGIN_CONFIG_DIR": self.dir.name}
        patcher = patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("HERDR_PANE_ID", None)
        os.environ.pop("HERDR_PLUGIN_CONTEXT_JSON", None)
        self.dismissed_path = Path(self.dir.name, "dismissed.json")
        self.dismissed_path.write_text("{}")

    def write_config(self, text):
        Path(self.dir.name, "config.toml").write_text(text)

    def set_dismissed(self, records):
        self.dismissed_path.write_text(json.dumps(records))

    def read_dismissed(self):
        return json.loads(self.dismissed_path.read_text() or "{}")

    def run_with(self, host, *argv):
        with patch.object(aq, "call", host):
            return aq.main(list(argv))

    def queue_order(self, host):
        agents = host("agent.list")["agents"]
        with patch.object(aq, "call", host):
            live = aq.live_state(agents, aq.DEFAULTS)
        return [a["pane_id"] for a in aq.queue(agents, live, aq.DEFAULTS)]


class ConfigTest(Env):
    def test_defaults_without_file(self):
        self.assertEqual(aq.load_config(), aq.DEFAULTS)

    def test_rejects_bad_configs(self):
        for text in (
            'status_order = ["blocked", "done", "idle", "working"]',
            'status_order = ["done", "blocked", "idle", "working", "unknown"]',
            'then = ["nope"]',
            'then = ["recent", "oldest"]',
            'then = ["tab", "tab"]',
            'colour = "red"',
        ):
            with self.subTest(text=text):
                self.write_config(text)
                with self.assertRaises(aq.ConfigError):
                    aq.load_config()

    def test_bad_config_exits_2_without_touching_herdr(self):
        self.write_config('then = ["nope"]')
        host = FakeHost([], [])
        self.assertEqual(self.run_with(host), 2)
        self.assertEqual(host.calls, [])

    def test_status_groups_share_done_and_idle(self):
        self.assertEqual(aq.status_groups(aq.DEFAULTS["status_order"]),
                         {"blocked": 0, "done": 1, "idle": 1, "working": 2, "unknown": 3})
        self.assertEqual(aq.status_groups(["working", "idle", "done", "blocked", "unknown"]),
                         {"working": 0, "idle": 1, "done": 1, "blocked": 2, "unknown": 3})


class ViewTest(Env):
    def test_default_view_sort(self):
        host = FakeHost([], [])
        self.assertEqual(self.run_with(host), 0)
        (view,) = host.methods("agent.view.set")
        self.assertEqual(view["source"], "plugin:agent-queue")
        self.assertEqual(view["sort"], [
            {"field": {"token": "agent_queue_snooze"}, "order": "asc"},
            {"field": {"token": "agent_queue_status"}, "order": "asc"},
            {"field": {"token": "agent_queue_pending"}, "order": "asc"},
            {"field": "status", "order": "asc"},
            {"field": "workspace_order", "order": "asc"},
            {"field": {"token": "agent_queue_tab"}, "order": "asc"},
            {"field": "state_change_seq", "order": "desc"},
        ])

    def test_idle_before_done_flips_status_and_then_is_configurable(self):
        self.write_config('status_order = ["blocked", "idle", "done", "working", "unknown"]\n'
                          'then = ["oldest"]')
        sort = aq.view_sort(aq.load_config())
        self.assertEqual(sort[3], {"field": "status", "order": "desc"})
        self.assertEqual(sort[4:], [{"field": "state_change_seq", "order": "asc"}])


AGENTS = [
    agent("w1:p1", "working", 50),
    agent("w1:p2", "idle", 40, tab="w1:t2", completion=2),
    agent("w1:p3", "done", 30, tab="w1:t2", completion=3),
    agent("w2:p4", "blocked", 10, workspace="w2", tab="w2:t9"),
    agent("w1:p5", "unknown", 60),
    agent("w1:p6", "done", 35, completion=6),
]
TABS = ["w1:t2", "w1:t1", "w2:t9"]   # t2 was moved left of t1


class QueueTest(Env):
    def order(self, config=None):
        live = {"spaces": {"w1": 0, "w2": 1}, "tabs": {t: i % 2 for i, t in enumerate(TABS)},
                "snoozed": {}, "dismissed": {}}
        live["tabs"]["w2:t9"] = 0
        return [a["pane_id"] for a in aq.queue(AGENTS, live, config or aq.DEFAULTS)]

    def test_default_queue(self):
        # blocked; done (tab t2 first); idle; working; unknown last
        self.assertEqual(self.order(),
                         ["w2:p4", "w1:p3", "w1:p6", "w1:p2", "w1:p1", "w1:p5"])

    def test_queue_matches_view_tokens(self):
        """The Python order and the sort the sidebar applies to synced tokens agree."""
        host = FakeHost([dict(a) for a in AGENTS], TABS)
        self.assertEqual(self.run_with(host, "sync"), 0)
        status_rank = {"blocked": 0, "done": 0, "idle": 1}  # name order inside a group
        def view_key(a):
            t = host.tokens[a["pane_id"]]
            return (t["agent_queue_snooze"], t["agent_queue_status"],
                    t["agent_queue_pending"],
                    status_rank.get(a["agent_status"], 0),
                    {"w1": 0, "w2": 1}[a["workspace_id"]], t["agent_queue_tab"],
                    -a["state_change_seq"])
        expected = [a["pane_id"] for a in sorted(AGENTS, key=view_key)]
        self.assertEqual(self.order(), expected)

    def test_blocked_stays_first_and_snoozed_stays_last(self):
        agents = [
            agent("w1:p1", "done", 10, completion=1),
            agent("w1:p2", "blocked", 20, tab="w1:t2"),
            agent("w1:p3", "idle", 30, tab="w1:t2", completion=2),
            agent("w1:p4", "blocked", 40, tab="w1:t2"),
        ]
        live = {"spaces": {"w1": 0}, "tabs": {"w1:t1": 1, "w1:t2": 0},
                "snoozed": {"w1:p4": 1000}, "dismissed": {"w1:p3": 2}}
        order = [a["pane_id"] for a in aq.queue(agents, live, aq.DEFAULTS)]
        self.assertEqual(order, ["w1:p2", "w1:p1", "w1:p3", "w1:p4"])


class SyncTest(Env):
    def test_writes_tokens_once_through_socket(self):
        host = FakeHost([dict(a) for a in AGENTS], TABS)
        self.assertEqual(self.run_with(host, "sync"), 0)
        self.assertEqual(host.tokens["w1:p3"],
                         {"agent_queue_snooze": "0", "agent_queue_snoozed": None,
                          "agent_queue_status": "0001", "agent_queue_pending": "0",
                          "agent_queue_tab": "0000"})
        self.assertEqual(host.tokens["w1:p1"]["agent_queue_status"], "0002")
        self.assertEqual(host.tokens["w1:p1"]["agent_queue_pending"], "1")
        self.assertEqual(host.tokens["w1:p1"]["agent_queue_tab"], "0001")
        self.assertEqual(host.tokens["w1:p5"]["agent_queue_status"], "0003")
        written = len(host.methods("pane.report_metadata"))
        self.assertEqual(written, len(AGENTS))
        self.assertEqual(self.run_with(host, "sync"), 0)
        self.assertEqual(len(host.methods("pane.report_metadata")), written)

    def test_status_change_rewrites_only_that_pane(self):
        host = FakeHost([dict(a) for a in AGENTS], TABS)
        self.run_with(host, "sync")
        before = len(host.methods("pane.report_metadata"))
        host.agents[0]["agent_status"] = "blocked"
        self.run_with(host, "sync")
        new = host.methods("pane.report_metadata")[before:]
        self.assertEqual([p["pane_id"] for p in new], ["w1:p1"])
        self.assertEqual(new[0]["tokens"]["agent_queue_status"], "0000")


class NavigateTest(Env):
    def host(self, focused=None):
        return FakeHost([dict(a) for a in AGENTS], TABS, focused=focused)

    def test_top_focuses_first(self):
        host = self.host(focused="w1:p1")
        self.run_with(host, "top")
        self.assertEqual(host.methods("agent.focus"), [{"target": "w2:p4"}])

    def test_next_walks_a_steady_list_although_focus_marks_done_seen(self):
        host = self.host(focused="w1:p1")
        self.run_with(host, "top")
        visited = [host.focused]
        for _ in range(6):
            self.run_with(host, "next")
            visited.append(host.focused)
        self.assertEqual(visited, ["w2:p4", "w1:p3", "w1:p6", "w1:p2", "w1:p1", "w1:p5", "w2:p4"])

    def test_prev_wraps_and_fresh_order_when_focus_moved_elsewhere(self):
        host = self.host(focused="w1:p1")
        self.run_with(host, "top")              # saved focus w2:p4
        host.focused = "w1:p2"                  # user clicked somewhere else
        self.run_with(host, "prev")
        self.assertEqual(host.focused, "w1:p6")
        host = self.host(focused="w2:p4")
        self.run_with(host, "prev")             # first in queue wraps to last
        self.assertEqual(host.focused, "w1:p5")

    def test_non_agent_focus_starts_at_either_end(self):
        host = self.host(focused="w1:shell")
        self.run_with(host, "next")
        self.assertEqual(host.focused, "w2:p4")
        host = self.host(focused="w1:shell")
        self.run_with(host, "prev")
        self.assertEqual(host.focused, "w1:p5")

    def test_action_context_names_the_current_pane(self):
        host = self.host(focused="w1:shell")
        context = json.dumps({"focused_pane_id": "w1:p3"})
        with patch.dict(os.environ, {"HERDR_PLUGIN_CONTEXT_JSON": context}):
            self.run_with(host, "next")
        self.assertEqual(host.focused, "w1:p6")
        self.assertEqual(host.methods("pane.current"), [])

    def test_no_agents_is_a_no_op(self):
        host = FakeHost([], [], focused="x")
        self.assertEqual(self.run_with(host, "top"), 0)
        self.assertEqual(host.methods("agent.focus"), [])


class SnoozeTest(Env):
    def setUp(self):
        super().setUp()
        self.now = 1_000_000.0
        patcher = patch.object(aq.time, "time", lambda: self.now)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.spawned = []
        patcher = patch.object(aq, "spawn_wake", self.spawned.append)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.host = FakeHost([dict(a) for a in AGENTS], TABS, focused="w2:p4")

    def snooze(self, pane):
        self.host.focused = pane
        return self.run_with(self.host, "snooze")

    def order(self):
        agents = self.host("agent.list")["agents"]
        with patch.object(aq, "call", self.host):
            live = aq.live_state(agents, aq.DEFAULTS)
        return [a["pane_id"] for a in aq.queue(agents, live, aq.DEFAULTS)]

    def test_snooze_moves_to_end_marks_tokens_and_focuses_new_top(self):
        self.assertEqual(self.snooze("w2:p4"), 0)
        # The new top was w1:p3; focusing it turned it idle.
        self.assertEqual(self.host.focused, "w1:p3")
        self.assertEqual(self.order(), ["w1:p6", "w1:p2", "w1:p3", "w1:p1", "w1:p5", "w2:p4"])
        self.assertEqual(self.host.tokens["w2:p4"]["agent_queue_snooze"], "1")
        self.assertRegex(self.host.tokens["w2:p4"]["agent_queue_snoozed"], r"^z \d\d:\d\d$")
        self.assertEqual(self.spawned, [self.now + 1800])

    def test_snooze_again_wakes_and_stays(self):
        self.snooze("w2:p4")
        self.assertEqual(self.snooze("w2:p4"), 0)
        self.assertEqual(self.host.focused, "w2:p4")
        self.assertEqual(self.host.tokens["w2:p4"]["agent_queue_snooze"], "0")
        self.assertIsNone(self.host.tokens["w2:p4"]["agent_queue_snoozed"])
        self.assertEqual(self.order()[0], "w2:p4")

    def test_snooze_ends_after_its_time(self):
        self.snooze("w2:p4")
        self.now += 1799
        self.assertEqual(self.order()[-1], "w2:p4")
        self.now += 2
        self.run_with(self.host, "sync")
        self.assertEqual(self.order()[0], "w2:p4")
        self.assertEqual(self.host.tokens["w2:p4"]["agent_queue_snooze"], "0")

    def test_snooze_ends_when_the_agent_changes_state(self):
        self.snooze("w1:p1")                  # working, snoozed
        self.assertEqual(self.order()[-1], "w1:p1")
        self.host.agents[0]["agent_status"] = "done"
        self.host.agents[0]["completion_seq"] = 99
        self.run_with(self.host, "sync")
        self.assertNotEqual(self.order()[-1], "w1:p1")
        self.assertEqual(self.host.tokens["w1:p1"]["agent_queue_snooze"], "0")

    def test_viewing_done_to_idle_keeps_the_snooze(self):
        self.snooze("w1:p3")                  # done
        self.host.agents[2]["agent_status"] = "idle"
        self.assertEqual(self.order()[-1], "w1:p3")

    def test_minutes_from_config_and_non_agent_refused(self):
        self.write_config("snooze_minutes = 5")
        self.snooze("w2:p4")
        self.assertEqual(self.spawned, [self.now + 300])
        self.assertEqual(self.snooze("w1:shell"), 1)
        self.write_config("snooze_minutes = 0")
        with self.assertRaises(aq.ConfigError):
            aq.load_config()

    def test_focus_keeps_snooze_and_expiry_returns_pending_above_dismissed(self):
        agents = [
            agent("w1:p1", "done", 10, completion=5),
            agent("w1:p2", "idle", 20, tab="w1:t2", completion=4),
        ]
        self.set_dismissed({"w1:p2": 4})
        self.host = FakeHost(agents, TABS, focused="w1:p1")
        self.assertEqual(self.snooze("w1:p1"), 0)
        self.assertEqual(self.host.focused, "w1:p2")
        self.assertEqual(self.order()[-1], "w1:p1")
        self.assertEqual(self.host.tokens["w1:p1"]["agent_queue_snooze"], "1")
        self.host("agent.focus", {"target": "w1:p1"})  # done -> idle
        self.assertEqual(self.host.agents[0]["agent_status"], "idle")
        self.run_with(self.host, "sync")
        self.assertEqual(self.order()[-1], "w1:p1")
        self.assertEqual(self.host.tokens["w1:p1"]["agent_queue_snooze"], "1")
        self.now += 1801
        self.run_with(self.host, "sync")
        self.assertEqual(self.order(), ["w1:p1", "w1:p2"])
        self.assertEqual(self.host.tokens["w1:p1"]["agent_queue_snooze"], "0")
        self.assertEqual(self.host.tokens["w1:p1"]["agent_queue_pending"], "0")
        self.assertEqual(self.host.tokens["w1:p2"]["agent_queue_pending"], "1")

    def test_dismiss_does_not_wake_a_snoozed_agent(self):
        self.host = FakeHost([
            agent("w1:p1", "done", 10, completion=5),
            agent("w1:p2", "done", 20, tab="w1:t2", completion=6),
        ], TABS, focused="w1:p1")
        self.snooze("w1:p1")
        self.host.focused = "w1:p1"
        self.assertEqual(self.run_with(self.host, "dismiss"), 0)
        self.assertEqual(self.order()[-1], "w1:p1")
        self.assertEqual(self.host.tokens["w1:p1"]["agent_queue_snooze"], "1")
        self.assertEqual(self.host.tokens["w1:p1"]["agent_queue_pending"], "1")


class PendingTest(Env):
    def test_opened_done_stays_above_dismissed_idle_in_queue_and_view(self):
        host = FakeHost([
            agent("w1:p1", "done", 10, completion=5),
            agent("w1:p2", "idle", 20, tab="w1:t2", completion=4),
        ], TABS, focused="w1:p1")
        self.set_dismissed({"w1:p2": 4})
        self.assertEqual(self.run_with(host), 0)
        (view,) = host.methods("agent.view.set")
        self.assertEqual(view["sort"][2],
                         {"field": {"token": "agent_queue_pending"}, "order": "asc"})
        self.assertEqual(self.run_with(host, "top"), 0)
        self.assertEqual(host.agents[0]["agent_status"], "idle")
        self.assertEqual(self.run_with(host, "sync"), 0)
        self.assertEqual(self.queue_order(host), ["w1:p1", "w1:p2"])
        self.assertEqual(host.tokens["w1:p1"]["agent_queue_pending"], "0")
        self.assertEqual(host.tokens["w1:p2"]["agent_queue_pending"], "1")


class DismissTest(Env):
    def test_dismiss_moves_to_dismissed_position_and_focuses_new_top(self):
        host = FakeHost([
            agent("w1:p1", "done", 10, completion=5),
            agent("w1:p2", "done", 20, tab="w1:t2", completion=6),
            agent("w1:p3", "idle", 30, completion=4),
        ], TABS, focused="w1:p1")
        self.set_dismissed({"w1:p3": 4})
        self.assertEqual(self.run_with(host, "dismiss"), 0)
        self.assertEqual(host.focused, "w1:p2")
        self.assertEqual(host.methods("agent.focus"), [{"target": "w1:p2"}])
        self.assertEqual(self.read_dismissed(), {"w1:p3": 4, "w1:p1": 5})
        self.assertEqual(self.run_with(host, "sync"), 0)
        self.assertEqual(self.queue_order(host), ["w1:p2", "w1:p1", "w1:p3"])
        self.assertEqual(host.tokens["w1:p1"]["agent_queue_pending"], "1")
        self.assertEqual(host.tokens["w1:p2"]["agent_queue_pending"], "0")

    def test_advancing_completion_seq_returns_dismissed_agent_to_pending(self):
        host = FakeHost([
            agent("w1:p1", "done", 10, completion=5),
            agent("w1:p2", "idle", 20, tab="w1:t2", completion=4),
            agent("w1:p3", "blocked", 30),
        ], TABS, focused="w1:p1")
        self.set_dismissed({"w1:p2": 4})
        self.assertEqual(self.run_with(host, "dismiss"), 0)
        self.assertEqual(host.focused, "w1:p3")
        self.assertEqual(self.read_dismissed(), {"w1:p2": 4, "w1:p1": 5})
        self.assertEqual(self.queue_order(host), ["w1:p3", "w1:p1", "w1:p2"])
        host.agents[0]["agent_status"] = "working"
        self.assertEqual(self.run_with(host, "sync"), 0)
        self.assertEqual(host.tokens["w1:p1"]["agent_queue_pending"], "1")
        host.agents[0]["agent_status"] = "done"
        host.agents[0]["completion_seq"] = 7
        self.assertEqual(self.run_with(host, "sync"), 0)
        self.assertEqual(host.tokens["w1:p1"]["agent_queue_pending"], "0")
        self.assertEqual(self.queue_order(host), ["w1:p3", "w1:p1", "w1:p2"])

    def test_dismiss_on_dismissed_agent_restores_pending_without_moving_focus(self):
        host = FakeHost([
            agent("w1:p1", "done", 10, completion=5),
            agent("w1:p2", "idle", 20, tab="w1:t2", completion=4),
            agent("w1:p3", "done", 30, completion=7),
        ], TABS, focused="w1:p2")
        self.set_dismissed({"w1:p1": 5, "w1:p2": 4})
        self.assertEqual(self.run_with(host, "dismiss"), 0)
        self.assertEqual(host.focused, "w1:p2")
        self.assertEqual(host.methods("agent.focus"), [])
        self.assertEqual(self.read_dismissed(), {"w1:p1": 5})
        self.assertEqual(self.run_with(host, "sync"), 0)
        self.assertEqual(self.queue_order(host), ["w1:p3", "w1:p2", "w1:p1"])
        self.assertEqual(host.tokens["w1:p2"]["agent_queue_pending"], "0")
        self.assertEqual(host.tokens["w1:p1"]["agent_queue_pending"], "1")

    def test_dismiss_refuses_without_changing_state(self):
        self.dismissed_path.write_text('{"w1:keep": 1}')
        cases = {
            "no agent": ([agent("w1:p1", "done", 10, completion=5)], "w1:shell"),
            "working": ([agent("w1:p1", "working", 10)], "w1:p1"),
            "blocked": ([agent("w1:p1", "blocked", 10)], "w1:p1"),
            "no completion_seq": ([agent("w1:p1", "done", 10)], "w1:p1"),
            "idle no completion_seq": ([agent("w1:p1", "idle", 10)], "w1:p1"),
        }
        for name, (agents, focused) in cases.items():
            with self.subTest(name):
                host = FakeHost(agents, TABS, focused=focused)
                err = io.StringIO()
                with redirect_stderr(err):
                    self.assertEqual(self.run_with(host, "dismiss"), 1)
                self.assertTrue(err.getvalue().strip())
                self.assertEqual(host.methods("agent.focus"), [])
                self.assertEqual(host.methods("pane.report_metadata"), [])
                self.assertEqual(self.dismissed_path.read_text(), '{"w1:keep": 1}')


class StartupTest(Env):
    def test_startup_marks_idle_dismissed_and_keeps_done_pending(self):
        host = FakeHost([
            agent("w1:p1", "idle", 10, completion=4),
            agent("w1:p2", "done", 20, tab="w1:t2", completion=5),
            agent("w1:p3", "idle", 30, tab="w1:t2"),
        ], TABS)
        self.set_dismissed({"w1:p1": 1, "gone:p9": 2})
        self.assertEqual(self.run_with(host, "startup"), 0)
        self.assertEqual(self.read_dismissed(), {"w1:p1": 4})
        self.assertEqual(host.tokens["w1:p2"]["agent_queue_pending"], "0")
        self.assertEqual(host.tokens["w1:p1"]["agent_queue_pending"], "1")
        self.assertEqual(self.queue_order(host), ["w1:p2", "w1:p3", "w1:p1"])

    def test_first_run_without_dismissed_file_marks_idle_dismissed(self):
        self.dismissed_path.unlink()
        host = FakeHost([
            agent("w1:p1", "done", 10, completion=5),
            agent("w1:p2", "idle", 20, tab="w1:t2", completion=4),
        ], TABS)
        self.assertEqual(self.run_with(host), 0)
        self.assertEqual(self.read_dismissed(), {"w1:p2": 4})
        self.assertEqual(host.tokens["w1:p1"]["agent_queue_pending"], "0")
        self.assertEqual(host.tokens["w1:p2"]["agent_queue_pending"], "1")
        self.assertEqual(self.queue_order(host), ["w1:p1", "w1:p2"])

    def test_apply_with_existing_dismissed_file_keeps_idle_pending(self):
        host = FakeHost([
            agent("w1:p1", "idle", 10, tab="w1:t2", completion=5),
            agent("w1:p2", "idle", 20, completion=4),
        ], TABS)
        self.set_dismissed({"w1:p2": 4})
        self.assertEqual(self.run_with(host), 0)
        self.assertEqual(self.read_dismissed(), {"w1:p2": 4})
        self.assertEqual(host.tokens["w1:p1"]["agent_queue_pending"], "0")
        self.assertEqual(host.tokens["w1:p2"]["agent_queue_pending"], "1")
        self.assertEqual(self.queue_order(host), ["w1:p1", "w1:p2"])


class ManifestTest(unittest.TestCase):
    def test_manifest(self):
        manifest = tomllib.loads((ROOT / "herdr-plugin.toml").read_text())
        self.assertEqual(manifest["id"], "agent-queue")
        self.assertEqual(manifest["version"], "1.0.0")
        self.assertEqual({a["id"] for a in manifest["actions"]},
                         {"top", "next", "prev", "apply", "snooze", "dismiss"})
        self.assertIn("pane.agent_status_changed", {e["on"] for e in manifest["events"]})
        self.assertFalse({"build", "hooks"} & manifest.keys())
        for entry in manifest["startup"] + manifest["events"] + manifest["actions"]:
            self.assertEqual(entry["command"][:2], ["python3", "agent_queue.py"])
        self.assertEqual(manifest["startup"][0]["command"],
                         ["python3", "agent_queue.py", "startup"])
        apply = next(a for a in manifest["actions"] if a["id"] == "apply")
        self.assertEqual(apply["command"], ["python3", "agent_queue.py"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
