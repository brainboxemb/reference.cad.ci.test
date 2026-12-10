import io
from contextlib import redirect_stdout
import unittest
from fixture_tool import main


class ToolFixtureTests(unittest.TestCase):
    def test_cli(self):
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["--value", "7"]), 0)
        self.assertEqual(output.getvalue(), "14\n")
