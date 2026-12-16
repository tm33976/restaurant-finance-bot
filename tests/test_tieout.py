import os
import unittest

os.environ["NAMMA_TODAY"] = "2026-12-17"

from namma.check import tieout


class TieOutTests(unittest.TestCase):
    def test_every_summary_figure(self):
        failed = [check for check in tieout() if not check.ok]
        self.assertEqual(
            [(check.name, check.detail) for check in failed],
            [],
        )


if __name__ == "__main__":
    unittest.main()
