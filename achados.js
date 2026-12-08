(function () {
  "use strict";

  const CONFIRMADAS = {
    irregularidade_confirmada: true,
    desvio_confirmado: true,
  };

  const STATUS_FASE = {
    pendente: true,
    em_conferencia: true,
    investigacao_publica: true,
    decisao_recorrivel: true,
    decisao_definitiva: true,
    desfecho_nao_verificado: true,
    confirmado_oficialmente: true,
    arquivado: true,
    encerrado: true,
  };

  const CLASSIF = {
    lacuna: true,
    indicio: true,
    divergencia_documentada: true,
    informativo: true,
    irregularidade_confirmada: true,
    desvio_confirmado: true,
  };

  let achados = [];
  let origem = "";
  let cobertura = null;
  let abaCobertura = false;
  const rotulos = {
    indicio: "Indício documentado",
    divergencia_documentada: "Divergência confirmada nos documentos",
    irregularidade_confirmada: "Irregularidade apontada por órgão de controle",
    desvio_confirmado: "Irregularidade apontada por órgão de controle",
  };

  const DOSSIES_MPES = {
    "cgm-pca25-4325-samu": "mpes.html#cgm-pca25-4325-samu",
    "cgm-pca25-3078-prime": "mpes.html#cgm-pca25-3078-prime",
    "samarco-00000812-2026": "mpes.html#samarco-00000812-2026",
    "cgm-pca25-13205-casa-homem": "mpes.html#cgm-pca25-13205-casa-homem",
    "rio-doce-classificacao-899-frdc": "mpes.html#rio-doce-classificacao-899-frdc",
    "rio-doce-empenho-0001325-2026": "mpes.html#rio-doce-empenho-0001325-2026",
    "rio-doce-empenho-0002207-2026": "mpes.html#rio-doce-empenho-0002207-2026",
    "samarco-00002206-2026": "mpes.html#rio-doce-empenho-0002207-2026",
    "samarco-00002208-2026": "mpes.html#rio-doce-empenho-0002207-2026",
    "samarco-00000872-2026": "mpes.html#samarco-00000872-2026",
    "samarco-00001904-2026": "mpes.html#samarco-00001904-2026",
    "samarco-00003383-2026": "mpes.html#samarco-00001904-2026",
    "samarco-00003724-2026": "mpes.html#samarco-00001904-2026",
    "samarco-00002567-2026": "mpes.html#samarco-00002567-2026",
    "samarco-00002123-2026": "mpes.html#samarco-00002123-2026",
    "samarco-00002550-2026": "mpes.html#samarco-00002550-2026",
    "samarco-00002549-2026": "mpes.html#samarco-00002550-2026",
    "samarco-00002548-2026": "mpes.html#samarco-00002550-2026",
    "samarco-destinacao-plano-eixo3": "mpes.html#samarco-destinacao-plano-eixo3",
    "samarco-prime-0854-2890-3847": "mpes.html#samarco-prime-0854-2890-3847",
    "samarco-00000854-2026": "mpes.html#samarco-prime-0854-2890-3847",
    "samarco-00002890-2026": "mpes.html#samarco-prime-0854-2890-3847",
    "samarco-origem-0003847-2026": "mpes.html#samarco-prime-0854-2890-3847",
    "samarco-origem-0003314-2026": "mpes.html#samarco-origem-0003314-2026",
    "samarco-origem-0000563-2026": "mpes.html#cgm-semus-auditoria-025-2023-hmsj",
    "pista-mobiliario-2021-2024": "mpes.html#pista-mobiliario-2021-2024",
    "diretas-grupo-942163c550e8": "mpes.html#cobertura-diretas-2025-2026",
    "diretas-grupo-072c44652d01": "mpes.html#cobertura-diretas-2025-2026",
    "diretas-grupo-77ca65d04329": "mpes.html#cobertura-diretas-2025-2026",
    "diretas-grupo-4750f968db37": "mpes.html#cobertura-diretas-2025-2026",
    "diretas-grupo-940da24813f8": "mpes.html#cobertura-diretas-2025-2026",
    "diretas-grupo-b3fd5c7308a2": "mpes.html#cobertura-diretas-2025-2026",
    "diretas-grupo-37e91d444495": "mpes.html#cobertura-diretas-2025-2026",
    "diretas-grupo-1a839bc6fb7b": "mpes.html#cobertura-diretas-2025-2026",
    "diretas-grupo-5123bd7c3cea": "mpes.html#cobertura-diretas-2025-2026",
    "diretas-grupo-3113807b728f": "mpes.html#cobertura-diretas-2025-2026",
    "diretas-par-efdd80ed8852": "mpes.html#cobertura-diretas-2025-2026",
    "diretas-par-7c944851ed99": "mpes.html#cobertura-diretas-2025-2026",
    "diretas-par-89d9ea6f6326": "mpes.html#cobertura-diretas-2025-2026",
    "diretas-par-0982a3bc7b3f": "mpes.html#cobertura-diretas-2025-2026",
    "diretas-par-33a31779dc3d": "mpes.html#cobertura-diretas-2025-2026",
    "cgm-semus-auditoria-025-2023-hmsj": "mpes.html#cgm-semus-auditoria-025-2023-hmsj",
    "cgm-tcees-mpes-tjes-santa-casa-hospital-dilo-2021-2025": "mpes.html#cgm-tcees-mpes-tjes-santa-casa-hospital-dilo-2021-2025",
  };

  function visivel(caso) {
    return Boolean(rotulos[caso.classificacao]) && caso.revisado === true &&
      caso.status !== "arquivado" &&
      caso.fontes.some(fonte => /^https?:\/\//i.test(fonte.url || ""));
  }

  const obter = id => document.getElementById(id);
  const dimensoes = {
    orgao: caso => caso.orgao,
    fonte: caso => caso.fonte_verba || caso.refs.fonte_marcador,
    fornecedor: caso => caso.refs.fornecedor,
  };

  function opcoesFiltros() {
    for (const [nome, valor] of Object.entries(dimensoes)) {
      const opcoes = [...new Set(achados.filter(visivel).map(valor).filter(Boolean))].sort();
      obter("filtro-" + nome).replaceChildren(new Option("Todos", ""),
        ...opcoes.map(opcao => new Option(opcao, opcao)));
    }
  }

  function periodo(caso) {
    return caso.periodo || String(caso.ano || "");
  }

  function dentroDoPeriodo(caso) {
    const inicio = obter("filtro-inicio").value;
    const fim = obter("filtro-fim").value;
    const primeiro = caso.competencia_inicio || (caso.ano ? caso.ano + "-01" : "");
    const ultimo = caso.competencia_fim || (caso.ano ? caso.ano + "-12" : "");
    return (!inicio || (ultimo && ultimo >= inicio)) && (!fim || (primeiro && primeiro <= fim));
  }

  const el = {
    estado: document.getElementById("estado-carga"),
    estadoMsg: document.getElementById("estado-mensagem"),
    metaFonte: document.getElementById("meta-fonte"),
    filtros: document.getElementById("secao-filtros"),
    form: document.getElementById("form-filtros"),
    tipo: document.getElementById("filtro-tipo"),
    status: document.getElementById("filtro-status"),
    classificacao: document.getElementById("filtro-classificacao"),
    ano: document.getElementById("filtro-ano"),
    texto: document.getElementById("filtro-texto"),
    listaSecao: document.getElementById("secao-lista"),
    lista: document.getElementById("lista-achados"),
    contagem: document.getElementById("contagem"),
    fileInput: document.getElementById("file-input"),
  };

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function linkHtml(url, rotulo) {
    if (!url) return "";
    const u = String(url);
    if (!/^https?:\/\//i.test(u)) return escapeHtml(rotulo || u);
    return (
      '<a href="' +
      escapeHtml(u) +
      '" target="_blank" rel="noopener noreferrer">' +
      escapeHtml(rotulo || u) +
      "</a>"
    );
  }

  function formatarBRL(centavos) {
    if (typeof centavos !== "number" || !Number.isFinite(centavos)) return null;
    return (centavos / 100).toLocaleString("pt-BR", {
      style: "currency",
      currency: "BRL",
    });
  }

  function setEstado(tipo, msg, meta) {
    el.estado.classList.toggle("vazio", tipo === "vazio");
    el.estado.classList.toggle("erro", tipo === "erro");
    el.estadoMsg.textContent = msg;
    if (meta) {
      el.metaFonte.hidden = false;
      el.metaFonte.innerHTML = meta;
    } else {
      el.metaFonte.hidden = true;
      el.metaFonte.textContent = "";
    }
  }

  function situacaoOficialValida(s) {
    if (!s || typeof s !== "object") return null;
    const data = s.data || s.data_verificacao || s.data_decisao || null;
    const temReconhecimento = s.reconhece_fato === true && Boolean(s.orgao && s.numero && s.url && data);
    const temIdent =
      s.orgao || s.tipo_ato || s.numero || s.url || s.url_desfecho || s.url_recurso;
    if (!temIdent && !data) return null;
    // Confirmed categories require competent decision that expressly recognizes the fact
    return {
      orgao: s.orgao || null,
      tipo_ato: s.tipo_ato || null,
      numero: s.numero || null,
      data: data,
      data_verificacao: s.data_verificacao || data,
      resultado: s.resultado || null,
      url: s.url || s.url_desfecho || null,
      url_recurso: s.url_recurso || null,
      fase: s.fase || null,
      alcance: s.alcance || null,
      reconhece_fato: temReconhecimento,
    };
  }

  function mapearConservador(raw) {
    if (!raw || typeof raw !== "object") return null;
    const id = raw.id != null ? String(raw.id) : null;
    if (!id) return null;

    let classificacao = raw.classificacao || null;
    let status = raw.status || null;
    let tipo = raw.tipo || "outro";

    if (classificacao && !CLASSIF[classificacao]) classificacao = "indicio";
    if (status && !STATUS_FASE[status]) status = "investigacao_publica";
    if (!classificacao) classificacao = "indicio";
    if (!status) status = "investigacao_publica";

    const situacao = situacaoOficialValida(raw.situacao_oficial);
    // Confirmed categories only with competent decision expressly recognizing the fact
    if (CONFIRMADAS[classificacao] || CONFIRMADAS[tipo]) {
      if (!situacao || situacao.reconhece_fato !== true) {
        classificacao = "indicio";
        if (tipo === "irregularidade_confirmada" || tipo === "desvio_confirmado") {
          tipo = "outro";
        }
        status =
          status === "confirmado_oficialmente" || status === "decisao_definitiva"
            ? "desfecho_nao_verificado"
            : status;
      }
    }

    // If reformed/archived outcome supersedes confirmation
    if (
      situacao &&
      /reformad|anulado|arquiv|improcedente|absolv/i.test(String(situacao.resultado || ""))
    ) {
      if (CONFIRMADAS[classificacao]) classificacao = "informativo";
      status = "arquivado";
    }

    const fontesRaw = Array.isArray(raw.fontes) ? raw.fontes : [];
    const fontes = fontesRaw
      .map(function (f) {
        if (!f) return null;
        if (typeof f === "string") return { titulo: f, url: null };
        return {
          titulo: f.titulo || f.nome || null,
          url: f.url || null,
        };
      })
      .filter(Boolean);

    let lacunas = [];
    if (Array.isArray(raw.lacunas)) lacunas = raw.lacunas.map(String);
    else if (raw.lacuna) lacunas = [String(raw.lacuna)];

    const evidencias = Array.isArray(raw.evidencias)
      ? raw.evidencias.filter(function (e) {
          return e && typeof e === "object";
        })
      : [];

    return {
      ...raw,
      id: id,
      titulo: raw.titulo || id,
      tipo: tipo,
      status: status,
      classificacao: classificacao,
      ano: raw.ano != null && raw.ano !== "" ? Number(raw.ano) : null,
      resumo: raw.resumo || "",
      situacao_oficial: situacao,
      evidencias: evidencias,
      lacunas: lacunas,
      lacuna: lacunas[0] || raw.lacuna || "",
      proxima_conferencia: raw.proxima_conferencia || "",
      fontes: fontes,
      processo: raw.processo || null,
      orgao: raw.orgao || null,
      refs: raw.refs && typeof raw.refs === "object" ? raw.refs : {},
      _origem: raw._origem || "desconhecida",
    };
  }

  function mesclarListas(baseList, oficialList) {
    const map = new Map();
    (baseList || []).forEach(function (a) {
      const m = mapearConservador(Object.assign({}, a, { _origem: "base" }));
      if (m) map.set(m.id, m);
    });
    (oficialList || []).forEach(function (a) {
      const m = mapearConservador(Object.assign({}, a, { _origem: "oficiais" }));
      if (!m) return;
      if (map.has(m.id)) {
        const prev = map.get(m.id);
        map.set(
          m.id,
          Object.assign({}, prev, m, {
            evidencias: [].concat(prev.evidencias || [], m.evidencias || []),
            lacunas: Array.from(
              new Set([].concat(prev.lacunas || [], m.lacunas || []))
            ),
            fontes: [].concat(prev.fontes || [], m.fontes || []),
            _origem: "base+oficiais",
          })
        );
      } else {
        map.set(m.id, m);
      }
    });
    return Array.from(map.values()).sort(function (a, b) {
      const ya = a.ano || 0;
      const yb = b.ano || 0;
      if (ya !== yb) return yb - ya;
      return String(a.titulo).localeCompare(String(b.titulo), "pt-BR");
    });
  }

  function popularAnos() {
    const anos = Array.from(
      new Set(
        achados
          .map(function (a) {
            return a.ano;
          })
          .filter(Boolean)
      )
    ).sort();
    el.ano.innerHTML =
      '<option value="">Todos</option>' +
      anos
        .map(function (a) {
          return '<option value="' + a + '">' + a + "</option>";
        })
        .join("");
  }

  function filtrar() {
    const tipo = el.tipo.value;
    const status = el.status.value;
    const clas = el.classificacao.value;
    const ano = el.ano.value;
    const q = (el.texto.value || "").trim().toLowerCase();
    return achados.filter(function (a) {
      if (!visivel(a) || !dentroDoPeriodo(a)) return false;
      for (const [nome, valor] of Object.entries(dimensoes)) {
        const selecionado = obter("filtro-" + nome).value;
        if (selecionado && selecionado !== valor(a)) return false;
      }
      if (tipo && a.tipo !== tipo) return false;
      if (status && a.status !== status) return false;
      if (clas && a.classificacao !== clas && !(clas === "irregularidade_confirmada" && a.classificacao === "desvio_confirmado")) return false;
      if (ano && String(a.ano) !== ano) return false;
      if (q) {
        const blob = (
          a.titulo +
          " " +
          a.resumo +
          " " +
          a.lacuna +
          " " +
          (a.refs && a.refs.empenho ? a.refs.empenho : "") +
          " " +
          (a.refs && a.refs.fornecedor ? a.refs.fornecedor : "")
        ).toLowerCase();
        if (blob.indexOf(q) === -1) return false;
      }
      return true;
    });
  }

  function badge(text, cls) {
    return (
      '<span class="badge ' +
      (cls || "badge-neutro") +
      '">' +
      escapeHtml(text) +
      "</span>"
    );
  }

  function classBadge(c) {
    if (c === "lacuna") return "badge-ausente";
    if (c === "indicio") return "badge-parcial";
    if (c === "divergencia_documentada") return "badge-div";
    if (CONFIRMADAS[c]) return "badge-ausente";
    return "badge-neutro";
  }

  function renderDetalhe(lista) {
    obter("detalhe-conteudo").innerHTML = lista
      .map(function (a) {
        const sit = a.situacao_oficial;
        let destaqueDesfecho = "";
        if (sit) {
          const rot =
            (sit.resultado ? String(sit.resultado) + " · " : "") +
            (sit.tipo_ato || "ato") +
            (sit.numero ? " " + sit.numero : "") +
            (sit.data || sit.data_verificacao
              ? " · " + (sit.data || sit.data_verificacao)
              : "");
          destaqueDesfecho =
            '<div class="aviso-etica" style="margin:0.5rem 0"><strong>Desfecho / situação oficial:</strong> ' +
            escapeHtml(rot) +
            (sit.orgao ? " — " + escapeHtml(String(sit.orgao)) : "") +
            (sit.fase ? " · fase: " + escapeHtml(String(sit.fase)) : "") +
            (sit.alcance ? " · alcance: " + escapeHtml(String(sit.alcance)) : "") +
            (sit.url ? " · " + linkHtml(sit.url, "documento") : "") +
            (sit.url_recurso ? " · " + linkHtml(sit.url_recurso, "desfecho ou recurso") : "") +
            (!sit.reconhece_fato
              ? " <em>(sem reconhecimento expresso de irregularidade/desvio — não eleva categoria)</em>"
              : "") +
            "</div>";
        } else if (CONFIRMADAS[a.classificacao]) {
          destaqueDesfecho =
            '<p class="hint">situacao_oficial vazia: categoria confirmada não deveria aparecer sem decisão.</p>';
        }

        const evid =
          a.evidencias && a.evidencias.length
            ? "<h4>Evidências</h4><ul class='evidencias'>" +
              a.evidencias
                .map(function (ev) {
                  return (
                    '<li class="evidencia"><div><strong>' +
                    escapeHtml(ev.tipo || "evidência") +
                    "</strong>" +
                    (ev.data ? " · " + escapeHtml(String(ev.data)) : "") +
                    "</div><div>" +
                    escapeHtml(ev.trecho || "") +
                    "</div>" +
                    (ev.url ? "<div>" + linkHtml(ev.url) + "</div>" : "") +
                    "</li>"
                  );
                })
                .join("") +
              "</ul>"
            : '<p class="empty-inline">Sem evidências estruturadas neste caso.</p>';

        const lac =
          a.lacunas && a.lacunas.length
            ? "<h4>Lacunas</h4><ul>" +
              a.lacunas
                .map(function (L) {
                  return "<li>" + escapeHtml(String(L)) + "</li>";
                })
                .join("") +
              "</ul>"
            : "";

        const revisao = a.revisao_documental;
        const prox = revisao ? "<h4>Revisão documental</h4><p>" +
          escapeHtml(revisao.situacao + " · " + revisao.responsavel) + "</p><p>" +
          escapeHtml(revisao.tarefa || "") + "</p>" +
          (revisao.resultado_preliminar ? "<p>" + escapeHtml(revisao.resultado_preliminar) + "</p>" : "") +
          (revisao.documentos_verificados || []).map(doc =>
            "<p>" + linkHtml(doc.url, doc.titulo) + "</p>").join("") :
          a.proxima_conferencia ? "<h4>Conferência documental pendente</h4><p>" +
            escapeHtml(a.proxima_conferencia) + "</p>" : "";

        const fontes =
          a.fontes && a.fontes.length
            ? "<h4>Fontes</h4><ul>" +
              a.fontes
                .map(function (f) {
                  return (
                    "<li>" +
                    (f.url
                      ? linkHtml(f.url, f.titulo || f.url)
                      : escapeHtml(f.titulo || "fonte")) +
                    "</li>"
                  );
                })
                .join("") +
              "</ul>"
            : "";

        const refs = a.refs || {};
        const valor = formatarBRL(refs.valor_centavos);
        const metaRefs =
          '<dl class="dl-grid">' +
          [
            ["Empenho", refs.empenho],
            ["Fornecedor (UI)", refs.fornecedor],
            ["CNPJ/CPF mascarado", refs.cnpj_mascarado],
            ["Valor", valor],
            ["Processo", a.processo],
            ["Órgão", a.orgao],
            ["Origem carga", a._origem],
          ]
            .filter(function (p) {
              return p[1] != null && p[1] !== "";
            })
            .map(function (p) {
              return (
                "<dt>" +
                escapeHtml(p[0]) +
                "</dt><dd>" +
                escapeHtml(String(p[1])) +
                "</dd>"
              );
            })
            .join("") +
          "</dl>";

        return (
          '<article class="empenho-foco" data-id="' +
          escapeHtml(a.id) +
          '"><h3 style="margin:0 0 0.4rem;font-size:1.05rem">' +
          escapeHtml(a.titulo) +
          "</h3><div style='display:flex;flex-wrap:wrap;gap:0.35rem;margin-bottom:0.5rem'>" +
          badge(a.tipo, "badge-neutro") +
          badge(a.status, "badge-parcial") +
          badge(rotulos[a.classificacao] || a.classificacao, classBadge(a.classificacao)) +
          (a.ano ? badge(String(a.ano), "badge-neutro") : "") +
          "</div><p>" +
          escapeHtml(a.resumo || "") +
          "</p>" +
          (DOSSIES_MPES[a.id]
            ? '<p><a class="btn btn-secondary" href="' + DOSSIES_MPES[a.id] + '">Dossiê para o MPES</a></p>'
            : "") +
          cadeiaHtml(a) +
          revisaoOrigemHtml(a.revisao_origem) +
          revisaoExecucaoHtml(a.revisao_execucao) +
          (a.revisao_cobertura ? "<h4>Revisão de cobertura</h4><p>" +
            escapeHtml(a.revisao_cobertura) + "</p>" : "") +
          destaqueDesfecho +
          metaRefs +
          evid +
          lac +
          prox +
          fontes +
          "</article>"
        );
      })
      .join("");
  }

  const etapas = [
    ["origem", "Origem da verba"], ["finalidade", "Finalidade aprovada"],
    ["alteracao", "Alteração"], ["contrato", "Contrato"], ["empenho", "Empenho"],
    ["liquidacao", "Liquidação"], ["pagamento", "Pagamento"], ["entrega", "Entrega"],
  ];

  function cadeiaHtml(caso) {
    const passos = etapas.map(([id, titulo]) => {
      const elo = caso.cadeia?.[id] || {};
      const detalhes = [elo.data, formatarBRL(elo.valor_centavos), elo.identificador,
        elo.pagina && "Página " + elo.pagina, elo.trecho].filter(Boolean).join(" · ");
      return "<li><strong>" + titulo + "</strong> · " +
        escapeHtml(detalhes || "Documento ou vínculo ainda não localizado") +
        (elo.url ? " · " + linkHtml(elo.url, "Documento") : "") + "</li>";
    }).join("");
    return "<h4>Cadeia documental</h4><ol>" + passos +
      "</ol><h4>O recurso podia ser usado para esse outro fim?</h4><p>" +
      escapeHtml(caso.permissao || "Indeterminado com os documentos disponíveis.") +
      "</p>" + (caso.regra_aplicavel?.url ? "<h4>Regra consultada</h4><p>" +
      escapeHtml(caso.regra_aplicavel.trecho || "") + " · " +
      linkHtml(caso.regra_aplicavel.url, "Documento") + "</p>" : "") +
      (caso.divergencia ? "<h4>Ponto da divergência</h4><p>" +
      escapeHtml(caso.divergencia) + "</p>" : "");
  }

  function revisaoOrigemHtml(revisao) {
    if (!revisao) return "";
    const status = {resolvida: "Documentado nos registros", parcial: "Parcial",
      nao_localizada: "Documento não localizado"};
    return "<details><summary>Revisão de origem e finalidade · Cursor</summary><p>" +
      escapeHtml(revisao.conclusao) + "</p><ul>" +
      revisao.lacunas.map(lacuna => "<li><strong>" + escapeHtml(lacuna.descricao) +
        "</strong> · " + escapeHtml(status[lacuna.status] || lacuna.status) + ". " +
        escapeHtml(lacuna.detalhe || "") + "</li>").join("") + "</ul><ul>" +
      revisao.fontes.map(fonte => "<li>" + linkHtml(fonte.url, fonte.titulo) +
        "</li>").join("") + "</ul></details>";
  }

  function revisaoExecucaoHtml(elos) {
    if (!elos?.length) return "";
    const rotulos = {resolvida: "Documentado", parcial: "Parcial", nao_localizada: "Não localizado"};
    return "<details><summary>Revisão de execução e entrega · Antigravity</summary>" +
      elos.map(elo => "<h4>" + escapeHtml(elo.titulo) + "</h4><p><strong>" +
        escapeHtml(rotulos[elo.status] || elo.status) + "</strong> · " +
        escapeHtml(elo.resumo) + "</p><ul>" + elo.fontes.map(fonte =>
          "<li>" + linkHtml(fonte.url, fonte.titulo || fonte.url) +
          (fonte.pagina ? " · " + escapeHtml(fonte.pagina) : "") + "</li>").join("") +
        "</ul>").join("") + "</details>";
  }

  function renderCobertura() {
    const dados = cobertura || {};
    const revisao = dados.revisao_geral;
    const inventario = revisao ? "<p>Revisão de " + escapeHtml(revisao.data) + " · " +
      escapeHtml(revisao.inventario) + " registros inventariados nas bases de achados e " +
      escapeHtml(revisao.lacunas_gerais) +
      ' lacunas gerais examinadas. <a href="revisao-cobertura-geral.json" download>Baixar inventário e revisão</a></p>' : "";
    const fontes = (dados.fontes || []).map(fonte =>
      "<li>" + linkHtml(fonte.url, fonte.nome) + " · " + escapeHtml(fonte.descricao) + "</li>").join("");
    const emRevisao = achados.filter(caso => !visivel(caso));
    const excluidos = emRevisao.map((caso, indice) =>
      '<li><button type="button" class="btn btn-ghost" data-revisao="' + indice + '">' +
      escapeHtml(caso.titulo) + "</button> · " +
      escapeHtml([caso.motivo_exclusao, ...caso.lacunas].filter(Boolean).join(" · ") ||
        "Revisão documental pendente") +
      (DOSSIES_MPES[caso.id]
        ? ' · <a href="' + DOSSIES_MPES[caso.id] + '">Dossiê para o MPES</a>'
        : "") +
      "</li>").join("");
    obter("cobertura-dados").innerHTML = "<p>" + escapeHtml(dados.resumo ||
      "A cobertura consolidada ainda não está disponível.") + "</p>" + inventario +
      (dados.revisao_execucao_samarco ? '<p><a href="revisao-execucao-samarco.json" download>Baixar revisão de execução dos 20 empenhos</a></p>' : "") +
      (dados.revisao_notas_prime ? '<p><a href="revisao-notas-prime.json" download>Baixar revisão das notas fiscais da Prime (empenho 0000812/2026)</a></p>' : "") +
      (dados.revisao_lacunas_compras_mobiliario ? '<p><a href="revisao-lacunas-compras-mobiliario.json" download>Baixar revisão de lacunas de compras diretas e mobiliário</a></p>' : "") +
      '<p><a href="mpes.html">Dossiês para o MPES</a> — a cobertura nova (indenização RMV, CIM 0000872 e 027/2026, locações, Belabru, diretas e mobiliário) foi incorporada aos textos.</p>' +
      "<ul>" + fontes +
      "</ul><h3>Lacunas gerais</h3><ul>" + (dados.lacunas || []).map(lacuna =>
        "<li>" + escapeHtml(lacuna) + "</li>").join("") +
      "</ul><h3>Itens em revisão ou descartados</h3><ul>" + excluidos + "</ul>";
    obter("cobertura-dados").querySelectorAll("[data-revisao]").forEach(botao => {
      botao.addEventListener("click", () => abrirCaso(emRevisao[Number(botao.dataset.revisao)]));
    });
  }

  function abrirCaso(caso) {
    renderDetalhe([caso]);
    obter("detalhe-achado").showModal();
  }

  function renderLista(lista) {
    const contagens = Object.entries(rotulos).slice(0, 3).map(([chave, rotulo]) =>
      rotulo + " · " + lista.filter(caso => caso.classificacao === chave ||
        (chave === "irregularidade_confirmada" && caso.classificacao === "desvio_confirmado")).length);
    el.contagem.textContent = lista.length + " casos. " + contagens.join(" | ");
    const valores = new Map();
    const creditos = new Map();
    for (const caso of lista) {
      for (const item of caso.valores_creditos_deduplicaveis || []) {
        if (item.id && Number.isSafeInteger(item.centavos)) creditos.set(item.id, item.centavos);
      }
      for (const item of caso.valores_deduplicaveis || []) {
        if (item.id && Number.isSafeInteger(item.centavos) && !valores.has(item.id)) {
          valores.set(item.id, item.centavos);
        }
      }
    }
    const questionados = new Map();
    for (const caso of lista) {
      for (const item of caso.valores_questionados_deduplicaveis || []) {
        if (item.id && Number.isSafeInteger(item.centavos) && !questionados.has(item.id)) {
          questionados.set(item.id, item.centavos);
        }
      }
    }
    const rastreado = valores.size ?
      "Valor rastreado com identificador único " +
        formatarBRL([...valores.values()].reduce((total, valor) => total + valor, 0)) :
      "Sem valores de despesa deduplicáveis nos casos filtrados.";
    const questionado = questionados.size ? "Valor questionado " +
      formatarBRL([...questionados.values()].reduce((total, valor) => total + valor, 0)) :
      "Valor questionado indeterminado ou não aplicável.";
    const totalCreditos = creditos.size ? " Créditos rastreados " +
      formatarBRL([...creditos.values()].reduce((total, valor) => total + valor, 0)) + "." : "";
    obter("totais-achados").textContent = rastreado + " " + questionado + totalCreditos;
    const cabecalhos = ["Achado", "Órgão e fornecedor", "Período e fonte", "Finalidade prevista",
      "Aplicação identificada", "Valor rastreado", "Valor questionado", "Situação", "Documento"];
    const linhas = lista.map((caso, indice) => {
      const campos = [[caso.orgao, caso.refs.fornecedor].filter(Boolean).join(" · "),
        [periodo(caso), dimensoes.fonte(caso)].filter(Boolean).join(" · "),
        caso.finalidade_prevista, caso.aplicacao_identificada,
        formatarBRL(caso.valor_rastreado_centavos),
        formatarBRL(caso.valor_questionado_centavos), rotulos[caso.classificacao]];
      const principal = caso.documento_principal || caso.fontes.find(fonte => fonte.url)?.url;
      return '<tr role="row"><th scope="row" role="rowheader"><button type="button" class="btn btn-secondary" data-caso="' +
        indice + '">' + escapeHtml(caso.titulo) + "</button></th>" +
        campos.map((campo, coluna) => '<td role="cell"><span class="rotulo-celula" aria-hidden="true">' +
          escapeHtml(cabecalhos[coluna + 1]) + "</span><span>" +
          escapeHtml(campo || "—") + "</span></td>").join("") +
        '<td role="cell" class="documento-celula">' + linkHtml(principal, "Documento") + "</td></tr>";
    }).join("");
    el.lista.innerHTML = lista.length ? '<table role="table" aria-label="Achados documentados"><thead role="rowgroup"><tr role="row">' +
      cabecalhos.map(titulo => '<th scope="col" role="columnheader">' + titulo + "</th>").join("") +
      '</tr></thead><tbody role="rowgroup">' + linhas + "</tbody></table>" :
      '<p class="empty-inline">Nenhum achado documentado com os filtros atuais.</p>';
    el.lista.querySelectorAll("[data-caso]").forEach(botao => {
      botao.addEventListener("click", () => {
        abrirCaso(lista[Number(botao.dataset.caso)]);
      });
    });
  }

  function mostrarAba(verCobertura) {
    abaCobertura = verCobertura;
    obter("cobertura").hidden = !verCobertura;
    el.filtros.hidden = verCobertura;
    el.listaSecao.hidden = verCobertura;
    obter("ver-casos").setAttribute("aria-pressed", String(!verCobertura));
    obter("ver-cobertura").setAttribute("aria-pressed", String(verCobertura));
  }

  obter("ver-casos").addEventListener("click", () => mostrarAba(false));
  obter("ver-cobertura").addEventListener("click", () => mostrarAba(true));

  function renderTudo() {
    const lista = filtrar();
    renderLista(lista);
  }

  function aplicar(lista, metaHtml, origemTxt) {
    achados = lista;
    origem = origemTxt || "";
    popularAnos();
    opcoesFiltros();
    const tipos = [...new Set(achados.filter(visivel).map(caso => caso.tipo))].sort();
    const tipoAnterior = el.tipo.value;
    const nomesTipos = {outro: "Outro", folha_pagamento: "Folha de pagamento",
      contratacao_direta_indicio: "Contratação direta", empenho_lacuna: "Empenho",
      empenho_previo: "Empenho prévio", entrega_ateste: "Entrega e ateste"};
    el.tipo.replaceChildren(new Option("Todos", ""),
      ...tipos.map(tipo => new Option(nomesTipos[tipo] || tipo, tipo)));
    if (tipos.includes(tipoAnterior)) el.tipo.value = tipoAnterior;
    renderCobertura();
    mostrarAba(abaCobertura);
    el.filtros.hidden = !achados.length;
    el.listaSecao.hidden = !achados.length;
    if (!achados.length) {
      setEstado(
        "vazio",
        "Nenhum achado carregado. Gere achados-base.json ou abra um JSON local.",
        metaHtml || null
      );
      return;
    }
    const nConf = achados.filter(function (a) {
      return CONFIRMADAS[a.classificacao];
    }).length;
    setEstado(
      "ok",
      achados.length +
        " achado(s) · confirmados oficiais na carga: " +
        nConf +
        " (só com decisão válida).",
      metaHtml || "Origem: " + escapeHtml(origem)
    );
    renderTudo();
  }

  async function fetchJson(path) {
    const res = await fetch(path, { cache: "no-store" });
    if (res.status === 404) return null;
    if (!res.ok) throw new Error(path + " HTTP " + res.status);
    return res.json();
  }

  async function carregar() {
    setEstado("ok", "Carregando achados-base.json e achados-oficiais.json…");
    try {
      const base = await fetchJson("achados-base.json");
      const oficiais = await fetchJson("achados-oficiais.json");
      cobertura = base?.cobertura || null;
      const baseList = base && Array.isArray(base.achados) ? base.achados : [];
      const ofList =
        oficiais && Array.isArray(oficiais.achados)
          ? oficiais.achados
          : oficiais && Array.isArray(oficiais)
            ? oficiais
            : [];
      const merged = mesclarListas(baseList, ofList.filter(caso => caso.revisado === true));
      const aviso =
        (base && base.meta && base.meta.aviso
          ? escapeHtml(String(base.meta.aviso))
          : "") +
        (oficiais
          ? " · oficiais mesclados"
          : " · achados-oficiais.json ausente (ok)");
      aplicar(
        merged,
        aviso + " · base: achados-base.json",
        "achados-base" + (ofList.length ? "+oficiais" : "")
      );
    } catch (err) {
      setEstado(
        "erro",
        "Falha ao carregar achados: " + (err.message || err),
        "Sirva a pasta via HTTP ou use Abrir JSON local."
      );
      el.filtros.hidden = true;
      el.listaSecao.hidden = true;
    }
  }

  el.form.addEventListener("submit", function (e) {
    e.preventDefault();
    renderTudo();
  });
  el.form.addEventListener("reset", function () {
    setTimeout(renderTudo, 0);
  });

  el.fileInput.addEventListener("change", function () {
    const f = el.fileInput.files && el.fileInput.files[0];
    el.fileInput.value = "";
    if (!f) return;
    const reader = new FileReader();
    reader.onload = function () {
      try {
        const data = JSON.parse(String(reader.result));
        const list = Array.isArray(data.achados)
          ? data.achados
          : Array.isArray(data)
            ? data
            : [];
        aplicar(
          mesclarListas(list, []),
          "Arquivo local: " + escapeHtml(f.name),
          f.name
        );
      } catch (err) {
        setEstado("erro", "JSON inválido: " + (err.message || err), escapeHtml(f.name));
      }
    };
    reader.readAsText(f, "UTF-8");
  });

  window.PainelAchados = {
    getAchados: function () {
      return achados;
    },
    mapearConservador: mapearConservador,
  };

  carregar();
})();
