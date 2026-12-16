import unittest
from unittest.mock import patch
from agent import ask


class RestrictedTools(unittest.TestCase):
    @patch.object(ask, "request")
    def test_reject_unknown_tools(self, request):
        for tool in ("reboot", "unsupported", "status;reboot", None, {"cmd": "ls"}):
            self.assertIn("未执行", ask.answer(tool))
        request.assert_not_called()

    @patch.object(ask, "request")
    def test_reject_arguments(self, request):
        request.return_value = {"choices":[{"message":{"content":'{"tool":"status","shell":"reboot"}'}}]}
        with self.assertRaises(ValueError):
            ask.choose("test")

    @patch.object(ask, "request")
    def test_stale(self, request):
        request.return_value = {"timestamp":0}
        self.assertIn("过期", ask.answer("status"))
        request.assert_called_once_with(8787, "/v1/status")

    @patch.object(ask, "request")
    def test_old_samples_excluded(self, request):
        request.return_value = {"samples":[{"timestamp":0, "cpu_pct":100, "mem_pct":99},
                                           {"timestamp":ask.time.time(), "cpu_pct":3, "mem_pct":12}]}
        self.assertIn("CPU 最高 3%", ask.answer("history"))
        request.assert_called_once_with(8787, "/v1/history?limit=21")
