import unittest

from mock_consumer import run_operation


class ConsumerOperation(unittest.TestCase):
    def test_operation(self):
        run_operation("secondary", self)
