# Security checklist: TypeScript (NestJS, Express, Next.js)

How the themes of `secure-coding` look in this stack, the unsafe APIs to grep for in a diff, and the
test shape. A hit from the grep list in a diff needs a fix, or a justification comment plus a test.

## Idioms per theme

| Theme | Do | Grep for (unsafe) |
|---|---|---|
| Input | global `ValidationPipe({ whitelist: true, forbidNonWhitelisted: true, transform: true })`; one DTO per operation with `class-validator`; `zod` schemas outside Nest; `@MaxLength`, `@IsInt`, `@Min` on every field | `@Body() body: any`, `body as`, a DTO reused for create and admin update |
| Output | let React or the template escape; DOMPurify for rich text | `dangerouslySetInnerHTML`, `innerHTML =`, `v-html`, `bypassSecurityTrust`, `document.write` |
| Injection | Prisma or TypeORM parameters; `execFile` with an argument array | `$queryRawUnsafe`, `$executeRawUnsafe`, `.query(\`` with `${`, `.raw(`, `child_process.exec(`, `eval(`, `new Function(`, `vm.runIn`, `$where`, `new RegExp(` on input |
| Authentication | `@nestjs/passport` or the provider SDK; `argon2` (argon2id) for passwords; `@nestjs/throttler` on login and reset | `createHash(` for passwords, `bcrypt` cost below 10, login without a throttle |
| Authorization | global guard through `APP_GUARD` (deny by default) plus an explicit `@Public()`; role guard per handler; repository methods that take the actor: `findOne({ where: { id, tenantId: actor.tenantId } })` | `findOne({ where: { id } })` or `findById(id)` in a handler without the owner; `req.body.tenantId`, `headers['x-tenant-id']` as the source of truth; `Object.assign(entity, dto)` |
| Session and tokens | `jose` `jwtVerify(token, key, { algorithms: ['ES256'], audience, issuer })` or `@nestjs/jwt` with `algorithms` set; cookies `secure`, `httpOnly`, `sameSite` | `jwt.decode(` used for auth, `ignoreExpiration: true`, `verify` without `algorithms`, tokens in `localStorage` |
| Crypto | `node:crypto` `createCipheriv('aes-256-gcm', ...)` with a random 12-byte IV; `randomBytes`, `randomUUID`; `timingSafeEqual` | `Math.random` for ids or tokens, `createHash('md5')`, `createHash('sha1')` for secrets, `createCipher(` (deprecated, no IV), `-ecb` |
| Secrets | `@nestjs/config` with a validation schema (Joi or zod) so startup fails without the value | `process.env.X \|\| '`, `?? 'dev`, secrets in `next.config` public env, `NEXT_PUBLIC_` holding a secret |
| Errors and logs | one global exception filter mapping to a generic body with a correlation id; `pino` with `redact` paths; `helmet()` | `console.log(req`, `res.json(err)`, `stack` in a response, logging `headers.authorization` |
| Upload | `multer` `limits: { fileSize, files }`; magic bytes with `file-type`; generated name; object storage with private ACL | `file.originalname` in a path, `express.static` over the upload folder |
| SSRF | one outbound helper: parse, allow http and https, `dns.promises.lookup(host, { all: true })`, refuse private and loopback ranges (`ipaddr.js`), connect to the checked address, `redirect: 'manual'`, timeout | `fetch(`, `axios.get(`, `got(` with a URL from input outside that helper |
| Deserialization | `JSON.parse` plus a schema; `js-yaml` v4 `load` (safe schema); XML parser with entities off | `node-serialize`, `serialize-javascript` on input, `_.merge`, `_.defaultsDeep`, `Object.assign` deep with user JSON, `noent: true` |
| CORS and headers | `app.enableCors({ origin: [exact list], credentials: true })`; `helmet` CSP | `origin: true`, `origin: '*'` with credentials, `origin` callback that returns true for all |

## Test shapes (Jest or Vitest with supertest)

Minimal shape; every element a check needs: `api-security-testing/references/elements.md`.

```ts
// BOLA with positive control, through the real router and guards (no guard mocks)
it('denies bob on the invoice of alice', async () => {
  await request(app.getHttpServer()).get(`/invoices/${aliceInvoice.id}`).set(auth(alice)).expect(200);
  const res = await request(app.getHttpServer()).get(`/invoices/${aliceInvoice.id}`).set(auth(bob));
  expect(res.status).toBe(404);
  expect(JSON.stringify(res.body)).not.toContain(aliceInvoice.customerEmail);
});

// mass assignment: privileged field does not stick
it('ignores role on profile update', async () => {
  await request(app.getHttpServer()).patch('/me').set(auth(alice)).send({ name: 'A', role: 'admin' });
  const me = await request(app.getHttpServer()).get('/me').set(auth(alice));
  expect(me.body.role).toBe('user');
});
```

The `auth()` helper signs a token with the test key; the guard, the pipe and the filter stay real.
`Test.createTestingModule` with `overrideGuard` is allowed only for tests that are not about access.

## Supply chain

- `.npmrc` with `ignore-scripts=true`; allowlist the packages that need scripts and rebuild them
  explicitly (`npm rebuild <name>`).
- `npm ci` (or `pnpm install --frozen-lockfile`) everywhere; `npm audit signatures` in CI.
- Scoped private packages resolve only from the private registry (`@scope:registry=` in `.npmrc`).
- New package: slow lane, `supply-chain` (`references/tools.md`: OSV-Scanner, license list, Scorecard).

## Tools

`semgrep --metrics=off --config <pinned local copy of the typescript and nodejs rulesets>`;
`eslint-plugin-security` as a hint, not a gate; `osv-scanner scan source -r .`.
