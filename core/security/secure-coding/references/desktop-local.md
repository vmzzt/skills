# Local desktop app (runs on the user's machine)

The attacker is a local process, a malicious file the user opens, or a stolen backup. Read with
`controls.md`; stack idioms are in the adapter `security.md`.

| Control | Rule | Test that is born |
|---|---|---|
| Key hand-off | A key or secret passes to a child process by a pipe or a file descriptor, never by argv or the environment (both are readable by other local users and in crash reports) | start the child; read `/proc/<pid>/cmdline` and the environment: the key is absent |
| Internal note and dumps | A secret held in memory is zeroed after use and marked out of core dumps; an internal note or token never goes to a log or a crash report | force a crash or dump in a test; scan the output for the secret |
| No new privileges | The process sets `no_new_privs` (or the platform equivalent) so a child cannot gain rights through setuid | read the process status flag in a test |
| External file parsing | A file the user opens (document, archive, image) is parsed in a child with no network, a memory and CPU limit (`prlimit` or the platform equivalent) and a timeout | a hostile sample (huge, nested) is killed by the limit, the app stays up |
| Backup restored at once | A backup is restored right after it is created, into a scratch location, and compared | a test restores the fresh backup and checks the content |
| Migration fingerprint | Before a data migration, compute a logical fingerprint (counts, checksums by table or record kind); compute it again after and compare | a test migrates a fixture and fails when one row is lost |

A control not applicable to the stack is written "not applicable: <why>".
