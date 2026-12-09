"""Standard-library regressions for Code Mode's bounded grammar."""

import unittest

from android_mcp.code_mode import code_mode_enabled, run_code_mode


class CodeModeTests(unittest.TestCase):
    def test_mode_defaults_off_and_cli_overrides_environment(self):
        for value in (None, "", "0", "off", "false", "unexpected"):
            self.assertFalse(code_mode_enabled(None, value))
        for value in ("1", "on", " TRUE "):
            self.assertTrue(code_mode_enabled(None, value))
        self.assertFalse(code_mode_enabled(False, "true"))
        self.assertTrue(code_mode_enabled(True, "false"))

    def test_composes_results_and_projects_fields(self):
        actions = {"status": lambda: {"connected": True}, "counts": lambda: {"count": 3}}
        result = run_code_mode(
            "const a = await tools.status({}); const b = await tools.counts({}); "
            "return [a.connected, b];",
            actions,
        )
        self.assertEqual(result, {"result": [True, {"count": 3}]})

    def test_invalid_code_does_not_make_any_call(self):
        called = []
        actions = {"status": lambda: called.append(True)}
        prefix = "const a = await tools.status({}); "
        invalid = (
            prefix + "const b = await tools.unavailable({}); return a;",
            prefix + "const a = await tools.status({}); return a;",
            prefix + "return b;",
            prefix + "return a.connected + 1;",
            prefix + "return []",
            prefix + "return [" + ",".join(["a"] * 9) + "]",
            'const a = await tools.status({"args": 1}); return a;',
            " " * 4097 + prefix + "return a;",
            "; ".join(f"const x{i} = await tools.status({{}})" for i in range(9)) + "; return x0;",
        )
        for script in invalid:
            with self.subTest(script=script[:120]), self.assertRaises(ValueError):
                run_code_mode(script, actions)
        self.assertEqual(called, [])

    def test_unavailable_return_field_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unavailable field"):
            run_code_mode(
                "const a = await tools.status({}); return a.missing;",
                {"status": lambda: {"connected": False}},
            )


if __name__ == "__main__":
    unittest.main()
