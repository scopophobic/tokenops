from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
from pathlib import Path

from tokenops import ast_graph, db, logs, observability
from tokenops.identity import (
    clear_identity,
    current_identity,
    default_github_client_id,
    login_with_username,
    saved_github_client_id,
    save_github_client_id,
)
from tokenops.cli import _compact_number, cmd_summary, score_unscored, write_snapshot
from tokenops.cognee_adapter import normalize_graph
from tokenops.env import load_dotenv
from tokenops.evidence import capture_repository
from tokenops.insights import generate as generate_insights
from tokenops.intent import extract_intent
from tokenops.llm import gemini_intent, gemini_suggestions
from tokenops.onboarding import inspect_project
from tokenops.plan_status import codex_plan_status
from tokenops.profile_export import build_profile_payload, export_profile, render_profile
from tokenops.productivity import productivity_estimate, workflow_analysis
from tokenops.providers import inspect_providers
from tokenops.scoring import assign_change_stats, assign_weighted_deltas, score_session
from tokenops.terminal_dashboard import render as render_terminal_dashboard
from tokenops.work_units import group_sessions


class TokenOpsTests(unittest.TestCase):
    def test_terminal_dashboard_renders_core_evidence_without_color(self) -> None:
        output = render_terminal_dashboard(
            {
                "project": "/tmp/project",
                "summary": {"score": 72, "average_score": 68, "nodes_shipped": 9, "average_churn": 1},
                "usage": {"observed": {"total_tokens": 12000, "sessions": 4}, "scored": {"proven_sessions": 3}},
                "productivity": {"score": 64, "confidence": "medium"},
                "quality": {"checks": 2, "passed": 2},
                "models": [],
                "scores": [{"provider": "codex", "score": 72, "weighted_delta": 9, "total_tokens": 12000}],
            },
            width=88,
            color=False,
        )
        self.assertIn("AI ENGINEERING OBSERVATORY", output)
        self.assertIn("EVIDENCE HEALTH", output)
        self.assertIn("75%", output)
        self.assertNotIn("\033[", output)

    def test_parse_claude_jsonl(self) -> None:
        events = logs.parse_jsonl_file(Path("tests/fixtures/claude.jsonl"))
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["total_tokens"], 150)
        self.assertEqual(events[0]["model"], "claude-sonnet-4")
        self.assertEqual(events[0]["referenced_files"], ["app.py"])

    def test_parse_codex_session_jsonl(self) -> None:
        events = logs.parse_jsonl_file(Path("tests/fixtures/codex_session.jsonl"))
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["provider"], "codex")
        self.assertEqual(events[0]["model"], "gpt-5.5")
        self.assertEqual(events[0]["session_id"], "c1")
        self.assertEqual(events[0]["cwd"], "/tmp/project")
        self.assertEqual(events[0]["total_tokens"], 150)
        self.assertEqual(events[0]["referenced_files"], ["api.py", "/tmp/project/routes.py"])
        self.assertEqual(events[1]["total_tokens"], 75)
        self.assertEqual(events[1]["referenced_files"], ["validators.py"])

    def test_parse_codex_history_jsonl(self) -> None:
        events = logs.parse_jsonl_file(Path("tests/fixtures/codex_history.jsonl"))
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["provider"], "codex")
        self.assertEqual(events[0]["session_id"], "h1")
        self.assertIn("2026", events[0]["timestamp"])

    def test_parse_codex_skips_environment_context_blob(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "codex.jsonl"
            path.write_text(
                "\n".join(
                    [
                        '{"timestamp":"2026-07-03T09:00:00Z","type":"session_meta","payload":{"session_id":"c1","id":"c1","cwd":"/tmp/project"}}',
                        '{"timestamp":"2026-07-03T09:00:01Z","type":"response_item","payload":{"type":"message","role":"user","content":[{"type":"text","text":"<environment_context>\\\\n  <cwd>/tmp/project</cwd>\\\\n</environment_context>"}]}}',
                        '{"timestamp":"2026-07-03T09:00:02Z","type":"event_msg","payload":{"type":"user_message","message":"Do the thing"}}',
                    ]
                ),
                encoding="utf-8",
            )

            events = logs.parse_jsonl_file(path)

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["prompt_text"], "Do the thing")

    def test_parse_codex_dedupes_wrapper_prompt_rows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "codex.jsonl"
            path.write_text(
                "\n".join(
                    [
                        '{"timestamp":"2026-07-03T09:00:00Z","type":"session_meta","payload":{"session_id":"c1","id":"c1","cwd":"/tmp/project","model":"gpt-5.5"}}',
                        '{"timestamp":"2026-07-03T09:00:01Z","type":"response_item","payload":{"type":"message","role":"user","content":[{"type":"text","text":"Do the thing"}]}}',
                        '{"timestamp":"2026-07-03T09:00:01Z","type":"event_msg","payload":{"type":"user_message","message":"Do the thing"}}',
                        '{"timestamp":"2026-07-03T09:00:02Z","type":"event_msg","payload":{"type":"token_count","info":{"last_token_usage":{"input_tokens":120,"output_tokens":30,"total_tokens":150}}}}',
                    ]
                ),
                encoding="utf-8",
            )

            events = logs.parse_jsonl_file(path)

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["prompt_text"], "Do the thing")
        self.assertEqual(events[0]["total_tokens"], 150)

    def test_parse_opencode_prompt_history_jsonl(self) -> None:
        events = logs.parse_jsonl_file(Path("tests/fixtures/opencode_history.jsonl"))
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["provider"], "opencode")
        self.assertEqual(events[0]["prompt_text"], "Add tests")

    def test_parse_opencode_db(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "opencode.db"
            con = sqlite3.connect(db_path)
            con.executescript(
                """
                create table session (
                  id text primary key,
                  directory text not null,
                  model text not null,
                  title text not null,
                  tokens_input integer not null,
                  tokens_output integer not null,
                  tokens_reasoning integer not null,
                  tokens_cache_read integer not null,
                  tokens_cache_write integer not null
                );
                create table message (
                  id text primary key,
                  session_id text not null,
                  time_created integer not null,
                  data text not null
                );
                create table part (
                  id text primary key,
                  message_id text not null,
                  session_id text not null,
                  data text not null
                );
                """
            )
            con.execute(
                "insert into session values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("s1", "/tmp/project", "qwen3-coder", "Build feature", 100, 25, 5, 10, 2),
            )
            con.execute(
                "insert into message values (?, ?, ?, ?)",
                ("m1", "s1", 1782986512000, '{"role":"user"}'),
            )
            con.execute(
                "insert into part values (?, ?, ?, ?)",
                ("p1", "m1", "s1", '{"type":"text","text":"Build the feature"}'),
            )
            con.execute(
                "insert into part values (?, ?, ?, ?)",
                (
                    "p2",
                    "assistant-msg",
                    "s1",
                    '{"type":"patch","files":["/tmp/project/app.py","/tmp/project/README"]}',
                ),
            )
            con.execute(
                "insert into part values (?, ?, ?, ?)",
                (
                    "p3",
                    "assistant-msg",
                    "s1",
                    '{"type":"tool","tool":"write","state":{"input":{"filePath":"/tmp/project/config.toml"}}}',
                ),
            )
            con.commit()
            con.close()

            events = logs.parse_opencode_db(db_path)

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["provider"], "opencode")
        self.assertEqual(events[0]["model"], "qwen3-coder")
        self.assertEqual(events[0]["cwd"], "/tmp/project")
        self.assertEqual(events[0]["total_tokens"], 142)
        self.assertEqual(events[0]["referenced_files"], ["/tmp/project/app.py", "/tmp/project/config.toml"])
        self.assertIn("2026", events[0]["timestamp"])

    def test_project_filter_skips_unrelated_cwd(self) -> None:
        events = [
            {"cwd": "/work/project", "prompt_text": "one"},
            {"cwd": "/work/project/subdir", "prompt_text": "two"},
            {"cwd": "/work/other", "prompt_text": "three"},
            {"prompt_text": "no cwd"},
        ]
        matched, skipped = logs.filter_project_events(events, Path("/work/project"))
        self.assertEqual([event["prompt_text"] for event in matched], ["one", "two", "no cwd"])
        self.assertEqual(skipped, 1)

    def test_strict_project_filter_skips_unknown_cwd(self) -> None:
        events = [
            {"cwd": "/work/project", "prompt_text": "one"},
            {"cwd": "/work/other", "prompt_text": "two"},
            {"prompt_text": "unknown"},
        ]
        matched, skipped = logs.filter_project_events(events, Path("/work/project"), include_unknown=False)
        self.assertEqual([event["prompt_text"] for event in matched], ["one"])
        self.assertEqual(skipped, 2)

    def test_ast_snapshot_and_delta(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "app.py"
            app.write_text("def a():\n    return 1\n", encoding="utf-8")
            before = ast_graph.snapshot_codebase(root)
            app.write_text("def a():\n    return 1\n\nclass B:\n    pass\n", encoding="utf-8")
            after = ast_graph.snapshot_codebase(root)
            delta, nodes = ast_graph.weighted_delta(before, after)
            self.assertEqual(delta, 3)
            self.assertEqual(nodes[0]["node_type"], "class")

    def test_ast_delta_counts_modified_nodes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "app.py"
            app.write_text("def a():\n    return 1\n", encoding="utf-8")
            before = ast_graph.snapshot_codebase(root)
            app.write_text("def a():\n    return 2\n", encoding="utf-8")
            after = ast_graph.snapshot_codebase(root)
            delta, nodes = ast_graph.weighted_delta(before, after)

        self.assertEqual(delta, 1)
        self.assertEqual(nodes[0]["node_type"], "function")
        self.assertEqual(nodes[0]["change_type"], "modified")

    def test_cognee_normalize_graph(self) -> None:
        nodes = normalize_graph(
            {
                "nodes": [
                    {"type": "function", "name": "handler", "path": "/tmp/project/app.py", "line": "7"},
                    {"type": "route", "name": "get_user", "file_path": "api.py", "lineno": 12},
                    {"type": "unknown", "name": "skip", "path": "x.py"},
                ]
            },
            Path("/tmp/project"),
        )
        self.assertEqual([node["node_type"] for node in nodes], ["function", "api_endpoint"])
        self.assertEqual(nodes[0]["file_path"], "app.py")

    def test_ast_snapshot_can_use_fake_cognee_backend(self) -> None:
        fake = types.ModuleType("cognee")

        def codify(path: str) -> dict:
            return {"nodes": [{"type": "class", "name": "Service", "path": str(Path(path) / "service.py")}]}

        fake.codify = codify  # type: ignore[attr-defined]
        with patch.dict(sys.modules, {"cognee": fake}):
            with patch("importlib.util.find_spec", return_value=object()):
                with patch.dict(os.environ, {"TOKENOPS_AST_BACKEND": "cognee"}):
                    nodes = ast_graph.snapshot_codebase(Path("/tmp/project"))

        self.assertEqual(len(nodes), 1)
        self.assertEqual(nodes[0]["node_type"], "class")

    def test_score_penalizes_churn(self) -> None:
        session = {"id": 2, "total_tokens": 100, "referenced_files": ["app.py"], "prompt_text": ""}
        recent = [{"id": 1, "referenced_files": ["app.py"], "prompt_text": ""}]
        score = score_session(session, 1, recent)
        self.assertEqual(score["semantic_churn"], 1)
        self.assertEqual(score["score"], 100)
        self.assertIn("evidence_coverage", score)
        self.assertIn("relevance_multiplier", score)

    def test_score_caps_bulk_output_and_marks_fallback_lower_confidence(self) -> None:
        session = {"id": 2, "total_tokens": 10_000, "referenced_files": [], "prompt_text": "Build feature"}
        small = score_session(session, 8, [], changed_node_count=8, attribution="matched")
        bulk = score_session(session, 80, [], changed_node_count=45, attribution="fallback")

        self.assertLess(bulk["raw_efficiency"], 80 / 10_000)
        self.assertLess(bulk["score"], 100)
        self.assertLessEqual(bulk["score"], small["score"])
        self.assertIn(bulk["confidence"], {"none", "low"})

    def test_productivity_estimate_exposes_components_and_confidence(self) -> None:
        estimate = productivity_estimate(
            {"nodes_shipped": 10, "average_score": 40, "scored_sessions": 5},
            {
                "observed": {"sessions": 10},
                "scored": {"proven_sessions": 5, "ignored_sessions": 5},
            },
            [],
        )

        self.assertEqual(estimate["confidence"], "medium")
        self.assertEqual(estimate["components"]["output_evidence"], 50)
        self.assertEqual(estimate["components"]["data_coverage"], 50)
        self.assertIn("maintainability", estimate["components"])
        self.assertTrue(0 < estimate["score"] <= 100)
        self.assertIn("zero-node", estimate["notes"][0])

    def test_productivity_estimate_uses_recorded_quality_checks(self) -> None:
        estimate = productivity_estimate(
            {"nodes_shipped": 1, "average_score": 10, "scored_sessions": 1},
            {"observed": {"sessions": 1}, "scored": {"proven_sessions": 1}},
            [],
            quality={
                "checks": 1,
                "passed": 1,
                "failed": 0,
                "latest": [{"name": "tests", "status": "passed"}],
            },
        )

        self.assertEqual(estimate["components"]["quality_signal"], 95)
        self.assertEqual(estimate["quality"]["passed"], 1)

    def test_workflow_analysis_tracks_quality_and_coverage(self) -> None:
        analysis = workflow_analysis(
            {"scored_sessions": 2, "observed_sessions": 10, "average_churn": 1, "total_tokens": 200},
            {
                "observed": {"sessions": 10, "total_tokens": 1000},
                "scored": {"proven_sessions": 2, "proven_tokens": 200},
            },
            {"build_ratio": 20},
            {"checks": 1, "passed": 1, "failed": 0, "latest": [{"status": "passed"}]},
            {"changed_files": 3, "insertions": 120, "deletions": 20, "test_files": 1, "source_files": 2, "doc_files": 0},
        )

        self.assertEqual(analysis["metrics"]["evidence_coverage"], 20)
        self.assertEqual(analysis["metrics"]["validated_work"], 95)
        self.assertLess(analysis["metrics"]["workflow_focus"], 100)
        self.assertIn(analysis["confidence"], {"medium", "low"})
        self.assertTrue(analysis["insights"])

    def test_assign_weighted_deltas_by_referenced_file(self) -> None:
        sessions = [
            {"id": 1, "referenced_files": ["api.py"], "prompt_text": "Add API"},
            {"id": 2, "referenced_files": ["ui.py"], "prompt_text": "Polish UI"},
        ]
        new_nodes = [
            {"file_path": "api.py", "name": "handler", "weight": 3},
            {"file_path": "ui.py", "name": "render", "weight": 1},
        ]
        self.assertEqual(assign_weighted_deltas(sessions, new_nodes), {1: 3, 2: 1})
        self.assertEqual(
            assign_change_stats(sessions, new_nodes),
            {
                1: {"weight": 3, "count": 1, "matched": 1, "fallback": 0},
                2: {"weight": 1, "count": 1, "matched": 1, "fallback": 0},
            },
        )

    def test_assign_weighted_deltas_uses_prompt_and_leaves_unmatched_change_unattributed(self) -> None:
        sessions = [
            {"id": 1, "referenced_files": [], "prompt_text": "Refactor auth_service.py"},
            {"id": 2, "referenced_files": [], "prompt_text": "General cleanup"},
        ]
        new_nodes = [
            {"file_path": "auth_service.py", "name": "AuthService", "weight": 3},
            {"file_path": "unknown.py", "name": "helper", "weight": 1},
        ]
        self.assertEqual(assign_weighted_deltas(sessions, new_nodes), {1: 3, 2: 0})

    def test_extract_intent_from_session(self) -> None:
        intent = extract_intent(
            {
                "id": 9,
                "prompt_text": "Fix the API validation tests",
                "referenced_files": ["tests/test_api.py"],
            }
        )
        self.assertEqual(intent["action"], "fix")
        self.assertEqual(intent["task_type"], "backend")
        self.assertEqual(intent["target"], "tests/test_api.py")

    def test_db_and_profile_export(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with db.connect(root / "tokenops.sqlite3") as con:
                inserted = db.insert_sessions(con, logs.parse_jsonl_file(Path("tests/fixtures/claude.jsonl")))
                self.assertEqual(inserted, 2)
                sessions = db.unsccored_sessions(con)
                score = score_session(sessions[0], 2, [])
                score["before_snapshot_id"] = "baseline:test"
                score["after_snapshot_id"] = "after:test"
                score["new_node_count"] = 3
                db.insert_score(con, score)
                summary = db.summary(con)
                self.assertEqual(summary["scored_sessions"], 1)
                self.assertEqual(summary["total_tokens"], 150)
                self.assertEqual(summary["observed_total_tokens"], 250)
                self.assertEqual(summary["tokens_without_structural_evidence"], 100)
                series = db.score_series(con)
                self.assertEqual(series[0]["model"], "claude-sonnet-4")
                self.assertEqual(series[0]["before_snapshot_id"], "baseline:test")
                self.assertEqual(series[0]["after_snapshot_id"], "after:test")
                self.assertEqual(series[0]["new_node_count"], 3)
                details = db.score_details(con)
                self.assertEqual(details[0]["model"], "claude-sonnet-4")
                self.assertIn("2 weighted graph-evidence points", details[0]["explanation"])
                models = db.model_summary(con)
                self.assertEqual(models[0]["model"], "claude-sonnet-4")
                self.assertEqual(models[0]["scored_sessions"], 1)
                self.assertEqual(models[0]["tokens_per_node"], 75.0)
                self.assertEqual(models[0]["confidence"], "low")
                zero_score = score_session(sessions[1], 0, [])
                zero_score["new_node_count"] = 99
                db.insert_score(con, zero_score)
                self.assertEqual(db.summary(con)["score"], score["score"])
                self.assertEqual(db.summary(con)["total_tokens"], 150)
                self.assertEqual(db.summary(con)["observed_total_tokens"], 250)
                self.assertEqual(db.summary(con)["ignored_tokens"], 100)
                usage = db.token_usage_summary(con)
                self.assertEqual(usage["scored"]["proven_tokens"], 150)
                self.assertEqual(usage["scored"]["ignored_tokens"], 100)
                folders = db.project_token_summary(con, root)
                self.assertEqual(folders[0]["folder"], "Root files")
                self.assertEqual(folders[0]["tokens"], 250)
                self.assertEqual(db.usage_by_day(con)[0]["total_tokens"], 250)
                self.assertEqual(db.usage_by_month(con)[0]["total_tokens"], 250)
                behavior = db.behavior_summary(con)
                self.assertEqual(behavior["sessions"], 2)
                self.assertEqual(behavior["build_sessions"], 1)
                visual = db.graph_visual(con)
                self.assertIn("nodes", visual)
                self.assertIn("links", visual)
                zero_detail = db.score_details(con, 2, changed_only=False)[0]
                self.assertEqual(zero_detail["weighted_delta"], 0)
                self.assertEqual(zero_detail["new_node_count"], 0)
                score["new_node_count"] = 99
                db.insert_score(con, score)
                capped_detail = db.score_details(con, 2, changed_only=False)[1]
                self.assertEqual(capped_detail["weighted_delta"], 2)
                self.assertEqual(capped_detail["new_node_count"], 2)
                db.insert_intent(con, extract_intent(sessions[0]))
                self.assertEqual(db.intent_summary(con)[0]["count"], 1)
                db.insert_quality_checks(
                    con,
                    [
                        {
                            "name": "tests",
                            "command": "python3 -m unittest",
                            "status": "passed",
                            "exit_code": 0,
                            "duration_ms": 12,
                            "output": "ok",
                            "created_at": "2026-07-04T00:00:00Z",
                        }
                    ],
                )
                self.assertEqual(db.quality_summary(con)["passed"], 1)
            json_path, html_path = export_profile(root / "profile", "alice", summary, series)
            self.assertTrue(json_path.exists())
            self.assertTrue(html_path.exists())
            self.assertNotIn("Add a hello", html_path.read_text(encoding="utf-8"))

    def test_profile_export_includes_public_identity_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            identity = {
                "provider": "github",
                "username": "alice",
                "account_id": 123,
                "name": "Alice",
                "avatar_url": "https://example.test/avatar.png",
                "html_url": "https://github.com/alice",
                "verified": True,
                "token": "must-not-export",
            }
            json_path, html_path = export_profile(
                root / "profile",
                "alice",
                {"score": 10, "average_score": 10, "total_tokens": 20, "average_churn": 0, "nodes_shipped": 1, "scored_sessions": 1},
                [{"score": 10, "semantic_churn": 0, "weighted_delta": 1}],
                identity=identity,
            )
            data = json_path.read_text(encoding="utf-8")
            html_body = html_path.read_text(encoding="utf-8")

        self.assertIn('"verified": true', data)
        self.assertIn('"username": "alice"', data)
        self.assertNotIn("must-not-export", data)
        self.assertIn("Verified GitHub identity", html_body)

    def test_profile_payload_includes_graph_backend_metadata(self) -> None:
        payload = build_profile_payload(
            "alice",
            {"score": 10, "average_score": 10, "total_tokens": 20, "average_churn": 0, "nodes_shipped": 1, "scored_sessions": 1},
            [{"score": 10, "semantic_churn": 0, "weighted_delta": 1}],
            graph_backend={
                "available": True,
                "mode": "cognee",
                "cloud": {
                    "configured": True,
                    "service_url": "https://cloud.example",
                    "has_api_key": True,
                    "api_key": "must-not-export",
                },
            },
        )
        html_body = render_profile(payload)

        self.assertEqual(payload["graph_backend"]["mode"], "cognee")
        self.assertTrue(payload["graph_backend"]["cloud"]["configured"])
        self.assertNotIn("api_key", payload["graph_backend"]["cloud"])
        self.assertNotIn("must-not-export", str(payload))
        self.assertIn("Cognee available", html_body)
        self.assertIn("Cognee Cloud configured", html_body)

    def test_local_github_identity_storage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "identity.json"
            saved = login_with_username("alice", path, verify_public=False)
            loaded = current_identity(path)
            removed = clear_identity(path)

        self.assertEqual(saved["username"], "alice")
        self.assertEqual(loaded["username"], "alice")
        self.assertFalse(loaded["verified"])
        self.assertTrue(removed)

    def test_github_client_id_can_be_saved_for_browser_login(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "auth.json"
            save_github_client_id("client-123", path)

            client_id = saved_github_client_id(path)

        self.assertEqual(client_id, "client-123")

    def test_github_client_id_env_alias_is_supported(self) -> None:
        with patch.dict("os.environ", {"GITHUB_CLIENT_ID": "client-env"}, clear=True):
            self.assertEqual(default_github_client_id(), "client-env")

    def test_codex_plan_status_reads_local_token_count_and_models(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            session_dir = root / "sessions" / "2026" / "07" / "04"
            session_dir.mkdir(parents=True)
            (session_dir / "rollout.jsonl").write_text(
                "\n".join(
                    [
                        '{"timestamp":"2026-07-04T10:00:00Z","type":"event_msg","payload":{"type":"token_count","info":{"last_token_usage":{"total_tokens":120},"total_token_usage":{"total_tokens":5000},"model_context_window":258400},"rate_limits":{"primary":{"used_percent":25,"window_minutes":300,"resets_at":1783195003},"secondary":{"used_percent":50,"window_minutes":10080,"resets_at":1783675704},"credits":{"has_credits":false,"unlimited":false,"balance":null},"plan_type":"plus"}}}',
                    ]
                ),
                encoding="utf-8",
            )
            (root / "models_cache.json").write_text(
                '{"models":[{"slug":"gpt-5.5","display_name":"GPT-5.5","description":"frontier","visibility":"list","supported_in_api":true,"context_window":272000,"max_context_window":272000,"supported_reasoning_levels":[{"effort":"low"},{"effort":"high"}],"service_tiers":[{"id":"priority","name":"Fast","description":"faster"}]},{"slug":"hidden","visibility":"hide"}]}',
                encoding="utf-8",
            )

            status = codex_plan_status(root)

        self.assertTrue(status["available"])
        self.assertEqual(status["usage"]["plan_type"], "plus")
        self.assertEqual(status["usage"]["last_token_usage"]["total_tokens"], 120)
        self.assertEqual(status["usage"]["rate_limits"]["primary"]["remaining_percent"], 75.0)
        self.assertEqual(status["models"][0]["slug"], "gpt-5.5")
        self.assertEqual(len(status["models"]), 1)

    def test_db_migrates_score_window_columns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "legacy.sqlite3"
            con = sqlite3.connect(db_path)
            con.executescript(
                """
                create table sessions (
                  id integer primary key autoincrement,
                  session_id text not null,
                  provider text not null,
                  timestamp text not null,
                  prompt_text text not null,
                  input_tokens integer not null default 0,
                  output_tokens integer not null default 0,
                  total_tokens integer not null default 0,
                  cwd text,
                  referenced_files text not null default '[]',
                  source_file text,
                  source_line integer,
                  unique(provider, source_file, source_line)
                );
                create table scores (
                  id integer primary key autoincrement,
                  session_row_id integer not null unique,
                  weighted_delta integer not null,
                  semantic_churn integer not null,
                  total_tokens integer not null,
                  raw_efficiency real not null,
                  score integer not null,
                  confidence text not null,
                  created_at text not null default current_timestamp
                );
                """
            )
            con.close()

            with db.connect(db_path) as migrated:
                session_columns = {row["name"] for row in migrated.execute("pragma table_info(sessions)").fetchall()}
                columns = {row["name"] for row in migrated.execute("pragma table_info(scores)").fetchall()}
                tables = {row["name"] for row in migrated.execute("select name from sqlite_master where type = 'table'").fetchall()}

        self.assertIn("model", session_columns)
        self.assertIn("before_snapshot_id", columns)
        self.assertIn("after_snapshot_id", columns)
        self.assertIn("new_node_count", columns)
        self.assertIn("snapshots", tables)

    def test_snapshot_metadata_and_latest_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "app.py"
            app.write_text("def a():\n    return 1\n", encoding="utf-8")
            with db.connect(root / "tokenops.sqlite3") as con:
                snapshot_id, node_count = write_snapshot(con, root, reason="test")
                latest = db.latest_snapshot_record(con)
                latest_id, nodes = db.latest_snapshot(con)

        self.assertEqual(latest_id, snapshot_id)
        self.assertEqual(latest["reason"], "test")
        self.assertEqual(latest["node_count"], node_count)
        self.assertEqual(len(nodes), node_count)

    def test_score_unscored_creates_auto_baseline_without_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "app.py"
            app.write_text("def a():\n    return 1\n", encoding="utf-8")
            db_path = root / "tokenops.sqlite3"
            with db.connect(db_path) as con:
                db.insert_sessions(
                    con,
                    [
                        {
                            "session_id": "s1",
                            "provider": "codex",
                            "model": "gpt-test",
                            "timestamp": "2026-07-03T10:00:00Z",
                            "prompt_text": "Inspect project",
                            "total_tokens": 100,
                            "referenced_files": [],
                            "source_file": "x.jsonl",
                            "source_line": 1,
                        }
                    ],
                )

            scored = score_unscored(root, db_path)

            with db.connect(db_path) as con:
                snapshots = db.snapshot_history(con)
                diagnostics = db.score_diagnostics(con)

        self.assertEqual(scored, 1)
        self.assertEqual(len(snapshots), 2)
        self.assertEqual(snapshots[-1]["reason"], "auto-baseline")
        self.assertEqual(snapshots[0]["reason"], "score")
        self.assertIn("graph comparison found no added or modified", diagnostics[0]["reason"])

    def test_reset_project_state_clears_project_tables(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "app.py"
            app.write_text("def a():\n    return 1\n", encoding="utf-8")
            with db.connect(root / "tokenops.sqlite3") as con:
                inserted = db.insert_sessions(con, logs.parse_jsonl_file(Path("tests/fixtures/claude.jsonl")))
                self.assertEqual(inserted, 2)
                sessions = db.unsccored_sessions(con)
                db.insert_score(con, score_session(sessions[0], 2, []))
                db.insert_intent(con, extract_intent(sessions[0]))
                db.insert_nodes(con, "snapshot:test", ast_graph.snapshot_codebase(root))
                db.reset_project_state(con)

                self.assertEqual(con.execute("select count(*) as c from sessions").fetchone()["c"], 0)
                self.assertEqual(con.execute("select count(*) as c from scores").fetchone()["c"], 0)
                self.assertEqual(con.execute("select count(*) as c from intents").fetchone()["c"], 0)
                self.assertEqual(con.execute("select count(*) as c from nodes").fetchone()["c"], 0)
                self.assertEqual(con.execute("select count(*) as c from snapshots").fetchone()["c"], 0)

    def test_clear_derived_state_preserves_sessions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "app.py"
            app.write_text("def a():\n    return 1\n", encoding="utf-8")
            with db.connect(root / "tokenops.sqlite3") as con:
                inserted = db.insert_sessions(con, logs.parse_jsonl_file(Path("tests/fixtures/claude.jsonl")))
                self.assertEqual(inserted, 2)
                sessions = db.unsccored_sessions(con)
                db.insert_score(con, score_session(sessions[0], 2, []))
                db.insert_intent(con, extract_intent(sessions[0]))
                db.insert_nodes(con, "snapshot:test", ast_graph.snapshot_codebase(root))
                db.clear_derived_state(con)

                self.assertEqual(con.execute("select count(*) as c from sessions").fetchone()["c"], 2)
                self.assertEqual(con.execute("select count(*) as c from scores").fetchone()["c"], 0)
                self.assertEqual(con.execute("select count(*) as c from intents").fetchone()["c"], 0)
                self.assertEqual(con.execute("select count(*) as c from nodes").fetchone()["c"], 0)
                self.assertEqual(con.execute("select count(*) as c from snapshots").fetchone()["c"], 0)

    def test_prune_duplicate_codex_sessions_keeps_tokenized_row(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "tokenops.sqlite3"
            with db.connect(db_path) as con:
                inserted = db.insert_sessions(
                    con,
                    [
                        {
                            "session_id": "c1",
                            "provider": "codex",
                            "model": "gpt-5.5",
                            "timestamp": "2026-07-03T09:00:01Z",
                            "prompt_text": "Do the thing",
                            "input_tokens": 0,
                            "output_tokens": 0,
                            "total_tokens": 3,
                            "cwd": "/tmp/project",
                            "referenced_files": [],
                            "source_file": "codex.jsonl",
                            "source_line": 2,
                        },
                        {
                            "session_id": "c1",
                            "provider": "codex",
                            "model": "gpt-5.5",
                            "timestamp": "2026-07-03T09:00:01Z",
                            "prompt_text": "Do the thing",
                            "input_tokens": 120,
                            "output_tokens": 30,
                            "total_tokens": 150,
                            "cwd": "/tmp/project",
                            "referenced_files": [],
                            "source_file": "codex.jsonl",
                            "source_line": 3,
                        },
                    ],
                )
                self.assertEqual(inserted, 2)

                removed = db.prune_duplicate_codex_sessions(con)

                self.assertEqual(removed, 1)
                rows = con.execute("select input_tokens, output_tokens, total_tokens from sessions order by id").fetchall()
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["input_tokens"], 120)
                self.assertEqual(rows[0]["total_tokens"], 150)

    def test_summary_does_not_pick_best_model_without_shipped_nodes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "tokenops.sqlite3"
            cfg = types.SimpleNamespace(project_path=root, db_path=db_path)
            with db.connect(db_path) as con:
                db.insert_sessions(
                    con,
                    [
                        {
                            "session_id": "s1",
                            "provider": "codex",
                            "model": "gpt-test",
                            "timestamp": "2026-07-03T10:00:00Z",
                            "prompt_text": "Inspect project",
                            "total_tokens": 100,
                            "referenced_files": [],
                            "source_file": "x.jsonl",
                            "source_line": 1,
                        }
                    ],
                )
                session = db.unsccored_sessions(con)[0]
                db.insert_score(con, score_session(session, 0, []))

            with patch("tokenops.cli.read_config", return_value=cfg):
                with patch("builtins.print") as printed:
                    cmd_summary(types.SimpleNamespace())

        lines = [call.args[0] for call in printed.call_args_list]
        self.assertTrue(any(line.startswith("Experimental Workflow Estimate:") for line in lines))
        self.assertIn("Scored Tokens: 0 (0)", lines)
        self.assertIn("Observed Tokens: 100 (100)", lines)
        self.assertIn("Tokens Without Structural Evidence: 100 (1 session(s))", lines)
        self.assertIn("Best Model: not enough shipped-node data yet", lines)

    def test_compact_number_formats_large_values(self) -> None:
        self.assertEqual(_compact_number(999), "999")
        self.assertEqual(_compact_number(12_400), "12.4K")
        self.assertEqual(_compact_number(2_497_569), "2.5M")
        self.assertEqual(_compact_number(1_000_000_000), "1B")

    def test_model_confidence_thresholds(self) -> None:
        self.assertEqual(db._model_confidence(20, 25), "high")
        self.assertEqual(db._model_confidence(5, 5), "medium")
        self.assertEqual(db._model_confidence(1, 1), "low")
        self.assertEqual(db._model_confidence(50, 0), "none")

    def test_gemini_suggestions_are_optional(self) -> None:
        with patch.dict("os.environ", {"TOKENOPS_DISABLE_DOTENV": "1"}, clear=True):
            self.assertEqual(gemini_suggestions({}, [], []), [])

    def test_load_dotenv_reads_local_keys_without_overriding_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text(
                'GEMINI_API_KEY="from-file"\nTOKENOPS_GEMINI_MODEL=gemini-test\n',
                encoding="utf-8",
            )
            with patch.dict("os.environ", {"GEMINI_API_KEY": "from-env"}, clear=True):
                load_dotenv(root)
                self.assertEqual(os.environ["GEMINI_API_KEY"], "from-env")
                self.assertEqual(os.environ["TOKENOPS_GEMINI_MODEL"], "gemini-test")

    def test_gemini_suggestions_redact_prompt_and_paths(self) -> None:
        captured: dict[str, bytes] = {}

        class Response:
            def __enter__(self) -> "Response":
                return self

            def __exit__(self, *args: object) -> None:
                return None

            def read(self) -> bytes:
                return b'{"output_text":"[{\\"severity\\":\\"info\\",\\"title\\":\\"Tighten scope\\",\\"body\\":\\"Batch related edits before asking for fixes.\\"}]"}'

        def fake_urlopen(request: object, timeout: float) -> Response:
            captured["body"] = request.data  # type: ignore[attr-defined]
            return Response()

        sessions = [
            {
                "provider": "claude-code",
                "timestamp": "2026-07-02T10:00:00Z",
                "prompt_text": "Secret prompt mentioning /private/project/app.py",
                "total_tokens": 100,
                "referenced_files": ["/private/project/app.py"],
            }
        ]
        with patch.dict(
            "os.environ",
            {"GEMINI_API_KEY": "test-key", "TOKENOPS_DISABLE_DOTENV": "1"},
            clear=True,
        ):
            with patch("urllib.request.urlopen", fake_urlopen):
                suggestions = gemini_suggestions({"score": 12}, sessions, [])

        self.assertEqual(suggestions[0]["title"], "Tighten scope")
        body = captured["body"].decode("utf-8")
        self.assertNotIn("Secret prompt", body)
        self.assertNotIn("/private/project/app.py", body)
        self.assertIn(".py", body)

    def test_gemini_intent_requires_explicit_opt_in(self) -> None:
        session = {
            "id": 1,
            "provider": "codex",
            "model": "gpt-test",
            "prompt_text": "Fix the billing API",
            "referenced_files": ["billing/api.py"],
        }
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}, clear=True):
            self.assertIsNone(gemini_intent(session))

    def test_gemini_intent_classifies_when_enabled(self) -> None:
        captured: dict[str, bytes] = {}

        class Response:
            def __enter__(self) -> "Response":
                return self

            def __exit__(self, *args: object) -> None:
                return None

            def read(self) -> bytes:
                return (
                    b'{"output_text":"{\\"action\\":\\"fix\\",\\"target\\":\\"billing api\\",'
                    b'\\"scope\\":\\"api\\",\\"task_type\\":\\"backend\\",\\"confidence\\":\\"high\\"}"}'
                )

        def fake_urlopen(request: object, timeout: float) -> Response:
            captured["body"] = request.data  # type: ignore[attr-defined]
            return Response()

        session = {
            "id": 7,
            "provider": "codex",
            "model": "gpt-test",
            "prompt_text": "Fix the billing API without changing checkout",
            "referenced_files": ["/private/project/billing/api.py"],
        }
        with patch.dict(
            "os.environ",
            {
                "GEMINI_API_KEY": "test-key",
                "TOKENOPS_GEMINI_INTENTS": "1",
                "TOKENOPS_DISABLE_DOTENV": "1",
            },
            clear=True,
        ):
            with patch("urllib.request.urlopen", fake_urlopen):
                intent = gemini_intent(session)

        self.assertEqual(
            intent,
            {
                "session_row_id": 7,
                "action": "fix",
                "target": "billing api",
                "scope": "api",
                "task_type": "backend",
                "confidence": "high",
            },
        )
        body = captured["body"].decode("utf-8")
        self.assertIn("Fix the billing API", body)
        self.assertIn("api.py", body)
        self.assertNotIn("/private/project/billing/api.py", body)

    def test_provider_inspection_counts_roots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            claude_root = root / "claude"
            codex_root = root / "codex"
            claude_root.mkdir()
            codex_root.mkdir()
            (claude_root / "claude.jsonl").write_text(Path("tests/fixtures/claude.jsonl").read_text(), encoding="utf-8")
            (codex_root / "codex.jsonl").write_text(
                Path("tests/fixtures/codex_session.jsonl").read_text(), encoding="utf-8"
            )
            with patch("tokenops.providers.default_claude_log_roots", return_value=(claude_root,)):
                with patch("tokenops.providers.default_codex_log_roots", return_value=(codex_root,)):
                    with patch("tokenops.providers.default_opencode_log_roots", return_value=()):
                        statuses = {status.name: status for status in inspect_providers(Path("/tmp/project"))}

        self.assertEqual(statuses["claude-code"].events, 2)
        self.assertEqual(statuses["codex"].events, 2)
        self.assertEqual(statuses["codex"].matched_events, 2)

    def test_projects_isolate_sessions_metrics_and_snapshots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with db.connect(root / "tokenops.sqlite3") as con:
                first = db.ensure_project(con, root / "one")
                second = db.ensure_project(con, root / "two")
                event = {
                    "session_id": "s1", "provider": "codex", "model": "m",
                    "timestamp": "2026-07-18T00:00:00Z", "prompt_text": "change one.py",
                    "input_tokens": 80, "output_tokens": 20, "total_tokens": 100,
                    "usage_source": "provider_exact", "referenced_files": ["one.py"],
                    "source_file": "one.jsonl", "source_line": 1,
                }
                db.insert_sessions(con, [event], project_id=first)
                db.insert_sessions(con, [{**event, "session_id": "s2", "source_file": "two.jsonl", "total_tokens": 250}], project_id=second)

                self.assertEqual(db.token_usage_summary(con, project_id=first)["observed"]["total_tokens"], 100)
                self.assertEqual(db.token_usage_summary(con, project_id=second)["observed"]["total_tokens"], 250)
                self.assertEqual(len(db.list_projects(con)), 2)

    def test_raw_events_are_append_only_and_usage_provenance_is_visible(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            event = logs.normalize_record(
                {"sessionId": "s1", "prompt": "hello", "usage": {"total_tokens": 42}},
                root / "claude.jsonl", 1,
            )
            self.assertEqual(event["usage_source"], "provider_exact")
            with db.connect(root / "tokenops.sqlite3") as con:
                project_id = db.ensure_project(con, root)
                self.assertEqual(db.insert_raw_events(con, project_id, [event], parser_version=logs.PARSER_VERSION), 1)
                self.assertEqual(db.insert_raw_events(con, project_id, [event], parser_version=logs.PARSER_VERSION), 0)
                db.insert_sessions(con, [event], project_id=project_id)
                quality = db.token_usage_summary(con, project_id=project_id)["data_quality"]
                self.assertEqual(quality["exact_tokens"], 42)
                self.assertEqual(quality["exact_percent"], 100)

    def test_unmatched_changes_are_persisted_as_unattributed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with db.connect(root / "tokenops.sqlite3") as con:
                project_id = db.ensure_project(con, root)
                sessions = [{"id": 1, "prompt_text": "general cleanup", "referenced_files": []}]
                nodes = [{"node_id": "n1", "identity_key": "unknown.py:function:helper", "file_path": "unknown.py", "name": "helper", "change_type": "added", "weight": 1}]
                assigned = assign_change_stats(sessions, nodes)
                db.replace_attributions(con, project_id, nodes, sessions, assigned)
                summary = db.attribution_summary(con, project_id)

                self.assertEqual(assigned[1]["weight"], 0)
                self.assertEqual(summary["unattributed_changes"], 1)
                self.assertEqual(summary["coverage_percent"], 0)

    def test_setup_detection_suggests_project_validations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
            (root / "app.py").write_text("print('ok')\n", encoding="utf-8")
            report = inspect_project(root)

        self.assertIn("Python", report["languages"])
        commands = [row["command"] for row in report["validation_suggestions"]]
        self.assertIn("python3 -m pytest", commands)
        self.assertIn("ruff check .", commands)

    def test_work_units_require_scope_evidence_and_explain_grouping(self) -> None:
        base = {"provider": "codex", "cwd": "/repo", "task_type": "feature", "weighted_delta": 0}
        sessions = [
            {**base, "id": 1, "session_id": "a", "timestamp": "2026-07-18T10:00:00Z", "prompt_text": "edit api", "referenced_files": ["api.py"], "total_tokens": 100},
            {**base, "id": 2, "session_id": "b", "timestamp": "2026-07-18T10:10:00Z", "prompt_text": "test api", "referenced_files": ["api.py", "test_api.py"], "total_tokens": 200},
            {**base, "id": 3, "session_id": "c", "cwd": "/other", "timestamp": "2026-07-18T10:11:00Z", "prompt_text": "write docs", "referenced_files": ["README.md"], "total_tokens": 50},
        ]
        units = group_sessions(sessions, branch="main", commit="abc")
        self.assertEqual(len(units), 2)
        self.assertEqual(units[0]["session_ids"], [1, 2])
        self.assertEqual(units[0]["total_tokens"], 300)
        self.assertGreater(units[0]["grouping_confidence"], 0)

    def test_repository_evidence_captures_working_tree_hashes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess = __import__("subprocess")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            (root / "new.py").write_text("print('new')\n", encoding="utf-8")
            evidence = capture_repository(root)
        self.assertEqual(evidence["event_type"], "repository_observed")
        self.assertEqual(evidence["changes"][0]["file_path"], "new.py")
        self.assertEqual(evidence["changes"][0]["change_type"], "added")
        self.assertTrue(evidence["changes"][0]["after_hash"])

    def test_work_units_insights_privacy_and_export_are_project_scoped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with db.connect(root / "tokenops.sqlite3") as con:
                project_id = db.ensure_project(con, root)
                event = {"session_id": "s", "provider": "codex", "model": "m", "timestamp": "2026-07-18T00:00:00Z", "prompt_text": "secret task", "total_tokens": 60000, "referenced_files": ["app.py"], "source_file": "log", "source_line": 1}
                db.insert_sessions(con, [event], project_id=project_id)
                source = db.work_unit_source_sessions(con, project_id)
                db.rebuild_work_units(con, project_id, group_sessions(source))
                units = db.list_work_units(con, project_id)
                rows = generate_insights(units, db.quality_summary(con, project_id=project_id))
                db.replace_insights(con, project_id, rows)
                db.update_project_settings(con, project_id, {"mode": "strict_metadata", "retention_days": 30})
                db.apply_privacy_policy(con, project_id, db.project_settings(con, project_id))
                exported = db.export_project_data(con, project_id)
                prompt = con.execute("select prompt_text from sessions where project_id = ?", (project_id,)).fetchone()[0]
            self.assertEqual(prompt, "[redacted]")
            self.assertTrue(exported["work_units"])
            self.assertTrue(exported["insights"])
            self.assertEqual(exported["schema_version"], 2)

    def test_local_v2_api_exposes_evidence_work_units_insights_and_privacy(self) -> None:
        from fastapi.testclient import TestClient
        from tokenops.api import create_app
        from tokenops.config import Config

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = Config(project_path=root, log_paths=(), db_path=root / "tokenops.sqlite3")
            with patch("tokenops.api.read_config", return_value=cfg):
                client = TestClient(create_app())
                self.assertEqual(client.get("/api/evidence").status_code, 200)
                self.assertEqual(client.get("/api/work-units").json(), [])
                self.assertEqual(client.get("/api/insights").json(), [])
                self.assertEqual(client.get("/api/privacy").json(), {})
                updated = client.put("/api/privacy", json={"mode": "strict_metadata", "retention_days": 7})
                self.assertEqual(updated.json()["settings"]["mode"], "strict_metadata")
                self.assertEqual(client.get("/api/v2/product?period=7d").status_code, 200)
                self.assertEqual(
                    client.get("/api/v2/product?period=custom&start=bad&end=2026-07-01").status_code,
                    400,
                )
                self.assertEqual(client.get("/api/v2/work-units/999").status_code, 404)

    def test_observability_periods_use_calendar_boundaries(self) -> None:
        month = observability.resolve_period("month", today=__import__("datetime").date(2026, 7, 30))
        self.assertEqual(month["start"], "2026-07-01")
        self.assertEqual(month["end"], "2026-07-30")
        self.assertEqual(month["comparison_start"], "2026-06-01")
        self.assertEqual(month["comparison_end"], "2026-06-30")
        with self.assertRaises(ValueError):
            observability.resolve_period("custom", start="2026-07-30", end="2026-07-01")

    def test_outcome_overview_uses_work_units_and_confidence_gates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with db.connect(root / "tokenops.sqlite3") as con:
                project_id = db.ensure_project(con, root)
                event = {
                    "session_id": "s1", "provider": "codex", "model": "gpt-test",
                    "timestamp": "2026-07-18T10:00:00Z", "prompt_text": "fix app.py",
                    "input_tokens": 80, "output_tokens": 20, "total_tokens": 100,
                    "usage_source": "provider_exact", "referenced_files": ["app.py"],
                    "source_file": "session.jsonl", "source_line": 1,
                }
                db.insert_sessions(con, [event], project_id=project_id)
                session = db.latest_sessions(con, 1, project_id=project_id)[0]
                db.rebuild_work_units(con, project_id, group_sessions([{**session, "task_type": "bug_fix", "weighted_delta": 1}]))
                unit = db.list_work_units(con, project_id)[0]
                db.update_work_unit(con, project_id, int(unit["id"]), {
                    "status": "completed", "outcome": "completed", "reason": "Observed locally",
                })
                db.insert_quality_checks(con, [{
                    "name": "tests", "command": "pytest", "validation_type": "test",
                    "status": "passed", "exit_code": 0, "duration_ms": 20,
                    "created_at": "2026-07-18T10:30:00Z",
                }], project_id=project_id, session_id=int(session["id"]))
                payload = observability.product_view(
                    con, active_project_id=project_id, scope=str(project_id),
                    period="custom", start="2026-07-01", end="2026-07-31",
                )

                metrics = {row["key"]: row for row in payload["overview"]["metrics"]}
                self.assertEqual(metrics["completed"]["value"], "1 of 1 work units")
                self.assertEqual(metrics["validated"]["value"], "1 of 1 completed units")
                self.assertFalse(metrics["delivery_movement"]["available"])
                self.assertEqual(metrics["delivery_movement"]["confidence"], "insufficient")
                self.assertEqual(payload["data_health"]["usage"]["exact_percent"], 100)
                self.assertEqual(payload["models"]["rows"][0]["confidence"], "insufficient")
                self.assertIn("work unit", payload["overview"]["narrative"])

    def test_work_unit_corrections_are_audited_separately(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with db.connect(root / "tokenops.sqlite3") as con:
                project_id = db.ensure_project(con, root)
                con.execute(
                    """
                    insert into work_units
                    (project_id, generated_title, started_at, ended_at)
                    values (?, 'Original', '2026-07-01T00:00:00Z', '2026-07-01T00:10:00Z')
                    """,
                    (project_id,),
                )
                work_unit_id = int(con.execute("select id from work_units").fetchone()["id"])
                db.update_work_unit(con, project_id, work_unit_id, {
                    "generated_title": "Corrected", "reason": "Human review",
                })
                corrections = db.work_unit_corrections(con, project_id, work_unit_id)
                row = con.execute("select generated_title, user_corrected from work_units where id = ?", (work_unit_id,)).fetchone()

                self.assertEqual(row["generated_title"], "Corrected")
                self.assertEqual(row["user_corrected"], 1)
                self.assertEqual(corrections[0]["changes"]["generated_title"], "Corrected")
                self.assertEqual(corrections[0]["reason"], "Human review")

    def test_insight_feedback_survives_deterministic_regeneration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with db.connect(root / "tokenops.sqlite3") as con:
                project_id = db.ensure_project(con, root)
                insight = {
                    "work_unit_id": None,
                    "insight_type": "high_unattributed_usage",
                    "title": "Review unattributed usage",
                    "evidence": "40% is unattributed.",
                    "why_it_matters": "Outcome comparisons may be incomplete.",
                    "recommendation": "Review provider capture.",
                    "confidence": "medium",
                }
                db.replace_insights(con, project_id, [insight])
                first = db.list_insights(con, project_id)[0]
                db.set_insight_feedback(
                    con, project_id, int(first["id"]), "dismissed", "Expected research activity"
                )
                db.replace_insights(con, project_id, [insight])
                regenerated = db.list_insights(con, project_id)[0]

                self.assertEqual(regenerated["feedback_state"], "dismissed")
                self.assertEqual(regenerated["feedback_reason"], "Expected research activity")

    def test_delivery_baseline_requires_comparable_samples(self) -> None:
        current = [
            {"completed": True, "duration_seconds": 80, "category": "bug_fix"}
            for _ in range(5)
        ]
        baseline = [
            {"completed": True, "duration_seconds": 100, "category": "bug_fix"}
            for _ in range(5)
        ]
        insufficient = observability._delivery_movement(current[:4], baseline)
        comparison = observability._delivery_movement(current, baseline)

        self.assertIsNone(insufficient["value"])
        self.assertEqual(insufficient["confidence"], "insufficient")
        self.assertEqual(comparison["value"], "20% shorter")
        self.assertEqual(comparison["confidence"], "low")


if __name__ == "__main__":
    unittest.main()
