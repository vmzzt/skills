# Dockerfile: hardened example and rules

```dockerfile
# syntax=docker/dockerfile:1
FROM node:24-trixie-slim@sha256:<digest> AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/tmp/npm-cache npm ci --cache /tmp/npm-cache
COPY . .
RUN npm run build && npm prune --omit=dev

FROM gcr.io/distroless/nodejs24-debian13:nonroot@sha256:<digest>
WORKDIR /app
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/dist ./dist
USER 65532
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s CMD ["/nodejs/bin/node", "dist/health.js"]
CMD ["dist/main.js"]
```

Both stages use the same Debian release: a native module built on a newer glibc does not load on an older
one. Read the current image list of the base before copying this tag: a retired tag still pulls, without fixes.

Build-time secret (a private registry token), never in an `ARG`:

```dockerfile
RUN --mount=type=secret,id=npmrc,target=/run/secrets/npmrc NPM_CONFIG_USERCONFIG=/run/secrets/npmrc npm ci
```

```bash
docker build --secret id=npmrc,src="$NPMRC_FILE" -t app:dev .   # a path outside the build context
```

`.dockerignore` minimum:

```
.git
.env*
*.pem
*.key
node_modules
coverage
```

## How each rule is checked

| Rule | Checked by | Also |
|---|---|---|
| Base pinned by digest | hadolint (missing or `latest` tag); the digest by hand | update bot proposes digest bumps |
| Multi-stage | by hand | image size compared before and after |
| Non-root | Trivy config, Checkov | `docker run --rm <image> id -u` prints a non-zero uid |
| No secret in the image | Trivy config (secret-like `ENV` and `ARG` names), gitleaks | `docker history --no-trunc <image>` and `trivy image --scanners secret` show nothing; secrets enter with `RUN --mount=type=secret` |
| Remote download verified | `ADD`: Checkov; `curl \| sh`: by hand, heredoc bodies too | checksum step in the build log |
| Healthcheck | Checkov; Trivy config (LOW, below the gate) | probes on Kubernetes |

## Pin a digest

```bash
docker buildx imagetools inspect node:24-trixie-slim --format '{{json .Manifest.Digest}}'
```

Write `node:24-trixie-slim@sha256:<that digest>`. Rebuild on every digest bump; never let the tag float.

## Dockerfile

Details and a full example: `references/dockerfile.md`.

1. **Minimal base, pinned by digest**: distroless, a `-slim` or a static `scratch` image;
   `FROM image:tag@sha256:<digest>`. The tag documents, the digest decides. An update bot raises
   digest bumps as reviewed changes.
2. **Multi-stage**: compile, install dev dependencies and run tests in a build stage; the final
   stage receives only the artifact and the runtime dependencies. No compiler, package manager cache
   or shell when the runtime does not need them.
3. **Non-root**: a numeric `USER` (for example `65532`) in the final stage; files owned by root and
   read-only to that user; the app listens on a port above 1024.
4. **No secret in the image**: no `ENV` or `ARG` with a secret value (build args stay in the image
   history), no `COPY` of `.env`, keys or credential files. Build-time secrets through
   `RUN --mount=type=secret`; runtime secrets from the orchestrator. `.dockerignore` excludes `.git`,
   `.env*`, keys and local configs.
5. **Reproducible inputs**: lockfile install (`npm ci`, `pip install --require-hashes`, `cargo build
   --locked`); a downloaded tool has a version and a checksum (`ADD --checksum=` or a `sha256sum -c`
   step); never `curl | sh`.
6. **Healthcheck**: `HEALTHCHECK` for images run by a plain container runtime; on Kubernetes the
   probes of Step 5 do the job (the runtime ignores `HEALTHCHECK` there).
7. Labels for traceability: source repository, commit and build date (OCI annotations).
