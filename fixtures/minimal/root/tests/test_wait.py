import time
import unittest


class Wait(unittest.TestCase):
    def test_cancellable_wait(self):
        time.sleep(90)
        self.assertTrue(True)
