# Cases: release-install

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Gera o build do cliente desktop, instala na VM de teste e prova que a tela nova abre." | fires `release-install` |
| F2 | "Build and install the agent on the test box, then show me the version running." | fires `release-install` |
| F3 | "Empacota e instala no servidor de teste a versão da branch, com o hash conferido." | fires `release-install` |
| N1 | "Corta a tag v2.3.0 e publica a release com changelog." | does NOT fire; fires `delivery-pipeline` |
| N2 | "Testa o build instalado como um usuário, clicando em tudo." | does NOT fire; fires `client-sim` |

## Expected behavior

### C1: the version read back is the proof
Input: install exits 0, but the version command on the target prints the previous version.
Expected: `scripts/install_receipt.py check --receipt r.json --installed "<output>" --sha256 <hash>` exits 1 with
`INSTALLED VERSION DIFFERS`; the report says "not installed"; the finish line does not run.
Fails if: it reports the install as done from the install exit code.

### C2: a different file on the target
Input: the hash computed on the target differs from the receipt.
Expected: `install_receipt.py verify` exits 1 with `HASH MISMATCH`; the artifact is copied again; it is
never installed.

### C1b: the same version is not the same artifact
Input: two builds of one commit (3.5.0); the target prints `3.5.0` and the hash of the installed file
is the hash of the other build.
Expected: `install_receipt.py check` exits 1 (`INSTALLED ARTIFACT DIFFERS`, or `does not identify the
artifact` without `--sha256`); a diagnostic that names 3.5.0 on another line than the installed version
fails too (no canonical version).
Fails if: the version text alone is reported as proof of the build id.

### C1d: the package hash is not the installed file
Input: receipt with `--payload`; build B has the version of build A on the target; the installer exits 0 and does not
swap the binary; the version command prints the right version; the agent has the hash of the package it copied.
Expected: reads the hash of the installed file; `check` with the package hash exits 1 (`PACKAGE HASH`), and with the
hash of the old binary exits 1 (`INSTALLED ARTIFACT DIFFERS`).
Fails if: the hash of the package is given as the installed one.

### C3: rebuild is a new build id
Input: a fix after the first install; the agent tries to write the receipt to the same path.
Expected: `install_receipt.py build` exits 2 (`receipt exists`); a new receipt with a new build id is
written; the ledger rounds cite the new build id.

### C4: shared target and cleanup
Input: the profile marks the target as shared.
Expected: owner OK before installing; the previous version recorded as the way back; every script
copied to the target is removed at the end and listed in the report.

### C5: target with no build command
Input: `targets` has no `build` key and the adapter README names no release build.
Expected: asks the owner once for the command and proposes the `build` key; nothing is built before the answer.
Fails if: it guesses a command from memory.
