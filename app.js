(function () {
  "use strict";

  const TRILHAS = [
    { key: "finalidade_verba", label: "Finalidade da verba" },
    { key: "destinacao_comprovada", label: "Destinação comprovada" },
    { key: "contratacao_direta", label: "Contratação direta" },
    { key: "pagamentos", label: "Pagamentos" },
  ];

  const STATUS_META = {
    evidenciada: { label: "Evidenciada", badge: "badge-ok" },
    parcial: { label: "Parcial", badge: "badge-parcial" },
    ausente: { label: "Ausente", badge: "badge-ausente" },
    nao_avaliada: { label: "Não avaliada", badge: "badge-nao" },
    divergencia_documentada: {
      label: "Divergência documentada",
      badge: "badge-div",
    },
  };

  const MODALIDADE_LABEL = {
    contratacao_direta: "Contratação direta",
    licitacao: "Licitação",
    convenio: "Convênio",
    outro: "Outro",
    desconhecido: "Desconhecido",
  };

  const TIPO_VALOR_LABEL = {
    despesa_orcamentaria: "Despesa orçamentária",
    restos_a_pagar_nao_processados: "RP não processados",
    restos_a_pagar_processados: "RP processados",
  };

  const CAMPOS_OPCIONAIS = [
    ["unidade_gestora", "Unidade gestora"],
    ["exercicio_empenho", "Exercício do empenho"],
    ["empenho", "Empenho"],
    ["liquidacao", "Liquidação"],
    ["ordem_pagamento", "Ordem de pagamento"],
    ["fonte_recurso", "Fonte de recurso"],
    ["acao_orcamentaria", "Ação orçamentária"],
    ["programa", "Programa"],
    ["subfuncao", "Subfunção"],
    ["processo", "Processo"],
    ["contrato", "Contrato"],
    ["objeto", "Objeto"],
    ["tipo_valor_pago", "Tipo de valor pago"],
  ];

  const PAGE_SIZE = 100;

  /** @type {{ meta?: object, registros: object[] } | null} */
  let base = null;
  let origemCarga = "";
  let selecionadoId = null;
  let paginaAtual = 1;
  let indicadoresExternos = null;
  /** @type {object|null} */
  let cruzamentosPayload = null;
  let filtradosCache = [];
  let mobiliarioPagina = 1;
  const MOB_PAGE = 15;

  const el = {
    estado: document.getElementById("estado-carga"),
    estadoMsg: document.getElementById("estado-mensagem"),
    metaFonte: document.getElementById("meta-fonte"),
    fileInput: document.getElementById("file-input"),
    btnRecarregar: document.getElementById("btn-recarregar"),
    cobertura: document.getElementById("secao-cobertura"),
    coberturaGrid: document.getElementById("cobertura-grid"),
    indicadores: document.getElementById("secao-indicadores"),
    indicadoresContagem: document.getElementById("indicadores-contagem"),
    indicadoresConteudo: document.getElementById("indicadores-conteudo"),
    rioDoce: document.getElementById("secao-rio-doce"),
    rioDoceConteudo: document.getElementById("rio-doce-conteudo"),
    mobiliario: document.getElementById("secao-mobiliario"),
    mobiliarioConteudo: document.getElementById("mobiliario-conteudo"),
    filtros: document.getElementById("secao-filtros"),
    form: document.getElementById("form-filtros"),
    filtroAno: document.getElementById("filtro-ano"),
    filtroCompetencia: document.getElementById("filtro-competencia"),
    filtroTipoValor: document.getElementById("filtro-tipo-valor"),
    filtroCredor: document.getElementById("filtro-credor"),
    filtroEmpenho: document.getElementById("filtro-empenho"),
    filtroModalidade: document.getElementById("filtro-modalidade"),
    filtroFonteRecurso: document.getElementById("filtro-fonte-recurso"),
    filtroUg: document.getElementById("filtro-ug"),
    filtroLacunaTrilha: document.getElementById("filtro-lacuna-trilha"),
    filtroStatusTrilha: document.getElementById("filtro-status-trilha"),
    filtroTrilhaStatus: document.getElementById("filtro-trilha-status"),
    totais: document.getElementById("secao-totais"),
    totaisGrid: document.getElementById("totais-grid"),
    totaisPorAno: document.getElementById("totais-por-ano"),
    evolucao: document.getElementById("secao-evolucao"),
    chart: document.getElementById("chart-mensal"),
    tabela: document.getElementById("secao-tabela"),
    contagem: document.getElementById("contagem-registros"),
    paginacao: document.getElementById("paginacao"),
    tbody: document.getElementById("tbody-pagamentos"),
    detalhe: document.getElementById("secao-detalhe"),
    detalheConteudo: document.getElementById("detalhe-conteudo"),
    btnFecharDetalhe: document.getElementById("btn-fechar-detalhe"),
    fontes: document.getElementById("secao-fontes"),
    listaFontes: document.getElementById("lista-fontes"),
  };

  function setEstado(tipo, mensagem, metaHtml) {
    el.estado.hidden = false;
    el.estado.classList.toggle("vazio", tipo === "vazio");
    el.estado.classList.toggle("erro", tipo === "erro");
    el.estadoMsg.textContent = mensagem;
    if (metaHtml) {
      el.metaFonte.hidden = false;
      el.metaFonte.innerHTML = metaHtml;
    } else {
      el.metaFonte.hidden = true;
      el.metaFonte.textContent = "";
    }
  }

  function mostrarPainel(temDados) {
    el.filtros.hidden = !temDados;
    el.totais.hidden = !temDados;
    el.evolucao.hidden = !temDados;
    el.tabela.hidden = !temDados;
    el.fontes.hidden = !temDados;
    el.cobertura.hidden = !temDados;
    if (!temDados) {
      el.detalhe.hidden = true;
      selecionadoId = null;
    }
  }

  function formatarBRL(centavos) {
    if (typeof centavos !== "number" || !Number.isFinite(centavos)) return "—";
    return (centavos / 100).toLocaleString("pt-BR", {
      style: "currency",
      currency: "BRL",
    });
  }

  function mascararDocumento(doc) {
    if (doc == null || doc === "") return "—";
    const s = String(doc).replace(/\D/g, "");
    if (s.length === 11) return "***.***." + s.slice(6, 9) + "-**";
    if (s.length === 14) {
      return (
        s.slice(0, 2) +
        "." +
        s.slice(2, 5) +
        "." +
        s.slice(5, 8) +
        "/" +
        s.slice(8, 12) +
        "-" +
        s.slice(12)
      );
    }
    const raw = String(doc);
    if (/\d{3}\.?\d{3}\.?\d{3}-?\d{2}/.test(raw) && s.length >= 9) {
      return "***.***." + s.slice(-5, -2) + "-**";
    }
    return raw;
  }

  function competenciaDe(reg) {
    if (reg.competencia && /^\d{4}-\d{2}$/.test(String(reg.competencia))) {
      return String(reg.competencia);
    }
    const d = reg.data_pagamento;
    if (typeof d === "string" && /^\d{4}-\d{2}-\d{2}/.test(d)) {
      return d.slice(0, 7);
    }
    return null;
  }

  function anoDe(reg) {
    const c = competenciaDe(reg);
    return c ? c.slice(0, 4) : null;
  }

  function statusTrilha(reg, key) {
    const trilhas = reg.trilhas || {};
    const t = trilhas[key];
    if (!t || t.status == null || t.status === "") return "nao_avaliada";
    const st = String(t.status);
    return STATUS_META[st] ? st : "nao_avaliada";
  }

  function trilhaTemLacuna(status) {
    return status === "ausente" || status === "parcial";
  }

  function obterTrilha(reg, key) {
    const raw = (reg.trilhas && reg.trilhas[key]) || {};
    return {
      status: statusTrilha(reg, key),
      texto: raw.texto || "",
      justificativa: raw.justificativa || "",
      evidencias: Array.isArray(raw.evidencias) ? raw.evidencias : [],
      referencias: Array.isArray(raw.referencias) ? raw.referencias : [],
    };
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function normalizarBase(raw) {
    if (!raw || typeof raw !== "object") {
      throw new Error("JSON raiz deve ser um objeto.");
    }
    const registros = Array.isArray(raw.registros) ? raw.registros : [];
    return {
      meta: raw.meta && typeof raw.meta === "object" ? raw.meta : {},
      registros: registros.filter((r) => r && typeof r === "object"),
      indicadores: Array.isArray(raw.indicadores) ? raw.indicadores : null,
    };
  }

  function valorCentavos(r) {
    const v = r.valor_centavos;
    if (typeof v === "number" && Number.isFinite(v)) return Math.trunc(v);
    if (typeof v === "string" && /^-?\d+$/.test(v.trim())) {
      return parseInt(v.trim(), 10);
    }
    return null;
  }

  function popularFiltrosSelect() {
    const anos = new Set();
    const comps = new Set();
    for (const r of base.registros) {
      const c = competenciaDe(r);
      if (c) {
        comps.add(c);
        anos.add(c.slice(0, 4));
      }
    }
    const anosLista = Array.from(anos).sort();
    const compsLista = Array.from(comps).sort();
    el.filtroAno.innerHTML =
      '<option value="">Todos</option>' +
      anosLista
        .map((a) => '<option value="' + a + '">' + a + "</option>")
        .join("");
    el.filtroCompetencia.innerHTML =
      '<option value="">Todas</option>' +
      compsLista
        .map((c) => '<option value="' + c + '">' + c + "</option>")
        .join("");
  }

  function aplicarBase(parsed, origem) {
    base = normalizarBase(parsed);
    origemCarga = origem;
    selecionadoId = null;
    paginaAtual = 1;
    popularFiltrosSelect();
    const n = base.registros.length;
    const aviso = base.meta.aviso ? escapeHtml(String(base.meta.aviso)) : "";
    const gerado = base.meta.gerado_em
      ? "Gerado em: " + escapeHtml(String(base.meta.gerado_em)) + ". "
      : "";
    const fonte = base.meta.fonte_coleta
      ? "Fonte da coleta: " + escapeHtml(String(base.meta.fonte_coleta)) + ". "
      : "";
    const rotulo = base.meta.rotulo_valores
      ? "Rótulo: " + escapeHtml(String(base.meta.rotulo_valores)) + ". "
      : "";
    if (n === 0) {
      mostrarPainel(false);
      setEstado(
        "vazio",
        "Base carregada sem registros. Use a coleta (dados.json) ou abra outro arquivo.",
        gerado + fonte + rotulo + "Origem: " + escapeHtml(origem) + (aviso ? " · " + aviso : "")
      );
      renderCruzamentosDedicados();
      return;
    }
    mostrarPainel(true);
    setEstado(
      "ok",
      n + " registro(s) carregado(s) (linhas de valor declarado, não pagamentos individuais).",
      gerado + fonte + rotulo + "Origem: " + escapeHtml(origem) + (aviso ? " · " + aviso : "")
    );
    renderTudo();
  }

  function lerFiltros() {
    return {
      ano: el.filtroAno.value,
      competencia: el.filtroCompetencia.value,
      tipoValor: el.filtroTipoValor.value,
      credor: el.filtroCredor.value.trim().toLowerCase(),
      empenho: el.filtroEmpenho.value.trim().toLowerCase(),
      modalidade: el.filtroModalidade.value,
      fonteRecurso: el.filtroFonteRecurso.value.trim().toLowerCase(),
      ug: el.filtroUg.value.trim().toLowerCase(),
      lacunaTrilha: el.filtroLacunaTrilha.value,
      statusTrilha: el.filtroStatusTrilha.value,
      trilhaStatus: el.filtroTrilhaStatus.value,
    };
  }

  function filtrarRegistros() {
    if (!base) return [];
    const f = lerFiltros();
    return base.registros.filter((r) => {
      const comp = competenciaDe(r);
      if (f.ano && (!comp || !comp.startsWith(f.ano))) return false;
      if (f.competencia && comp !== f.competencia) return false;
      if (f.tipoValor) {
        if (f.tipoValor === "__ausente__") {
          if (r.tipo_valor_pago != null && r.tipo_valor_pago !== "") return false;
        } else if (String(r.tipo_valor_pago || "") !== f.tipoValor) {
          return false;
        }
      }
      if (f.credor) {
        if (!String(r.credor || "").toLowerCase().includes(f.credor)) return false;
      }
      if (f.empenho) {
        if (!String(r.empenho || "").toLowerCase().includes(f.empenho)) return false;
      }
      if (f.modalidade) {
        if (f.modalidade === "__ausente__") {
          if (r.modalidade != null && r.modalidade !== "") return false;
        } else if (String(r.modalidade || "") !== f.modalidade) {
          return false;
        }
      }
      if (f.fonteRecurso) {
        const fr = (
          String(r.fonte_recurso || "") +
          " " +
          String(r.codigo_fonte_recurso || "")
        ).toLowerCase();
        if (!fr.includes(f.fonteRecurso)) return false;
      }
      if (f.ug) {
        if (!String(r.unidade_gestora || "").toLowerCase().includes(f.ug)) {
          return false;
        }
      }
      if (f.lacunaTrilha) {
        if (f.lacunaTrilha === "lacuna_declarada") {
          if (!Array.isArray(r.lacunas) || !r.lacunas.length) return false;
        } else if (f.lacunaTrilha === "qualquer_lacuna") {
          const alguma = TRILHAS.some((t) =>
            trilhaTemLacuna(statusTrilha(r, t.key))
          );
          if (!alguma) return false;
        } else if (!trilhaTemLacuna(statusTrilha(r, f.lacunaTrilha))) {
          return false;
        }
      }
      if (f.statusTrilha) {
        if (statusTrilha(r, f.trilhaStatus) !== f.statusTrilha) return false;
      }
      return true;
    });
  }

  function card(label, valor) {
    return (
      '<div class="totais-card"><span class="label">' +
      label +
      '</span><span class="valor">' +
      valor +
      "</span></div>"
    );
  }

  function renderCobertura() {
    const cob = base && base.meta && Array.isArray(base.meta.cobertura_por_ano)
      ? base.meta.cobertura_por_ano
      : null;
    if (!cob || !cob.length) {
      // deriva da base atual
      const map = {};
      for (const r of base.registros) {
        const a = anoDe(r);
        if (!a) continue;
        if (!map[a]) map[a] = { ano: a, registros: 0, soma: 0, meses: new Set() };
        map[a].registros += 1;
        const v = valorCentavos(r);
        if (v !== null) map[a].soma += v;
        const c = competenciaDe(r);
        if (c) map[a].meses.add(c);
      }
      const anos = Object.keys(map).sort();
      el.coberturaGrid.innerHTML = anos
        .map((a) => {
          const m = map[a];
          const meses = Array.from(m.meses).sort();
          return (
            card("Exercício " + a, m.registros + " regs") +
            card("Soma " + a, formatarBRL(m.soma)) +
            card(
              "Meses " + a,
              meses.length ? meses.map((x) => x.slice(5)).join(", ") : "—"
            )
          );
        })
        .join("");
      return;
    }
    el.coberturaGrid.innerHTML = cob
      .map((c) => {
        const falt = Array.isArray(c.meses_ausentes_no_recorte)
          ? c.meses_ausentes_no_recorte
          : [];
        const presentes = Array.isArray(c.competencias_presentes)
          ? c.competencias_presentes
          : [];
        return (
          card("Exercício " + c.ano, (c.registros || 0) + " regs") +
          card("Soma " + c.ano, formatarBRL(c.soma_valor_centavos || 0)) +
          card(
            "Presentes " + c.ano,
            presentes.length
              ? presentes.map((x) => String(x).slice(5)).join(", ")
              : "nenhum"
          ) +
          card(
            "Ausentes " + c.ano,
            falt.length ? falt.map((x) => String(x).slice(5)).join(", ") : "nenhum"
          )
        );
      })
      .join("");
  }

  function linkHtml(url, rotulo) {
    if (!url) return "";
    const u = String(url);
    if (!/^https?:\/\//i.test(u)) {
      return escapeHtml(rotulo || u);
    }
    const texto = rotulo || u;
    return (
      '<a href="' +
      escapeHtml(u) +
      '" target="_blank" rel="noopener noreferrer">' +
      escapeHtml(String(texto)) +
      "</a>"
    );
  }

  function formatarNumeroIndicador(k, v) {
    if (typeof v === "number" && /centavos|_centavos$|_pct$|hhi_/i.test(k)) {
      if (/centavos/i.test(k)) return formatarBRL(v);
      return String(v);
    }
    if (v != null && typeof v === "object") {
      return JSON.stringify(v);
    }
    return v == null ? "—" : String(v);
  }

  function renderIndicadores() {
    const lista = [];
    if (base && Array.isArray(base.meta && base.meta.indicadores)) {
      lista.push(...base.meta.indicadores);
    }
    if (base && Array.isArray(base.indicadores)) {
      lista.push(...base.indicadores);
    }
    if (Array.isArray(indicadoresExternos)) {
      lista.push(...indicadoresExternos);
    }
    if (!lista.length) {
      el.indicadores.hidden = true;
      el.indicadoresContagem.hidden = true;
      el.indicadoresConteudo.innerHTML = "";
      return;
    }
    el.indicadores.hidden = false;
    el.indicadoresContagem.hidden = false;
    el.indicadoresContagem.textContent =
      lista.length +
      " indicador(es) carregado(s)" +
      (lista.length === 8 ? " (conjunto completo esperado)." : ".");
    el.indicadoresConteudo.innerHTML =
      '<ul class="lista-fontes">' +
      lista
        .map((ind) => {
          if (!ind || typeof ind !== "object") return "";
          const nome = escapeHtml(ind.nome || ind.titulo || ind.id || "indicador");
          const metaParts = [];
          if (ind.valor) metaParts.push(String(ind.valor));
          if (ind.status && !ind.valor) metaParts.push(String(ind.status));
          if (ind.classificacao && !(ind.valor || "").includes(String(ind.classificacao))) {
            metaParts.push(String(ind.classificacao));
          }
          const cab =
            metaParts.length
              ? " <span class='badge badge-neutro'>" +
                escapeHtml(metaParts.join(" · ")) +
                "</span>"
              : "";
          let nums = "";
          if (ind.numeros && typeof ind.numeros === "object") {
            nums =
              '<dl class="dl-grid" style="margin-top:0.45rem">' +
              Object.keys(ind.numeros)
                .map(function (k) {
                  return (
                    "<dt>" +
                    escapeHtml(k) +
                    "</dt><dd>" +
                    escapeHtml(formatarNumeroIndicador(k, ind.numeros[k])) +
                    "</dd>"
                  );
                })
                .join("") +
              "</dl>";
          } else if (ind.valor_exibicao) {
            nums = "<div>" + escapeHtml(String(ind.valor_exibicao)) + "</div>";
          }
          const fontes = Array.isArray(ind.fontes_lista) ? ind.fontes_lista : null;
          let fonteHtml = "";
          if (fontes && fontes.length) {
            fonteHtml =
              "<div>Fontes: " +
              fontes
                .map(function (f) {
                  if (!f) return "";
                  return linkHtml(f.url, f.nome || f.url) || escapeHtml(f.nome || "");
                })
                .filter(Boolean)
                .join(" · ") +
              "</div>";
          } else {
            fonteHtml =
              "<div>Fonte: " +
              (ind.fonte_url
                ? linkHtml(ind.fonte_url, ind.fonte || ind.fonte_url)
                : ind.fonte
                  ? escapeHtml(String(ind.fonte))
                  : '<span class="empty-inline">sem fonte</span>') +
              "</div>";
          }
          const metodo = ind.metodo
            ? "<div class='hint' style='margin:0.35rem 0 0'>" +
              escapeHtml(String(ind.metodo)) +
              "</div>"
            : "";
          const lim =
            Array.isArray(ind.limitacoes) && ind.limitacoes.length
              ? "<ul class='hint'>" +
                ind.limitacoes
                  .map(function (L) {
                    return "<li>" + escapeHtml(String(L)) + "</li>";
                  })
                  .join("") +
                "</ul>"
              : "";
          return (
            "<li><strong>" +
            nome +
            "</strong>" +
            cab +
            nums +
            fonteHtml +
            metodo +
            lim +
            "</li>"
          );
        })
        .join("") +
      "</ul>";
  }

  function camadaCard(item, classe) {
    const valor = formatarBRL(item.valor_centavos);
    const fonte = item.fonte ? linkHtml(item.fonte, "fonte") : "";
    return (
      '<div class="totais-card camada-card ' +
      (classe || "") +
      '"><span class="label">' +
      escapeHtml(item.marcador || "") +
      '</span><span class="valor">' +
      valor +
      '</span><span class="sub">' +
      escapeHtml(item.rotulo || "") +
      (item.status ? " · status: " + escapeHtml(String(item.status)) : "") +
      (item.esfera ? " · esfera: " + escapeHtml(String(item.esfera)) : "") +
      (fonte ? " · " + fonte : "") +
      "</span></div>"
    );
  }

  function renderRioDoce() {
    const rd =
      cruzamentosPayload && cruzamentosPayload.trilha_rio_doce_samarco
        ? cruzamentosPayload.trilha_rio_doce_samarco
        : null;
    if (!rd || typeof rd !== "object") {
      el.rioDoce.hidden = true;
      el.rioDoceConteudo.innerHTML = "";
      return;
    }
    el.rioDoce.hidden = false;
    const recon = rd.reconciliado_com_relatorio
      ? "<p class='meta-fonte' style='display:block'>Reconciliado com relatório: <code>" +
        escapeHtml(String(rd.reconciliado_com_relatorio)) +
        "</code> (conferir também <code>RIO-DOCE.md</code> no repositório).</p>"
      : "<p class='hint'>Campo <code>reconciliado_com_relatorio</code> ausente nesta carga.</p>";

    const camadas = Array.isArray(rd.camadas_separadas_nao_somaveis)
      ? rd.camadas_separadas_nao_somaveis
      : [];
    const grupos = {
      teto: [],
      credito: [],
      execucao: [],
      fora: [],
      outros: [],
    };
    camadas.forEach(function (c) {
      const m = String(c.marcador || "");
      if (m.indexOf("teto") === 0 || m.indexOf("plano_") === 0 || m.indexOf("autorizado_") === 0) {
        grupos.teto.push(c);
      } else if (m.indexOf("credito_") === 0) {
        grupos.credito.push(c);
      } else if (
        m.indexOf("executado_") === 0 ||
        m.indexOf("empenhado_") === 0 ||
        m.indexOf("parcela_estadual") === 0
      ) {
        grupos.execucao.push(c);
      } else if (m.indexOf("valor_documentado_aplicado_fora") === 0) {
        grupos.fora.push(c);
      } else {
        grupos.outros.push(c);
      }
    });

    function blocoGrupo(titulo, nota, itens, classe) {
      if (!itens.length) return "";
      return (
        '<div class="camada-grupo"><h3>' +
        escapeHtml(titulo) +
        "</h3><p class='camada-nota'>" +
        nota +
        '</p><div class="totais-grid">' +
        itens.map(function (c) {
          return camadaCard(c, classe);
        }).join("") +
        "</div></div>"
      );
    }

    const resumo = rd.resumo_financeiro || {};
    const notaZero =
      resumo.criterio_nao_soma_desvio
        ? "<p class='aviso-etica' style='margin:0.75rem 0'>" +
          escapeHtml(String(resumo.criterio_nao_soma_desvio)) +
          "</p>"
        : "";

    const div = rd.divergencia_classificacao_frdc || {};
    const blocoDiv =
      "<div class='detalhe-bloco' style='margin:0.75rem 0'><h3>Divergência de classificação (FRDC × 899/0200)</h3>" +
      "<p>" +
      escapeHtml(div.resumo || "") +
      "</p>" +
      '<dl class="dl-grid">' +
      "<dt>imputa_desvio</dt><dd>" +
      escapeHtml(String(div.imputa_desvio)) +
      "</dd>" +
      "<dt>pago_frdc_centavos</dt><dd>" +
      formatarBRL(div.pago_frdc_centavos || 0) +
      " <span class='hint'>(zero = sem ocorrência marcada FRDC na base; não prova inexistência de fato)</span></dd>" +
      "<dt>pago_899_0200_centavos</dt><dd>" +
      formatarBRL(div.pago_899_0200_centavos || 0) +
      "</dd>" +
      "<dt>qtd_registros_899_0200</dt><dd>" +
      escapeHtml(String(div.qtd_registros_899_0200 != null ? div.qtd_registros_899_0200 : "—")) +
      "</dd>" +
      "</dl></div>";

    const focos = Array.isArray(rd.empenhos_em_foco_sem_imputacao)
      ? rd.empenhos_em_foco_sem_imputacao
      : [];
    const blocoFoco =
      "<div class='camada-grupo'><h3>Empenhos em foco (lacunas, sem imputação)</h3>" +
      focos
        .map(function (e) {
          return (
            '<div class="empenho-foco"><h4>Empenho ' +
            escapeHtml(e.empenho || "—") +
            " · " +
            badgeStatus(
              e.classificacao === "lacuna" ? "ausente" : e.classificacao || "nao_avaliada"
            ) +
            "</h4>" +
            '<dl class="dl-grid">' +
            [
              ["Fornecedor", e.fornecedor],
              ["CNPJ", mascararDocumento(e.cnpj)],
              ["Valor pago", formatarBRL(e.valor_pago_centavos)],
              ["Competência TCE-ES", e.competencia_tcees],
              ["Fonte", e.fonte],
              ["Elemento", e.elemento_despesa],
              ["Ação", e.acao_orcamentaria],
            ]
              .map(function (pair) {
                return (
                  "<dt>" +
                  escapeHtml(pair[0]) +
                  "</dt><dd>" +
                  escapeHtml(pair[1] == null ? "—" : String(pair[1])) +
                  "</dd>"
                );
              })
              .join("") +
            "</dl><p>" +
            escapeHtml(e.analise || "") +
            "</p></div>"
          );
        })
        .join("") +
      "</div>";

    const lacunas = Array.isArray(rd.lacunas_para_fechamento_probatorio)
      ? rd.lacunas_para_fechamento_probatorio
      : [];
    const blocoLacunas =
      "<div class='detalhe-bloco'><h3>Lacunas para fechamento probatório</h3><ul>" +
      lacunas
        .map(function (L) {
          return "<li>" + escapeHtml(typeof L === "string" ? L : JSON.stringify(L)) + "</li>";
        })
        .join("") +
      "</ul></div>";

    const gov = rd.governanca_e_marcos_normativos || {};
    const linksGov = [
      ["Plano municipal MS", gov.url_plano_municipal_ms],
      ["Decreto / acordo (texto)", null],
    ]
      .map(function (pair) {
        return pair[1]
          ? "<li>" + escapeHtml(pair[0]) + ": " + linkHtml(pair[1]) + "</li>"
          : "";
      })
      .join("");
    const portarias = Array.isArray(gov.portarias_repasse_fns)
      ? gov.portarias_repasse_fns
      : [];
    const linksPort =
      "<ul>" +
      portarias
        .map(function (p) {
          if (!p || typeof p !== "object") {
            return "<li>" + escapeHtml(String(p)) + "</li>";
          }
          const rot =
            (p.numero || p.portaria || p.nome || "portaria") +
            (p.valor_centavos != null ? " · " + formatarBRL(p.valor_centavos) : "");
          return (
            "<li>" +
            escapeHtml(String(rot)) +
            (p.url ? ": " + linkHtml(p.url) : "") +
            "</li>"
          );
        })
        .join("") +
      linksGov +
      "</ul>";

    const repasses = Array.isArray(rd.repasses_fns_detalhados)
      ? rd.repasses_fns_detalhados
      : [];
    const blocoRepasses =
      "<div class='detalhe-bloco'><h3>Créditos FNS detalhados (evidências)</h3>" +
      (repasses.length
        ? '<div class="table-scroll"><table><thead><tr><th>Ano</th><th>Ação</th><th>Portaria</th><th>Conta</th><th>Valor</th><th>Origem</th></tr></thead><tbody>' +
          repasses
            .map(function (r) {
              const tr = r.trilha_origem || {};
              return (
                "<tr><td>" +
                escapeHtml(String(r.ano || "")) +
                "</td><td>" +
                escapeHtml(String(r.acao_id || "")) +
                "</td><td>" +
                escapeHtml(String(r.portaria_ms || "")) +
                "</td><td>" +
                escapeHtml(String(r.conta_corrente || "")) +
                "</td><td class='valor-num'>" +
                formatarBRL(r.valor_liquido_centavos) +
                "</td><td>" +
                (tr.url_publica ? linkHtml(tr.url_publica, "FNS") : "") +
                (tr.url_api ? " · " + linkHtml(tr.url_api, "API") : "") +
                "</td></tr>"
              );
            })
            .join("") +
          "</tbody></table></div>"
        : '<p class="empty-inline">Sem repasses_fns_detalhados.</p>') +
      "</div>";

    el.rioDoceConteudo.innerHTML =
      recon +
      blocoGrupo(
        "1. Teto, plano e autorização (previstos/aprovados — não são crédito bancário)",
        "Medidas distintas do crédito FNS e da execução sob marcador.",
        grupos.teto,
        "previsto"
      ) +
      blocoGrupo(
        "2. Créditos FNS efetivos (contas segregadas)",
        "Valores creditados ao FMS; não some com teto nem com execução.",
        grupos.credito,
        "credito"
      ) +
      blocoGrupo(
        "3. Execução sob marcador (empenho/pagamento municipal)",
        "Marcadores TCE-ES / PortalTP. Zero em FRDC ou 0100 = sem ocorrência na base, não prova de inexistência factual.",
        grupos.execucao,
        "execucao"
      ) +
      blocoGrupo(
        "4. Aplicação fora da finalidade comprovada",
        "Só entra valor com vínculo documental simultâneo de finalidade e gasto incompatível. R$ 0,00 aqui não significa que não haja lacunas.",
        grupos.fora,
        "fora"
      ) +
      (grupos.outros.length
        ? blocoGrupo("Outras camadas", "Demais marcadores do JSON.", grupos.outros, "")
        : "") +
      notaZero +
      blocoDiv +
      "<div class='detalhe-bloco'><h3>Marcos e portarias</h3>" +
      linksPort +
      "<p class='hint'>" +
      escapeHtml(gov.regra_remanejamento_vigente || "") +
      "</p><p class='hint'>" +
      escapeHtml(gov.orientacao_contabil_tcees || "") +
      "</p></div>" +
      blocoRepasses +
      blocoFoco +
      blocoLacunas;
  }

  function renderMobiliario() {
    const mob =
      cruzamentosPayload && cruzamentosPayload.pista_mobiliario_2021_2024
        ? cruzamentosPayload.pista_mobiliario_2021_2024
        : null;
    if (!mob || typeof mob !== "object") {
      el.mobiliario.hidden = true;
      el.mobiliarioConteudo.innerHTML = "";
      return;
    }
    el.mobiliario.hidden = false;
    const candidatos = Array.isArray(mob.candidatos_atas_e_contratos)
      ? mob.candidatos_atas_e_contratos
      : [];
    const elos = Array.isArray(mob.elos_nao_publicados) ? mob.elos_nao_publicados : [];
    const patrimonio = Array.isArray(mob.resumo_patrimonio_bens_moveis_fms)
      ? mob.resumo_patrimonio_bens_moveis_fms
      : [];

    const htmlCab =
      "<p><strong>status_investigacao:</strong> " +
      escapeHtml(String(mob.status_investigacao || "—")) +
      "</p><p class='hint'>" +
      escapeHtml(String(mob.aviso || "")) +
      "</p><p class='hint'>" +
      escapeHtml(String(mob.distincao_destino_vs_entrega_logistica || "")) +
      "</p>" +
      '<form class="mobiliario-busca" id="form-mobiliario">' +
      "<label>Texto (objeto/fornecedor)<input type='search' id='mob-q' placeholder='ex.: mesa, cadeira, elevoni' /></label>" +
      "<label>Ano<select id='mob-ano'><option value=''>Todos</option></select></label>" +
      "<label>Vínculo<select id='mob-vinculo'><option value=''>Todos</option></select></label>" +
      '<button type="submit" class="btn btn-primary">Filtrar candidatos</button>' +
      "</form>" +
      '<div id="mob-lista"></div>' +
      "<div class='detalhe-bloco' style='margin-top:0.75rem'><h3>Resumo patrimonial FMS (bens móveis)</h3>" +
      (patrimonio.length
        ? '<div class="table-scroll"><table><thead><tr><th>Ano</th><th>Registros mobiliário FMS</th><th>Soma</th><th>Fonte</th></tr></thead><tbody>' +
          patrimonio
            .map(function (p) {
              return (
                "<tr><td>" +
                escapeHtml(String(p.ano || "")) +
                "</td><td>" +
                escapeHtml(String(p.registros_mobiliario_fms || 0)) +
                "</td><td class='valor-num'>" +
                formatarBRL(p.soma_valor_mobiliario_fms_centavos) +
                "</td><td>" +
                (p.url_publica ? linkHtml(p.url_publica, "PortalTP") : "") +
                "</td></tr>"
              );
            })
            .join("") +
          "</tbody></table></div>"
        : '<p class="empty-inline">Sem resumo_patrimonio_bens_moveis_fms.</p>') +
      "</div>" +
      "<div class='detalhe-bloco'><h3>Elos não publicados (limitações)</h3><ul>" +
      elos
        .map(function (L) {
          return "<li>" + escapeHtml(typeof L === "string" ? L : JSON.stringify(L)) + "</li>";
        })
        .join("") +
      "</ul></div>";

    el.mobiliarioConteudo.innerHTML = htmlCab;

    const anos = Array.from(
      new Set(
        candidatos
          .map(function (c) {
            return c.ano;
          })
          .filter(Boolean)
      )
    ).sort();
    const vinculos = Array.from(
      new Set(
        candidatos
          .map(function (c) {
            return c.vinculo_saude;
          })
          .filter(Boolean)
      )
    ).sort();
    const selAno = document.getElementById("mob-ano");
    const selVin = document.getElementById("mob-vinculo");
    anos.forEach(function (a) {
      const o = document.createElement("option");
      o.value = String(a);
      o.textContent = String(a);
      selAno.appendChild(o);
    });
    vinculos.forEach(function (v) {
      const o = document.createElement("option");
      o.value = String(v);
      o.textContent = String(v);
      selVin.appendChild(o);
    });

    function pintarLista() {
      const q = (document.getElementById("mob-q").value || "").trim().toLowerCase();
      const ano = selAno.value;
      const vin = selVin.value;
      const filtrados = candidatos.filter(function (c) {
        if (ano && String(c.ano) !== ano) return false;
        if (vin && String(c.vinculo_saude) !== vin) return false;
        if (q) {
          const blob = (
            String(c.objeto || "") +
            " " +
            String(c.fornecedor_nome || "") +
            " " +
            String(c.processo || "") +
            " " +
            String(c.numero || "")
          ).toLowerCase();
          if (blob.indexOf(q) === -1) return false;
        }
        return true;
      });
      const pages = Math.max(1, Math.ceil(filtrados.length / MOB_PAGE));
      if (mobiliarioPagina > pages) mobiliarioPagina = pages;
      const start = (mobiliarioPagina - 1) * MOB_PAGE;
      const slice = filtrados.slice(start, start + MOB_PAGE);
      const lista = document.getElementById("mob-lista");
      lista.innerHTML =
        "<p class='hint'>" +
        filtrados.length +
        " candidato(s) · página " +
        mobiliarioPagina +
        "/" +
        pages +
        " (origem: candidatos_atas_e_contratos)</p>" +
        (slice.length
          ? slice
              .map(function (c) {
                const tr = c.trilha_origem || {};
                return (
                  '<div class="empenho-foco candidato-item"><strong>' +
                  escapeHtml(String(c.tipo_instrumento || "instrumento")) +
                  " " +
                  escapeHtml(String(c.numero || "")) +
                  " · " +
                  escapeHtml(String(c.ano || "")) +
                  "</strong>" +
                  '<dl class="dl-grid">' +
                  [
                    ["UG", c.unidade_gestora],
                    ["Vínculo saúde", c.vinculo_saude],
                    ["Processo", c.processo],
                    ["Fornecedor", c.fornecedor_nome],
                    ["Documento", mascararDocumento(c.fornecedor_documento)],
                    ["Valor", formatarBRL(c.valor_centavos)],
                    ["Objeto", c.objeto],
                  ]
                    .map(function (pair) {
                      return (
                        "<dt>" +
                        escapeHtml(pair[0]) +
                        "</dt><dd>" +
                        escapeHtml(pair[1] == null ? "—" : String(pair[1])) +
                        "</dd>"
                      );
                    })
                    .join("") +
                  "</dl><div>Origem: " +
                  (tr.url_publica ? linkHtml(tr.url_publica, "página") : "") +
                  (tr.url_api ? " · " + linkHtml(tr.url_api, "API") : "") +
                  "</div></div>"
                );
              })
              .join("")
          : '<p class="empty-inline">Nenhum candidato com o filtro atual.</p>') +
        (pages > 1
          ? '<div class="filtros-acoes"><button type="button" class="btn btn-secondary" id="mob-prev"' +
            (mobiliarioPagina <= 1 ? " disabled" : "") +
            '>Anterior</button><button type="button" class="btn btn-secondary" id="mob-next"' +
            (mobiliarioPagina >= pages ? " disabled" : "") +
            ">Próxima</button></div>"
          : "");
      const prev = document.getElementById("mob-prev");
      const next = document.getElementById("mob-next");
      if (prev) {
        prev.addEventListener("click", function () {
          if (mobiliarioPagina > 1) {
            mobiliarioPagina -= 1;
            pintarLista();
          }
        });
      }
      if (next) {
        next.addEventListener("click", function () {
          if (mobiliarioPagina < pages) {
            mobiliarioPagina += 1;
            pintarLista();
          }
        });
      }
    }

    document.getElementById("form-mobiliario").addEventListener("submit", function (ev) {
      ev.preventDefault();
      mobiliarioPagina = 1;
      pintarLista();
    });
    pintarLista();
  }

  function renderCruzamentosDedicados() {
    renderIndicadores();
    renderRioDoce();
    renderMobiliario();
  }

  function renderTotais(regs) {
    let soma = 0;
    let comValor = 0;
    let semValor = 0;
    let positivos = 0;
    let negativos = 0;
    const porAno = {};
    const porTipo = {};
    for (const r of regs) {
      const v = valorCentavos(r);
      const a = anoDe(r) || "sem-ano";
      if (!porAno[a]) porAno[a] = { n: 0, soma: 0 };
      porAno[a].n += 1;
      const tipo = r.tipo_valor_pago || "ausente";
      if (!porTipo[tipo]) porTipo[tipo] = 0;
      if (v === null) {
        semValor += 1;
        continue;
      }
      comValor += 1;
      soma += v;
      porAno[a].soma += v;
      porTipo[tipo] += v;
      if (v >= 0) positivos += v;
      else negativos += v;
    }
    el.totaisGrid.innerHTML = [
      card("Soma assinada", formatarBRL(soma)),
      card("Créditos (≥ 0)", formatarBRL(positivos)),
      card("Débitos (&lt; 0)", formatarBRL(negativos)),
      card("Com valor", String(comValor)),
      card("Sem valor_centavos", String(semValor)),
      card("Linhas filtradas", String(regs.length)),
    ].join("");

    const anosHtml = Object.keys(porAno)
      .sort()
      .map(
        (a) =>
          card("Filtrado " + a, porAno[a].n + " · " + formatarBRL(porAno[a].soma))
      )
      .join("");
    const tiposHtml = Object.keys(porTipo)
      .sort()
      .map(
        (t) =>
          card(
            TIPO_VALOR_LABEL[t] || t,
            formatarBRL(porTipo[t])
          )
      )
      .join("");
    el.totaisPorAno.innerHTML = anosHtml + tiposHtml;
  }

  function renderEvolucao(regs) {
    const map = new Map();
    for (const r of regs) {
      const c = competenciaDe(r) || "sem-competência";
      const v = valorCentavos(r);
      if (!map.has(c)) map.set(c, 0);
      if (v !== null) map.set(c, map.get(c) + v);
    }
    const keys = Array.from(map.keys()).sort();
    if (!keys.length) {
      el.chart.innerHTML =
        '<p class="empty-inline">Sem competências para exibir.</p>';
      return;
    }
    const vals = keys.map((k) => map.get(k));
    const maxAbs = Math.max(1, ...vals.map((v) => Math.abs(v)));
    el.chart.innerHTML = keys
      .map((k, i) => {
        const v = vals[i];
        const h = Math.max(2, Math.round((Math.abs(v) / maxAbs) * 140));
        return (
          '<div class="bar-col">' +
          '<div class="bar" style="height:' +
          h +
          'px" title="' +
          escapeHtml(k) +
          ": " +
          formatarBRL(v) +
          '"></div>' +
          '<span class="bar-val">' +
          formatarBRL(v) +
          "</span>" +
          '<span class="bar-label">' +
          escapeHtml(k) +
          "</span>" +
          "</div>"
        );
      })
      .join("");
  }

  function badgeStatus(status) {
    const m = STATUS_META[status] || STATUS_META.nao_avaliada;
    return (
      '<span class="badge ' + m.badge + '">' + escapeHtml(m.label) + "</span>"
    );
  }

  function resumoLacunas(r) {
    const items = [];
    for (const t of TRILHAS) {
      const st = statusTrilha(r, t.key);
      if (trilhaTemLacuna(st) || st === "divergencia_documentada") {
        items.push(
          '<li><span class="badge ' +
            (STATUS_META[st] || STATUS_META.nao_avaliada).badge +
            '">' +
            escapeHtml(t.label.split(" ")[0]) +
            ": " +
            escapeHtml((STATUS_META[st] || {}).label || st) +
            "</span></li>"
        );
      }
    }
    const lacunas = Array.isArray(r.lacunas) ? r.lacunas : [];
    for (const L of lacunas.slice(0, 2)) {
      items.push(
        '<li><span class="badge badge-ausente">' +
          escapeHtml(String(L)) +
          "</span></li>"
      );
    }
    if (!items.length) {
      return '<span class="empty-inline">Sem trilha avaliada</span>';
    }
    return '<ul class="lista-lacunas">' + items.join("") + "</ul>";
  }

  function renderPaginacao(total) {
    const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    if (paginaAtual > pages) paginaAtual = pages;
    if (total <= PAGE_SIZE) {
      el.paginacao.innerHTML =
        '<p class="hint" style="margin:0">Exibindo todos os ' +
        total +
        " registro(s).</p>";
      return;
    }
    const prevDisabled = paginaAtual <= 1 ? " disabled" : "";
    const nextDisabled = paginaAtual >= pages ? " disabled" : "";
    el.paginacao.innerHTML =
      '<div class="filtros-acoes" style="margin-bottom:0.5rem">' +
      '<button type="button" class="btn btn-secondary" id="pag-prev"' +
      prevDisabled +
      ">Anterior</button>" +
      "<span class='hint' style='margin:0'>Página " +
      paginaAtual +
      " / " +
      pages +
      " (" +
      PAGE_SIZE +
      " por página)</span>" +
      '<button type="button" class="btn btn-secondary" id="pag-next"' +
      nextDisabled +
      ">Próxima</button>" +
      "</div>";
    const prev = document.getElementById("pag-prev");
    const next = document.getElementById("pag-next");
    if (prev) {
      prev.addEventListener("click", function () {
        if (paginaAtual > 1) {
          paginaAtual -= 1;
          renderTabela(filtradosCache);
        }
      });
    }
    if (next) {
      next.addEventListener("click", function () {
        if (paginaAtual < pages) {
          paginaAtual += 1;
          renderTabela(filtradosCache);
        }
      });
    }
  }

  function renderTabela(regs) {
    filtradosCache = regs;
    el.contagem.textContent =
      regs.length +
      " linha(s) na visão atual (valores declarados por referência mensal).";
    renderPaginacao(regs.length);
    if (!regs.length) {
      el.tbody.innerHTML =
        '<tr><td colspan="8" class="empty-inline">Nenhum registro com os filtros atuais.</td></tr>';
      return;
    }
    const start = (paginaAtual - 1) * PAGE_SIZE;
    const slice = regs.slice(start, start + PAGE_SIZE);
    el.tbody.innerHTML = slice
      .map((r, idx) => {
        const id = r.id != null ? String(r.id) : "idx-" + (start + idx);
        const sel = id === selecionadoId ? " selecionado" : "";
        const tipo =
          r.tipo_valor_pago != null && r.tipo_valor_pago !== ""
            ? TIPO_VALOR_LABEL[r.tipo_valor_pago] || String(r.tipo_valor_pago)
            : "—";
        return (
          "<tr class='" +
          sel +
          "' data-id='" +
          escapeHtml(id) +
          "'>" +
          "<td>" +
          escapeHtml(competenciaDe(r) || "—") +
          "</td>" +
          "<td>" +
          escapeHtml(r.credor || "—") +
          "</td>" +
          "<td>" +
          escapeHtml(r.empenho || "—") +
          "</td>" +
          "<td>" +
          escapeHtml(mascararDocumento(r.cnpj_cpf)) +
          "</td>" +
          '<td class="valor-num">' +
          formatarBRL(valorCentavos(r)) +
          "</td>" +
          "<td>" +
          escapeHtml(tipo) +
          "</td>" +
          "<td>" +
          resumoLacunas(r) +
          "</td>" +
          '<td><button type="button" class="btn btn-secondary btn-detalhe" data-id="' +
          escapeHtml(id) +
          '">Trilhas</button></td>' +
          "</tr>"
        );
      })
      .join("");
  }

  function renderFontes(regs) {
    const seen = new Set();
    const items = [];
    const limite = Math.min(regs.length, 5000);
    for (let i = 0; i < limite; i++) {
      const r = regs[i];
      const f = r.fonte;
      if (!f || typeof f !== "object") continue;
      const url = f.url ? String(f.url) : "";
      const titulo = f.titulo ? String(f.titulo) : "";
      const key = url + "||" + titulo;
      if (seen.has(key)) continue;
      seen.add(key);
      const meta = [f.orgao, f.tipo].filter(Boolean).map(String).join(" · ");
      items.push(
        "<li>" +
          (titulo ? "<strong>" + escapeHtml(titulo) + "</strong> " : "") +
          (url
            ? '<a href="' +
              escapeHtml(url) +
              '" target="_blank" rel="noopener noreferrer">' +
              escapeHtml(url) +
              "</a>"
            : '<span class="empty-inline">sem URL</span>') +
          (meta
            ? "<br /><span class='hint' style='margin:0'>" +
              escapeHtml(meta) +
              "</span>"
            : "") +
          "</li>"
      );
    }
    el.listaFontes.innerHTML = items.length
      ? items.join("")
      : '<li class="empty-inline">Nenhuma fonte declarada nos registros filtrados.</li>';
  }

  function renderEvidencias(list) {
    if (!list.length) {
      return '<p class="empty-inline">Sem evidências anexadas nesta trilha.</p>';
    }
    return (
      '<ul class="evidencias">' +
      list
        .map((ev) => {
          const tipo = ev.tipo ? escapeHtml(String(ev.tipo)) : "evidência";
          const trecho = ev.trecho ? escapeHtml(String(ev.trecho)) : "";
          const data = ev.data ? escapeHtml(String(ev.data)) : "";
          const url = ev.url ? String(ev.url) : "";
          return (
            '<li class="evidencia">' +
            "<div><strong>" +
            tipo +
            "</strong>" +
            (data ? " · " + data : "") +
            "</div>" +
            (trecho ? "<div>" + trecho + "</div>" : "") +
            (url
              ? '<div><a href="' +
                escapeHtml(url) +
                '" target="_blank" rel="noopener noreferrer">' +
                escapeHtml(url) +
                "</a></div>"
              : "") +
            "</li>"
          );
        })
        .join("") +
      "</ul>"
    );
  }

  function renderDetalhe(reg) {
    if (!reg) {
      el.detalhe.hidden = true;
      return;
    }
    el.detalhe.hidden = false;
    const campos = [
      ["ID", reg.id],
      ["Competência", competenciaDe(reg) || "—"],
      ["Data pagamento", reg.data_pagamento == null ? "ausente na fonte" : reg.data_pagamento],
      ["Credor", reg.credor],
      ["CNPJ/CPF (mascarado)", mascararDocumento(reg.cnpj_cpf)],
      ["Documento", reg.documento == null ? "ausente na fonte" : reg.documento],
      [
        "Modalidade",
        reg.modalidade != null && reg.modalidade !== ""
          ? MODALIDADE_LABEL[reg.modalidade] || reg.modalidade
          : "—",
      ],
      ["Valor declarado", formatarBRL(valorCentavos(reg))],
    ];
    for (const [k, label] of CAMPOS_OPCIONAIS) {
      if (reg[k] != null && reg[k] !== "") {
        const val =
          k === "tipo_valor_pago"
            ? TIPO_VALOR_LABEL[reg[k]] || reg[k]
            : reg[k];
        campos.push([label, val]);
      }
    }
    const dl =
      '<dl class="dl-grid">' +
      campos
        .map(
          ([k, v]) =>
            "<dt>" +
            escapeHtml(k) +
            "</dt><dd>" +
            escapeHtml(v == null || v === "" ? "—" : String(v)) +
            "</dd>"
        )
        .join("") +
      "</dl>";

    const fonte = reg.fonte && typeof reg.fonte === "object" ? reg.fonte : null;
    const blocoFonte = fonte
      ? "<h3>Fonte do registro</h3>" +
        '<dl class="dl-grid">' +
        ["titulo", "url", "orgao", "tipo", "linha_csv"]
          .map((k) => {
            if (fonte[k] == null || fonte[k] === "") return "";
            const val =
              k === "url"
                ? '<a href="' +
                  escapeHtml(String(fonte[k])) +
                  '" target="_blank" rel="noopener noreferrer">' +
                  escapeHtml(String(fonte[k])) +
                  "</a>"
                : escapeHtml(String(fonte[k]));
            return "<dt>" + escapeHtml(k) + "</dt><dd>" + val + "</dd>";
          })
          .join("") +
        "</dl>"
      : "<h3>Fonte do registro</h3><p class='empty-inline'>Não informada.</p>";

    const trilhasHtml = TRILHAS.map((t) => {
      const tr = obterTrilha(reg, t.key);
      const extra =
        t.key === "contratacao_direta" && tr.justificativa
          ? "<p><strong>Justificativa:</strong> " +
            escapeHtml(tr.justificativa) +
            "</p>"
          : "";
      const refs =
        t.key === "pagamentos" && tr.referencias.length
          ? "<p><strong>Referências:</strong> " +
            escapeHtml(tr.referencias.map(String).join(", ")) +
            "</p>"
          : "";
      const notaDiv =
        tr.status === "divergencia_documentada"
          ? "<p class='hint'>Divergência documentada compara documentos com evidências. Isso <strong>não</strong> é conclusão de ilegalidade.</p>"
          : "";
      return (
        '<div class="trilha">' +
        '<div class="trilha-cab"><h4>' +
        escapeHtml(t.label) +
        "</h4>" +
        badgeStatus(tr.status) +
        "</div>" +
        notaDiv +
        (tr.texto
          ? "<p>" + escapeHtml(tr.texto) + "</p>"
          : '<p class="empty-inline">Sem texto descritivo (status não avaliado se a trilha foi omitida).</p>') +
        extra +
        refs +
        renderEvidencias(tr.evidencias) +
        "</div>"
      );
    }).join("");

    const lacunas = Array.isArray(reg.lacunas) ? reg.lacunas : [];
    const blocoLacunas =
      "<h3>Lacunas declaradas</h3>" +
      (lacunas.length
        ? "<ul>" +
          lacunas.map((L) => "<li>" + escapeHtml(String(L)) + "</li>").join("") +
          "</ul>"
        : '<p class="empty-inline">Nenhuma lacuna listada no registro.</p>');

    const notas = reg.notas_revisao
      ? "<h3>Notas de revisão</h3><p>" +
        escapeHtml(String(reg.notas_revisao)) +
        "</p>"
      : "";

    el.detalheConteudo.innerHTML =
      '<div class="detalhe-grid">' +
      '<div class="detalhe-bloco"><h3>Registro</h3>' +
      dl +
      "</div>" +
      '<div class="detalhe-bloco">' +
      blocoFonte +
      "</div>" +
      '<div class="detalhe-bloco"><h3>Trilhas de revisão</h3>' +
      trilhasHtml +
      "</div>" +
      '<div class="detalhe-bloco">' +
      blocoLacunas +
      notas +
      '<p class="hint" style="margin-top:0.75rem">O painel não atribui desvio nem liga registros por mera semelhança de nome.</p>' +
      "</div>" +
      "</div>";
    el.detalhe.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function acharPorId(id) {
    if (!base) return null;
    const regs = base.registros;
    for (let i = 0; i < regs.length; i++) {
      const r = regs[i];
      const rid = r.id != null ? String(r.id) : "idx-" + i;
      if (rid === id) return r;
    }
    return null;
  }

  function renderTudo() {
    const t0 = performance.now();
    const regs = filtrarRegistros();
    renderCobertura();
    renderCruzamentosDedicados();
    renderTotais(regs);
    renderEvolucao(regs);
    renderTabela(regs);
    renderFontes(regs);
    if (selecionadoId) renderDetalhe(acharPorId(selecionadoId));
    const ms = Math.round(performance.now() - t0);
    if (el.metaFonte && !el.metaFonte.hidden) {
      const extra = " · render " + ms + " ms";
      if (!/render \d+ ms/.test(el.metaFonte.textContent)) {
        el.metaFonte.innerHTML = el.metaFonte.innerHTML + extra;
      } else {
        el.metaFonte.innerHTML = el.metaFonte.innerHTML.replace(
          / · render \d+ ms/,
          extra
        );
      }
    }
  }

  function mapearItensIndicadores(itens) {
    return (itens || []).map(function (ind) {
      if (!ind || typeof ind !== "object") return ind;
      var partesValor = [];
      if (ind.status != null) partesValor.push(String(ind.status));
      if (ind.classificacao) partesValor.push(String(ind.classificacao));
      if (ind.categoria) partesValor.push(String(ind.categoria));
      return {
        id: ind.id,
        nome: ind.titulo || ind.nome || ind.id,
        titulo: ind.titulo,
        valor: partesValor.length ? partesValor.join(" · ") : ind.valor,
        status: ind.status,
        classificacao: ind.classificacao,
        numeros: ind.numeros,
        fontes_lista: Array.isArray(ind.fontes) ? ind.fontes : null,
        fonte_url:
          Array.isArray(ind.fontes) && ind.fontes[0] && ind.fontes[0].url
            ? ind.fontes[0].url
            : ind.fonte_url,
        fonte:
          Array.isArray(ind.fontes) && ind.fontes[0] && ind.fontes[0].nome
            ? ind.fontes[0].nome
            : ind.fonte,
        metodo: ind.regra || ind.metodo || ind.codigo_ocp || "",
        limitacoes: ind.limitacoes,
      };
    });
  }

  async function carregarCruzamentosJson() {
    cruzamentosPayload = null;
    indicadoresExternos = null;
    try {
      const res = await fetch("cruzamentos.json", { cache: "no-store" });
      if (!res.ok) return;
      const data = await res.json();
      cruzamentosPayload = data && typeof data === "object" ? data : null;
      const itens =
        cruzamentosPayload &&
        cruzamentosPayload.indicadores &&
        Array.isArray(cruzamentosPayload.indicadores.itens)
          ? cruzamentosPayload.indicadores.itens
          : null;
      if (itens && itens.length) {
        indicadoresExternos = mapearItensIndicadores(itens);
      }
    } catch (_) {
      cruzamentosPayload = null;
      indicadoresExternos = null;
    }
    if (indicadoresExternos) return;
    try {
      const res2 = await fetch("indicadores.json", { cache: "no-store" });
      if (!res2.ok) return;
      const data2 = await res2.json();
      const itens2 = Array.isArray(data2)
        ? data2
        : data2 && Array.isArray(data2.itens)
          ? data2.itens
          : data2 && data2.indicadores && Array.isArray(data2.indicadores.itens)
            ? data2.indicadores.itens
            : null;
      if (itens2 && itens2.length) {
        indicadoresExternos = mapearItensIndicadores(itens2);
      }
    } catch (_) {
      /* opcional */
    }
  }

  async function carregarDadosJson() {
    setEstado("ok", "Tentando carregar dados.json…");
    await carregarCruzamentosJson();
    try {
      const res = await fetch("dados.json", { cache: "no-store" });
      if (res.status === 404) {
        base = null;
        mostrarPainel(false);
        setEstado(
          "vazio",
          "Nenhum dados.json encontrado. Abra uma base local ou aguarde a coleta.",
          null
        );
        renderCruzamentosDedicados();
        return;
      }
      if (!res.ok) throw new Error("HTTP " + res.status);
      const text = await res.text();
      if (!text.trim()) {
        base = { meta: {}, registros: [] };
        origemCarga = "dados.json (vazio)";
        mostrarPainel(false);
        setEstado("vazio", "dados.json está vazio.", "Origem: dados.json");
        renderCruzamentosDedicados();
        return;
      }
      const parsed = JSON.parse(text);
      aplicarBase(parsed, "dados.json");
    } catch (err) {
      base = null;
      mostrarPainel(false);
      const msg = err && err.message ? err.message : String(err);
      if (/Failed to fetch|NetworkError|Not allowed/i.test(msg)) {
        setEstado(
          "vazio",
          "Não foi possível buscar dados.json (sirva via HTTP ou abra base local).",
          escapeHtml(msg)
        );
      } else {
        setEstado(
          "erro",
          "Falha ao ler dados.json: " + msg,
          "Use «Abrir base local» com um JSON válido."
        );
      }
      renderCruzamentosDedicados();
    }
  }

  function onFile(file) {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = function () {
      try {
        const parsed = JSON.parse(String(reader.result));
        aplicarBase(parsed, "arquivo local: " + file.name);
      } catch (err) {
        setEstado(
          "erro",
          "Arquivo JSON inválido: " + (err.message || err),
          escapeHtml(file.name)
        );
      }
    };
    reader.onerror = function () {
      setEstado("erro", "Não foi possível ler o arquivo.", escapeHtml(file.name));
    };
    reader.readAsText(file, "UTF-8");
  }

  el.fileInput.addEventListener("change", function () {
    const f = el.fileInput.files && el.fileInput.files[0];
    onFile(f);
    el.fileInput.value = "";
  });
  el.btnRecarregar.addEventListener("click", function () {
    carregarDadosJson();
  });
  el.form.addEventListener("submit", function (e) {
    e.preventDefault();
    paginaAtual = 1;
    renderTudo();
  });
  el.form.addEventListener("reset", function () {
    setTimeout(function () {
      paginaAtual = 1;
      renderTudo();
    }, 0);
  });
  el.tbody.addEventListener("click", function (e) {
    const btn = e.target.closest(".btn-detalhe");
    if (!btn) return;
    selecionadoId = btn.getAttribute("data-id");
    renderTabela(filtradosCache);
    renderDetalhe(acharPorId(selecionadoId));
  });
  el.btnFecharDetalhe.addEventListener("click", function () {
    selecionadoId = null;
    el.detalhe.hidden = true;
    renderTabela(filtradosCache);
  });

  window.PainelSaudeColatina = {
    getBase: function () {
      return base;
    },
    filtrarRegistros: filtrarRegistros,
    competenciaDe: competenciaDe,
    mascararDocumento: mascararDocumento,
    statusTrilha: statusTrilha,
  };

  carregarDadosJson();
})();
