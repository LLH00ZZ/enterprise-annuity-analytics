"""离线回归测试。基于已归档的首批样例，在目标二内部的临时目录隔离写入。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
import contextlib
import io
import tempfile
import unittest
from unittest.mock import patch

import crawler as c


class CrawlerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.todo = c.tasks()
        cls.data = (c.RAW / "投管人/M02-华夏基金/2025Q1.pdf").read_bytes()

    def test_sample(self):
        reg = {r["任务ID"]: r for r in c.read(c.BOOK)}
        for key in c.SAMPLE:
            row = reg[key]
            data = (c.ROOT / row["相对路径"]).read_bytes()
            self.assertEqual(row["SHA256"], c.digest(data))
            self.assertTrue(c.validate(self.todo[key], data))

    def test_log_retry(self):
        from unittest.mock import Mock
        tmp=Mock()
        locked=PermissionError()
        locked.winerror=5
        tmp.replace.side_effect=[locked,None]
        with patch.object(workspace.time,"sleep"):
            workspace.replace_file(tmp,"log.csv")
        self.assertEqual(tmp.replace.call_count,2)
        tmp.replace.side_effect=PermissionError()
        with self.assertRaises(PermissionError):
            workspace.replace_file(tmp,"log.csv")

    def test_fake_pdf(self):
        with self.assertRaisesRegex(ValueError, "HTML 提示页"):
            c.validate(self.todo["M02-2025Q1"], b"<html>200 OK</html>")

    def test_truncated_pdf(self):
        with self.assertRaisesRegex(ValueError, "非完整 PDF"):
            c.validate(self.todo["M02-2025Q1"], self.data[:12000])

    def test_unverified_scan(self):
        file = c.RAW / "投管人/M12-华泰资产/2025Q1.pdf"
        if not file.is_file():
            self.skipTest("需先取得华泰资产扫描件")
        b = file.read_bytes()
        self.assertIn("扫描版", c.validate(self.todo["M12-2025Q1"], b))
        with self.assertRaisesRegex(ValueError, "未核扫描件"):
            c.validate(self.todo["M12-2025Q2"], b)

    def test_wrong_issuer(self):
        with self.assertRaisesRegex(ValueError, "投管人"):
            c.validate(self.todo["M06-2025Q1"], self.data)

    def test_wrong_quarter(self):
        with self.assertRaisesRegex(ValueError, "报告期"):
            c.validate(self.todo["M02-2025Q2"], self.data)

    def test_national_mismatch(self):
        with self.assertRaises(ValueError):
            c.validate(self.todo["N-2024Q3"], (c.RAW / "人社部/2024Q4.pdf").read_bytes())

    def test_skip_on_denial(self):
        from queue import Queue
        q = Queue()
        with patch.object(c, "fetch", side_effect=ValueError("HTTP 403")) as mock:
            c.get_group([self.todo["M06-2025Q1"], self.todo["M06-2025Q2"]], q)
            self.assertEqual(mock.call_count, 1)
            self.assertEqual(q.get()[2], "HTTP 403")
            self.assertIn("未请求", q.get()[2])

    def test_isolated_import_and_retry(self):
        # 模拟错配、补采、更版、重复运行，不向真实登记表写测试数据。
        with tempfile.TemporaryDirectory(dir=c.STATE) as temp, contextlib.ExitStack() as ctx:
            root = Path(temp)
            ctx.enter_context(patch.multiple(c, ROOT=root, RAW=root/"原件", RUNS=root/"日志",
                                             STATUS=root/"状态.csv", BOOK=root/"登记.csv"))
            ctx.enter_context(contextlib.redirect_stdout(io.StringIO()))
            def run(*args):
                with patch.object(sys, "argv", ["crawler.py", *args]):
                    return c.cli()
            incoming = c.RAW / "待导入"
            incoming.mkdir(parents=True)
            (incoming / "M02-2025Q1.pdf").write_bytes(self.data)
            (incoming / "M06-2025Q1.pdf").write_bytes(self.data)
            self.assertEqual(run("--import-files"), 1)
            self.assertEqual(len(c.read(c.BOOK)), 1)
            good = (workspace.ROOT / "02-原始报告/投管人/M06-招商基金/2025Q1.pdf").read_bytes()
            with patch.object(c, "fetch", return_value=good) as mock:
                self.assertEqual(run("--retry-failed"), 0)
                mock.assert_called_once_with(self.todo["M06-2025Q1"]["url"])
                self.assertEqual(run("--ids", "M02-2025Q1"), 0)
                self.assertEqual(mock.call_count, 1)
            (incoming / "M02-2025Q1.pdf").write_bytes(self.data + b"\n")
            (incoming / "M06-2025Q1.pdf").write_bytes(good)
            self.assertEqual(run("--import-files"), 0)
            self.assertEqual(run("--import-files"), 0)
            reg = c.read(c.BOOK)
            self.assertEqual(len(reg), 3)
            self.assertEqual([v["版本号"] for v in reg if v["任务ID"] == "M02-2025Q1"], ["1", "2"])
            self.assertEqual((root / reg[0]["相对路径"]).read_bytes(), self.data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
