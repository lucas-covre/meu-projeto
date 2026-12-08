# Metodologia de Rastreio, Cruzamento de Fontes Oficiais e Triagem de Riscos — Saúde de Colatina (ES)

**Data de referência:** 2026-12-08  
**Escopo temporal principal:** exercícios de **2025 e 2026** (com recorte histórico **2021–2024** para a pista de mobiliário e instrumentos anteriores de reparação).  
**Artefatos associados:** [`cruzamentos.py`](file:///home/lacovre/orca/projects/meu-projeto/cruzamentos.py), [`cruzamentos.json`](file:///home/lacovre/orca/projects/meu-projeto/cruzamentos.json) e [`RIO-DOCE.md`](file:///home/lacovre/orca/projects/meu-projeto/RIO-DOCE.md).

---

## 1. Princípios, Escopo e Taxonomia de Achados

### 1.1 Restrições de governança e privacidade
1. **Apenas fontes públicas abertas já disponíveis:** toda coleta e análise restringe-se a APIs, portais de transparência, diários oficiais e bases governamentais públicas sem autenticação.
2. **Nenhuma interação externa:** não são feitos protocolos, solicitações formais de documentos, contatos com órgãos públicos nem uso de nome, dados pessoais, login ou conta do usuário.
3. **Processamento 100% local:** nenhuma base pública coletada, extrato ou documento é enviado a serviços externos de IA; eventuais rotinas de similaridade semântica rodam localmente em GPU/CPU.
4. **Não imputação:** nenhum indicador estatístico, similaridade textual ou divergência contábil comprova irregularidade, fraude ou desvio de finalidade.

### 1.2 Separação obrigatória: Divergência Documentada, Indício e Lacuna

| Categoria | Definição operacional | Regra de relato e soma |
| --- | --- | --- |
| **Divergência documentada** | Contradição objetiva e verificável entre dois registros públicos oficiais ou entre um registro e uma norma técnica explícita (ex.: repasse federal creditado sob *Fundo Rio Doce — Decreto 12.412/2025* frente à despesa registrada em `899/0200` sem complemento `FRDC` previsto na Portaria Normativa TCE-ES nº 77/2025). | Descrever exatamente os dois documentos/fontes divergentes, a norma de referência e hipóteses administrativas plausíveis, **sem imputar dolo ou desvio**. |
| **Indício** | Padrão quantitativo ou qualitativo que ultrapassa um limiar de triagem metodológica (ex.: concentração de fornecedor privado ≥ 25%, dispensas repetidas com alta similaridade de objeto no mesmo exercício, fatia de atos diretos ≥ 50%). | Apresentar regra, números exatos, trilha de origem e limitações; serve exclusivamente para priorizar conferência documental, **nunca** como prova de irregularidade. |
| **Lacuna** | Ausência de dado, chave de junção ou documento público necessário para fechar um elo da cadeia de rastreio (ex.: ausência de número de contrato no CSV do TCE-ES; ausência de histórico de transferência interna em `json_bens_moveis`; ausência de contrato público vinculado ao empenho `0001325/2026`). | Registrar explicitamente o elo ausente e o que seria necessário verificar documentalmente; **nunca preencher com estimativas** e **nunca somar como valor desviado**. |

> **Regra de ouro para valores "aplicados fora da finalidade":** um valor só pode ser somado nessa categoria se **quatro elementos** estiverem simultaneamente documentados em fonte oficial: (1) **vínculo financeiro** comprovado à fonte/conta vinculada; (2) **gasto efetivo** (empenho/liquidação/pagamento); (3) **incompatibilidade material** do objeto/execução; e (4) **regra vigente na data da despesa** (incluindo eventuais alterações/remanejamentos formalizados). Faltando qualquer elo, o achado é **lacuna** ou **indício** e o total documentado fora da finalidade permanece **R$ 0,00**.

---

## 2. Fontes Públicas Oficiais Verificadas e Identificadores

### 2.1 Identificadores públicos confirmados de Colatina (ES)

| Entidade / Atributo | Identificador oficial | Verificação |
| --- | --- | --- |
| Município / Código IBGE (7 dígitos) | Colatina (ES) / `3201506` | `https://servicodados.ibge.gov.br/api/v1/localidades/municipios/3201506` |
| Código IBGE (6 dígitos — FNS) | `320150` (`sgUf=ES`) | `https://consultafns.saude.gov.br/recursos/municipios/uf/ES` |
| Fundo Municipal de Saúde de Colatina (FMS) | CNPJ `14.578.805/0001-21` (`14578805000121`) · PNCP `orgaos=13376` | `https://pncp.gov.br/api/pncp/v1/orgaos/14578805000121` (7 unidades ativas) |
| Município / Prefeitura Municipal de Colatina | CNPJ `27.165.729/0001-74` (`27165729000174`) · PNCP `orgaos=75976` | `https://pncp.gov.br/api/pncp/v1/orgaos/27165729000174` (8 unidades ativas, incluindo 3 da Saúde: `015`, `27165729000174-015`, `5943`) |

> **Achado estrutural relevante:** a Saúde de Colatina possui unidades compradoras ativas no PNCP sob **dois CNPJs distintos** (`14.578.805/0001-21` e `27.165.729/0001-74`), além de utilizar atas de registro de preços centralizadas pela Secretaria Municipal de Administração. Consultar apenas um CNPJ subestima contratações da Saúde.

### 2.2 Mapa de endpoints oficiais confirmados e como obter cada atributo-chave

| Fonte oficial | Endpoints confirmados (HTTP 200) | O que fornece | Observações técnicas e limitações verificadas |
| --- | --- | --- | --- |
| **PNCP** (`pncp.gov.br`) | `/api/pncp/v1/orgaos/{cnpj}[/unidades]`<br>`/api/search/?tipos_documento={edital\|contrato\|ata}&status=todos&orgaos={13376\|75976}`<br>`/api/pncp/v1/orgaos/{cnpj}/contratos/{ano}/{seq}`<br>`/api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{seq}/itens`<br>`.../itens/{n}/resultados`<br>`.../arquivos` | **Objeto**, modalidade, nº controle PNCP, **fornecedor (CNPJ/CPF e razão social)** em contratos e `/resultados`, valores estimados/homologados e **PDFs de Decisão Administrativa / TR** em `/arquivos` (texto pesquisável nativo). | As rotas `/api/consulta/v1/contratacoes/publicacao`, `/api/consulta/v1/contratos` (que também impõe janela ≤ 365 dias) e `/api/consulta/v1/orgaos/{cnpj}/compras/{ano}/{seq}` (para onde `/pncp-api/v1/.../compras/...` redireciona com 301) apresentaram timeout de leitura durante os testes; `/api/search/` exige `status=todos` e `User-Agent` de navegador. |
| **Portal da Transparência de Colatina** (`colatina-es.portaltp.com.br`, Dados Abertos CC-BY 4.0) | `/api/transparencia.asmx/json_contratos?ano={YYYY}`<br>`.../json_dispensas_inexigibilidades?ano={YYYY}&mes={MM}`<br>`.../json_inexigibilidade?ano={YYYY}&mes={MM}`<br>`.../json_atas?ano={YYYY}`<br>`.../json_empenhos?ano={YYYY}&mes={MM}`<br>`.../json_bens_moveis?ano={YYYY}&pagina={P}&tamanho=1000` | **Objeto**, **fundamento legal estruturado (`base_legal`)** em dispensas e inexigibilidades, número do processo municipal, **CNPJ/CPF do favorecido** em contratos/atas/empenhos, elemento de despesa, fonte municipal detalhada (`189902000001`/`289902000001`) e **tombamentos patrimoniais**. | Respostas encapsuladas em XML `<string xmlns="http://tempuri.org/">[...JSON...]</string>`. `json_dispensas_inexigibilidades` não informa o CNPJ/nome do vencedor (exige cruzamento com PNCP `/resultados`). `json_bens_moveis` retorna 0 registros para 2026 até a coleta. |
| **FNS — Fundo Nacional de Saúde** (`consultafns.saude.gov.br`) | `/recursos/anos`<br>`/recursos/municipios/uf/ES`<br>`/recursos/consulta-consolidada/repasse-bloco?ano={YYYY}&sgUf=ES&coMunicipioIbge=320150`<br>`/recursos/consulta-detalhada/detalhe-acao?ano={YYYY}&estado=ES&municipio=320150&cpfCnpjUg=14578805000121&page=1&count=100`<br>`/recursos/consulta-detalhada/detalhe-pagamento?...&acoes={id}` | **Finalidade do repasse** por bloco (Manutenção vs. Estruturação), grupo, componente e ação; **número da Portaria MS**, **processo SEI**, **ordem bancária SIAFI**, data SIAFI e **banco/agência/conta corrente** de destino no FMS. | Usa código IBGE de 6 dígitos (`320150`). Não informa em quais empenhos ou fornecedores municipais o saldo foi gasto. |
| **TCE-ES CidadES** (`dados.es.gov.br`) | `https://dados.es.gov.br/api/3/action/package_show?id=tcees-empenho` (coletado em `coletar.py` → `dados.json`) | Execução mensal paga da função `10` (Saúde) de Colatina: empenho, exercício, competência, credor, unidade gestora/orçamentária, fonte/detalhamento/complemento, ação, programa, subfunção e valor pago (`Paga`, `RPNPPago`, `RPPPago`). | Não informa data individual do pagamento, ordem bancária, número do contrato, número do processo administrativo, objeto detalhado nem garante CNPJ do credor. |
| **Diário Oficial dos Municípios do ES (DOM/ES)** | `https://ioes.dio.es.gov.br/dom` | Publicação oficial de extratos de contratos, dispensas, atas e atos municipais. | `https://diariomunicipal.es.gov.br` apresentou erro de certificado autoassinado; em `ioes.dio.es.gov.br/dom`, a página inicial respondeu 200 OK mas `/dom/buscanova` retornou HTTP 500 durante os testes. |
| **CET / Ministério da Saúde (Anexo 8 Rio Doce)** | `https://www.gov.br/saude/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/cet-rio-doce/planos-de-acao/colatina-es`<br>Portarias BVSMS (`prt8118_18_09_2025.html`, `prt11542_09_06_2026.html`) | Plano de Ação Municipal aprovado (Resolução CET nº 62/2025), regras de remanejamento (Resolução CET nº 74/2026) e autorizações de repasse por bloco/natureza. | O caminho antigo `/cet/...` retornou HTTP 404; o caminho efetivo documentado em `RIO-DOCE.md` é `/cet-rio-doce/...`. |

### 2.3 Síntese operacional: como obter os três atributos críticos
1. **Objeto da contratação:** obtido em `objeto` no PortalTP (`json_contratos`, `json_dispensas_inexigibilidades`, `json_inexigibilidade`, `json_atas`), em `description`/`objetoContrato` no PNCP (`/api/search/` e `/contratos/{ano}/{seq}`) e, em nível de item, em `/compras/{ano}/{seq}/itens`.
2. **Fundamento da contratação direta:** obtido estruturadamente no campo `base_legal` do PortalTP (`json_dispensas_inexigibilidades` e `json_inexigibilidade`) e, em íntegra documental, nos PDFs de `Ato que autoriza a Contratação Direta` / `Decisão Administrativa` publicados em `/api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{seq}/arquivos` (verificado com extração textual local via `pypdf`, sem necessidade de OCR nos documentos digitais nativos testados).
3. **Finalidade do repasse federal:** obtida no FNS em três níveis crescentes de detalhe — bloco e grupo (`consulta-consolidada/repasse-bloco`), ação específica (`consulta-detalhada/detalhe-acao`) e ato/conta de crédito (`consulta-detalhada/detalhe-pagamento`: `nuPortaria`, `processoFormatado`, `numeroDocumentoSiafi`, `dataCriacaoSiafi`, `codigoBanco`/`codigoAgencia`/`contaCorrente`).

---

## 3. Cadeia de Rastreio e Limitações de Junção

### 3.1 Fluxo de rastreabilidade ponta a ponta

```
[1. Repasse / Finalidade]         FNS (Portaria + Bloco/Grupo/Ação + OB SIAFI + Conta Bancária FMS)
          │
          │  elo parcial: código de fonte/detalhamento/complemento (TCE-ES/PortalTP)
          │  lacuna estrutural: ausência de extrato bancário público ligando OB -> empenho
          ▼
[2. Empenho / Pagamento]          TCE-ES CidadES (dados.json) + Ponte PortalTP (json_empenhos: CNPJ + elemento + fonte)
          │
          │  elo parcial: credor normalizado + CNPJ (via PortalTP) + exercício/valor
          │  lacuna estrutural: TCE-ES não traz nº contrato, nº processo nem objeto
          ▼
[3. Compra / Contrato / Direta]   PortalTP (contrato/processo/base_legal/CNPJ) + PNCP (itens/resultados/arquivos PDF)
          │
          │  elo parcial: descrição de bem + AF eventual no texto de json_bens_moveis
          │  lacuna estrutural: sem chave contrato/NF -> tombamento nem histórico de transferências
          ▼
[4. Destinação / Patrimônio]      PortalTP json_bens_moveis (tombamento, data, tipo, localização) + TR/Editais
```

### 3.2 Limitações de junção confirmadas em campo (2025–2026)
1. **TCE-ES (`dados.json`) ↔ Contratos/Diretas:** o CSV aberto do TCE-ES (`12.438` registros pagos em 2025–2026) não traz número de contrato, processo administrativo ou objeto; o cruzamento automatizado em `cruzamentos.py` ocorre por nome normalizado do credor (`46` de `83` fornecedores distintos casados = **55,42%**), sendo o `json_empenhos` do PortalTP a ponte necessária para recuperar CNPJ, elemento de despesa e fonte municipal de 12 dígitos.
2. **PortalTP Dispensas ↔ PNCP Compras:** o PortalTP publica `base_legal` e `processo` mas omite o fornecedor vencedor; o PNCP publica o fornecedor vencedor em `/itens/{n}/resultados` e os PDFs em `/arquivos`, mas o índice `/api/search/` não expõe o número do processo municipal (exigindo pareamento por ano, modalidade, número do ato e similaridade do objeto).
3. **Números de contrato entre PNCP e PortalTP:** o PNCP costuma registrar `numeroContratoEmpenho` sem barra/ano (`000037`), enquanto o PortalTP registra `000037/2026`; a normalização com ano explícito em `cruzamentos.py` eliminou duplicidades e consolidou **57 contratos únicos da Saúde** em 2025–2026 (34 em 2025; 23 em 2026).
4. **FNS ↔ Despesa municipal:** o FNS separa rigorosamente Custeio e Investimento em contas bancárias distintas, mas códigos de fonte municipais podem agregar ambos sob o mesmo rótulo (caso verificado em `189902000001`/`289902000001`).
5. **Patrimônio (`json_bens_moveis`):** publica apenas registros de `Aquisicao` e `Baixas`, sem chave estrangeira para contrato/empenho/nota fiscal, sem histórico cronológico de transferências internas entre unidades e sem registros publicados para 2026 até a coleta.

---

## 4. Contratação Direta e Fracionamento Conforme a Regra da Época

### 4.1 Limites legais de dispensa em razão do valor por exercício

A análise de fracionamento deve aplicar estritamente a norma vigente **na data da abertura/autorização da contratação**:

| Período de vigência | Norma aplicável | Obras/engenharia (e manut. veículos na Lei 14.133) | Outros serviços e compras | Regra de consórcios públicos / agências executivas |
| --- | --- | ---: | ---: | --- |
| Até 30/12/2023 (regime anterior) | Lei nº 8.666/1993, art. 24, I e II (atualizado pelo Decreto nº 9.412/2018) | R$ 33.000,00 | R$ 17.600,00 | Dobrado (art. 24, § 1º): R$ 66.000,00 / R$ 35.200,00 |
| 2021 (original) | Lei nº 14.133/2021, art. 75, I e II | R$ 100.000,00 | R$ 50.000,00 | Dobrado (art. 75, § 2º) |
| **2024** | Lei nº 14.133/2021 + **Decreto nº 11.871/2023** | **R$ 119.812,02** | **R$ 59.906,02** | Dobrado: R$ 239.624,04 / R$ 119.812,04 |
| **2025** | Lei nº 14.133/2021 + **Decreto nº 12.343/2024** | **R$ 125.451,15** | **R$ 62.725,59** | Dobrado: R$ 250.902,30 / R$ 125.451,18 |
| **2026** | Lei nº 14.133/2021 + **Decreto nº 12.807/2025** | **R$ 130.984,20** | **R$ 65.492,11** | Dobrado: R$ 261.968,40 / R$ 130.984,22 |

### 4.2 Regras materiais para avaliar fracionamento sem falsos positivos
1. **Critério da Lei nº 14.133/2021, art. 75, § 1º:** para dispensas por valor (incisos I e II), somam-se as despesas realizadas **no mesmo exercício financeiro**, pela **mesma unidade gestora**, em **objetos de mesma natureza** (mesmo ramo de atividade, aferido preferencialmente por classificação padronizada PDM/CNAE ou subclasse de objeto).
2. **Hipóteses autônomas não sujeitas ao teto por valor:** antes de apontar indício de fracionamento, é obrigatório segregar:
   - **Dispensa emergencial (art. 75, VIII):** exige demonstração de emergência/calamidade e limitação estrita ao necessário (máx. 1 ano, vedada prorrogação);
   - **Demandas judiciais de saúde** (medicamentos/insumos/fraldas sob prazo judicial curto): exigem verificação da decisão judicial e da justificativa de preço;
   - **Contrato de programa com consórcio público (art. 75, XI):** p.ex., CIM Noroeste (Lei nº 11.107/2005);
   - **Inexigibilidade (art. 74):** inviabilidade de competição (ex.: locação de imóveis específicos em bairros distintos sob art. 74, V; credenciamento; fornecedor exclusivo).
3. **Requisitos documentais mínimos da contratação direta (art. 72 da Lei nº 14.133/2021):** documento de formalização de demanda (e ETP/TR quando aplicável), estimativa de despesa e pesquisa de preços, parecer jurídico/técnico, demonstração de compatibilidade orçamentária, comprovação de habilitação, **razão da escolha do contratado**, **justificativa de preço** e **autorização da autoridade competente** divulgada no PNCP.

---

## 5. Avaliação do Cardinal (`cardinal-rs`), Metodologia OCP, Sinais de Alerta e GPU Local

### 5.1 Avaliação técnica do OCDS Cardinal (`github.com/open-contracting/cardinal-rs`)

A inspeção direta do código-fonte e da documentação de `open-contracting/cardinal-rs` confirma **11 indicadores nativos** implementados sobre arquivos OCDS (`compiled releases`):

| Indicador Cardinal | Descrição | Campos OCDS exigidos | Aplicabilidade atual (PNCP + PortalTP Colatina) |
| --- | --- | --- | --- |
| `R018`, `R024`, `R025`, `R028`, `R030`, `R035`, `R036`, `R038`, `R058` (9 indicadores) | Lance único, preço muito próximo/descontado, lances idênticos, lance tardio vencedor, desclassificação excessiva | `/bids/details[]` (todos os lances individuais, inclusive perdedores e desclassificados, com datas, valores e status) | **Indisponível (lacuna de fonte):** PNCP e PortalTP publicam resultados homologados/vencedores, não o conjunto completo de lances por licitante em formato OCDS aberto. |
| `R048` | Fornecedor heterogêneo | Códigos hierárquicos de itens (`UNSPSC`/`CPV`) por item adjudicado | **Indisponível (lacuna de fonte):** `catalogoCodigoItem` no PNCP está majoritariamente nulo nos itens verificados e inexistente no PortalTP. |
| `R003` | Prazo curto de submissão de propostas | `/tender/tenderPeriod/startDate` e `endDate` em certames competitivos | **Parcial:** aplicável apenas quando a API de detalhe de compra competitiva retorna janela de propostas (endpoint `/api/consulta/v1/...` apresentou timeout). |

**Conclusão técnica sobre Cardinal:** executar o binário `ocdscardinal` literalmente sobre a base atual deixaria 10 a 11 indicadores sem cálculo. Por isso, `cruzamentos.py` adota a metodologia mais ampla do guia **OCP — Red Flags for Integrity**, implementando de forma reproduzível e auditável os indicadores **efetivamente sustentados pelos campos reais** de 2025–2026.

### 5.2 Indicadores OCP executados em `cruzamentos.json` (cobertura real 2025–2026)

| ID do Indicador | Classificação | Resultados reais verificados (2025–2026) | Principais limitações |
| --- | --- | --- | --- |
| `concentracao_fornecedor_contratos` | `indicio` | **57 contratos** únicos, 41 fornecedores, R$ 68.233.344,31. Geral: Top-1 **CIM Noroeste** (consórcio público, 8 contratos, R$ 33,27 mi = 48,75%; HHI 2.686,2). **Privado (40 fornecedores, R$ 34,97 mi):** Top-1 **São José Construtora** (`000073-ADS/2026`, R$ 8,76 mi = **25,05%**), Top-3 = 51,64%, HHI privado = 1.177,6. | Valor global contratado ≠ valor efetivamente pago; aditivos e atas sem termo de contrato alteram fatias reais. |
| `concentracao_fornecedor_diretas` | `indicio` (`parcial`) | **78 diretas** (34 em 2025 + 44 em 2026): **74 com fornecedor** via PNCP `/resultados` (59 distintos; **8 com ≥ 2 diretas**), 4 sem vencedor publicado. | PortalTP não traz CNPJ do vencedor em `json_dispensas_inexigibilidades`; 4 casos sem resultado no PNCP. |
| `dispensas_repetidas_objeto_comparavel` | `indicio` | **78 objetos** (3.003 pares), limiar ≥ 0,55 (embeddings locais RTX 3050 + TF-IDF): **40 pares comparáveis no mesmo exercício** (36 ambos Dispensa), 26 entre anos, **5 clusters de dispensa no mesmo ano acima do teto do art. 75, II** (2025: R$ 62.725,59; 2026: R$ 65.492,11). Vários pares são compras de medicamentos/fraldas por demanda judicial. | Similaridade semântica é apenas triagem: demanda judicial, emergência (art. 75 VIII) e registros revogados precisam ser filtrados na leitura dos autos. |
| `cobertura_fundamento_legal_diretas` | `lacuna` | **51/78 (65,38%)** possuem `base_legal` estruturada no PortalTP (25 Art. 75 II; 13 Art. 75 VIII; 4 Art. 74 Caput; 3 Art. 74 III-f; 3 Art. 75 XI; demais 3); **74/78 (94,87%)** possuem PDFs anexos no PNCP; **0** sem nenhum dos dois. | 27 atos sem `base_legal` estruturada exigem leitura do PDF anexo no PNCP; cadastro não substitui conferência da pesquisa de preços. |
| `proporcao_contratacao_direta_pncp` | `indicio` | **74 diretas** (62 Dispensas + 12 Inexigibilidades) em 99 publicações PNCP Saúde = **74,75% por contagem** (vs. 22 Pregões Eletrônicos + 3 Concorrências). | Contagem de atos não equivale a peso financeiro (pregões de medicamentos/serviços concentram grande volume financeiro). |
| `repasses_fns_por_bloco` | `informativo` | **2025:** R$ 209.638.258,95 (39 ações; R$ 198,39 mi Manutenção + R$ 11,24 mi Estruturação). **2026:** R$ 196.709.013,86 (31 ações; R$ 190,76 mi Manutenção + R$ 5,95 mi Estruturação). | FNS informa bloco/grupo/ação/conta, mas não os empenhos pagos pelo município. |
| `cruzamento_contratos_empenhos` | `informativo` | Leitura de `dados.json` (12.438 registros TCE-ES, 477 credores): **46 de 83** fornecedores de contratos/diretas casados por nome normalizado (**55,42%**). | Sem chave contrato/processo no TCE-ES; variações de grafia/filiais reduzem casamento automático. |
| `trilha_reparacao_rio_doce_saude` | `divergencia_documentada` | Reconciliação integral com `RIO-DOCE.md` (detalhada na Seção 6). Valor documentado fora da finalidade: **R$ 0,00**. | Divergência `899/0200` vs `FRDC`; falta extrato bancário público das contas vinculadas e contratos dos empenhos em foco. |

### 5.3 Sinais de alerta em pagamentos (triagem contábil-financeira)
Ao analisar séries de pagamentos (`dados.json` + `json_empenhos`), os seguintes sinais justificam conferência documental priorizada — sempre como **indício**, nunca como acusação:
- **Concentração abrupta em fornecedor privado** (participação ≥ 25% no valor anual da unidade ou salto sem lastro contratual público correspondente);
- **Sequência de empenhos/pagamentos em valores imediatamente abaixo dos tetos do art. 75** no mesmo exercício e elemento de despesa;
- **Pagamentos recorrentes a credor sem contrato, ata ou dispensa localizado** no PNCP e no PortalTP no exercício ou exercício anterior;
- **Mudança de fonte de recurso vinculada** (ou uso de fonte genérica/divergente da orientação do TCE-ES, como `899/0200` sem `FRDC`) e **descompasso entre natureza do crédito (custeio vs. capital)** e elemento de despesa (`33xx` vs. `44xx`);
- **Anulações vultosas posteriores ao empenho** (ex.: empenho `0000563/2026` de R$ 2,54 mi integralmente anulado em ago/2026) — que devem ser sempre descontadas para evitar dupla contagem ou falsos alarmes.

### 5.4 Benchmark CPU vs. GPU Local (NVIDIA GeForce RTX 3050 8 GiB)
A comparação de descrições de objetos das 78 contratações diretas (3.003 pares) foi executada **100% localmente** com embeddings multilíngues `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (combinados com TF-IDF lexical na proporção 0,65 / 0,35) em PyTorch `2.14.1+cu126` / CUDA `12.6`:

| Lote avaliado | CPU (ms) | GPU RTX 3050 (ms) | Ganho (speedup) |
| --- | ---: | ---: | ---: |
| Base real de contratações diretas 2025–2026 (78 textos / 3.003 pares) | 793,60 ms | 98,19 ms | **8,08×** |
| Lote de estresse (256 textos / 32.640 pares) | 2.283,59 ms | 264,28 ms | **8,64×** |

*Nota sobre OCR:* os PDFs oficiais testados em `/api/pncp/v1/orgaos/14578805000121/compras/2026/{43,50}/arquivos/1` contêm camada de texto digital nativo extraível diretamente via `pypdf` (3.268 e 3.425 caracteres nas primeiras páginas), dispensando OCR. Caso documentos digitalizados sem texto sejam incorporados futuramente, a GPU local pode acelerar OCR em lote localmente sem envio externo.

---

## 6. Trilha Prioritária — Reparação Rio Doce / Samarco (Anexo 8 / PES Rio Doce)

Esta seção reconcilia a verificação independente de [`RIO-DOCE.md`](file:///home/lacovre/orca/projects/meu-projeto/RIO-DOCE.md) com a coleta automatizada em [`cruzamentos.py`](file:///home/lacovre/orca/projects/meu-projeto/cruzamentos.py) e [`cruzamentos.json`](file:///home/lacovre/orca/projects/meu-projeto/cruzamentos.json).

### 6.1 Camadas separadas sem duplicação ou somatório cruzado

| Camada / Marcador | Valor (R$) | Esfera | Status / Observação |
| --- | ---: | --- | --- |
| Teto municipal divulgado (notícia SERD/ES) | 93.100.000,00 | Municipal | **Previsto** — não é portaria de crédito nem receita recebida |
| Plano Municipal de Ação aprovado (Resolução CMS 11/2025 + **Resolução CET nº 62/2025**) | 42.746.585,00 | Municipal | Finalidade detalhada em 3 eixos: Eixo 1 Atenção à Saúde (R$ 30,84 mi), Eixo 2 Vigilância (R$ 1,53 mi), Eixo 3 Infraestrutura (R$ 10,37 mi) — Custeio 72,02% / Investimento 27,98% |
| Autorizado — Portaria GM/MS nº 8.118/2025 (17/09/2025) | 29.127.171,76 | Municipal | Autorização MS (exercício 2025) |
| Autorizado — Portaria GM/MS nº 11.542/2026 (08/06/2026) | 13.619.414,27 | Municipal | Autorização MS (exercício 2026; ação `00XW`, fonte `1132`, PTRES `264225`) |
| **Crédito FNS efetivo — Custeio** (BB Ag. `001120`, c/c `0000909025`, 5 OBs) | **30.785.865,51** | Municipal | 4 OBs dez/2025 (`073814`, `073818`, `074846`, `074847`) + 1 OB 29/06/2026 (`056637`) |
| **Crédito FNS efetivo — Investimento** (BB Ag. `001120`, c/c `0000909033`, 3 OBs) | **11.960.717,32** | Municipal | 2 OBs dez/2025 (`074161`, `074383`) + 1 OB 29/06/2026 (`057988`) |
| **Total creditado FNS Fundo Rio Doce (8 OBs 2025–2026)** | **42.746.582,83** | Municipal | Diferença de R$ 3,20 frente às portarias (R$ 42.746.586,03) |
| Empenhado líquido PortalTP (`189902000001` / `289902000001` ACORDO SAMARCO - SAUDE, 2026) | 14.626.700,43 | Municipal | Descontadas anulações (inclui empenho `0003314/2026` Belabru R$ 632 mil ainda não pago e exclui `0000563/2026` R$ 2,54 mi anulado integralmente) |
| **Pago TCE-ES — Fonte `899` / Detalhamento `0200`** (2026-03 a 2026-10) | **12.309.005,18** | Municipal | 41 linhas / 16 empenhos; **divergência documental de classificação contábil** frente à orientação `FRDC` |
| **Pago TCE-ES — Complemento `FRDC`** (Portaria Normativa TCE-ES nº 77/2025) | **0,00** | Municipal | 0 ocorrências (**lacuna de marcação contábil**) |
| **Pago TCE-ES Saúde — Fonte `899` / Detalhamento `0100`** (Renova / PG-14) | **0,00** | Municipal | Deliberação CIF nº 824/2024 aprovou PG-14 sem valor publicado nem pagamento localizado no FMS |
| Parcela Estadual Anexo 8 (alínea *d* — SESA/ES) | 260.000.000,00 | **Estadual** | Inclui Complexo Hospitalar de Colatina (Hospital Sílvio Ávidos / SRS / Policlínica) — **não é receita do FMS** |
| **Valor documentado como aplicado fora da finalidade** | **0,00** | Municipal | Nenhuma despesa reúne os 4 critérios probatórios simultâneos |

### 6.2 Fechamento de lacuna do FNS, regra de remanejamento e instrumentos anteriores
- **Elos de crédito FNS confirmados:** via `consulta-detalhada/detalhe-pagamento`, foram recuperados os 8 números de OB SIAFI, datas exatas de emissão (`16/12/2025`, `17/12/2025`, `22/12/2025` e `29/06/2026`), processos SEI e contas bancárias segregadas no Banco do Brasil (Ag. `001120`, c/c `0000909025` para Custeio e c/c `0000909033` para Investimento) — fechando a lacuna de OBs registrada na API `detalhe-acao` em `RIO-DOCE.md`.
- **Regras de alteração/remanejamento vigentes:** a **Resolução CET nº 74, de 20/05/2026** (e Instrutivo) veda remanejamento entre dotações distintas e troca custeio ↔ investimento nos recursos de 2025 (admitindo apenas remanejamento dentro da mesma dotação/natureza com formalização) e remete 2026 a ato normativo próprio. Até a data da coleta, não foi localizada uma "Resolução CET nº 95" pública para o PES Rio Doce (as resoluções estaduais localizadas para o ES são `CET nº 64/2026` e `CET nº 75/2026`).
- **Segregação de instrumentos anteriores Renova e não-Saúde:** no PortalTP (`json_empenhos` 2025–2026), os recursos anteriores da Fundação Renova (`189901000000`/`289901000000 - C.R BANDES 001/2018 - FUNDACAO RENOVA` e `189901000001`/`289901000001 - PROGRAMA AGENDA INTEGRADA - RENOVA`, obras na Prefeitura e SANEAR) e da Assistência Social (`189901000002 - PROFORT SUAS - Rio Doce`) operam em fontes próprias, segregadas da fonte da Saúde (`189902000001`/`289902000001`).

### 6.3 Divergência `FRDC` e os dois empenhos em foco (sem imputação)
1. **Divergência documental de classificação (`899/0200` × `FRDC`):** o TCE-ES (Portaria Normativa nº 77/2025) orientou classificar recursos do Fundo Rio Doce (Decreto nº 12.412/2025) em fonte de transferência da União com complemento `FRDC`, reservando `899/0200` para transferências diretas Samarco. Em Colatina, os R$ 12,31 mi pagos aparecem sob `899/0200` com 0 ocorrências em `FRDC`, exigindo reconciliação contábil e extratos bancários — **não** configurando prova de desvio.
2. **Empenho `0001325/2026` — MAPDATA-TECNOLOGIA (`66.582.784/0001-11`) — R$ 13.472,00 (2026-08):** elemento `44904000000` (Serviços de TIC — PJ), ação `2.094` (Manutenção Administrativa SEMUS). Sem contrato/dispensa localizado no PNCP/PortalTP Saúde 2025–2026 vinculando o pagamento ao Eixo 3 (TI/investimento) do Plano. **Classificação: lacuna documental.**
3. **Empenho `0002207/2026` — CIM NOROESTE (`02.236.721/0001-20`) — R$ 2.000.000,00 (2026-06):** elemento `33933950000`, ação `2.113` (Assistência Hospitalar e Ambulatorial). O CIM Noroeste detém contratos públicos vigentes com o FMS (`000037/2026` R$ 8 mi TVSPS/consultas/exames; `000027/2026` R$ 5,975 mi serviços médicos; `000022/2025` R$ 10 mi ambulatorial/hospitalar), mas o TCE-ES não traz chave empenho ↔ contrato e o rótulo "hospitalar" não é idêntico às linhas do Plano Municipal. **Classificação: lacuna de demonstração específica.**
4. **Ações de investimento do Eixo 3 ainda sem pagamento sob `899/0200` até 2026-10:** UBS Maria Ortiz (obra R$ 2,56 mi e mobiliário R$ 853,6 mil), fibra óptica (R$ 4,20 mi) e computadores/tablets (R$ 2,76 mi) não aparecem pagos até outubro/2026 (o empenho `0003314/2026` Belabru, R$ 632 mil, unidade móvel de vacinação, consta empenhado em 26/08/2026 sem pagamento homologado até o recorte).

---

## 7. Pista Não Verificada — Mobiliário da Saúde (2021–2024 e Acompanhamento 2025–2026)

A hipótese relatada (móveis da Saúde adquiridos antes de 2025 para unidades específicas e eventualmente usados em outros locais) é tratada estritamente como **pista não verificada**.

### 7.1 Candidatos públicos localizados (2021–2026)
- **Atas de Registro de Preços e contratos candidatos (65 registros em `cruzamentos.json`):** destacam-se as ARPs centralizadas pela Prefeitura para reestruturação de mobiliário/equipamentos da Administração Municipal (`013032/2021` em 2022; `014883/2022` em 2022; `010434/2024` em 2024; `002308/2026` em 2026), a ARP específica do FMS `014334/2025` (Elevoni Comércio, R$ 447.691,47 — mobiliário permanente) e a Dispensa PNCP `14578805000121-1-000043/2026` (cadeira odontológica destinada à UBS Paul de Graça Aranha).
- **Repasses federais FNS de Estruturação/Investimento (2021–2024 — 8 ações):** 2021 (R$ 117,6 mil APS), 2022 (R$ 341,7 mil APS + R$ 59,8 mil Saúde Bucal), 2023 (R$ 525,1 mil Especializada + R$ 1,09 mi APS + R$ 2,26 mi Portaria GM/MS nº 544/2023) e 2024 (R$ 647,6 mil Especializada + R$ 843,2 mil APS).
- **Tombamentos patrimoniais do FMS em `json_bens_moveis` (mobiliário):**
  - **2021:** 815 itens (R$ 332.339,53) — destaque para `BENS A ALIENAR - SEMUS` (367) e `COORD. DE ATENCAO PRIMARIA` (168);
  - **2022:** 481 itens (R$ 203.679,12) — `BENS A ALIENAR - SEMUS` (145), `COORD. DE ATENCAO PRIMARIA` (88), `BENS A LOCALIZAR - SEMUS` (17);
  - **2023:** 658 itens (R$ 188.489,89) — `COORD. DE ATENCAO PRIMARIA` (434), `BENS A ALIENAR - SEMUS` (127), `ALMOXARIFADO SEMUS` (29);
  - **2024:** 16 itens (R$ 22.001,50) — `SAUDE BUCAL` (10), `SEMUS - SAMU` (6), com menção textual a `AF 001448/2024 (PREFEITURA)` (confirmando aquisição pelo FMS via ata centralizada da Prefeitura);
  - **2025:** 239 itens (R$ 31.324,40) — `AUDITORIO - SEMUS` (200), `ALMOXARIFADO SEMUS` (39);
  - **2026:** 0 registros publicados até a coleta.

### 7.2 Distinção obrigatória: destino obrigatório vs. endereço de entrega logística
A lotação de grandes lotes em `COORD. DE ATENCAO PRIMARIA`, `ALMOXARIFADO SEMUS` ou `AUDITORIO - SEMUS` pode refletir **endereço de entrega logística / central de distribuição** ou **cadastro patrimonial desatualizado**, o que não comprova desvio de finalidade. A demonstração de uso fora de destino obrigatório exige comprovar que o ato de repasse ou Termo de Referência vinculava o bem a uma unidade específica e que houve realocação sem ato de autorização válido.

### 7.3 Elos não publicados (lacunas)
1. Termos de Referência / Editais integrais especificando as unidades beneficiárias obrigatórias das ARPs 2021–2025;
2. Chave estruturada ligando tombamento individual a processo, contrato, empenho, nota fiscal e portaria FNS;
3. Termos de recebimento definitivo com local efetivo de entrega e ateste;
4. Histórico cronológico de movimentações/transferências patrimoniais internas (`json_bens_moveis` publica apenas `Aquisicao` e `Baixas`);
5. Atos formais de autorização de remanejamento patrimonial entre unidades;
6. Publicação patrimonial de 2026 em `json_bens_moveis`.

---

## 8. Reprodutibilidade

O script [`cruzamentos.py`](file:///home/lacovre/orca/projects/meu-projeto/cruzamentos.py) reproduz toda a coleta pública, deduplicação, reconciliação Rio Doce, levantamento histórico de mobiliário e cálculo dos 8 indicadores:

```bash
# Execução padrão em Python 3 (stdlib pura; TF-IDF em CPU):
python3 cruzamentos.py --anos 2025 2026

# Execução com embeddings locais em GPU (RTX 3050 CUDA + SentenceTransformers):
<python-com-torch-cuda> cruzamentos.py --anos 2025 2026

# Opções úteis: --sem-cache (ignora cache HTTP em .cache/cruzamentos), --sem-gpu, --sem-pista-mobiliario
```

*Este documento não contém instruções de protocolo, contato com órgãos públicos nem uso de dados pessoais ou credenciais do usuário.*
