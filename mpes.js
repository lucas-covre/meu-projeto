"use strict";

document.querySelectorAll("[data-copiar]").forEach(botao => {
  botao.addEventListener("click", async () => {
    const texto = document.getElementById(botao.dataset.copiar);
    const status = botao.parentElement.querySelector("[role=status]");
    try {
      await navigator.clipboard.writeText(texto.value);
      status.textContent = "Texto copiado.";
    } catch {
      texto.focus();
      texto.select();
      status.textContent = "Texto selecionado. Use o comando de copiar.";
    }
  });
});

document.querySelectorAll("[data-baixar]").forEach(botao => {
  botao.addEventListener("click", () => {
    const texto = document.getElementById(botao.dataset.baixar);
    const url = URL.createObjectURL(new Blob([texto.value], {type: "text/plain;charset=utf-8"}));
    const link = document.createElement("a");
    link.href = url;
    link.download = botao.dataset.arquivo;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
});

const CHAVE_ENVIOS = "mpes-envios";

function lerEnvios() {
  try {
    const bruto = JSON.parse(localStorage.getItem(CHAVE_ENVIOS) || "{}");
    return bruto && typeof bruto === "object" ? bruto : {};
  } catch {
    return {};
  }
}

function gravarEnvios(mapa) {
  localStorage.setItem(CHAVE_ENVIOS, JSON.stringify(mapa));
}

function hojeISO() {
  const d = new Date();
  return [
    d.getFullYear(),
    String(d.getMonth() + 1).padStart(2, "0"),
    String(d.getDate()).padStart(2, "0")
  ].join("-");
}

function dataBr(iso) {
  if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return "";
  const [ano, mes, dia] = iso.split("-");
  return `${dia}/${mes}/${ano}`;
}

function fichasAptas() {
  return [...document.querySelectorAll(".ficha-mpes")].filter(ficha =>
    ficha.querySelector(":scope > header .badge-ok") &&
    !ficha.querySelector(":scope > header .badge-nao")
  );
}

function registroDe(mapa, id) {
  const atual = mapa[id] || {};
  return {
    enviada: Boolean(atual.enviada),
    data: atual.data || "",
    protocolo: atual.protocolo || ""
  };
}

function aplicarFicha(ficha, registro) {
  const id = ficha.id;
  const painel = ficha.querySelector(".mpes-envio");
  const estado = painel.querySelector(".mpes-envio-estado");
  const campos = painel.querySelector(".mpes-envio-campos");
  const data = painel.querySelector("[data-envio-data]");
  const protocolo = painel.querySelector("[data-envio-protocolo]");
  const marcar = painel.querySelector("[data-marcar-envio]");
  const desmarcar = painel.querySelector("[data-desmarcar-envio]");
  const selo = ficha.querySelector(".badge-enviada");
  const atalho = document.querySelector(`nav a[href="#${CSS.escape(id)}"]`);

  ficha.classList.toggle("ficha-enviada", registro.enviada);
  campos.hidden = !registro.enviada;
  marcar.hidden = registro.enviada;
  desmarcar.hidden = !registro.enviada;
  selo.hidden = !registro.enviada;
  data.value = registro.enviada ? (registro.data || hojeISO()) : registro.data;
  protocolo.value = registro.protocolo;

  if (registro.enviada) {
    const quando = dataBr(registro.data || hojeISO());
    const proto = registro.protocolo.trim();
    estado.textContent = proto
      ? `Enviada em ${quando}. Protocolo ${proto}.`
      : `Enviada em ${quando}. Sem número de protocolo anotado.`;
    if (atalho) {
      atalho.classList.add("nav-enviada");
      atalho.title = proto ? `Enviada ao MP · protocolo ${proto}` : `Enviada ao MP em ${quando}`;
    }
  } else {
    estado.textContent = "Ainda não marcada como enviada. A marca fica só neste navegador.";
    if (atalho) {
      atalho.classList.remove("nav-enviada");
      atalho.removeAttribute("title");
    }
  }
}

function atualizarResumo() {
  const mapa = lerEnvios();
  const fichas = fichasAptas();
  const enviadas = fichas.filter(ficha => registroDe(mapa, ficha.id).enviada).length;
  const resumo = document.getElementById("resumo-envios");
  resumo.querySelector("[data-resumo-envios]").textContent =
    `${enviadas} de ${fichas.length} representações aptas marcadas como enviadas.`;
}

function montarPainel(ficha) {
  const cabecalho = ficha.querySelector(":scope > header");
  const selo = document.createElement("span");
  selo.className = "badge badge-enviada";
  selo.hidden = true;
  selo.textContent = "Enviada ao MP";
  cabecalho.insertBefore(selo, cabecalho.querySelector("h2"));

  const painel = document.createElement("div");
  painel.className = "mpes-envio";
  painel.innerHTML =
    '<p class="mpes-envio-titulo">Envio ao Ministério Público</p>' +
    '<p class="mpes-envio-estado"></p>' +
    '<div class="mpes-envio-campos" hidden>' +
      '<label>Data do envio <input type="date" data-envio-data></label>' +
      '<label>Protocolo, se houver <input type="text" data-envio-protocolo maxlength="80" placeholder="número do protocolo" autocomplete="off"></label>' +
    "</div>" +
    '<div class="mpes-envio-acoes">' +
      '<button type="button" class="btn btn-primary" data-marcar-envio>Marcar como enviada</button>' +
      '<button type="button" class="btn btn-ghost" data-desmarcar-envio hidden>Desmarcar envio</button>' +
    "</div>";
  cabecalho.insertAdjacentElement("afterend", painel);

  painel.querySelector("[data-marcar-envio]").addEventListener("click", () => {
    const mapa = lerEnvios();
    const atual = registroDe(mapa, ficha.id);
    mapa[ficha.id] = {
      enviada: true,
      data: atual.data || hojeISO(),
      protocolo: atual.protocolo
    };
    gravarEnvios(mapa);
    aplicarFicha(ficha, mapa[ficha.id]);
    atualizarResumo();
  });

  painel.querySelector("[data-desmarcar-envio]").addEventListener("click", () => {
    const mapa = lerEnvios();
    const atual = registroDe(mapa, ficha.id);
    mapa[ficha.id] = { ...atual, enviada: false };
    gravarEnvios(mapa);
    aplicarFicha(ficha, mapa[ficha.id]);
    atualizarResumo();
  });

  painel.querySelector("[data-envio-data]").addEventListener("change", evento => {
    const mapa = lerEnvios();
    const atual = registroDe(mapa, ficha.id);
    mapa[ficha.id] = { ...atual, data: evento.target.value || atual.data };
    gravarEnvios(mapa);
    aplicarFicha(ficha, mapa[ficha.id]);
  });

  painel.querySelector("[data-envio-protocolo]").addEventListener("input", evento => {
    const mapa = lerEnvios();
    const atual = registroDe(mapa, ficha.id);
    mapa[ficha.id] = { ...atual, protocolo: evento.target.value };
    gravarEnvios(mapa);
    aplicarFicha(ficha, mapa[ficha.id]);
    atualizarResumo();
  });
}

(function iniciarEnvios() {
  const aviso = document.querySelector("main > .aviso-etica");
  if (!aviso) return;

  const resumo = document.createElement("section");
  resumo.id = "resumo-envios";
  resumo.className = "resumo-envios";
  resumo.innerHTML =
    "<strong>Controle de envio</strong>" +
    '<p data-resumo-envios></p>' +
    "<p>A marca não protocola nada. Serve só para você ver, nesta página, o que já foi ao MP. Fica gravada neste navegador.</p>";
  aviso.insertAdjacentElement("afterend", resumo);

  const mapa = lerEnvios();
  fichasAptas().forEach(ficha => {
    montarPainel(ficha);
    aplicarFicha(ficha, registroDe(mapa, ficha.id));
  });
  atualizarResumo();
})();
