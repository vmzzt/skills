# Security checklist: Rust (axum, actix-web, tokio)

How the themes of `secure-coding` look in this stack, the unsafe APIs to grep for in a diff, and the
test shape. A hit from the grep list in a diff needs a fix, or a justification comment plus a test.

## Memory safety first

- `#![forbid(unsafe_code)]` at the crate root of every crate that does not need `unsafe`.
- Every `unsafe` block has a `// SAFETY:` comment with the invariant, and a test (Miri where it
  runs: `cargo +nightly miri test`). FFI boundaries validate lengths and null pointers.
- Integer arithmetic on sizes, money and indexes: `checked_*` or `saturating_*`; release builds wrap
  silently on overflow unless `overflow-checks = true` in the release profile.
- `unwrap()`, `expect()` and indexing on data from input are a denial of service: return an error.

## Idioms per theme

| Theme | Do | Grep for (unsafe) |
|---|---|---|
| Input | `serde` structs with `#[serde(deny_unknown_fields)]`; `validator` derive or newtypes that validate in `TryFrom`; body limits | `serde_json::Value` as a request type, `from_str` without bounds |
| Output | templates with auto-escape (`askama`, `maud`); sanitize rich text with `ammonia` | `PreEscaped(`, `\|safe`, `Html(format!(` with input |
| Injection | `sqlx::query!` and `query_as!` (checked at compile time) or `.bind()`; `Command::new(bin).args([...])` | `format!(` inside `query(`, `Command::new("sh").arg("-c")` |
| Authentication | `argon2` crate (argon2id) with `password-hash`; `subtle::ConstantTimeEq`; `tower_governor` for limits | hashing passwords with `sha2`, `==` on tokens |
| Authorization | an extractor that yields the authenticated actor; repository functions that take `&Actor` and filter by owner and tenant; a router layer that denies by default | handlers that load by id without the actor; tenant from a header |
| Session and tokens | `jsonwebtoken::Validation::new(Algorithm::ES256)` with `set_audience` and `set_issuer` | `insecure_disable_signature_validation`, `validate_exp = false`, `Validation::default()` with an untrusted algorithm |
| Crypto | RustCrypto `aes-gcm` or `chacha20poly1305`, `ring`; keys and nonces from `rand::rngs::OsRng` | the `md5` crate, `sha1` for secrets, a fixed nonce, home-made constructions |
| Secrets | `secrecy::SecretString` (no `Debug` leak); config that fails without the value | `unwrap_or("` on secrets, `{:?}` of a config struct in logs |
| Errors and logs | an error type that implements `IntoResponse` with a generic body and a correlation id; `tracing` with explicit fields | `format!("{:?}", err)` sent to the client, `panic!` on input paths |
| Upload | `DefaultBodyLimit` or `RequestBodyLimitLayer`; magic bytes with `infer`; generated names | `PathBuf::from(user_name)`, `zip` extraction without path and size checks |
| SSRF | `reqwest` with `redirect::Policy::none()`, a custom DNS resolver that refuses loopback, private, link-local and unique local ranges, timeout | `reqwest::get(url)` with input outside the helper |
| Deserialization | typed `serde` structs; `quick-xml` (no external entities) | `serde_json::from_value` into a type chosen by input, `bincode` from untrusted input without size limits |

## Test shape (tower `oneshot` with the real router and layers)

Minimal shape; every element a check needs: `api-security-testing/references/elements.md`.

```rust
#[tokio::test]
async fn bob_cannot_read_alice_invoice() {
    let app = test_app().await; // real router, real auth layer, test signing key
    let ok = app.clone().oneshot(get(&format!("/invoices/{}", ALICE_INV), &alice_token())).await.unwrap();
    assert_eq!(ok.status(), StatusCode::OK);
    let res = app.oneshot(get(&format!("/invoices/{}", ALICE_INV), &bob_token())).await.unwrap();
    assert_eq!(res.status(), StatusCode::NOT_FOUND);
}
```

## Supply chain

- `cargo deny check advisories bans licenses sources` in the gate (`deny.example.toml` in this
  adapter); `cargo audit`; `cargo build --locked`.
- `build.rs` and procedural macros run at compile time on the developer machine and in CI: a new one
  goes through `supply-chain` like an install script.
- `cargo vet` or `cargo crev` when the profile asks for audited crates.

## Local desktop app

The controls and the tests that must exist are in `secure-coding/references/desktop-local.md`; here is
how Rust does each one.

| Control | Rust |
|---|---|
| Key hand-off | `std::process::Command` with `stdin(Stdio::piped())` and write the key to the pipe; never `.arg(key)` or `.env("KEY", key)`. Hold it as `secrecy::SecretBox` |
| Dumps | `zeroize` on the buffer; `libc::prctl(PR_SET_DUMPABLE, 0)` at start; no `{:?}` of a struct that holds a secret |
| No new privileges | `libc::prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0)` before spawning any child; read `NoNewPrivs` in `/proc/self/status` in the test |
| Parsing an external file | a child process started with `pre_exec` that calls `setrlimit` (CPU, address space) and drops the network (a new network namespace, or seccomp); the parent waits with a timeout and kills it |
| Backup | write to a temp file, `fsync`, rename; then restore into a scratch dir and compare hashes in the same run |
| Migration fingerprint | count and hash rows per table (`blake3`) before and after, inside the same transaction scope, and fail on a difference |

## Tools

`cargo clippy -- -D warnings`; `cargo geiger` to count `unsafe` in the tree; `semgrep --metrics=off`
with a pinned local copy of the rust ruleset; `osv-scanner scan source -r .`.
