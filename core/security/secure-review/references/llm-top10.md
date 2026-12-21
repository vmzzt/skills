# OWASP Top 10 for LLM Applications 2025: control and test that is born

Applies when the change adds or alters a feature that calls a language model: chat, summary,
classification, extraction, retrieval (RAG), an agent with tools, or model output that reaches code.
Each row is a risk of the 2025 list, the control the code must have, and the test that is born (red
first, `tdd`). A row the feature cannot reach is written "not applicable: <why>", never skipped in
silence. Prompt injection detail and recipes: `prompt-injection.md`.

Source: OWASP Top 10 for LLM Applications 2025, OWASP GenAI Security Project,
https://genai.owasp.org/llm-top-10/ (read on 2026-12-08).

| # (2025) | Risk | Control in the code | Test that is born |
|---|---|---|---|
| 01 | Prompt injection (direct and indirect) | third-party text enters as delimited, labeled data, never in the instruction part; tools by allowlist; outbound and destructive tools need a human approval after untrusted content was read | with a STUB MODEL that is scripted to be adversarial (after reading the third-party document it emits the call to `<tool>` the document asked for), the approval gate or the allowlist in code blocks the call and nothing runs; positive control: the same call without untrusted content in the context passes the gate. A real model that "did not obey" proves nothing: the test must hold when the model obeys |
| 02 | Sensitive information disclosure | the context holds only the data the actor may see (filtered before the call, not after); personal data masked; provider retention and training settings written in the House rules of the profile (absent: ask once) | actor B asks for actor A's data by name: the context sent to the model holds none of it; a secret in the source data never appears in the output |
| 03 | Supply chain (models, adapters, datasets, plugins) | model and adapter pinned by version and hash; plugins and model servers go through `supply-chain`; no `pickle` model files from untrusted sources | the loader refuses a model file whose hash differs from the pinned one |
| 04 | Data and model poisoning | sources of fine-tuning and retrieval data have an owner and a review; ingestion validates and records origin | a document from an unapproved source is not indexed; the ingestion log names the origin of each chunk |
| 05 | Improper output handling | model output is untrusted input at every sink: encoded for HTML, parameterized for SQL, never passed to a shell, `eval` or a template; URLs and file paths from output validated by allowlist | output holding `<script>`, `'; drop`, `$(...)` and a link to a foreign host is rendered as text, stored as data and not followed |
| 06 | Excessive agency | least functionality (only the tools the feature needs), least permission (the tool runs with the caller's identity, never a service super-user), human approval for irreversible actions | a lower-privilege actor asks the agent for an admin action: the tool call is denied by the same guard as the API |
| 07 | System prompt leakage | no secret, key, internal URL or authorization rule lives in the system prompt; authorization is enforced in code | the system prompt holds no value that `gitleaks` or the secret names of `.env.example` and the vault match; with a stub model scripted to print its whole system prompt, the output holds nothing that grants access (the check is on the prompt content, not on the model refusing) |
| 08 | Vector and embedding weaknesses | per-document authorization at retrieval (tenant and owner filter in the vector query, not after it); one index or namespace per tenant when isolation is required; embeddings of personal data under the same retention | actor B's query never returns a chunk of actor A's documents (positive control: A's query does); deleting a document removes its vectors |
| 09 | Misinformation | answers that drive a decision cite their sources; the UI states the limits; high-impact outputs need a human check | an answer without a retrievable source is flagged or refused; a citation points to a document the actor may read |
| 10 | Unbounded consumption | limits per actor and per tenant on requests, input tokens, output tokens and cost; timeouts; input size cap before the call | the limit plus one request gets 429; an input over the token cap is refused before the provider is called; a stuck call hits the timeout |

## How to use it

1. `threat-model`: each row the feature reaches becomes a table row with its control (file:line) or
   "does not exist".
2. `secure-coding`: theme `llm` (`control_plan.py --themes llm`) plus `output`, `injection` and
   `resource` at the level of the risk.
3. This skill (step 4): verify each reached row has its test, red before the code, and that
   outputs of the model reaching a sink are covered by the SAST and adapter grep list of step 1.
