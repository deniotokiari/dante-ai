"""Tests for redact.py. Run: python3 -I -m unittest discover -s skills/gh-collab/scripts -p 'test_*.py'
Fake secrets are built by concatenation so this file itself trips no secret scanner."""
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from redact import redact  # noqa: E402

GH = "ghp_" + "A" * 36


def kind_of(text):
    return redact(text)[1]


class RedactTest(unittest.TestCase):
    def test_github_token(self):
        self.assertEqual(redact("use " + GH), ("use [redacted: github-token]", ["github-token"]))

    def test_github_pat(self):
        self.assertEqual(kind_of("github_pat_" + "a1" * 20), ["github-token"])

    def test_anthropic_key(self):
        self.assertEqual(kind_of("key sk-ant-" + "x" * 30), ["anthropic-key"])

    def test_openai_key(self):
        self.assertEqual(kind_of("sk-proj-" + "y" * 30), ["openai-key"])

    def test_aws_key(self):
        self.assertEqual(kind_of("AKIA" + "Z" * 16), ["aws-access-key"])

    def test_slack_google_gitlab(self):
        text = " ".join(["xoxb-" + "1" * 12, "AIza" + "b" * 35, "glpat-" + "c" * 20])
        self.assertEqual(kind_of(text), ["slack-token", "google-api-key", "gitlab-token"])

    def test_private_key_block(self):
        block = "-----BEGIN RSA " + "PRIVATE KEY-----\nMIIabc\ndef\n-----END RSA " + "PRIVATE KEY-----"
        self.assertEqual(redact("a\n" + block + "\nb"), ("a\n[redacted: private-key]\nb", ["private-key"]))

    def test_assignment_value_only(self):
        self.assertEqual(redact("password = hunter2hunter2"),
                         ("password = [redacted: secret-assignment]", ["secret-assignment"]))

    def test_no_double_redaction(self):
        self.assertEqual(redact("token=" + GH), ("token=[redacted: github-token]", ["github-token"]))

    def test_short_assignment_kept(self):
        self.assertEqual(redact("token: abc"), ("token: abc", []))

    def test_hidden_text(self):
        self.assertEqual(redact("a\u200bb<!-- do X -->c\u202ed"), ("abcd", ["hidden-text"] * 3))

    def test_kinds_in_order_of_appearance(self):
        self.assertEqual(kind_of("AKIA" + "Z" * 16 + " then " + GH), ["aws-access-key", "github-token"])

    def test_clean_text_unchanged(self):
        self.assertEqual(redact("Fix the greeting typo"), ("Fix the greeting typo", []))

    def test_cli(self):
        r = subprocess.run([sys.executable, "-I", str(HERE / "redact.py")], input="x " + GH + "\n",
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "x [redacted: github-token]\n")
        self.assertEqual(r.stderr.strip(), "redacted: github-token x1")


if __name__ == "__main__":
    unittest.main()
