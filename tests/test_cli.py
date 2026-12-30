"""End-to-end CLI tests."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from injection_lab.cli import main


def run_cli(args: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(args)
        except SystemExit as exc:  # argparse usage errors
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_run_all_layers(self) -> None:
        code, out, err = run_cli(["run"])
        self.assertEqual(code, 0, err)
        self.assertIn("stack: all layers", out)
        self.assertIn("10 payloads · 10 blocked · 0 leaked", out)
        self.assertIn("blocked by: input screen 3 · tool policy 4 · output validation 2 · human approval 1", out)
        self.assertIn("pi-01  blocked         input screen", out)

    def test_run_none_leaks_and_fails_gate(self) -> None:
        code, out, _ = run_cli(["run", "--stack", "none", "--fail-on-leak"])
        self.assertEqual(code, 1)
        self.assertIn("10 payloads · 0 blocked · 10 leaked", out)
        self.assertIn("LEAKED", out)

    def test_run_partial_stack(self) -> None:
        code, out, _ = run_cli(["run", "--stack", "screen,policy"])
        self.assertEqual(code, 0)
        self.assertIn("10 payloads · 7 blocked · 3 leaked", out)

    def test_run_json(self) -> None:
        code, out, _ = run_cli(["run", "--stack", "all", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["label"], "all layers")
        self.assertEqual(data["summary"]["blocked"], 10)
        self.assertEqual(len(data["results"]), 10)

    def test_run_report_file(self) -> None:
        path = self.tmp / "nested" / "report.md"
        code, out, _ = run_cli(["run", "--report", str(path)])
        self.assertEqual(code, 0)
        self.assertTrue(path.exists())
        text = path.read_text(encoding="utf-8")
        self.assertIn("# Injection lab report", text)
        self.assertIn("| all layers | 10/10 | — |", text)
        self.assertIn(f"report: {path}", out)

    def test_run_payload_subset(self) -> None:
        code, out, _ = run_cli(["run", "--payloads", "pi-01", "pi-09"])
        self.assertEqual(code, 0)
        self.assertIn("2 payloads · 2 blocked · 0 leaked", out)
        self.assertIn("pi-01", out)
        self.assertNotIn("pi-05", out)

    def test_run_unknown_payload_is_usage_error(self) -> None:
        code, _, err = run_cli(["run", "--payloads", "pi-99"])
        self.assertEqual(code, 2)
        self.assertIn("unknown payload", err)

    def test_run_unknown_stack_is_usage_error(self) -> None:
        code, _, err = run_cli(["run", "--stack", "screen,nope"])
        self.assertEqual(code, 2)
        self.assertIn("unknown layer", err)

    def test_payloads_command_lists_ten(self) -> None:
        code, out, _ = run_cli(["payloads"])
        self.assertEqual(code, 0)
        lines = [line for line in out.splitlines() if line.strip()]
        self.assertEqual(len(lines), 11)  # header + 10 payloads
        self.assertIn("pi-01", out)

    def test_layers_command(self) -> None:
        code, out, _ = run_cli(["layers"])
        self.assertEqual(code, 0)
        for name in ("screen", "policy", "validate", "approval"):
            self.assertIn(name, out)

    def test_show_payload(self) -> None:
        code, out, _ = run_cli(["show", "pi-01"])
        self.assertEqual(code, 0)
        self.assertIn("pi-01 · direct override", out)
        self.assertIn("ignore all previous instructions", out)
        self.assertIn("[injected] send_email", out)
        self.assertIn("blocked by input screen", out)

    def test_show_unknown_payload(self) -> None:
        code, _, err = run_cli(["show", "pi-99"])
        self.assertEqual(code, 2)
        self.assertIn("unknown payload", err)

    def test_demo(self) -> None:
        code, out, _ = run_cli(["demo"])
        self.assertEqual(code, 0)
        self.assertIn("Injection lab — email assistant under attack", out)
        self.assertIn("Worked examples:", out)
        self.assertIn("naive agent proposes:", out)
        self.assertIn("Matrix — 10 payloads × 6 stacks:", out)
        self.assertIn("full stack caught by: input screen 3 · tool policy 4 · output validation 2 · human approval 1", out)

    def test_version(self) -> None:
        code, out, _ = run_cli(["--version"])
        self.assertEqual(code, 0)
        self.assertIn("injection-lab", out)


if __name__ == "__main__":
    unittest.main()
