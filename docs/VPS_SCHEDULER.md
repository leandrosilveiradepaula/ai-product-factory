# VPS Linux como agendador de wake da AI Product Factory

Padrão reutilizado de `crypto-intelligence-agent` OPS23: `systemd` timer + serviço
`oneshot` + script Python mínimo. **Somente disparo**: Python/CI da Factory
continua no GitHub Actions, e a fonte de verdade durável permanece no Supabase.

## Contrato

- O timer pode disparar a cada 15 minutos, sem SLA de conclusão e sem retries no
  mesmo serviço (`Restart=no`, `Persistent=false`).
- O script chama somente
  `POST /repos/leandrosilveiradepaula/ai-product-factory/actions/workflows/autonomous-runner.yml/dispatches`
  com `{"ref":"main","inputs":{"vps_wake":"true"}}`.
- O workflow existente mantém `schedule-probe`, autorização OIDC do
  Control Plane, CAS e limites de custos, integração, CI, Preview e gate humano.
- A entrada `vps_wake=true` permite o job `candidate-repin` e a recuperação
  determinística já versionada da jornada CRM #209, sem mudar
  `FACTORY_PRIMARY_MODEL_ENABLED` nem invocar o executor pago.
- Não criar Start, task, execução SQL financeira, PR/merge nem publicar release
  diretamente da VPS. A VPS não recebe segredos do Supabase ou da OpenAI.
- O GitHub Actions `schedule` permanece como **redundância** até comprovar
  a operação de `systemd` no servidor e recibos vinculados à jornada.

## Implantação (somente mediante autorização de alteração da VPS)

No servidor correto, com usuário administrador, instalar/revisar os arquivos
`deploy/systemd/ai-product-factory-vps-wake.service` e
`deploy/systemd/ai-product-factory-vps-wake.timer`.
Os caminhos fixados no serviço são:
`/opt/ai-product-factory` (checkout somente-leitura),
`/usr/bin/python3`, usuário `factory-wake` sem root,
`/etc/ai-product-factory/vps-wake.env` (somente leitura do usuário do serviço).

1. Criar usuário sem shell interativo e diretórios de modo privado,
   sem interferir no Crypto Intelligence Agent ou em outros serviços.
2. Configurar `FACTORY_VPS_GITHUB_TOKEN` em `vps-wake.env`, fora do
   repositório, sem passar tokens por argumentos, URLs, logs ou commits.
   O token deve ter **Actions: write somente neste repositório**.
   Preferir token de instalação GitHub App de curta validade quando
   houver mecanismo existente para renová-lo; caso contrário, token de
   granularidade mínima, com rotação. Não reutilizar `FACTORY_GITHUB_TOKEN`
   que concede escrita cross-repo no CRM.
3. Garantir checkout de `main` no commit correto e o script
   `scripts/dispatch_factory_vps_wake.py`. Não fazer auto-pull do
   checkout pelo timer; atualização de versão é operação controlada.
4. Instalar as duas unidades em `/etc/systemd/system`; verificar com
   `systemd-analyze verify` e
   `systemd-analyze calendar '*-*-* *:00/15:00 UTC'`.
5. `systemctl daemon-reload`; iniciar **apenas** o timer com
   `systemctl enable --now ai-product-factory-vps-wake.timer`.
   Conferir `systemctl list-timers`,
   `systemctl status ai-product-factory-vps-wake.timer` e
   `journalctl -u ai-product-factory-vps-wake.service`.
6. Verificar resposta local `accepted`, localizar no GitHub o
   `workflow_dispatch` da Factory no SHA `main`, conferir
   `candidate-repin` executado, o recibo OIDC, o estado no Supabase,
   o CI nativo CRM e a ausência de chamadas pagas.
7. Só após a prova operacional, tornar a VPS o agendador primário e
   avaliar remover o cron do GitHub em PR separado, mantendo backup
   de outro tipo. Até lá os disparos duplicados são contidos pela
   concorrência GitHub e pelos CAS do Control Plane.

### Diagnósticos fail-closed

