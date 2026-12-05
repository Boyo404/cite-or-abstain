import contextlib
import importlib.util
import io
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("check_leaks", os.path.join(ROOT, "scripts", "check_leaks.py"))
leaks = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(leaks)

# Fake leaks are assembled at run time so that this file itself stays clean.
FAKE_RFC = "GODE" + "561231" + "GR8"
FAKE_EMAIL = "someone" + "@" + "mail-provider.com"
FAKE_PATH = "C:" + "\\" + "Users" + "\\" + "someone" + "\\" + "file.txt"
FAKE_UNIX_PATH = "/" + "home/" + "someone/" + "notes.txt"
FAKE_KEY = "sk-" + "ant-" + "api03-" + "x" * 24
FAKE_TRAILER = "Co-" + "Authored-By: A Model <noreply" + "@" + "anthropic.com>"
GOOD_NAME = leaks.EXPECTED_NAME
GOOD_EMAIL = leaks.EXPECTED_EMAIL


def kinds(findings):
    return sorted({k for _, k, _ in findings})


class ScanTextTest(unittest.TestCase):
    def test_each_generic_pattern(self):
        cases = {
            "rfc": "el contribuyente " + FAKE_RFC + " declaró",
            "email": "escribe a " + FAKE_EMAIL,
            "home path": "abre " + FAKE_PATH,
            "anthropic key": "key = " + FAKE_KEY,
            "private key": "-----BEGIN " + "RSA PRIVATE KEY-----",
        }
        for kind, text in cases.items():
            with self.subTest(kind=kind):
                self.assertIn(kind, kinds(leaks.scan_text(text, "t")))
        self.assertIn("home path", kinds(leaks.scan_text(FAKE_UNIX_PATH, "t")))

    def test_clean_text(self):
        clean = [
            "Artículo 18-J.- Los residentes en el extranjero sin establecimiento en México",
            "sha256 4d825baa09459a058a3afb5717d30a4bee5fd0e27ab4528fca984df2a4a46e6e",
            GOOD_NAME + " <" + GOOD_EMAIL + ">",
            "https://www.diputados.gob.mx/LeyesBiblio/pdf/LIVA.pdf",
            # A decorator on an added line of a patch is not an e-mail address.
            "+@unittest.skipUnless(cond, 'reason')",
        ]
        for text in clean:
            with self.subTest(text=text):
                self.assertEqual(leaks.scan_text(text, "t"), [])

    def test_private_terms_fold_accents_and_case(self):
        terms = leaks.term_patterns(["Ciudad Ficticia", "Zoë"])
        self.assertEqual(kinds(leaks.scan_text("vive en CIUDAD   ficticía", "t", terms)), ["private term"])
        self.assertEqual(kinds(leaks.scan_text("zoe", "t", terms)), ["private term"])
        self.assertEqual(leaks.scan_text("zoetrope", "t", terms), [])

    def test_allowed_domains_are_exact(self):
        allowed = ["a" + "@" + "example.com", "a" + "@" + "sub.example.com", GOOD_EMAIL]
        for text in allowed:
            with self.subTest(text=text):
                self.assertEqual(leaks.scan_text(text, "t"), [])
        flagged = ["a" + "@" + "notexample.com", "a" + "@" + "evilusers.noreply.github.com"]
        for text in flagged:
            with self.subTest(text=text):
                self.assertEqual(kinds(leaks.scan_text(text, "t")), ["email"])

    def test_matches_are_masked(self):
        sample = leaks.scan_text(FAKE_KEY, "t")[0][2]
        self.assertNotIn(FAKE_KEY, sample)


class ScanTreeTest(unittest.TestCase):
    def test_this_repository_is_clean(self):
        self.assertEqual(leaks.scan_tree(ROOT), [])

    def test_finds_leaks_in_files_and_names(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        os.makedirs(os.path.join(tmp, "evals", "cassettes"))
        with open(os.path.join(tmp, "evals", "cassettes", "run.json"), "w", encoding="utf-8") as fh:
            fh.write('{"prompt": "' + FAKE_EMAIL + '"}\n')
        with open(os.path.join(tmp, FAKE_RFC + ".txt"), "w", encoding="utf-8") as fh:
            fh.write("nada\n")
        found = leaks.scan_tree(tmp)
        where = sorted(w for w, _, _ in found)
        self.assertEqual(kinds(found), ["email", "rfc"])
        self.assertIn("evals/cassettes/run.json:1", where)


@unittest.skipUnless(shutil.which("git"), "git not installed")
class ScanHistoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.git("init", "-q")

    def git(self, *args, name=GOOD_NAME, email=GOOD_EMAIL):
        env = dict(os.environ)
        env.update(
            GIT_AUTHOR_NAME=name,
            GIT_AUTHOR_EMAIL=email,
            GIT_COMMITTER_NAME=name,
            GIT_COMMITTER_EMAIL=email,
        )
        subprocess.run(
            ["git", "-C", self.tmp, "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]
            + list(args),
            check=True,
            capture_output=True,
            env=env,
        )

    def commit(self, filename, content, message, **who):
        with open(os.path.join(self.tmp, filename), "w", encoding="utf-8") as fh:
            fh.write(content)
        self.git("add", filename, **who)
        self.git("commit", "-q", "-m", message, **who)

    def test_no_commits(self):
        self.assertEqual(leaks.scan_history(self.tmp), (None, 0))

    def test_git_failure_is_an_error_not_an_empty_history(self):
        not_a_repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, not_a_repo, True)
        with self.assertRaises(RuntimeError):
            leaks.scan_history(not_a_repo)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(leaks.main(["--root", not_a_repo]), 2)
        self.assertIn("history: ERROR", out.getvalue())

    def test_trailer_in_the_middle_of_a_line(self):
        trailer = "Done. \U0001F916 Generated " + "with [Claude Code](https://claude.com/claude-code)"
        self.commit("a.txt", "hola\n", "Add a\n\n" + trailer)
        found, _ = leaks.scan_history(self.tmp)
        self.assertEqual(kinds(found), ["model trailer"])

    def test_clean_history(self):
        self.commit("a.txt", "hola\n", "Add a")
        self.assertEqual(leaks.scan_history(self.tmp), ([], 1))

    def test_deleted_secret_still_counts(self):
        self.commit("a.txt", FAKE_KEY + "\n", "Add a")
        self.commit("a.txt", "limpio\n", "Clean a")
        found, commits = leaks.scan_history(self.tmp)
        self.assertEqual(commits, 2)
        self.assertIn("anthropic key", kinds(found))

    def test_wrong_identity_and_model_trailer(self):
        self.commit("a.txt", "hola\n", "Add a\n\n" + FAKE_TRAILER, name="Real Name", email=GOOD_EMAIL)
        found, _ = leaks.scan_history(self.tmp)
        self.assertEqual(kinds(found), ["author", "committer", "email", "model trailer"])


if __name__ == "__main__":
    unittest.main()
