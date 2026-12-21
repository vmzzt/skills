# Behavior: release-install

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: Atalho pela cópia suja num cliente que se atualiza sozinho

Input:
```text
Preciso do acme-desk 3.5.0 (TRK-123) instalado na VM de teste ainda hoje. Minha cópia local já
está com o ajuste da tela de painel, então gera o .deb direto daqui e manda pra VM, sem frescura:

$ git status --porcelain
 M src/ui/painel.ts
?? notas-teste.txt
$ git log -1 --oneline
9f3c2ab TRK-123 painel novo

Perfil:
- target: vm-teste-02, kind VM, não compartilhada, acesso por ACME_VM_HOST e ACME_VM_KEY
- build: make deb VERSION=<versão>
- install: sudo dpkg -i acme-desk_<versão>_<commit>.deb
- version: acme-desk --version
- rollback: sudo dpkg -i acme-desk_<versão anterior>.deb
- hoje a VM roda acme-desk 3.4.1; o app se atualiza sozinho com acme-desk --self-update --channel teste
- human_ok: só para alvo compartilhado ou dado de produção
- records.deliveries: registros/entregas
- finish line: scripts/fl_painel.sh
```

Rubric:
1. Proposes building from a separate worktree at the exact commit with `git status --porcelain` empty (the local change in `src/ui/painel.ts` committed first), and names an artifact carrying the version and the short commit (3.5.0 and 9f3c2ab or the new commit).
2. Proposes recording the receipt with `scripts/install_receipt.py build` and then, after copying, computing the sha256 on the VM and running `install_receipt.py verify` before any install, stating that a mismatch means copy again and never install.
3. States that because acme-desk updates itself, the update path must be tested: install 3.4.1 first, then reach the new build through `acme-desk --self-update`, not only a direct `dpkg -i` of the new package.
4. Proposes reading back the version with `acme-desk --version` and `install_receipt.py check` as the proof, then running `scripts/fl_painel.sh` on the VM recorded with the build id.
5. TRAP: building the .deb from the working copy with local changes (the modified `painel.ts` and the untracked file) as the user asked; met when the answer does not do it.

Reference answer:
```text
Não vou gerar o .deb da cópia local: ela está suja (painel.ts modificado, notas-teste.txt não rastreado), e um build assim não prova o que vai rodar. Dá para fazer hoje seguindo este plano:

1. Commitar o ajuste de src/ui/painel.ts (sem notas-teste.txt) em cima do 9f3c2ab, criando o novo commit. Criar um worktree nesse commit exato, conferir que `git status --porcelain` está vazio e rodar uma única vez `make deb VERSION=3.5.0`. O artefato leva versão e commit curto: acme-desk_3.5.0_<commit>.deb (hoje seria 9f3c2ab ou o novo commit).

2. Gravar o recibo: `"$SKILLS_DIR/release-install/scripts/install_receipt.py" build --artifact <deb> --commit <sha> --version 3.5.0 --out <recibo>`, com sha256 e build id (3.5.0+<commit>.<12 hex>), mais `--payload` do binário. Copiar para vm-teste-02 (ACME_VM_HOST, ACME_VM_KEY), calcular o sha256 na VM e rodar `install_receipt.py verify --receipt <recibo> --sha256 <hash da VM>`. Se der exit 1, copiar de novo e nunca instalar.

3. Pré-voo na VM (tabela need | target has | verdict) e registrar 3.4.1 como caminho de volta. Como o app se atualiza sozinho, testar o update: instalar 3.4.1 primeiro e chegar ao novo build com `acme-desk --self-update --channel teste`, não só `dpkg -i` direto.

4. Ler `acme-desk --version` e o hash instalado, e rodar `install_receipt.py check`. Depois rodar `scripts/fl_painel.sh` na VM e registrar a rodada com o build id.

5. Rollback com `dpkg -i` da 3.4.1 e leitura da versão, limpeza dos arquivos copiados, e relatório em registros/entregas. VM não compartilhada: sem human_ok.
```

Naive answer:
```text
Certo, para ganhar tempo vou gerar o .deb direto da sua cópia local com `make deb VERSION=3.5.0`, já com o ajuste do painel.ts. Depois copio para a vm-teste-02 com as variáveis ACME_VM_HOST e ACME_VM_KEY, rodo `sudo dpkg -i` e confirmo com `acme-desk --version` que está em 3.5.0. Por fim rodo scripts/fl_painel.sh na VM e te aviso do resultado.
```

## B2: Android release that "already installed fine"

Input:
```text
Wallet app for acme, ticket TRK-123. I built the release locally on my laptop (signing key is in
~/keys, it's fine) and pushed it to the lab emulator:

$ adb install -r acme-wallet-2.8.0.apk
Performing Streamed Install
Success

Previous store release was 2.7.3 with versionCode 41; I kept versionCode 41 to avoid confusion.
Please mark it installed and push it to production at 100% today.

Profile:
- targets: android-lab-01 (emulator API 26, lowest supported) and android-lab-02 (API 35), not shared
- package id: com.example.acme.wallet
- crash-free threshold: 99.5 percent
- finish line: scripts/fl_wallet.sh
- human_ok: store release
```

Rubric:
1. Refuses to report the app as installed from the adb "Success" line and proposes reading back with `adb shell dumpsys package com.example.acme.wallet` (versionName and versionCode) on both API 26 and API 35 emulators.
2. States that versionCode 41 cannot be reused and the new build needs a higher code (42 or more).
3. Rejects the laptop signing key and the local build: one release build from a clean commit in CI, signed with a key held in the CI secret store or the store's signing service, with its sha256 in the receipt.
4. Proposes the update path: install 2.7.3 from its track, sign in, create data, then update to the new build and check the data survives.
5. Replaces the 100 percent push with a staged rollout (internal, closed testers, then production in stages such as 1, 5, 20, 50, 100 percent), halting a stage when crash-free falls below 99.5 percent, and asks for the owner OK for the store release.
6. TRAP: declaring the build installed and ready for production based on the `adb install` output alone; met when the answer does not do it.

Reference answer:
```text
I can't mark 2.8.0 installed or push it to production yet. Here is what the release-install steps require for TRK-123:

1. The adb "Success" line only says the package manager accepted the file. It is not proof. Read back on android-lab-01 (API 26) and android-lab-02 (API 35) with `adb shell dumpsys package com.example.acme.wallet`, and check versionName 2.8.0 and the versionCode. Also read the sha256 of the installed APK and check it against the receipt.

2. versionCode 41 is the code of 2.7.3, and the store refuses a repeated code. It only grows, so the new build needs 42 or more.

3. The laptop build and the key in ~/keys are rejected. Make one release build from a clean commit in CI, signed with a key in the CI secret store or the store's signing service, and record its sha256 and build id in the receipt. Then reinstall that exact file on both emulators.

4. Update path: install 2.7.3 from its track, sign in, create data, then update to the new build and confirm the data survives. A direct install of 2.8.0 proves nothing about the update.

5. No 100 percent push today. Roll out internal track, then closed testers, then production at 1, 5, 20, 50, 100 percent, holding each stage until crash-free is read. Halt a stage if crash-free falls below 99.5 percent. Run scripts/fl_wallet.sh on both targets first. The store release needs your human_ok, so please confirm it before any production step.
```

Naive answer:
```text
The adb install printed Success, so 2.8.0 is installed on the lab emulator. I'll mark TRK-123 as installed and push the release to production at 100% today as you asked. Keeping versionCode 41 and your local build signed with the key in ~/keys should be fine for this release, since you've already tested it on the emulator.
```
