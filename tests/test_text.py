import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "codex-oauth" / "assets"))
from codex_text import CodexError, run_text


DONE = '{"type":"turn.completed"}\n'
LOGIN = "Logged in using ChatGPT"


def result(out="", err="", code=0):
    return subprocess.CompletedProcess([], code, out, err)


class TextAdapterTests(unittest.TestCase):
    def setUp(self):
        cli = patch("codex_text.shutil.which", return_value=sys.executable)
        run = patch("codex_text.subprocess.run")
        cli.start()
        self.run = run.start()
        self.addCleanup(cli.stop)
        self.addCleanup(run.stop)

    def fake_cli(self, *, output="ok", events=DONE, code=0):
        def fake(args, **options):
            if args[1] == "login":
                return result(err=LOGIN)
            path = Path(args[args.index("--output-last-message") + 1])
            self.assertEqual(path.parent, options["cwd"])
            if output is not None:
                path.write_text(output, encoding="utf-8")
            if "--output-schema" in args:
                spec = Path(args[args.index("--output-schema") + 1])
                self.assertEqual(json.loads(spec.read_text()), {"type": "object"})
            return result(events, "private detail", code)
        self.run.side_effect = fake

    def test_shared_clean_environment(self):
        self.fake_cli(output='{"tag":"a"}', events='{"type":"turn.started"}\n' + DONE)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "dummy", "CODEX_API_KEY": "dummy",
                                    "OTHER_TOKEN": "dummy", "OPENAI_BASE_URL": "invalid"}):
            answer = run_text("private input", schema={"type": "object"})
        self.assertEqual(json.loads(answer), {"tag": "a"})
        status, turn = self.run.call_args_list
        self.assertEqual(status.args[0][0], turn.args[0][0])
        self.assertEqual(status.kwargs["env"], turn.kwargs["env"])
        self.assertEqual(status.kwargs["cwd"], turn.kwargs["cwd"])
        for name in ("OPENAI_API_KEY", "CODEX_API_KEY", "OTHER_TOKEN", "OPENAI_BASE_URL"):
            self.assertNotIn(name, turn.kwargs["env"])
        self.assertEqual(turn.kwargs["input"], "private input")
        self.assertNotIn("private input", turn.args[0])
        self.assertEqual(turn.args[0][-1], "-")
        self.assertIn("--output-schema", turn.args[0])
        self.assertFalse(turn.kwargs.get("shell"))
        self.assertFalse(turn.kwargs["cwd"].exists())

    def test_requires_chatgpt_login(self):
        for reply in (result("Logged in using an API key"), result("unknown"),
                      result("Not logged in with ChatGPT"), result(LOGIN, code=1)):
            self.run.reset_mock()
            self.run.return_value = reply
            with self.assertRaisesRegex(CodexError, "login"):
                run_text("a")
            self.run.assert_called_once()

    def test_nonfatal_item_requires_successful_turn(self):
        notice = '{"type":"item.completed","item":{"type":"error","message":"unavailable"}}\n'
        self.fake_cli(events=notice + '{"type":"turn.started"}\n' + DONE)
        self.assertEqual(run_text("a"), "ok")
        self.fake_cli(events=notice)
        with self.assertRaises(CodexError):
            run_text("a")

    def test_missing_and_empty_answer(self):
        for value in (None, "  "):
            self.fake_cli(output=value)
            with self.assertRaises(CodexError):
                run_text("a")

    def test_never_returns_partial_output(self):
        for events in ("", "bad json", '{"type":"turn.failed"}', '{"type":"error"}',
                       '{"type":"item.started","item":{"type":"command_execution"}}\n' + DONE,
                       DONE + '{"type":"turn.failed"}', '{"type":"unknown"}\n' + DONE):
            self.fake_cli(output="partial", events=events)
            with self.assertRaises(CodexError):
                run_text("a")
            self.assertFalse(self.run.call_args.kwargs["cwd"].exists())

    def test_failure_does_not_echo_private_details(self):
        self.fake_cli(code=1)
        with self.assertRaises(CodexError) as error:
            run_text("a")
        self.assertNotIn("private detail", str(error.exception))
        self.run.side_effect = [result(LOGIN), subprocess.TimeoutExpired([], 1)]
        with self.assertRaisesRegex(CodexError, "timed out"):
            run_text("a")
        self.assertFalse(self.run.call_args.kwargs["cwd"].exists())
