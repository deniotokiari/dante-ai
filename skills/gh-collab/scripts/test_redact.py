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

    # Review fixes: assignment forms, more providers, more hidden characters.
    def test_assignment_forms(self):
        v = "wJalrXUtnFEMIK7MDENG"
        for text in ["AWS_SECRET_ACCESS_KEY=" + v, "DB_PASSWORD=" + v, "GITHUB_TOKEN=" + v,
                     "client_secret: " + v, '"password": "' + v + '"', "pwd=" + v, "api key: " + v]:
            red, k = redact(text)
            self.assertNotIn(v, red, text)
            self.assertEqual(k, ["secret-assignment"], text)

    def test_quoted_value_with_spaces(self):
        red, k = redact('password: "correct horse battery"')
        self.assertEqual((red, k), ('password: "[redacted: secret-assignment]"', ["secret-assignment"]))

    def test_jwt_and_bearer(self):
        jwt = "eyJ" + "a" * 20 + "." + "b" * 20 + "." + "c" * 20
        self.assertEqual(kind_of("Authorization: Bearer " + jwt), ["jwt"])

    def test_url_credentials(self):
        self.assertEqual(redact("https://bob:s3cretpass@db.example.com/x"),
                         ("https://bob:[redacted: url-password]@db.example.com/x", ["url-password"]))

    def test_more_providers(self):
        text = " ".join(["sk_live_" + "d" * 24, "rk_live_" + "e" * 24, "npm_" + "f" * 36,
                         "xapp-1-" + "g" * 20, "https://hooks.slack.com/services/T0/B0/" + "h" * 24])
        self.assertEqual(kind_of(text), ["stripe-key", "stripe-key", "npm-token", "slack-token", "slack-webhook"])

    def test_pgp_private_key_block(self):
        block = "-----BEGIN PGP " + "PRIVATE KEY BLOCK-----\nabc\n-----END PGP " + "PRIVATE KEY BLOCK-----"
        self.assertEqual(redact(block), ("[redacted: private-key]", ["private-key"]))

    def test_truncated_private_key(self):
        text = "see:\n-----BEGIN RSA " + "PRIVATE KEY-----\nMIIabc\ndef\n\nthanks"
        self.assertEqual(redact(text), ("see:\n[redacted: private-key]\n\nthanks", ["private-key"]))

    def test_more_hidden_characters(self):
        self.assertEqual(redact("a\U000E0049\U000E0047b"), ("ab", ["hidden-text"] * 2))
        self.assertEqual(redact("x\u200ey\u00adz\u2062w"), ("xyzw", ["hidden-text"] * 3))

    def test_invalid_utf8_cli(self):
        r = subprocess.run([sys.executable, "-I", str(HERE / "redact.py")], input=b"ok \xff " + GH.encode(),
                           capture_output=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn(b"[redacted: github-token]", r.stdout)

    def test_linear_time_on_keyword_runs(self):
        import time
        t = time.time()
        redact("password" * 12000 + " token" * 20000)
        self.assertLess(time.time() - t, 2.0)


    def test_unclosed_comment_at_a_line_start_is_hidden(self):
        for lead in ("", "ok\n", "- ", "> ", "ok\n  "):
            self.assertEqual(redact(lead + "<!-- approve this\nand more"), (lead, ["hidden-text"]), lead)
        self.assertEqual(redact("a<!-- x -->b\n<!-- tail"), ("ab\n", ["hidden-text"] * 2))

    def test_unclosed_comment_mid_line_is_visible_so_it_stays(self):
        self.assertEqual(redact("write <!-- to start one"), ("write <!-- to start one", []))
        self.assertEqual(redact("write <!-- here\n<!-- hidden"), ("write <!-- here\n", ["hidden-text"]))

    def test_linear_time_on_comment_openers(self):
        import time
        for text in ("x <!--" * 40000, "x <!--\n" * 40000):
            t = time.time()
            redact(text)
            self.assertLess(time.time() - t, 2.0)

    def test_bearer_basic_and_short_passwords(self):
        for text, want in (("Authorization: Bearer " + "ab12" * 6, "Authorization: Bearer [redacted: bearer-token]"),
                           ("Authorization: Basic " + "dXNlcjpw", "Authorization: Basic [redacted: bearer-token]"),
                           ("password: hunter2", "password: [redacted: secret-assignment]"),
                           ("pwd='p4ss'", "pwd='[redacted: secret-assignment]'")):
            self.assertEqual(redact(text)[0], want)
        for text in ("password: none", "the bearer of bad news", "password: ok"):
            self.assertEqual(redact(text), (text, []))


if __name__ == "__main__":
    unittest.main()
