"""run_gate.sh keeps the real exit code and re-anchors the agent on the last line of stdout.

Source: implement Step 5 ("read exit=0") and plan-and-execute (QUEUE.md: the active item is marked,
`- [>] <id> <title>`; after a context compaction the agent re-reads only the state files). The last line
printed by the gate is `Active item: <id> <title>` when the queue has one.

Run: python3 -I core/workflow/implement/tests/test_run_gate.py
"""
import os
import re
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "run_gate.sh")


def gate(queue_text=None, cmd=("true",), env_queue=False):
    d = tempfile.mkdtemp(prefix="gate-")
    env = {k: v for k, v in os.environ.items() if k != "QUEUE_FILE"}
    if queue_text is not None:
        q = os.path.join(d, "QUEUE.md")
        with open(q, "w", encoding="utf-8") as f:
            f.write(queue_text)
        if env_queue:
            env["QUEUE_FILE"] = q
    r = subprocess.run(["bash", SCRIPT, os.path.join(d, "logs"), "area", "--", *cmd], cwd=d,
                       capture_output=True, text=True, env=env)
    return r.returncode, r.stdout.rstrip("\n").split("\n")


QUEUE = "# Queue\n\n- [x] T1 done thing\n- [>] T2 Reject expired invitation\n- [ ] T3 later\n"


class RunGate(unittest.TestCase):
    def test_last_line_is_the_active_item_from_queue_md_in_cwd(self):
        code, lines = gate(QUEUE)
        self.assertEqual(code, 0)
        self.assertEqual(lines[-1], "Active item: T2 Reject expired invitation")

    def test_queue_file_variable_points_elsewhere(self):
        code, lines = gate(QUEUE, env_queue=True)
        self.assertEqual(lines[-1], "Active item: T2 Reject expired invitation")

    def test_exit_code_is_still_the_real_one_and_the_anchor_follows_a_failure(self):
        code, lines = gate(QUEUE, cmd=("false",))
        self.assertEqual(code, 1)
        self.assertEqual(lines[-1], "Active item: T2 Reject expired invitation")
        self.assertTrue(any("exit=1" in l for l in lines))

    def test_no_queue_prints_no_anchor(self):
        code, lines = gate(None)
        self.assertEqual(code, 0)
        self.assertFalse(lines[-1].startswith("Active item"))

    def test_queue_without_a_marked_item_prints_no_anchor(self):
        code, lines = gate("- [ ] T1 first\n- [ ] T2 second\n")
        self.assertFalse(lines[-1].startswith("Active item"))

    def test_a_log_folder_that_cannot_be_written_is_a_usage_error_not_a_red_gate(self):
        f = tempfile.NamedTemporaryFile()
        r = subprocess.run(["bash", SCRIPT, os.path.join(f.name, "logs"), "area", "--", "echo", "ran"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertNotIn("area exit=", r.stdout)

    def test_a_composite_profile_command_wrapped_as_the_skill_says_is_judged_whole(self):
        # implement Step 5: every part of the command is logged and a red part never prints exit=0
        text = open(os.path.join(os.path.dirname(os.path.dirname(SCRIPT)), "SKILL.md"), encoding="utf-8").read()
        found = re.search(r"`-- (.+?) '<command>'`", text)
        self.assertTrue(found, "Step 5 gives no wrapper for a composite command")
        wrapper = found.group(1).split()
        for command, code in (("echo lint-ok && sh -c 'echo 1 failed; exit 1'", 1), ("sh -c 'exit 3' | cat", 3),
                              ("sh -c 'exit 4'; echo done", 4), ("CI=1 sh -c 'exit $CI'", 1), ("echo a && echo b", 0)):
            got, lines = gate(None, cmd=(*wrapper, command))
            self.assertEqual(got, code, command)
            self.assertTrue(any(l.startswith(f"area exit={code} ") for l in lines), (command, lines))


if __name__ == "__main__":
    unittest.main()
