"""探針用:刻意失敗的測試,驗證 test 失敗的 PR 無法合併。驗完隨探針一併刪除。"""
import unittest


class ProbeFailTest(unittest.TestCase):
    def test_always_fails(self):
        self.fail("探針:這個測試刻意失敗")


if __name__ == "__main__":
    unittest.main()
