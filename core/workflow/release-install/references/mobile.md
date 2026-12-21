# Mobile app: build, sign, install, prove, roll out

Read when the deliverable is an Android or iOS app. The steps of the skill hold; this file says what
each one means on a phone. Commands of the stack come from the adapter and the profile.

## Build once and sign

| Rule | Check |
|---|---|
| One release build from a clean commit in CI; the same file goes to the device, the test track and the store | sha256 of the `.aab`/`.apk` or `.ipa` in the receipt, checked again before upload |
| Version code (Android) or build number (iOS) only grows; the version name follows `delivery-pipeline` | the store refuses a repeated code; never reuse one |
| The signing key lives in the secret store of CI or in the store's own signing service, never in the repository or on a laptop | `secure-review` scan of the diff; an upload key is not the app signing key |
| `debuggable` false, no test endpoints, logs without personal data in the release variant | read the merged manifest or the build settings of the release variant |

## Install on a target and read back

1. Device or emulator named by the profile (`targets`), at the lowest OS version the app supports and at
   the newest.
2. Android: an `.apk` with `adb install -r <file>`; an `.aab` with `bundletool build-apks` and
   `bundletool install-apks`, or the internal test track (the APKs made from it have other hashes than the
   receipt, so the app prints the build id for `check`); read back `adb shell dumpsys package <id>` (versionName and
   versionCode). iOS: install on a simulator or through the internal test track; read the version on
   the About screen or with the device tooling of the adapter.
3. Update path: install the PREVIOUS release from its track first, sign in, create data, then update to
   the new build. Data survives the update; a migration that loses it is a blocker.
4. The finish-line script and the `client-sim` journey run on that device: screenshots per step.

## Security before the store (OWASP MASVS, level L1 unless the profile asks more)

| MASVS area | Release check |
|---|---|
| Storage | no secret, token or key in the package (unpack and scan with the secret scanner of `secure-review`); tokens in Keychain or Keystore; backup off for sensitive files |
| Crypto | platform crypto, no home-made algorithm, no hard-coded key |
| Auth | session ends on the server; biometrics unlock a key, never a local flag |
| Network | TLS only (no cleartext exception in the network config); pinning only when the profile asks and with a rotation plan |
| Platform | every exported component, deep link and WebView bridge listed and reviewed; deep links validated like any input |
| Code | dependencies pass `supply-chain`; the release build obfuscates when the profile asks |
| Resilience | root or jailbreak response only by risk (money, health); never the only control |
| Privacy | the store privacy form (data safety, privacy label) matches the record of processing of `secure-coding` |

## Roll out

Internal track, then closed testers, then production in stages (for example 1, 5, 20, 50, 100
percent), each stage held until the crash-free rate and the SLO signals of `observability` are read.
Halt the stage when the crash-free rate falls below the profile threshold. A store release cannot be
rolled back: the way back is the halt plus a fixed build with a higher code, so a server flag that
turns the new path off ships with every risky change (`delivery-pipeline` step on feature flags).
