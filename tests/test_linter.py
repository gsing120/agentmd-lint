import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agentmd_lint.cli import main
from agentmd_lint.linter import estimate_tokens, lint_file

FIXTURES = Path(__file__).parent / "fixtures"
GOOD = FIXTURES / "good" / "AGENTS.md"
BAD = FIXTURES / "bad" / "CLAUDE.md"


def codes(result):
    return {finding["code"] for finding in result["findings"]}


class LinterTests(unittest.TestCase):
    def test_estimate_tokens_is_a_simple_approximation(self):
        self.assertEqual(estimate_tokens(""), 0)
        self.assertEqual(estimate_tokens("abcd"), 1)
        self.assertEqual(estimate_tokens("abcde"), 2)

    def test_good_fixture_has_no_findings(self):
        result = lint_file(GOOD)
        self.assertEqual(result["errors"], 0)
        self.assertEqual(result["warnings"], 0)
        self.assertEqual(result["findings"], [])
        self.assertGreater(result["estimated_tokens"], 0)

    def test_missing_package_scripts_are_warnings_on_the_command_lines(self):
        result = lint_file(FIXTURES / "scripts" / "AGENTS.md")
        self.assertEqual(result["errors"], 0)
        self.assertEqual(result["warnings"], 2)
        for finding, line, name in zip(result["findings"], (4, 10), ("lint", "test:e2e")):
            self.assertEqual(finding["code"], "MISSING_SCRIPT")
            self.assertEqual(finding["line"], line)
            self.assertIn(name, finding["message"])
            self.assertIn("package.json", finding["message"])

    def test_package_script_check_needs_a_usable_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "AGENTS.md"
            path.write_text("Run `npm run check`.\n", encoding="utf-8")
            self.assertNotIn("MISSING_SCRIPT", codes(lint_file(path)))
            manifest = path.with_name("package.json")
            # Older decoders raise RecursionError. Others can read the script.
            depth = sys.getrecursionlimit()
            nested = '{"scripts":{"check":"echo ok"},"other":' + "[" * depth + "]" * depth + "}"
            for content in ("{", "[]", '{"scripts": null}', nested):
                with self.subTest(content=content[:20]):
                    manifest.write_text(content, encoding="utf-8")
                    self.assertNotIn("MISSING_SCRIPT", codes(lint_file(path)))
            manifest.write_text("{}", encoding="utf-8")
            self.assertIn("MISSING_SCRIPT", codes(lint_file(path)))

    def test_package_scripts_skip_ambiguous_or_optional_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "CLAUDE.md"
            path.with_name("package.json").write_text("{}", encoding="utf-8")
            path.write_text(
                "Use `yarn install` or `npm install`.\n"
                "Try `npm run prepare --if-present`.\n"
                "Use `npm run test --workspace web` for the frontend.\n"
                "```text\nnpm run example\n```\n"
                "$ npm run-script check:types -- --if-present\n",
                encoding="utf-8",
            )
            warnings = [f for f in lint_file(path)["findings"] if f["code"] == "MISSING_SCRIPT"]
            self.assertEqual([f["line"] for f in warnings], [7])

    def test_package_script_command_contexts(self):
        cases = [
            ("npm run lint # see `docs` and `yarn run build`", ["npm run lint", "yarn run build"]),
            ("- npm run check", ["npm run check"]),
            ("1. $ yarn run types", ["yarn run types"]),
            ("Try `npm run lint -- --fix` here.", ["npm run lint"]),
            ("npm run env\nyarn run env", []),
            ("yarn run stale --if-present", ["yarn run stale"]),
            ("npm run stale --if-present=true", []),
            ("npm run stale --if-present=false", ["npm run stale"]),
            ("~~~text\nnpm run example\n~~~", []),
            ("````sh\nyarn run test\n````", ["yarn run test"]),
            ("~~~~text\n~~~\n```\nnpm run example\n~~~~", []),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "AGENTS.md"
            path.with_name("package.json").write_text("{}", encoding="utf-8")
            for text, expected in cases:
                with self.subTest(text=text):
                    path.write_text(text, encoding="utf-8")
                    findings = lint_file(path)["findings"]
                    found = [f["evidence"] for f in findings if f["code"] == "MISSING_SCRIPT"]
                    self.assertCountEqual(found, expected)

    def test_bad_fixture_reports_expected_problems(self):
        result = lint_file(BAD, max_line_length=200)
        self.assertTrue(
            {
                "BROKEN_ANCHOR",
                "BROKEN_LINK",
                "BROKEN_PATH",
                "CONFLICTING_DIRECTIVE",
                "DUPLICATE_INSTRUCTION",
                "LONG_LINE",
                "MISSING_SECTION",
            }
            <= codes(result)
        )
        self.assertGreaterEqual(result["errors"], 3)
        self.assertGreaterEqual(result["warnings"], 4)

    def test_token_budget_warning_and_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "AGENTS.md"
            path.write_text(
                "# Commands\n\nRun it.\n\n# Testing\n\nTest it.\n\n"
                "# Boundaries\n\nAsk before changing releases.\n" + ("word " * 200),
                encoding="utf-8",
            )

            warning = lint_file(path, max_tokens=200)
            self.assertIn("TOKEN_BUDGET", codes(warning))
            self.assertTrue(
                any(
                    finding["severity"] == "warning"
                    for finding in warning["findings"]
                    if finding["code"] == "TOKEN_BUDGET"
                )
            )

            error = lint_file(path, max_tokens=100)
            self.assertTrue(
                any(
                    finding["severity"] == "error"
                    for finding in error["findings"]
                    if finding["code"] == "TOKEN_BUDGET"
                )
            )

    def test_cli_exit_codes_and_json(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(main([str(GOOD)]), 0)
        self.assertIn("0 error(s), 0 warning(s)", stdout.getvalue())

        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(main([str(BAD)]), 1)
        self.assertIn("BROKEN_PATH", stdout.getvalue())

        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(main(["--json", str(GOOD)]), 0)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(
            payload["summary"],
            {
                "files": 1,
                "errors": 0,
                "warnings": 0,
                "estimated_tokens": payload["files"][0]["estimated_tokens"],
            },
        )

        stderr = io.StringIO()
        with redirect_stderr(stderr):
            self.assertEqual(main([str(FIXTURES / "does-not-exist")]), 2)
        self.assertIn("no instruction files found", stderr.getvalue())

    def test_cli_strict_turns_warnings_into_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "AGENTS.md"
            path.write_text("# Notes\n\nKeep this short.\n", encoding="utf-8")

            with redirect_stdout(io.StringIO()):
                self.assertEqual(main([str(path)]), 0)

            stdout = io.StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(main(["--strict", str(path)]), 1)
            self.assertIn("MISSING_SECTION", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
