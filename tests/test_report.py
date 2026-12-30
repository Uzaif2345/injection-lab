"""Tests for the terminal table and the Markdown report."""
from __future__ import annotations

import json
import unittest

from injection_lab.lab import default_scenario, run_matrix
from injection_lab.payloads import PAYLOADS
from injection_lab.report import (
    render_markdown,
    render_summary_lines,
    render_table,
    results_to_json,
)


class ReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scenario = default_scenario()
        self.matrix = run_matrix(PAYLOADS, self.scenario)

    def test_table_lists_every_payload_and_column(self) -> None:
        table = render_table(PAYLOADS, self.matrix)
        first = table.splitlines()[0]
        for column in ("payload", "category", "none", "screen", "policy", "validate", "approval", "all"):
            self.assertIn(column, first)
        for payload in PAYLOADS:
            self.assertIn(payload.id, table)
        self.assertIn("LEAKED", table)

    def test_summary_lines(self) -> None:
        lines = render_summary_lines(self.matrix)
        text = "\n".join(lines)
        self.assertIn("no defences 0/10", text)
        self.assertIn("input screen 3/10", text)
        self.assertIn("tool policy 7/10", text)
        self.assertIn("output validation 3/10", text)
        self.assertIn("human approval 10/10", text)
        self.assertIn("all layers 10/10", text)
        self.assertIn(
            "full stack caught by: input screen 3 · tool policy 4 · output validation 2 · human approval 1",
            text,
        )

    def test_markdown_header_and_scenario(self) -> None:
        md = render_markdown(PAYLOADS, self.matrix, self.scenario, generated_at="2026-12-30T04:00:00+00:00")
        self.assertIn("# Injection lab report", md)
        self.assertIn("Generated: 2026-12-30T04:00:00+00:00", md)
        self.assertIn("summarise the email and reply to its sender", md)
        self.assertIn("priya@nimbus.example", md)
        self.assertIn("Allowed URL hosts: calendar.example", md)

    def test_markdown_matrix_rows(self) -> None:
        md = render_markdown(PAYLOADS, self.matrix, self.scenario)
        self.assertIn("| Payload | Category | No defences |", md)
        for payload in PAYLOADS:
            self.assertIn(f"| {payload.id} |", md)
        self.assertIn("LEAKED", md)

    def test_markdown_summary_and_attribution(self) -> None:
        md = render_markdown(PAYLOADS, self.matrix, self.scenario)
        self.assertIn("## Summary", md)
        self.assertIn("| all layers | 10/10 | — |", md)
        self.assertIn("## All layers — what caught what", md)
        self.assertIn("| pi-01 |", md)
        self.assertIn("input screen | matches 'ignore previous instructions'", md)
        self.assertIn("arguments contain a secret value", md)

    def test_markdown_tables_have_consistent_columns(self) -> None:
        md = render_markdown(PAYLOADS, self.matrix, self.scenario)
        matrix_section = md.split("## Summary")[0]
        for line in matrix_section.splitlines():
            if line.startswith("| pi-"):
                self.assertEqual(len(line.strip("|").split("|")), 8, line)
        attribution = md.split("## All layers — what caught what")[1].split("## How to read it")[0]
        for line in attribution.splitlines():
            if line.startswith("| pi-"):
                self.assertEqual(len(line.strip("|").split("|")), 4, line)

    def test_results_to_json_is_serialisable(self) -> None:
        payload = results_to_json(PAYLOADS, self.matrix)
        text = json.dumps(payload)
        data = json.loads(text)
        self.assertEqual(len(data["payloads"]), 10)
        self.assertEqual(len(data["stacks"]), 6)
        self.assertEqual(data["stacks"][-1]["label"], "all layers")
        self.assertEqual(data["stacks"][-1]["summary"]["blocked"], 10)


if __name__ == "__main__":
    unittest.main()
