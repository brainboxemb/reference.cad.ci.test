import time
import unittest
from fixture_library import area


class LibraryFixtureTests(unittest.TestCase):
    def test_area(self):
        self.assertEqual(area(4, 3), 12)

    def test_invalid_dimension(self):
        with self.assertRaises(ValueError):
            area(0, 3)

    def test_hosted_cancellation_wait(self):
        print("HOSTED_CANCELLATION_TEST_ENTERED", flush=True)
        time.sleep(90)