`permission_denied`: token inválido/sem `Actions: write`.
`workflow_not_found`: workflow não habilitado ou caminho errado.
`workflow_input_rejected`: versão do workflow incompatível.
`transport_error`/`transient_error`: falha de rede/provedor; não presumir
sucesso nem repetir o POST no mesmo lançamento.
`accepted`: GitHub aceitou **enfileirar**, não prova que o workflow
concluiu ou que o CRM foi reparado. Inspecionar a execução, SHA, jobs e
estado durável do banco.

### Reversão

`systemctl disable --now ai-product-factory-vps-wake.timer`. Essa ação
desativa somente os próximos disparos da VPS; jobs já aceitos pelo
GitHub seguem sujeitos aos gates de execução e devem ser verificados.
Manter os cron nativos enquanto não houver evidência operacional da VPS.


## Primary VPS timer with independently verified signed receipts (owner decision 2026-11-30)

The owner approved the systemd VPS timer as primary. GitHub's native schedule
is retained and remains independently monitored; it is not forged or renamed.
A dispatch boolean, timestamp coincidence, ordinary HTTP 204 or owner identity
does not prove timer provenance. The dedicated root-protected service receives
a locally generated Ed25519 signing key using systemd LoadCredential. It signs
only a fresh timer activation with the actual API-returned workflow run ID
and exact main SHA plus the Git blob of the running launcher. A separate
dispatch of the existing read-only OIDC preflight retains the signed receipt.
It waits for the original run, not a rerun. The certifier independently checks
the pinned public key, signature, exact source and attestation run identities,
success of schedule-probe and alerts including recovery/probe/alert steps,
source blobs and a unique durable Supabase heartbeat with the exact source
run ID and SHA. No manual wake or historical unsigned dispatch substitutes.
The 19-item certificate still requires every other proof and a human release.

The administrator must enroll the dedicated key once using
scripts/install_vps_wake_attestation.sh /opt/ai-product-factory/worker <exact-main-sha>
after human merge and fetch of origin/main (without changing the worker checkout). The installer
does not print the private key or token. Set the GitHub repository Actions
variable FACTORY_VPS_WAKE_ATTESTATION_PUBLIC_KEY to the printed public DER
base64, at repository Settings / Secrets and variables / Actions / Variables.
No new token permissions, migration, new timer, or Supabase credential on
the VPS. Do not set the key to a test key; trust the actual installed
root-owned service. If unavailable, the certificate fails closed.
The signer throttles the proof preflight to one successful/in-flight receipt
per SHA per hour while preserving the ordinary 15-minute work wake.
A native schedule can still provide the original independent proof.
Restore the original reviewed launcher and remove only the attestation
drop-in to roll back; retain historical receipts and cron. A compromised
signer key must be revoked by removing the public variable and rotating
the VPS credential; never silently trust a new key.


## Live manager clock source (01/12/2026 UTC)

On main 61546cbd five launches at 01:15-02:15 UTC logged timer_identity_stale
while their ordinary wake succeeded. The certifier reported empty VPS receipt
inventory. PID 1's read-only D-Bus properties at 02:15 UTC reported
LastTriggerUSec=1796091316607807, LastTriggerUSecMonotonic=3308339952246,
ExecMainStartTimestamp=1796091316620736 and
ExecMainStartTimestampMonotonic=3308339965175. These clocks agree. The actual
historical environment timestamp was not retained; do not infer a specific
upstream defect. systemd.exec documents the trigger environment as best-effort.

Read fixed typed systemd manager properties through the local bus.
Require the running timer, exact target service, live oneshot, invocation ID,
PID, consistent realtime/monotonic trigger and process timestamps, and stable
second timer snapshot. Keep the original 120-second window and independent
GitHub/Supabase/cryptographic verification. A manual launch, stale/unreadable
manager, or mismatched PID allows only unsigned wake. The ephemeral hosted CI
harness tests two real timer starts with stale environment plus a manual
start. No production proof, new privilege, migration, paid model, or task.

After human merge and exact CI success run the existing reviewed
install_vps_wake_attestation.sh with the new main SHA. It atomically replaces
the external root-owned launcher while preserving the existing Ed25519 key.
Ordinary worker rollout does not replace this external launcher. Do not change
the public GitHub variable. Verify installed blob, genuine signed run,
preflight, Supabase audit event and independent final 19/19 persistence.
