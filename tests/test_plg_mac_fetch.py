"""plg-mac-fetch.sh：不論 PLG 有沒有抓到，都要觸發每日更新（用假的 gh／python，不連網）。"""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "plg-mac-fetch.sh"
TRIGGER = "workflow run basketball-daily.yml --repo dvdmaru/basketball-tools --ref main"
PAYLOAD = ('{"season":"2026-27","asof_taipei_date":"2026-12-28",'
           '"league":{"standings":[1,2,3,4]}}')


class PlgMacFetchTest(unittest.TestCase):
    def run_script(self, *args, fetch_ok=True, trigger_ok=True):
        with tempfile.TemporaryDirectory() as d:
            home = pathlib.Path(d)
            (home / "Library/Logs").mkdir(parents=True)
            calls = home / "gh-calls"
            gh = home / "gh"
            gh.write_text(
                "#!/bin/bash\n"
                f'echo "$*" >> "{calls}"\n'
                f'if [ "$1" = workflow ]; then exit {0 if trigger_ok else 1}; fi\n'
                "cat > /dev/null\n")
            py = home / "py"
            fetch = f"echo '{PAYLOAD}'; exit 0" if fetch_ok else "exit 1"
            py.write_text(
                "#!/bin/bash\n"
                f'case "$1" in *fetch-tw-hoops.py) {fetch};; esac\n'
                f'exec "{sys.executable}" "$@"\n')
            gh.chmod(0o755)
            py.chmod(0o755)
            env = dict(os.environ, HOME=d, TMPDIR=d, PLG_GH=str(gh), PLG_PY=str(py))
            r = subprocess.run(["bash", str(SCRIPT), *args], env=env,
                               capture_output=True, text=True, timeout=30)
            log = calls.read_text().splitlines() if calls.exists() else []
            leftovers = list(home.glob("plg-override*"))
        self.assertEqual(leftovers, [])
        return r.returncode, log

    def test_success_updates_variable_then_triggers(self):
        code, calls = self.run_script()
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[0].startswith("variable set PLG_STANDINGS_OVERRIDE"))
        self.assertEqual(calls[1], TRIGGER)

    def test_fetch_failure_still_triggers_and_reports_failure(self):
        code, calls = self.run_script(fetch_ok=False)
        self.assertEqual(code, 1)
        self.assertEqual(calls, [TRIGGER])

    def test_trigger_failure_is_reported(self):
        code, _ = self.run_script(trigger_ok=False)
        self.assertEqual(code, 3)

    def test_no_trigger_flag(self):
        code, calls = self.run_script("--no-trigger")
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].startswith("variable set"))


if __name__ == "__main__":
    unittest.main()
