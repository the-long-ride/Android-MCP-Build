"""FastMCP transport fixtures; no ADB or physical device access."""
import os
import subprocess
import sys
import textwrap
import unittest


class CodeModeTransportTests(unittest.TestCase):
    def test_selected_display_snapshot_is_bounded_and_never_reads_device(self):
        fixture = textwrap.dedent("""
            import asyncio
            from unittest.mock import patch
            from fastmcp import Client
            import android_mcp.__main__ as server

            class Android:
                info_reads = 0

                @property
                def info(self):
                    self.info_reads += 1
                    assert self.info_reads == 1
                    return {
                        "displayWidth": 1080, "displayHeight": 2400, "displayRotation": 0,
                        "serial": "fixture-private", "productName": "fixture-private",
                    }

            async def main():
                android = Android()
                with (
                    patch("android_mcp.mobile.service.find_adb", return_value=None),
                    patch("android_mcp.mobile.service.u2.connect", return_value=android) as connect,
                    patch("android_mcp.mobile.service.monotonic", return_value=100) as clock,
                ):
                    async with Client(server.mcp) as client:
                        async def invoke(script):
                            result = await client.call_tool("code_mode", {"script": script}, raise_on_error=False)
                            return result

                        script = (
                            "const device = await tools.device_status({}); "
                            "const display = await tools.display_snapshot({}); "
                            "return [device.connected, display];"
                        )
                        missing = await invoke(script)
                        assert not missing.is_error, missing
                        assert missing.data == {"result": [False, {"available": False}]}, missing
                        connect.assert_not_called()

                        await client.call_tool("ConnectDevice", {"serial": "fixture-private"})
                        valid = await invoke(script)
                        assert not valid.is_error, valid
                        assert valid.data == {"result": [True, {
                            "available": True, "width": 1080, "height": 2400,
                            "rotation_degrees": 0, "age_seconds": 0,
                        }]}, valid
                        assert "fixture-private" not in str(valid.content)

                        invalid = await invoke("const s = await tools.display_snapshot({serial: 'other'}); return s;")
                        assert invalid.is_error, invalid
                        denied = await invoke("const s = await tools.ConnectDevice({}); return s;")
                        assert denied.is_error, denied

                        clock.return_value = 221
                        stale = await invoke(script)
                        assert stale.data == {"result": [True, {"available": False}]}, stale
                        await client.call_tool("Device", {"action": "disconnect"})
                        disconnected = await invoke(script)
                        assert disconnected.data == {"result": [False, {"available": False}]}, disconnected
                        assert android.info_reads == 1
                        connect.assert_called_once_with("fixture-private")

                        # bool is not a valid pixel count in a partially populated response.
                        connect.return_value = type("Malformed", (), {
                            "info": {"displayWidth": True, "displayHeight": 720, "displayRotation": 3},
                        })()
                        await client.call_tool("ConnectDevice", {"serial": "new-private"})
                        malformed = await invoke(script)
                        assert malformed.data == {"result": [True, {"available": False}]}, malformed
                        connect.side_effect = RuntimeError("private connection failure")
                        failure = await client.call_tool("ConnectDevice", {"serial": "failed-private"}, raise_on_error=False)
                        assert failure.is_error
                        failed = await invoke(script)
                        assert failed.data == {"result": [False, {"available": False}]}, failed

            asyncio.run(main())
        """)
        result = subprocess.run(
            [sys.executable, "-c", fixture, "--code-mode"],
            env={**os.environ, "ADBUTILS_ADB_PATH": "fixture-unused"},
            capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
