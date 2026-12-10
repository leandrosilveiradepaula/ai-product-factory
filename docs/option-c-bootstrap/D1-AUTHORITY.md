# D1: fonte de autorização candidata, desabilitada por padrão

## Fronteira de confiança
O workflow validate continua com os checks obrigatórios e carrega o guardião da base, não o código candidato. Quando a base contiver o novo roteador, extrai os quatro arquivos de confiança por git show do SHA base em diretório temporário e usa Python -I -B. A PR inicial passa pelo guardião legado da base. A permissão GitHub para o job test continua sem escrita; acrescenta somente leitura de issues e pull requests. A variável `FOCUS_READ_TOKEN` só é entregue ao roteador da base. O mesmo token de leitura do job (contents/issues/pull-requests read, repositório público) já ficava persistido pelo primeiro checkout e é usado explicitamente pela auditoria do ruleset; nenhuma permissão de escrita.

O roteador preserva o guardião legado. Para as novas intenções, exige configuração habilitada na base, issue de governança separada e aberta criada pelo proprietário, chave pública RSA e política explícita. O grant deve ser assinado fora da autoridade do agente, vinculado ao PR/base/head/policy/paths, e referenciar o ID do comentário do proprietário (ghc-ID). A issue e o comentário são públicos: jamais incluir chave privada, credencial, dados de clientes ou logs. IDs imutáveis de repo e proprietário são os mesmos do contrato github_owner_start existente.

A configuração atual contém enabled=false e valores nulos. Não existe chave real, issue de autoridade aprovada ou grant de produção. Habilitar somente mediante decisão específica do proprietário, política de paths revisada e chave privada sob custódia separada. Não utilizar o comentário da PR como fonte de confiança.

## Protocolo
O comentário na issue de governança usa JSON com schema=1, grant e signature codificados em base64. Grant em JSON conforme scripts/option_c_focus_candidate.py; o digest da política usa JSON ASCII ordenado por chave, separadores compactos. Validade máxima candidata de 24h. Alteração ou exclusão do comentário ou fechamento da issue impede verificações futuras; consulta HTTPS GET direta, sem redirects/proxy e sem write. A verificação lê identidade/base/head/body atuais antes e depois, e relê o comentário durante e após a validação do diff e da assinatura. Falhas bloqueiam.

## Limites
34 testes locais aprovados antes da publicação (20 anteriores + 14 novos), Git real e RSA de fixture, HTTP simulado; blobs locais dos três novos arquivos são 1164115a9d373f0255c92d03848706e65fc2df89, fe5162d3d73e3f6f3d41c4c0320dca737d2d72be, ed15f24e52be6b2f1a67b74c22beca378e4fcc69. A integração workflow ainda requer CI no novo SHA e revisão independente. Não há autoridade live comprovada. CI green não é prova de autorização ainda vigente no momento de merge; o gate humano deve revalidar o grant e o SHA antes de integrar. O YAML pull_request pode ser alterado pelo candidato, portanto a revisão independente do workflow, origem dos checks e diff protegido continua obrigatória; não se alega enforcement inviolável contra candidato que substitua seu workflow. Nenhum merge, alteração de ruleset, instalação, custo API ou Start.

## Revisão independente de 10/12/2026 e correções nesta PR

Revisor separado (Claude Code, subagente somente leitura), veredito: aprovada com correções menores. Corrigido nesta PR:
- `scripts/check_block1_focus.py` e todo `scripts/option_c_*` (raiz de confiança: chave, política, `enabled`) entraram em `SENSITIVE`: qualquer PR que os altere exige `Factory-Human-Gates: human-review`. Obrigatório antes de qualquer habilitação.
- Corpo de PR com CRLF (editor web) é normalizado antes de ler `Factory-Intent`, `Factory-Authorization` e demais metadados.
- O roteador informa o motivo específico do bloqueio (`reason`) e mantém `certification_pass_claimed:false`.
- Teste de ligação do workflow cobre a ramificação do roteador (quatro arquivos da base via `git show`, `python -I -B`, `exit 0` só após sucesso).

Regras operacionais para a futura ativação (não ativada nesta PR):
- **Revogar = excluir o comentário do grant.** Editar ou fechar a issue é reversível por quem tem a credencial do dono; só a exclusão elimina o ID. Check verde não é reavaliado após revogação ou expiração; revalidar no merge.
- **Criar grant:** comentar primeiro na issue de autoridade para obter o ID `ghc-<id>`, assinar o grant com esse ID e editar o comentário com o JSON assinado. A edição do comentário não é, portanto, sinal de adulteração.

Fica aberto para DEC-02 (decisão administrativa, fora desta PR): em `pull_request` o YAML do workflow vem do candidato e o ruleset exige 0 aprovações; uma PR pode alterar o próprio workflow, e o controle efetivo é o humano que faz o merge. Opções: CODEOWNERS/review obrigatório em `.github/` e `scripts/`, ou o guardião como workflow obrigatório a partir da main.
