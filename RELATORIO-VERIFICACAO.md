# Verificação painel + coleta (atualizado)

## Base real (`dados.json`)
- Registros: **12438** (IDs únicos)
- **2025:** 6509 regs; soma **R$ 312.093.818,29**; meses 01–12 (completo no catálogo)
- **2026:** 5929 regs; soma **R$ 296.334.821,80**; meses 01–10; ausentes **11–12**
- Partes ZIP 4 e 5 de 2026 no catálogo: 572 bytes (placeholder); puladas na coleta
- Amostra cruzada com CSV TCE-ES: valor/credor/empenho conferidos

## Indicadores (`cruzamentos.json`)
- Gerado por `cruzamentos.py --anos 2025 2026 --sem-gpu` (~50 s)
- 7 indicadores OCP/Cardinal exibidos no painel quando o arquivo existe
- Aviso: indicadores de triagem; não imputam desvio
- Benchmark: TF-IDF CPU ~4 ms em 3003 pares; GPU não carregada neste interpretador (download/coleta TCE não se beneficia de GPU)

## Desempenho
- Coleta TCE com cache: ~32 s (2025) + ~22 s (2026) no parse após download
- Parse JSON no painel ~0,1 s; tabela paginada (100/página)
- Gargalo: download + varredura CSV; GPU não introduzida no painel

## Testes de UI
- Real `http://127.0.0.1:8765` — 12438 carregados, filtro exercício 2025/2026, cobertura, indicadores
- Vazio em diretório temporário `:8766` — não toca `dados.json` do projeto
- Sintético em `:8767` — demo isolada em `exemplos/amostra-demo.json`
