"""Offline checks. No SSH login or Internet connection required."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import inspect_node


class InventoryTests(unittest.TestCase):
    def test_present_is_not_loaded(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, "agice-test.ko.xz").touch()
            actual = inspect_node.module_states(Path(root), ["agice_test", "agice_missing"])
        self.assertEqual(actual, {"agice_test": "file_present", "agice_missing": "not_confirmed"})

    def test_offline_by_default(self):
        with patch.object(inspect_node, "check_url") as probe:
            data = inspect_node.collect(False)
        probe.assert_not_called()
        self.assertNotIn("http_ipv4", data)
        self.assertIn("MemTotal", data["memory_KiB"])

    def test_reject_invalid_target_and_options(self):
        script = Path(__file__).resolve().parents[1] / "scripts" / "check-node"
        for args in (["-V"], ["bad alias"], ["node", "invalid"], ["node", "--online", "extra"]):
            result = subprocess.run([script, *args], capture_output=True)
            self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
