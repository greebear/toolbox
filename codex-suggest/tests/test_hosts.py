"""离线模拟下载缓存，验证构建依赖的校验失败行为。"""

import subprocess
import tempfile
import unittest
from pathlib import Path


class HostTest(unittest.TestCase):
    def test_corrupt_cache(self):
        """创建损坏的本地缓存，要求脚本在解压或联网前失败。"""
        script = Path(__file__).resolve().parents[1] / "bin/fetch-hosts"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "codex-code-mode-host-aarch64-apple-darwin.tar.gz").write_bytes(b"broken")
            result = subprocess.run(["bash", script, root], capture_output=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"FAILED", result.stdout + result.stderr)
            self.assertFalse((root / "codex-code-mode-host").exists())


if __name__ == "__main__":
    unittest.main()
