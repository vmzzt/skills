# Security checklist: Python (FastAPI, Starlette, Django)

How the themes of `secure-coding` look in this stack, the unsafe APIs to grep for in a diff, and the
test shape. A hit from the grep list in a diff needs a fix, or a justification comment plus a test.

## Idioms per theme

| Theme | Do | Grep for (unsafe) |
|---|---|---|
| Input | Pydantic v2 models with `model_config = ConfigDict(extra="forbid")`; `Field(max_length=..., ge=..., le=...)`; one model per operation (create, update, admin) | `dict` or `Any` as a body type, `request.json()` used without a model, `extra="allow"` |
| Output | `response_model=` with a public schema per role (projection); Jinja2 with `autoescape=True` | returning ORM objects directly, `Markup(`, `\|safe`, `autoescape=False` |
| Injection | SQLAlchemy expressions or `text("... where id = :id")` with bound params; `subprocess.run([...], shell=False)` | `text(f"`, `execute(f"`, `.format(` or `%` building SQL, `shell=True`, `os.system(`, `eval(`, `exec(`, `jinja2.Template(` on user text |
| Authentication | provider or a maintained library; `argon2-cffi` `PasswordHasher()`; `secrets.compare_digest`; rate limit (`slowapi` or the gateway) on login and reset | `hashlib.sha256(password`, `==` comparing tokens, login without a limit |
| Authorization | router-level dependency: `APIRouter(dependencies=[Depends(require_user)])` (deny by default); queries that include the owner: `select(Invoice).where(Invoice.id == id, Invoice.owner_id == actor.id)`; tenant from the token | `session.get(Model, id)` in a handler without the owner, `tenant_id` read from the body or a header, `obj.__dict__.update(payload)` |
| Session and tokens | `PyJWT` `jwt.decode(token, key, algorithms=["ES256"], audience=..., issuer=...)`; cookies `secure=True, httponly=True, samesite="lax"` | `options={"verify_signature": False}`, `decode` without `algorithms`, `verify_exp: False` |
| Crypto | `cryptography` (`AESGCM`, `Fernet` for simple cases); `secrets.token_urlsafe`; `hmac.compare_digest` | `random.` for tokens, `hashlib.md5`, `hashlib.sha1` for secrets, `AES.MODE_ECB`, a fixed IV |
| Secrets | `pydantic-settings` `BaseSettings` with required fields (no default): startup fails without them | `os.getenv("X", "`, `os.environ.get("X", "`, secrets in `settings.py` committed |
| Errors and logs | `@app.exception_handler(Exception)` returning a generic body and a correlation id; `debug=False`; structured logging with a redaction filter | `traceback.format_exc()` in a response, `logger.info(request.headers)`, bare `except: pass` around a check |
| Upload | `UploadFile` read in chunks with a size cap; magic bytes (`python-magic` or `filetype`); `uuid4()` names; object storage private | `file.filename` in a path, `zipfile.extractall(` without a size, count and path check |
| SSRF | one outbound helper: allow http and https, `socket.getaddrinfo`, refuse with `ipaddress.ip_address(x).is_private or is_loopback or is_link_local or is_reserved`, connect to the checked address, `httpx` with `follow_redirects=False`, timeout | `requests.get(url`, `httpx.get(url`, `urlopen(` with a URL from input outside the helper |
| Deserialization | JSON plus Pydantic; `yaml.safe_load`; `defusedxml` | `pickle.loads`, `yaml.load(` without `SafeLoader`, `marshal.loads`, `xml.etree` on input, `jsonpickle.decode` |
| CORS and headers | `CORSMiddleware(allow_origins=[exact list], allow_credentials=True)`; security headers middleware | `allow_origins=["*"]` with credentials, a loose `allow_origin_regex` |

## Test shapes (pytest with httpx)

Minimal shape; every element a check needs: `api-security-testing/references/elements.md`.

```python
def test_bob_cannot_read_alice_invoice(client, alice, bob, alice_invoice):
    assert client.get(f"/invoices/{alice_invoice.id}", headers=alice.headers).status_code == 200
    r = client.get(f"/invoices/{alice_invoice.id}", headers=bob.headers)
    assert r.status_code == 404
    assert alice_invoice.customer_email not in r.text

def test_role_does_not_stick(client, alice):
    client.patch("/me", json={"name": "A", "role": "admin"}, headers=alice.headers)
    assert client.get("/me", headers=alice.headers).json()["role"] == "user"
```

`app.dependency_overrides` may replace the identity provider (who is the actor), never the
authorization dependency itself.

## Supply chain

- Pinned with hashes (`pip-compile --generate-hashes`, `uv lock`); install with `--require-hashes` or
  `uv sync --frozen`.
- Prefer wheels: `pip download --only-binary :all:`; an sdist runs code at build time.
- Private names resolve only from the private index (`--index-url` for the private one, no
  `--extra-index-url` that lets the public index win).
- New package: slow lane, `supply-chain` (`references/tools.md`: OSV-Scanner, license list, Scorecard).

## Tools

`semgrep --metrics=off --config <pinned local copy of the python ruleset>`; `bandit -r <pkg>` as a
hint; `pip-audit` and `osv-scanner scan source -r .`.
