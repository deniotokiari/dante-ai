import unittest

from greet import greet


class GreetTest(unittest.TestCase):
    def test_greet_shape(self):
        self.assertTrue(greet("Ada").endswith(", Ada!"))


if __name__ == "__main__":
    unittest.main()
