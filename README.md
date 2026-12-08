# AI Product Factory

Fábrica de desenvolvimento e evolução de software com agentes autônomos.

> **Opção C — proposta documental de 08/12/2026.** Factory e motor de agentes residentes permanecem independentes; esta branch especifica a evolução, ainda não a implementa. Fase atual: documentação somente. Nenhuma ativação ou mudança de produção.

## Direção proposta

A Factory mantém gestão, requisitos, memória, planejamento, qualidade e governança. Agentes residentes executam tarefas autorizadas com independência operacional, revisão por papel/modelo e CI do GitHub. Domínio e políticas determinísticas protegem regras de negócio.

- [AGENTS.md](AGENTS.md): contrato de trabalho.
- [MEMORY.md](MEMORY.md): decisões e continuidade.
- [PROJECT_PLAN.md](PROJECT_PLAN.md): fases e prioridades.
- [Documentação da opção C](docs/option-c/README.md): arquitetura, regras, integração, seleção de LLMs, aceite, operação.
- [Contrato de finalização existente](docs/FINALIZATION_EXECUTION_CONTRACT.md), [release/rollback](docs/RELEASE_AUTONOMY.md) e [STATUS](docs/STATUS.md): referências do runtime e histórico de certificação; não foram substituídos no código.
- [README anterior no SHA base](https://github.com/leandrosilveiradepaula/ai-product-factory/tree/4377ca195a8ba6fd3992227bd3b357e2332ab19d/README.md): arquitetura e princípios do mecanismo legado.

## Uso local existente (sem credenciais)

Requisitos: Python 3.11+. Na raiz, definir PYTHONPATH=src ou instalar o pacote. Estes comandos são os documentados para o runtime legado; esta mudança não os executou.

```bash
export PYTHONPATH=src
python -m ai_product_factory.cli validate config/factory.example.json
python -m ai_product_factory.cli codex-decision --complexity high --files 20 --deep-debug
python scripts/check_test_collection.py
python -m unittest discover -s tests -v
```

No PowerShell, usar `$env:PYTHONPATH = "src"` antes dos mesmos comandos Python. CI verde não comprova product_ready nem publicação.

Nenhum Start, cadastro, migration, chamada paga ou merge de produção é autorizado por este README.
