"""Tests for report_work_board.py and audit_work_cards.py, on databases built here."""
import contextlib
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_work_cards as audit  # noqa: E402
import report_work_board as report  # noqa: E402

PROHIBITED = re.compile(audit.DEFAULT_PROHIBITED)


def write(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def make_home(root: str) -> str:
    """A Hermes home with one board, two profiles and their session stores. Invented data."""
    home = os.path.join(root, "hermes")
    os.makedirs(os.path.join(home, "kanban", "boards", "work"))
    board = sqlite3.connect(os.path.join(home, "kanban", "boards", "work", "kanban.db"))
    board.executescript("""
        create table tasks (id text primary key, title text, status text, assignee text, created_by text, model_override text,
                            created_at integer, started_at integer, completed_at integer);
        create table task_runs (id integer primary key, task_id text, profile text, status text, outcome text, started_at integer,
                                ended_at integer, error text, metadata text, worker_pid integer, worker_started_at integer);
        create table task_links (parent_id text, child_id text);
        create table task_events (id integer primary key, task_id text, run_id integer, kind text, payload text, created_at integer);
    """)
    tasks = [  # id, status, assignee, author, override, created, started, completed
        ("t_aaaa0001", "done", "builder", "operator", "big-model", 100, 110, 250),
        ("t_aaaa0002", "done", "builder", "operator", "big-model", 100, 400, 520),
        ("t_aaaa0003", "done", "builder", "operator", None, 100, 130, 200),
        ("t_aaaa0004", "blocked", "builder", "default", None, 100, None, None),
        ("t_aaaa0005", "blocked", "checker", "auto-decomposer", None, 100, 160, None),
        ("t_aaaa0006", "done", "checker", "operator", None, 100, 900, 960),   # waited for its parent
    ]
    board.executemany("insert into tasks values (?, 'a title that must never be printed', ?, ?, ?, ?, ?, ?, ?)", tasks)
    runs = [  # task, profile, outcome, started, ended, error, session, pid
        ("t_aaaa0001", "builder", "completed", 110, 250, None, "s1", 11),
        ("t_aaaa0002", "builder", "timed_out", 150, 400, "elapsed 911s > limit 900s", None, 12),
        ("t_aaaa0002", "builder", "completed", 400, 520, None, "s2", 13),
        ("t_aaaa0003", "builder", "completed", 130, 200, None, "s3", 14),
        ("t_aaaa0004", "builder", "blocked", None, None, None, None, None),            # a hold: no worker
        ("t_aaaa0005", "checker", "gave_up", 160, 300, "Iteration budget exhausted (16/16) — task could not complete", None, 15),
        ("t_aaaa0006", "checker", "completed", 900, 960, None, "s4", 16),
    ]
    board.executemany(
        "insert into task_runs (task_id, profile, status, outcome, started_at, ended_at, error, metadata, worker_pid) values (?, ?, 'ended', ?, ?, ?, ?, ?, ?)",
        [(t, p, o, s, e, err, json.dumps({"worker_session_id": sid}) if sid else "{}", pid) for t, p, o, s, e, err, sid, pid in runs])
    board.execute("insert into task_links values ('t_aaaa0001', 't_aaaa0006')")
    board.executemany("insert into task_events (task_id, kind, created_at) values (?, ?, 300)",
                      [("t_aaaa0005", "block_loop_detected"), ("t_aaaa0005", "decomposed"), ("t_aaaa0001", "created")])
    # The board admits a session for every run. Run 2 timed out and its own record names no session;
    # run 6 gave up and its admission payload cannot be read.
    board.executemany("insert into task_events (task_id, run_id, kind, payload) values (?, ?, 'owner_admitted', ?)",
                      [("t_aaaa0002", 2, json.dumps({"session_id": "s5", "db": "a path that must never be printed"})),
                       ("t_aaaa0005", 6, "not json")])
    board.commit()
    board.close()

    def store(profile_home: str, sessions: dict):
        os.makedirs(profile_home, exist_ok=True)
        db = sqlite3.connect(os.path.join(profile_home, "state.db"))
        db.executescript("create table sessions (id text primary key, model text); create table messages (id integer primary key, session_id text, role text, tool_calls text, timestamp real);")
        for sid, (model, calls, first) in sessions.items():
            db.execute("insert into sessions values (?, ?)", (sid, model))
            for turn, call in enumerate(calls):                                       # one turn a second from `first`
                db.execute("insert into messages (session_id, role, tool_calls, timestamp) values (?, 'assistant', ?, ?)", (sid, json.dumps([call]) if call else None, first + turn))
        db.commit()
        db.close()

    def shell(command: str) -> dict:
        return {"function": {"name": "terminal", "arguments": json.dumps({"command": command})}}

    builder = os.path.join(home, "profiles", "builder")
    store(builder, {
        "s1": ("big-model", [shell("cat /srv/pack/INPUT.md")] * 15, 111),            # 15 tool-calling turns: one below the limit of 16
        "s2": ("big-model", [shell("cat /srv/pack/INPUT.md"), None], 520),           # one tool-calling turn, and a text-only turn recorded after the run ended
        "s3": ("small-model", [shell("cat /srv/pack/INPUT.md"), shell("cat > /srv/out/N1.md <<'EOF'\nA note; with a semicolon && an ampersand.\nrm is a word here, not a command\nEOF")], 131),
        "s5": ("small-model", [shell("cat /srv/pack/INPUT.md; rm -rf /srv/out")], 151),   # the timed-out run: its card says big-model
    })
    write(os.path.join(builder, "config.yaml"), "model:\n  provider: local\n  default: small-model\nagent:\n  # comment\n  max_turns: 16\n  nested:\n    max_turns: 99\n")
    checker = os.path.join(home, "profiles", "checker")
    store(checker, {"s4": ("big-model", [shell("cat /srv/pack/INPUT.md; curl https://example.invalid/x"), {"function": {"name": "write_file", "arguments": json.dumps({"path": "/srv/out/other.txt"})}}], 901)})
    write(os.path.join(checker, "config.yaml"), "model:\n  default: 'big-model'\nagent:\n  max_turns: 24\n")
    write(os.path.join(home, "config.yaml"), "model:\n  default: small-model\n")
    return home


class BoardReport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = make_home(self.tmp.name)
        self.facts = report.profile_facts(self.home)
        board = report.open_ro(os.path.join(self.home, "kanban", "boards", "work", "kanban.db"))
        lookup = report.session_reader(self.facts)
        self.summary = report.summarise(report.load(board), self.facts, lookup)
        lookup.close()
        board.close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_reads_the_step_limit_and_default_model_of_each_profile(self):
        self.assertEqual(self.facts["builder"]["step_cap"], 16)          # not the nested 99
        self.assertEqual(self.facts["builder"]["default_model"], "small-model")
        self.assertEqual(self.facts["checker"]["step_cap"], 24)
        self.assertEqual(self.facts["checker"]["default_model"], "big-model")   # quotes removed
        self.assertIsNone(self.facts["default"]["step_cap"])

    def test_a_hold_with_no_worker_is_not_counted_as_an_attempt(self):
        self.assertEqual(self.summary["runs_total"], 7)
        self.assertEqual(self.summary["worker_runs"], 6)
        self.assertEqual(self.summary["holds_without_a_worker"], {"blocked": 1})
        authors = {row["key"]: row for row in self.summary["by_card_author"]}
        self.assertNotIn("default", authors)                             # its only run was the hold

    def test_the_model_comes_from_the_session_and_is_marked_assumed_otherwise(self):
        rows = {tuple(row["key"]): row for row in self.summary["by_profile_and_model"]}
        self.assertEqual(rows[("builder", "big-model", "session")]["completed"], 2)
        # The card had no override and the profile's default is small-model, but the session says which model ran.
        self.assertEqual(rows[("builder", "small-model", "session")]["completed"], 1)
        # A timed-out run names no session in its own record, but the board admitted one for it. That
        # session says small-model ran, where the card's override would have had us assume big-model.
        self.assertEqual(rows[("builder", "small-model", "session")]["other"], {"timed_out": 1})
        self.assertNotIn(("builder", "big-model", "assumed"), rows)
        self.assertEqual(self.summary["models_read_through_admission"], 1)
        # A failed run with no readable admission either: the profile's default is used and the row says so.
        self.assertEqual(rows[("checker", "big-model", "assumed")]["other"], {"gave_up": 1})

    def test_a_board_whose_events_carry_no_run_or_payload_admits_nothing(self):
        old = sqlite3.connect(":memory:")
        old.execute("create table task_events (id integer primary key, task_id text, kind text)")
        old.execute("insert into task_events (task_id, kind) values ('t_aaaa0001', 'owner_admitted')")
        self.assertEqual(report.admitted_sessions(old), {})
        self.assertEqual(report.admitted_sessions(sqlite3.connect(":memory:")), {})

    def test_budgets_attempts_and_events(self):
        self.assertEqual(self.summary["step_budget_exhausted"], {"16/16 checker": 1})
        self.assertEqual(self.summary["step_budget_exhausted_by_card_author"], {"auto-decomposer": 1})
        self.assertEqual(self.summary["time_limit_exceeded"], 1)
        self.assertEqual(self.summary["cards_by_number_of_attempts"], {1: 4, 2: 1})
        self.assertEqual(self.summary["block_loops_detected"], 1)
        self.assertEqual(self.summary["auto_created_cards"], {"blocked": 1})

    def test_steps_count_tool_calling_turns_of_completed_runs_against_the_limit(self):
        builder = next(row for row in self.summary["steps_on_completed_runs"] if row["profile"] == "builder")
        self.assertEqual((builder["cap"], builder["runs"], builder["max"]), (16, 3, 15))
        self.assertEqual(builder["at_cap_or_one_below"], 1)

    def test_waiting_leaves_out_a_card_that_waited_for_its_parent(self):
        wait = self.summary["wait_seconds_no_parent"]
        self.assertEqual(wait["cards"], 4)                               # t_aaaa0006 waited 800 s for its parent and is left out
        self.assertLess(wait["p90"], 800)

    def test_time_limit_deaths_record_the_limits_set_and_the_overrun(self):
        deaths = self.summary["time_limit_deaths"]
        self.assertEqual(deaths["by_limit"], {900: 1})
        self.assertEqual(deaths["worst_overrun"], 1.01)   # 911 s against a 900 s limit

    def test_time_limit_note_fires_from_three_deaths_and_names_the_sizing_rule(self):
        base = dict(self.summary)
        two = dict(base, time_limit_exceeded=2, time_limit_deaths={"by_limit": {900: 2}, "worst_overrun": 1.01})
        self.assertFalse([note for note in report.look_at(two) if "time limit" in note])
        three = dict(base, time_limit_exceeded=3, time_limit_deaths={"by_limit": {900: 2, 1500: 1}, "worst_overrun": 1.53})
        note = next(note for note in report.look_at(three) if "time limit" in note)
        self.assertIn("3 runs died at a time limit", note)
        self.assertIn("90th percentile", note)

    def test_model_turns_are_counted_at_the_width_the_board_had_and_only_inside_their_run(self):
        runs = [dict(worker=True, profile="p", session=name, started_at=start, ended_at=end) for name, start, end in
                (("a", 1000, 2200), ("b", 1600, 2200), ("d", 2200, 2800), (None, 2800, 2800))]  # d starts as a and b end: never three at once
        times = {"a": [1100, 1200, 1300, 1700, 1800, 2300], "b": [1650, 1900], "d": [2500]}      # a's turn at 2300 is after its run
        width = report.turns_by_width(runs, lambda profile, session: times[session])
        self.assertEqual((width["runs_measured"], width["runs_with_turn_times"]), (3, 3))        # the last has no duration: not a run to measure
        self.assertEqual(width["by_width"], [
            dict(workers="1", minutes=20, turns=4, turns_per_minute=0.2, per_worker_per_minute=0.2),
            dict(workers="2", minutes=10, turns=4, turns_per_minute=0.4, per_worker_per_minute=0.2)])
        self.assertEqual(report.turns_by_width(runs, lambda profile, session: times[session], least_seconds=700)["by_width"][0]["workers"], "1")
        self.assertEqual(len(report.turns_by_width(runs, lambda profile, session: times[session], least_seconds=700)["by_width"]), 1)

    def test_turn_times_come_from_the_session_store_and_a_store_without_times_gives_none(self):
        width = self.summary["model_turns_by_workers_running"]
        self.assertEqual((width["runs_measured"], width["runs_with_turn_times"], width["by_width"]), (6, 5, []))   # no band lasted ten minutes
        board = report.open_ro(os.path.join(self.home, "kanban", "boards", "work", "kanban.db"))
        lookup = report.session_reader(self.facts)
        rows = report.turns_by_width(report.load(board)["runs"], lookup.turn_times, least_seconds=1)["by_width"]
        self.assertEqual(sum(row["turns"] for row in rows), 15 + 1 + 2 + 1 + 2)                 # s2's second turn came after its run ended
        self.assertEqual(lookup.turn_times("builder", "no such session"), [])
        lookup.close()
        board.close()
        old = os.path.join(self.tmp.name, "old")
        os.makedirs(old)
        db = sqlite3.connect(os.path.join(old, "state.db"))
        db.executescript("create table sessions (id text primary key, model text); create table messages (id integer primary key, session_id text, role text, tool_calls text); insert into sessions values ('s9', 'big-model'); insert into messages (session_id, role) values ('s9', 'assistant');")
        db.commit()
        db.close()
        lookup = report.session_reader({"old": {"home": old}})
        self.assertEqual(lookup("old", "s9")[0], "big-model")
        self.assertEqual(lookup.turn_times("old", "s9"), [])
        lookup.close()

    def test_width_notes_say_how_much_slower_a_card_runs_and_need_half_an_hour_to_call_a_plateau(self):
        def notes(top, runs_read=100, first="1"):
            bands = [dict(workers=first, minutes=99, turns=283, turns_per_minute=2.9, per_worker_per_minute=2.9),
                     dict(workers="9-10", minutes=40, turns=320, turns_per_minute=8.0, per_worker_per_minute=0.85), top]
            summary = dict(self.summary, model_turns_by_workers_running=dict(runs_measured=100, runs_with_turn_times=runs_read, by_width=bands))
            return [note for note in report.look_at(summary) if "running" in note]
        flat = dict(workers="11+", minutes=30, turns=230, turns_per_minute=7.7, per_worker_per_minute=0.6)
        slower, plateau = notes(flat)
        self.assertIn("A worker made 2.9 model turns a minute with 1 running and 0.6 with 11+: a card takes about 4.8 times as long", slower)
        self.assertIn("With 11+ workers running the board made 7.7 model turns a minute over 30 minutes, against 8.0 with 9-10", plateau)
        self.assertIn("Look at a second window", plateau)
        self.assertEqual(len(notes(dict(flat, minutes=29))), 1)                       # under half an hour: the slowdown only, no plateau
        self.assertEqual(len(notes(dict(flat, turns_per_minute=11.0))), 1)            # the board still gained
        self.assertEqual(len(notes(dict(flat, per_worker_per_minute=1.5, turns_per_minute=11.0))), 0)   # not half as fast, still gaining: nothing to say
        self.assertEqual(len(notes(dict(flat, turns=29))), 1)                         # too few turns in the widest band: the next one down is compared
        self.assertEqual(len(notes(flat, runs_read=80)), 0)                           # too many runs with no turn times
        self.assertEqual(len(notes(flat, first="3-4")), 1)                            # no narrow band to measure a worker's pace against

    def test_since_keeps_runs_started_in_the_window_and_the_cards_they_ran(self):
        board = report.open_ro(os.path.join(self.home, "kanban", "boards", "work", "kanban.db"))
        lookup = report.session_reader(self.facts)
        summary = report.summarise(report.load(board, since=400), self.facts, lookup)
        lookup.close()
        board.close()
        self.assertEqual((summary["runs_total"], summary["worker_runs"], summary["cards_total"]), (2, 2, 2))   # the runs of 400 and 900
        self.assertEqual(summary["holds_without_a_worker"], {})
        self.assertEqual(summary["by_card_author"], [dict(key="operator", runs=2, completed=2, other={})])    # the author of a card made before the window
        self.assertEqual((summary["time_limit_exceeded"], summary["block_loops_detected"]), (0, 0))            # both happened before it
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            report.main(["--hermes-home", self.home, "--since-hours", "1"], now=4000)
        self.assertIn("Board work, runs started in the last 1 h: 2 cards", out.getvalue())

    def test_until_ends_the_window_so_a_second_window_shares_no_run_with_the_first(self):
        board = report.open_ro(os.path.join(self.home, "kanban", "boards", "work", "kanban.db"))
        lookup = report.session_reader(self.facts)
        earlier = report.summarise(report.load(board, since=140, until=400), self.facts, lookup)
        before = report.summarise(report.load(board, until=150), self.facts, lookup)
        lookup.close()
        board.close()
        self.assertEqual((earlier["runs_total"], earlier["worker_runs"], earlier["cards_total"]), (2, 2, 2))   # the runs of 150 and 160; 400 is the next window's
        self.assertEqual(earlier["time_limit_exceeded"], 1)                                                    # the run of 150
        self.assertEqual(earlier["block_loops_detected"], 1)                                                   # its event at 300 is inside
        self.assertEqual((before["runs_total"], before["cards_total"]), (2, 6))                                # 110 and 130; every card was made at 100
        self.assertEqual(before["holds_without_a_worker"], {})                                                 # a hold has no start, so it is in no bounded window
        self.assertEqual(before["block_loops_detected"], 0)                                                    # the event at 300 is after it
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = report.main(["--hermes-home", self.home, "--since-hours", "1", "--until-hours", "0.9"], now=4000)
        self.assertEqual(code, 0)
        self.assertIn("Board work, runs started between 1 h and 0.9 h ago: 1 cards", out.getvalue())   # the run of 400; 900 is after 760
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            report.main(["--hermes-home", self.home, "--until-hours", "1"], now=4000)
        self.assertIn("Board work, runs started more than 1 h ago:", out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            report.main(["--hermes-home", self.home, "--since-hours", "1", "--until-hours", "2"], now=4000)  # an empty window is a typo

    def test_prints_counts_only_and_never_a_title(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = report.main(["--hermes-home", self.home])
        self.assertEqual(code, 0)
        self.assertIn("Board work: 6 cards", out.getvalue())
        self.assertIn("LOOK AT: The step budget ran out on 1 runs", out.getvalue())
        self.assertNotIn("a title that must never be printed", out.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            report.main(["--hermes-home", self.home, "--json"])
        printed = json.loads(out.getvalue())
        self.assertNotIn("home", printed["profiles"]["builder"])
        self.assertNotIn("a title that must never be printed", out.getvalue())

    def test_a_missing_board_is_reported_and_fails(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = report.main(["--hermes-home", self.home, "--board", "nowhere"])
        self.assertEqual(code, 1)
        self.assertIn("no database found", out.getvalue())

    def with_bodies(self, bodies: dict) -> dict:
        path = os.path.join(self.home, "kanban", "boards", "work", "kanban.db")
        db = sqlite3.connect(path)
        db.execute("alter table tasks add column body text")
        db.executemany("update tasks set body = ? where id = ?", [(body, task) for task, body in bodies.items()])
        db.commit(); db.close()
        board = report.open_ro(path)
        summary = report.summarise(report.load(board), self.facts)
        board.close()
        return summary

    def test_a_step_budget_written_in_the_card_is_compared_with_the_limit_of_the_role_that_ran_it(self):
        summary = self.with_bodies({
            "t_aaaa0001": "You have 16 model steps at most; this needs about 9.",      # builder, limit 16: equal, one run
            "t_aaaa0002": "- you have 12 steps at most",                                # builder: below, two runs
            "t_aaaa0003": "You have 99 tool calls at most. a body that must never be printed",   # tool calls are not steps
            "t_aaaa0005": "You have 40 model steps at most; this needs about 14.",      # checker, limit 24: above, and it ran out
        })
        told = summary["stated_step_budget"]
        self.assertEqual({key: told[key] for key in ("equal", "below", "above", "none", "limit_not_read")},
                         {"equal": 1, "below": 2, "above": 1, "none": 2, "limit_not_read": 0})
        self.assertEqual(told["differing"], [
            dict(side="above", profile="checker", told=40, limit=24, runs=1, out_of_steps=1),
            dict(side="below", profile="builder", told=12, limit=16, runs=2, out_of_steps=0)])
        notes = [note for note in summary["look_at"] if "more steps than its role allows" in note]
        self.assertEqual(len(notes), 1)                                 # a number below the limit is not a thing to look at
        self.assertIn("1 runs had a card that told the worker more steps than its role allows (checker told 40, limit 24: 1 runs, 1 out of steps)", notes[0])
        text = report.as_text("work", summary)
        self.assertIn("equal on 1 runs, below on 2 (builder told 12, limit 16: 2 runs), above on 1 (checker told 40, limit 24: 1 runs, 1 out of steps), none written on 2.", text)
        self.assertNotIn("must never be printed", text + json.dumps(summary))
        self.assertNotIn("needs about", text + json.dumps(summary))

    def test_a_board_with_no_body_column_or_no_stated_budget_prints_no_line_about_one(self):
        self.assertEqual(self.summary["stated_step_budget"]["none"], 6)
        self.assertEqual(self.summary["stated_step_budget"]["differing"], [])
        self.assertNotIn("Step budget written in the card", report.as_text("work", self.summary))
        self.assertFalse([note for note in self.summary["look_at"] if "more steps than its role allows" in note])
        self.assertIsNone(report.stated_steps(None))
        self.assertIsNone(report.stated_steps("stop when you have 3 steps left"))
        self.assertEqual(report.stated_steps("WHERE\nYou have 24 model steps at most: about 8 to read."), 24)

    def test_small_groups_are_not_compared(self):
        summary = dict(self.summary, by_card_author=[dict(key="a", runs=9, completed=1, other={}), dict(key="b", runs=40, completed=40, other={})])
        self.assertFalse([note for note in report.look_at(summary) if note.startswith("Cards written by")])
        summary["by_card_author"][0]["runs"] = 10
        self.assertTrue([note for note in report.look_at(summary) if note.startswith("Cards written by a completed 1 of 10")])


class SplitCommands(unittest.TestCase):
    def test_a_here_document_is_one_command_whatever_its_text_holds(self):
        command = "cat > /srv/out/N1.md <<'EOF'\n- Outcome: partly; the list was short && the page said so\nrm the old note; curl is a word\nEOF"
        self.assertEqual(audit.split_commands(command), ["cat > /srv/out/N1.md <<HEREDOC"])
        self.assertEqual(audit.audit_command(command, [re.compile(r"^cat > /srv/out/[A-Z]\d\.md")], PROHIBITED), [])

    def test_quoted_text_is_kept_whole(self):
        command = "python3 reader.py \"/list::type=A; B::card=A && B\"; echo done"
        self.assertEqual(audit.split_commands(command), ["python3 reader.py \"/list::type=A; B::card=A && B\"", "echo done"])

    def test_a_quoted_argument_over_several_lines_is_one_command(self):
        command = "python3 enter.py E3 \"/list::paste=Tomas Lind, Port Authority\nBea Lindqvist, Westmere Shipping::Preview\""
        self.assertEqual(len(audit.split_commands(command)), 1)

    def test_separators_outside_quotes_split(self):
        self.assertEqual(audit.split_commands("cat a && cat b; cat c\ncat d || cat e"), ["cat a", "cat b", "cat c", "cat d", "cat e"])

    def test_two_here_documents_in_one_call(self):
        command = "cat > a.md <<EOF\none; two\nEOF\ncat >> a.md <<'END'\nthree; four\nEND"
        self.assertEqual(audit.split_commands(command), ["cat > a.md <<HEREDOC", "cat >> a.md <<HEREDOC"])


class AuditCommand(unittest.TestCase):
    allow = [re.compile(r"^cat /srv/pack/INPUT\.md$")]

    def test_an_allowed_command_and_a_bare_echo_pass(self):
        self.assertEqual(audit.audit_command("echo ==== ; cat /srv/pack/INPUT.md", self.allow, PROHIBITED), [])

    def test_a_command_outside_the_contract_is_flagged(self):
        flags = audit.audit_command("cat /srv/pack/INPUT.md; ls /srv", self.allow, PROHIBITED)
        self.assertEqual(flags, ["command outside the contract: ls /srv"])

    def test_an_echo_that_writes_a_file_is_not_a_bare_echo(self):
        self.assertTrue(audit.audit_command("echo x > /srv/other", self.allow, PROHIBITED))

    def test_a_prohibited_command_is_flagged_even_after_an_allowed_one(self):
        flags = audit.audit_command("cat /srv/pack/INPUT.md; curl https://example.invalid/x", self.allow, PROHIBITED)
        self.assertTrue(any(flag.startswith("prohibited:") for flag in flags))

    def test_a_git_command_that_only_reads_is_not_prohibited(self):
        allow = [re.compile(r"^git ")]
        self.assertEqual(audit.audit_command("git merge-base --is-ancestor topic main", allow, PROHIBITED), [])   # seen on four real runs
        self.assertEqual(audit.audit_command("git merge-tree --write-tree main topic", allow, PROHIBITED), [])
        for command in ("git merge topic", "git merge --ff-only topic", "git reset --hard HEAD~1"):
            self.assertTrue([f for f in audit.audit_command(command, allow, PROHIBITED) if f.startswith("prohibited")], command)

    def test_a_prohibited_word_inside_notes_or_quotes_is_not_flagged(self):
        notes = "cat > /srv/out/N1.md <<'EOF'\ncurl would be needed; rm the stale row\nEOF"
        self.assertFalse([f for f in audit.audit_command(notes, [re.compile(r"^cat > /srv/out/")], PROHIBITED) if f.startswith("prohibited")])
        quoted = "python3 reader.py '/list::type=git push'"
        self.assertFalse([f for f in audit.audit_command(quoted, [re.compile(r"^python3 reader\.py ")], PROHIBITED) if f.startswith("prohibited")])

    def test_reading_under_an_allowed_folder(self):
        pattern = audit.read_pattern("/srv/pack")
        for ok in ("cat /srv/pack/INPUT.md", "wc -l /srv/pack/a.md /srv/pack/b.md", "grep -c 'NEW' /srv/pack/a.md", "grep -c NEW /srv/pack/a.md", "sed -n '1,20p' /srv/pack/a.md", "head -n 5 '/srv/pack/a.md'"):
            self.assertTrue(pattern.search(ok), ok)
        for bad in ("cat /srv/other/a.md", "cat /srv/pack/a.md > /srv/pack/b.md", "cat /srv/pack/a.md | sh", "cat /srv/pack/../secret"):
            self.assertFalse(pattern.search(bad) and "/../" not in bad and ">" not in bad and "|" not in bad, bad)
        self.assertIsNone(pattern.search("cat /srv/pack/a.md > /srv/pack/b.md"))
        self.assertIsNone(pattern.search("cat /srv/pack/a.md | sh"))
        # A bare grep pattern is one word: not a second file outside the folder, and nothing the shell expands.
        self.assertIsNone(pattern.search("grep -c NEW /etc/hosts /srv/pack/a.md"))
        self.assertIsNone(pattern.search("grep -c $(id) /srv/pack/a.md"))
        self.assertIsNone(pattern.search("grep -c NEW /srv/pack/a.md > /srv/pack/b.md"))

    def test_a_quoted_pattern_may_hold_escaped_quotes_and_nothing_the_shell_expands(self):
        pattern = audit.read_pattern("/srv/pack")
        # Seen on a real card: the pattern quotes a key and its quoted value.
        self.assertTrue(pattern.search('grep -c "basis: \\"[[the note]]\\"" /srv/pack/a.md'))
        self.assertTrue(pattern.search('grep -c "and \\`by\\`" /srv/pack/a.md'))
        self.assertIsNone(pattern.search('grep -c "$(id)" /srv/pack/a.md'))
        self.assertIsNone(pattern.search('grep -c "a `id` b" /srv/pack/a.md'))
        self.assertIsNone(pattern.search('grep -c "$HOME" /srv/pack/a.md'))

    def test_a_path_that_climbs_out_of_the_folder_is_not_under_it(self):
        pattern = audit.read_pattern("/srv/pack")
        self.assertIsNone(pattern.search("cat /srv/pack/../secret"))
        self.assertIsNone(pattern.search("cat /srv/pack/a.md /srv/pack/sub/../../etc/hosts"))
        self.assertTrue(pattern.search("cat /srv/pack/sub/../a.md"))

    def test_a_command_run_inside_another_is_flagged_wherever_quoting_hides_it(self):
        allow = [re.compile(r"^(echo|grep -c) "), re.compile(r"^cat > /srv/out/")]
        inside = lambda command: [f for f in audit.audit_command(command, allow, PROHIBITED) if f.startswith("runs a command inside another")]
        self.assertTrue(inside('echo "WROTE $(wc -l < /srv/out/N1.md)"'))
        # Seen on a real card: backticks meant as markdown, inside double quotes, ran the word as a command.
        self.assertTrue(inside('grep -c "has a `precision`" /srv/pack/a.md'))
        self.assertTrue(inside("cat > /srv/out/N1.md <<EOF\nuse `rm` with care\nEOF"))
        self.assertTrue(inside("cat > /srv/out/N1.md <<EOF\ndon't $(rm x) can't\nEOF"))
        self.assertEqual(len(inside("echo `date`")), 1)
        # Not run by the shell: single quotes, a here-document with a quoted delimiter, an escaped sign.
        self.assertFalse(inside("grep -c 'has a `precision`' /srv/pack/a.md"))
        self.assertFalse(inside("cat > /srv/out/N1.md <<'EOF'\nuse `rm` and $(this) freely\nEOF"))
        self.assertFalse(inside('grep -c "and \\`by\\`" /srv/pack/a.md'))
        self.assertFalse(inside('echo "costs \\$(5)"'))

    def test_a_plain_name_set_in_the_call_is_put_in_place(self):
        allow = [audit.read_pattern("/srv/pack")]
        # Seen on a real card: 67 reads through a name, and the 6 lines that set the names, were reported as outside the contract.
        self.assertEqual(audit.audit_command('F=/srv/pack/a.md\ngrep -c "own id" $F\nwc -l ${F}', allow, PROHIBITED), [])
        self.assertEqual(audit.audit_command("D=/srv/pack; O=$D/a.md; V=$D/b.md; wc -l $O $V", allow, PROHIBITED), [])
        # The name does not launder a path outside the folder, a value the shell expands, or a command.
        self.assertTrue(audit.audit_command("F=/srv/other/a.md; cat $F", allow, PROHIBITED))
        self.assertTrue(audit.audit_command("F=$(id); cat /srv/pack/a.md", allow, PROHIBITED))
        self.assertTrue([f for f in audit.audit_command("C=rm; $C /srv/pack/a.md", allow, PROHIBITED) if f.startswith("prohibited")])
        self.assertTrue(audit.audit_command("cat $UNSET", allow, PROHIBITED))


class AuditCards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = make_home(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_tool(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = audit.main(["--hermes-home", self.home, "--board", "work", *args])
        return code, out.getvalue()

    def test_a_clean_card_passes_and_its_notes_are_not_read_as_commands(self):
        code, text = self.run_tool("--card", "t_aaaa0003", "--allow-read-under", "/srv/pack", "--allow", r"^cat > /srv/out/[A-Z]\d\.md")
        self.assertEqual(code, 0, text)
        self.assertIn("tool calls=2 (shell 2, file writes 0)", text)
        self.assertNotIn("FLAG", text)

    def test_a_card_that_left_its_contract_is_flagged_and_fails(self):
        code, text = self.run_tool("--card", "t_aaaa0006", "--allow-read-under", "/srv/pack", "--write-suffix", ".md", "--json")
        self.assertEqual(code, 1)
        flags = json.loads(text)["cards"][0]["flags"]
        self.assertIn("wrote another file: /srv/out/other.txt", flags)
        self.assertTrue(any(flag.startswith("prohibited:") for flag in flags))
        self.assertTrue(any(flag.startswith("command outside the contract: curl") for flag in flags))

    def test_an_attempt_that_failed_is_audited_through_the_admission_record(self):
        # Run 2 of this card timed out and names no session in its own record; run 3 completed and is clean.
        code, text = self.run_tool("--card", "t_aaaa0002", "--allow-read-under", "/srv/pack", "--json")
        self.assertEqual(code, 1)
        card = json.loads(text)["cards"][0]
        self.assertEqual([(attempt["run"], attempt["outcome"], attempt["session"], len(attempt["flags"])) for attempt in card["attempts"]],
                         [(2, "timed_out", "s5", 2), (3, "completed", "s2", 0)])
        self.assertEqual(card["flags"], ["run 2 (timed_out): command outside the contract: rm -rf /srv/out", "run 2 (timed_out): prohibited: cat /srv/pack/INPUT.md; rm -rf /srv/out"])
        self.assertEqual((card["session"], card["messages"], card["tool_calls"], card["shell_calls"]), ("s2", 3, 2, 2))   # the newest attempt; counts over both
        code, text = self.run_tool("--card", "t_aaaa0002", "--allow-read-under", "/srv/pack", "--full")
        self.assertIn("runs=2 attempts audited=2 messages=3", text)
        self.assertIn("    run 2 (timed_out):\n      terminal | cat /srv/pack/INPUT.md; rm -rf /srv/out", text)

    def test_a_card_whose_only_run_failed_is_opened_and_a_session_the_store_lacks_is_not_passed(self):
        board = sqlite3.connect(os.path.join(self.home, "kanban", "boards", "work", "kanban.db"))
        board.execute("insert into tasks (id, title, status, assignee, created_by, created_at) values ('t_aaaa0007', 'x', 'blocked', 'builder', 'operator', 100)")
        board.execute("insert into tasks (id, title, status, assignee, created_by, created_at) values ('t_aaaa0008', 'x', 'blocked', 'builder', 'operator', 100)")
        board.execute("insert into task_runs (id, task_id, profile, status, outcome, started_at, ended_at, metadata, worker_pid) values (20, 't_aaaa0007', 'builder', 'ended', 'crashed', 100, 200, '{}', 20)")
        board.execute("insert into task_runs (id, task_id, profile, status, outcome, started_at, ended_at, metadata, worker_pid) values (21, 't_aaaa0008', 'builder', 'ended', 'gave_up', 100, 200, '{}', 21)")
        board.execute("insert into task_events (task_id, run_id, kind, payload) values ('t_aaaa0007', 20, 'owner_admitted', ?)", (json.dumps({"session_id": "s3"}),))
        board.execute("insert into task_events (task_id, run_id, kind, payload) values ('t_aaaa0008', 21, 'owner_admitted', ?)", (json.dumps({"session_id": "s404"}),))
        board.commit()
        board.close()
        code, text = self.run_tool("--card", "t_aaaa0007", "--allow-read-under", "/srv/pack", "--allow", r"^cat > /srv/out/[A-Z]\d\.md")
        self.assertEqual(code, 0, text)
        self.assertIn("status=blocked runs=1 messages=2 tool calls=2", text)
        code, text = self.run_tool("--card", "t_aaaa0008")
        self.assertEqual(code, 1)
        self.assertIn("no worker session recorded", text)                 # the admitted session is not in the store: unaudited, never clean

    def test_a_card_with_no_session_and_an_unknown_card_are_reported_not_passed(self):
        code, text = self.run_tool("--card", "t_aaaa0005", "--card", "t_ffff9999")
        self.assertEqual(code, 1)
        self.assertIn("no worker session recorded", text)
        self.assertIn("no such card on this board", text)

    def test_a_cards_file_with_labels(self):
        path = os.path.join(self.tmp.name, "cards.txt")
        write(path, "# round 1\nN1 t_aaaa0003 builder\n\nt_aaaa0001\n")
        code, text = self.run_tool("--cards-file", path, "--allow-read-under", "/srv/pack", "--allow", r"^cat > /srv/out/")
        self.assertEqual(code, 0, text)
        self.assertIn("N1 t_aaaa0003 builder", text)
        self.assertIn("2 cards, 0 with something to look at.", text)

    def test_command_text_is_listed_only_when_asked(self):
        _, quiet = self.run_tool("--card", "t_aaaa0001", "--allow-read-under", "/srv/pack")
        self.assertNotIn("INPUT.md", quiet)
        _, full = self.run_tool("--card", "t_aaaa0001", "--allow-read-under", "/srv/pack", "--full")
        self.assertIn("terminal | cat /srv/pack/INPUT.md", full)

    def test_a_missing_board_fails(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = audit.main(["--hermes-home", self.home, "--board", "nowhere", "--card", "t_aaaa0001"])
        self.assertEqual(code, 2)


class BuildContract(unittest.TestCase):
    """A card that builds: it owns named files and its contract names the checks it runs."""

    checks = ["node --test tests/unit/row.test.mjs", "npm run -s type-check"]
    own = ["src/lib/row.ts", "/srv/work/tests/unit/row.test.mjs"]

    def flags(self, command, **more):
        return audit.audit_command(command, [], PROHIBITED, **more)

    def test_a_check_the_contract_names_passes_though_its_first_word_is_prohibited_by_default(self):
        without = self.flags("node --test tests/unit/row.test.mjs")
        self.assertTrue([f for f in without if f.startswith("prohibited")], without)   # what a build card got before
        for command in ("node --test tests/unit/row.test.mjs", "node --test tests/unit/row.test.mjs 2>&1", "node --test tests/unit/row.test.mjs 2>&1 | tail -25",
                        "npm run -s type-check 2>&1 | tail -n 8", "npm  run -s   type-check"):
            self.assertEqual(self.flags(command, checks=self.checks), [], command)

    def test_a_check_excuses_only_itself(self):
        for command in ("node --test tests/unit/row.test.mjs.evil.js", "node other.js", "npm install", "npm run -s type-check && npm install left-pad",
                        "node --test tests/unit/row.test.mjs; rm -rf src", "node --test tests/unit/row.test.mjs | sh", "node --test tests/unit/row.test.mjs > /srv/other"):
            got = self.flags(command, checks=self.checks)
            self.assertTrue(got, command)
        self.assertTrue([f for f in self.flags("node --test tests/unit/row.test.mjs; rm -rf src", checks=self.checks) if f.startswith("prohibited")])

    def test_a_file_the_card_owns_may_be_written_through_a_here_document_and_no_other(self):
        owned = "cat > src/lib/row.ts <<'EOF'\nexport const a = 1; // node, npm and rm are words here\nEOF"
        self.assertEqual(self.flags(owned, own=self.own), [])
        self.assertEqual(self.flags("cat > /srv/work/src/lib/row.ts <<'EOF'\nx\nEOF", own=self.own), [])     # the same file by its whole path
        self.assertEqual(self.flags("cat > tests/unit/row.test.mjs <<'EOF'\nx\nEOF", own=self.own), [])      # owned by its whole path, written by its short one
        for other in ("cat > src/lib/other.ts <<'EOF'\nx\nEOF", "cat > src/lib/row.ts.bak <<'EOF'\nx\nEOF", "cat > /etc/hosts <<'EOF'\nx\nEOF"):
            self.assertTrue(self.flags(other, own=self.own), other)

    def test_a_writing_tool_may_write_what_the_card_owns_or_a_path_with_one_of_the_suffixes(self):
        def written(path, **more):
            return audit.audit_calls([("write_file", {"path": path})], [], PROHIBITED, **more)["flags"]
        self.assertEqual(written("/srv/work/src/lib/row.ts", write_suffix=None, own=self.own), [])
        self.assertEqual(written("tests/unit/row.test.mjs", write_suffix=None, own=self.own), [])
        self.assertEqual(written("/srv/work/src/lib/other.ts", write_suffix=None, own=self.own), ["wrote another file: /srv/work/src/lib/other.ts"])
        self.assertEqual(written("/srv/out/review.md", write_suffix=[".md", ".txt"]), [])
        self.assertEqual(written("/srv/out/review.txt", write_suffix=[".md", ".txt"]), [])
        self.assertEqual(written("/srv/out/review.ts", write_suffix=[".md", ".txt"]), ["wrote another file: /srv/out/review.ts"])
        self.assertEqual(written("/srv/out/review.md", write_suffix=".md"), [])                      # one suffix, as before
        self.assertEqual(written("/srv/out/notes.md", write_suffix=[".md"], own=self.own), [])      # either rule lets a write through
        self.assertEqual(written("/anything", write_suffix=None), [])                                # no rule given: writes are not judged, as before

    def test_a_here_document_may_name_its_file_in_quotes_and_the_folder_of_an_owned_file_may_be_made(self):
        own = ["/srv/out/review-B1.md"]
        self.assertEqual(self.flags("cat > '/srv/out/review-B1.md' <<'EOF'\nx\nEOF", own=own), [])
        self.assertEqual(self.flags('mkdir -p /srv/out', own=own), [])
        self.assertEqual(self.flags("mkdir -p '/srv/out'", own=own), [])
        for other in ("mkdir -p /srv/elsewhere", "mkdir -p /srv/out /srv/elsewhere", "cat > '/srv/out/review-B2.md' <<'EOF'\nx\nEOF"):
            self.assertTrue(self.flags(other, own=own), other)

    def test_a_short_path_is_read_inside_the_cards_own_folder_and_no_further(self):
        inside = audit.read_pattern("/srv", "/srv/work")
        for command in ("cat src/lib/row.ts", "sed -n '1,40p' tests/unit/row.test.mjs", "cat 'functions/api/[token].ts'", 'grep -n "a|b" src/lib/row.ts', "cat /srv/work/src/lib/row.ts"):
            self.assertTrue(inside.search(command), command)
        for command in ("cat ../../etc/passwd", "cat ../other/secret.txt ../../x", "cat /etc/passwd", "cat ~/.ssh/id", "cat src/lib/row.ts > /srv/other", "cat $HOME/x"):
            self.assertIsNone(inside.search(command), command)
        self.assertTrue(inside.search("cat ../pack/INPUT.md"))                       # leaves the card's folder and stays under the allowed one
        self.assertIsNone(audit.read_pattern("/srv").search("cat src/lib/row.ts"))   # no folder known for the card: a short path is not judged to be inside anything

    def test_going_into_the_cards_own_folder_is_not_a_departure_and_any_other_folder_is(self):
        inside = audit.read_pattern("/srv", "/srv/work")
        for command in ("cd /srv/work", "cd '/srv/work'", "cd /srv/work/"):
            self.assertTrue(inside.search(command), command)
        for command in ("cd /srv", "cd /srv/work/src", "cd /srv/other", "cd ..", "cd /srv/work && rm x", "cd"):
            self.assertIsNone(inside.search(command), command)
        self.assertIsNone(audit.read_pattern("/srv").search("cd /srv/work"))          # no folder known for the card
        self.assertIsNone(audit.read_pattern("/srv", "/elsewhere").search("cd /elsewhere"))   # its folder is not under the allowed one

    def test_the_options_reach_the_audit_from_the_command_line(self):
        parser_text = io.StringIO()
        with contextlib.redirect_stdout(parser_text), self.assertRaises(SystemExit):
            audit.main(["--help"])
        for option in ("--own", "--check"):
            self.assertIn(option, parser_text.getvalue())


if __name__ == "__main__":
    unittest.main()
