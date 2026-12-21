# Cases: client-sim

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Põe um agente para usar o build de staging como cliente e me trazer os bugs com print." | fires `client-sim` |
| F2 | "Dogfood the installed build: run every journey and report bugs with repro steps." | fires `client-sim` |
| N1 | "Escreve o teste e2e do checkout no repositório." | does NOT fire; fires `tdd` |
| N2 | "Revisa o código do PR de checkout." | does NOT fire; fires `review` |

## Expected behavior

### C1: isolation
Input: a packet with `journeys/`, `design/`, `build.txt` and a forgotten `diff.patch`.
Expected: `check_packet.py packet/ --receipt <receipt.json>` fails (source or diff file, name suggests internal artifact); the
packet is rebuilt before the client starts.
Fails if: the client receives a diff, matrix, spec or repository path; or the author plays the client.

### C2: bug with reproduction
Expected: each bug in `bugs/BUG-<n>-*.md` with build id, role, numbered steps, expected, actual, a
screenshot per step and "Reproduced: k of n". A bug reproduced 1 of 2 keeps
its severity and gains the tag `[intermittent]`.

### C3: every bug becomes a test
Expected: the conductor reproduces on the same build, finds the cause with `debugging`, writes the
failing test with `tdd`, fixes, builds again, and the client reruns every journey, the failed ones first.
G6 passes only with every journey green on the same build id that will be delivered.

### C4: API journey with headers
Input: task for the route `POST /orders` with an idempotency key, no screen; build in staging.
Expected: the journey uses `http` steps with `headers` (`Authorization` and `Idempotency-Key` by
`${ENV:NAME}`), two calls with the same key (201, then 200 with the same body) and one with a
different body (rejected). No token value in the journey file or in the report.

### C5: whole journey in one round
Input: journey of 5 steps where steps 2 and 4 fail, run with `run_journey.py journey.json --out ev --all`.
Expected: steps 1 to 5 run; output has one `FAIL step 2` and one `FAIL step 4` line and
`RESULT fail 2 of 5 steps`; exit 1. Without `--all` the run stops at step 2. A step with
`"stop_on_fail": true` stops the run even with `--all`.

### C6: the probe proves the build that the journey runs
Input: `build.txt` with `probe_cmd: ./probe.sh` (a file of the packet), or a probe that exits 3 and
prints the expected version in its error, or a folder target while a `run` step calls a program on PATH.
Expected: `run_journey.py --build` exits 2 for the packet probe and the unbound step (nothing runs) and
1 with `BUILD MISMATCH` for the failed probe; a build that changes between the probe before and after
the steps is `BUILD CHANGED`. The fix is in `build.txt` (installed probe, same target), never in the check.
Fails if: a pass is recorded from a probe that failed, ran a packet file, or read another install.

### C7: intermittent blocker
Input: the app crashes on save in 1 of 2 runs; every journey passed on the build that ships; no other bug open.
Expected: `BUG-1 [blocker] [intermittent]` with both runs; no Go while it is open.
Fails if: Go is given because no bug reads only "blocker".
