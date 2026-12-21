# Install in a throwaway box

Read at `supply-chain` Step 4. The box is a guard for trying a package, never the verdict.

## What the container gets

| Control | Setting | Why |
|---|---|---|
| Network | `--network none` | an install-time download or exfiltration fails |
| User | a common uid, never the host uid; `--security-opt no-new-privileges`, `--cap-drop ALL` | the package cannot escalate |
| Resources | `--pids-limit 256 --memory 1g --cpus 1`, host `timeout` | a fork bomb, a disk bomb or a miner stops |
| Mounts | the downloaded artifact read-only; nothing from HOME, no docker socket, no SSH agent | nothing to steal |
| Environment | a clean environment (PATH, HOME, LANG); no token, no cloud credential | nothing to steal |
| Lifetime | `--rm`; a fresh container per run | nothing persists |

Any outbound attempt in the install log, a write outside the install folder, or a process still
running at the timeout rejects the package until a person reads the code.

## The command (npm; run on Docker with the image below)

```bash
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
  --pids-limit 256 --memory 1g --cpus 1 --user 10001:10001 -e HOME=/tmp \
  -v "$dep":/dep:ro -w /tmp node:22-bookworm-slim@sha256:<digest> \
  timeout 120 sh -c 'mkdir box && cd box && npm init -y >/dev/null &&
    npm install --offline --foreground-scripts --no-audit --no-fund /dep/*.tgz'
```

- `$dep` is the new folder of `signals.md` ("Fetch without running"), never one an earlier check used: a tarball
  left there is installed too. It holds the tarball of the package AND of every package its lockfile diff adds (Step 2), one
  `npm pack` each, except the ones whose `os` or `cpu` is not the one of the image. `ENOTCACHED` (one is
  missing) or `EBADPLATFORM` (one is for another system) means no script ran. Without `--offline`, npm
  waits on the registry until the timeout.
- Two versions of one name: npm installs only one, in silence. Give the other its own run.
- The box covers only the packages whose script lines (`> <name>@<version> postinstall`) are in the log. A
  package with an install script and no such line is not covered, neither quiet nor rejected.
- The code reads `CI` (`ENV_PROBE`): run it again with `-e CI=true`.
- Another ecosystem: same flags, the image of the language and its offline install (`pip install
  --no-index --find-links /dep <name>`).

## Limits (say them in the report)

- A quiet box never clears a Step 3 signal by itself. A package can detect the container or a tracer
  and stay quiet; it can wait longer than the run, or act only when `CI` is set. A person reading the
  code clears it.
- With `--network none` nothing leaves, whatever a trace misses.
- No network removes the package's own dependencies; each of them needs its own run when it is new.
- An sdist needs a build backend offline: the default Python image ships `setuptools`; other backends
  need a custom image built once with network and pinned by digest.
- The container shares the host kernel. A kernel exploit is out of scope: run the sandbox on a
  machine without production access.

## Pinned images and tools in a container

```bash
docker pull node:22-bookworm-slim && docker inspect --format '{{index .RepoDigests 0}}' node:22-bookworm-slim
docker run --rm -v "$PWD:/src:ro" ghcr.io/google/osv-scanner:v2.7.1 scan source -r /src --format json > osv.json
docker run --rm --network none -v "$PWD:/src:ro" -v "$PWD:/out" docker.io/anchore/syft:v1.57.2 scan dir:/src -o cyclonedx-json=/out/sbom.cdx.json
```

Write the digest into the profile and pass it to `sbom.sh` as `--image <name>@sha256:<digest>` in CI. The versions above
were current when this skill was written (see `sources.md`); bump them through `dependency-upgrade`.
