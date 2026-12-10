import unittest


class Failure(unittest.TestCase):
    def test_deliberate_failure(self):
        self.assertEqual(2 + 2, 5, 'Intentional infrastructure scenario failure')
