import os
import tempfile
import unittest

import todo


class TodoTest(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()
        self.tmp = tempfile.mkdtemp()
        os.chdir(self.tmp)

    def tearDown(self):
        os.chdir(self.cwd)

    def test_add_and_list(self):
        todo.add("buy milk")
        self.assertEqual(todo.render(todo.load()), "1. [ ] buy milk")

    def test_empty_list(self):
        self.assertEqual(todo.render([]), "no items")


if __name__ == "__main__":
    unittest.main()
