"""Coleta reproduzivel e verificacao de cruzamentos oficiais da Saude de Colatina (ES).

Fontes publicas oficiais verificadas (somente leitura, sem autenticacao e sem envio de dados externos):
1. PNCP (Portal Nacional de Contratacoes Publicas):
   - Orgaos e unidades: https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}[/unidades]
   - Busca de editais/atos, contratos e atas: https://pncp.gov.br/api/search/
   - Detalhes de contrato, itens, resultados (fornecedores) e arquivos:
     https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/contratos/{ano}/{seq}
     https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{seq}/itens[/N/resultados|/arquivos]
2. Publicacao Municipal — Portal da Transparencia de Colatina (Dados Abertos CC-BY 4.0):
   - https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_contratos?ano={YYYY}
   - https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_dispensas_inexigibilidades?ano={YYYY}&mes={MM}
   - https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_inexigibilidade?ano={YYYY}&mes={MM}
   - https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_atas?ano={YYYY}
   - https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_bens_moveis?ano={YYYY}&pagina={P}&tamanho=1000
3. Fundo Nacional de Saude (FNS — Ministerio da Saude):
   - Consolidado por bloco/grupo:
     https://consultafns.saude.gov.br/recursos/consulta-consolidada/repasse-bloco?ano={YYYY}&sgUf=ES&coMunicipioIbge=320150
   - Detalhado por acao/finalidade:
     https://consultafns.saude.gov.br/recursos/consulta-detalhada/detalhe-acao?ano={YYYY}&estado=ES&municipio=320150&cpfCnpjUg=14578805000121&page=1&count=100

Aviso metodologico:
Este script organiza dados publicos e indicadores de triagem (metodologia OCP / avaliacao Cardinal)
para apoio a verificacao documental. Nenhum indicador comprova irregularidade ou imputa desvio.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import tempfile
import time
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

IDENTIFICADORES_OFICIAIS = {
    "municipio": "Colatina",
    "uf": "ES",
    "codigo_ibge_7": "3201506",
    "codigo_ibge_6_fns": "320150",
    "cnpjs": {
        "fundo_municipal_saude": {
            "cnpj": "14578805000121",
            "cnpj_formatado": "14.578.805/0001-21",
            "razao_social": "FUNDO MUNICIPAL DE SAUDE DE COLATINA",
            "id_orgao_pncp": "13376",
        },
        "municipio_colatina": {
            "cnpj": "27165729000174",
            "cnpj_formatado": "27.165.729/0001-74",
            "razao_social": "MUNICIPIO DE COLATINA",
            "id_orgao_pncp": "75976",
            "unidades_saude_pncp": ["015", "27165729000174-015", "5943"],
        },
    },
}

# Limites anuais de dispensa em razao do valor (Lei 14.133/2021, art. 75, I e II, atualizados por Decreto)
LIMITES_DISPENSA_VALOR = {
    2024: {
        "norma": "Lei 14.133/2021, art. 75 (Decreto nº 11.871/2023)",
        "inciso_i_obras_centavos": 11981202,
        "inciso_ii_compras_servicos_centavos": 5990602,
    },
    2025: {
        "norma": "Lei 14.133/2021, art. 75 (Decreto nº 12.343/2024)",
        "inciso_i_obras_centavos": 12545115,
        "inciso_ii_compras_servicos_centavos": 6272559,
    },
    2026: {
        "norma": "Lei 14.133/2021, art. 75 (Decreto nº 12.807/2025)",
        "inciso_i_obras_centavos": 13098420,
        "inciso_ii_compras_servicos_centavos": 6549211,
    },
}

AVISO_NAO_IMPUTACAO = (
    "Indicadores de triagem baseados exclusivamente em dados publicos oficiais. "
    "Sinalizacoes representam indicios ou lacunas documentais para verificacao, "
    "nao comprovacao nem imputacao de irregularidade ou desvio."
)

STOPWORDS_PT = {
    "a", "as", "o", "os", "de", "da", "do", "das", "dos", "e", "em", "no", "na", "nos", "nas",
    "para", "por", "com", "sem", "ao", "aos", "ou", "um", "uma", "uns", "umas", "que", "se",
    "pelo", "pela", "pelos", "pelas", "como", "conforme", "atraves", "visando", "atender",
    "atendimento", "demandas", "demanda", "municipio", "municipal", "colatina", "es",
    "secretaria", "fundo", "saude", "contratacao", "aquisicao", "empresa", "especializada",
    "prestacao", "servicos", "servico", "fornecimento", "materiais", "material", "objeto",
    "presente", "termo", "referencia", "condicoes", "exigencias", "estabelecidas", "instrumento",
    "destinadas", "destinados", "destinado", "destinada", "periodo", "meses", "exercicio",
    "ano", "processo", "numero", "n", "nº", "lei", "art", "inciso", "caput", "ltda", "eireli",
}

RE_SAUDE = re.compile(
    r"\b(?:saude|semus|fms|ubs|caps|samu|cerest|policlinica|hospitalar|odontolog|"
    r"vigilancia\s+sanitaria|vigilancia\s+epidemiologica|farmac|vacinac|zoonoses|"
    r"atencao\s+basica|atencao\s+primaria|pronto\s+atendimento|medico|medicos|enfermagem)\b",
    re.I,
)

RE_MOBILIARIO = re.compile(
    r"\b(?:mobil\w*|moveis|movel\s+(?:de|para)\s+escritorio|cadeira\w*|armario\w*|"
    r"longarina\w*|estante\w*|balcao|balcoes|poltrona\w*|gaveteiro\w*|mesa\b|mesas\b|"
    r"arquivo\s+de\s+aco|divisoria\w*|maca\b|macas\b|cama\s+hosp\w*|mocho\w*)\b",
    re.I,
)

RE_NAO_MOBILIARIO = re.compile(
    r"\b(?:locacao\s+de\s+imovel|locacao\s+de\s+veicul|caminhao|sondagem\s+geologica|"
    r"sonorizacao|brigada|buffet|alimentos|generos\s+alimenticios|limpeza|energia\s+eletrica|"
    r"fraldas\s+descartaveis|unidade\s+movel\s+de\s+vacinacao|motosserra|tanque\s+pipa)\b",
    re.I,
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def strip_accents(text: str) -> str:
    if not text:
        return ""
    norm = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in norm if not unicodedata.combining(ch))


def normalizar_nome(text: str | None) -> str | None:
    if not text:
        return None
    s = strip_accents(text).upper()
    s = re.sub(r"[^A-Z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s or None


def normalizar_doc(doc: str | None) -> str | None:
    if not doc:
        return None
    digits = re.sub(r"\D", "", str(doc))
    return digits if len(digits) in (11, 14) else (digits or None)


def normalizar_processo(proc: str | None) -> str | None:
    if not proc:
        return None
    s = str(proc).strip()
    m = re.search(r"(\d+)\s*/\s*(\d{4})", s)
    if m:
        return f"{int(m.group(1)):06d}/{m.group(2)}"
    return s or None


def normalizar_numero_doc(num: str | None, ano: int | None = None) -> str | None:
    if not num:
        return None
    s = str(num).strip()
    m = re.search(r"(\d+)(?:-[A-Za-z]+)?\s*/\s*(\d{4})", s)
    if m:
        return f"{int(m.group(1)):06d}/{m.group(2)}"
    m2 = re.fullmatch(r"0*(\d+)(?:-[A-Za-z]+)?", s)
    if m2 and ano:
        return f"{int(m2.group(1)):06d}/{ano}"
    return s or None


def to_centavos(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        s = str(val).strip()
        if "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".")
        elif "," in s:
            s = s.replace(",", ".")
        d = (Decimal(s) * Decimal(100)).quantize(Decimal("1"))
        return int(d)
    except (InvalidOperation, ValueError):
        return None


def eh_saude(unidade: str | None, texto: str | None, orgao_cnpj: str | None = None) -> bool:
    if orgao_cnpj == "14578805000121":
        return True
    u = strip_accents(unidade or "").upper()
    if "SAUDE" in u or "SEMUS" in u or "FMS" in u:
        return True
    t = strip_accents(texto or "")
    return bool(RE_SAUDE.search(t))


def eh_consorcio_publico(nome: str | None) -> bool:
    n = normalizar_nome(nome) or ""
    return "CONSORCIO PUBLICO" in n or "CIM NOROESTE" in n


class HttpClient:
    """Cliente HTTP com retry, backoff e cache em disco opcional (somente leitura)."""

    def __init__(self, cache_dir: Path | None = None, use_cache: bool = True, timeout: int = 30):
        self.cache_dir = cache_dir
        self.use_cache = use_cache and cache_dir is not None
        self.timeout = timeout
        if self.use_cache and self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.requests_count = 0
        self.cache_hits = 0

    def _cache_path(self, url: str) -> Path:
        assert self.cache_dir is not None
        h = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{h}.bin"

    def get_bytes(self, url: str, accept: str = "application/json, text/xml, */*", retries: int = 4) -> bytes:
        if self.use_cache:
            cp = self._cache_path(url)
            if cp.exists() and cp.stat().st_size > 0:
                self.cache_hits += 1
                return cp.read_bytes()

        last_err: Exception | None = None
        for attempt in range(retries):
            try:
                req = Request(url, headers={"User-Agent": UA, "Accept": accept})
                with urlopen(req, timeout=self.timeout) as resp:
                    data = resp.read()
                self.requests_count += 1
                if self.use_cache:
                    cp = self._cache_path(url)
                    cp.write_bytes(data)
                return data
            except HTTPError as err:
                if err.code in (400, 404, 422):
                    raise
                last_err = err
            except (URLError, ConnectionResetError, TimeoutError, OSError) as err:
                last_err = err
            time.sleep(0.8 * (attempt + 1))
        assert last_err is not None
        raise last_err

    def get_json(self, url: str, retries: int = 4) -> Any:
        raw = self.get_bytes(url, accept="application/json", retries=retries)
        text = raw.decode("utf-8-sig", errors="replace").strip()
        if not text:
            return None
        return json.loads(text)

    def get_portaltp_json(self, url: str, retries: int = 4) -> list[dict[str, Any]]:
        raw = self.get_bytes(url, accept="text/xml, application/xml, */*", retries=retries)
        text = raw.decode("utf-8-sig", errors="replace").strip()
        if not text:
            return []
        if text.startswith("<"):
            root = ET.fromstring(text)
            payload = (root.text or "[]").strip()
            return json.loads(payload) if payload else []
        return json.loads(text)


# ---------------------------------------------------------------------------
# 1. Coleta PNCP (pncp.gov.br)
# ---------------------------------------------------------------------------

def coletar_pncp_orgaos_unidades(http: HttpClient) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, info in IDENTIFICADORES_OFICIAIS["cnpjs"].items():
        cnpj = info["cnpj"]
        url_org = f"https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}"
        url_uni = f"https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/unidades"
        org = http.get_json(url_org)
        unis = http.get_json(url_uni)
        out[key] = {
            "cnpj": cnpj,
            "razao_social": org.get("razaoSocial"),
            "validado": org.get("validado"),
            "poder_id": org.get("poderId"),
            "esfera_id": org.get("esferaId"),
            "unidades": [
                {
                    "codigo_unidade": u.get("codigoUnidade"),
                    "nome_unidade": u.get("nomeUnidade"),
                    "codigo_ibge": (u.get("municipio") or {}).get("codigoIbge"),
                    "ativo": u.get("statusAtivo"),
                }
                for u in (unis or [])
            ],
            "trilha_origem": {
                "url_orgao": url_org,
                "url_unidades": url_uni,
                "coletado_em": now_iso(),
            },
        }
    return out


def _buscar_pncp_paginas(
    http: HttpClient,
    orgao_id: str,
    tipo_doc: str,
    anos_set: set[int] | None = None,
    max_pages: int = 12,
) -> tuple[int, list[dict[str, Any]]]:
    items: list[dict[str, Any]] = []
    total = 0
    for pagina in range(1, max_pages + 1):
        qs = urlencode(
            {
                "tipos_documento": tipo_doc,
                "status": "todos",
                "orgaos": orgao_id,
                "ordenacao": "-data",
                "pagina": pagina,
                "tam_pagina": 100,
            }
        )
        url = f"https://pncp.gov.br/api/search/?{qs}"
        resp = http.get_json(url)
        if not isinstance(resp, dict):
            break
        total = int(resp.get("total") or 0)
        batch = resp.get("items") or []
        if not batch:
            break
        for it in batch:
            it["_search_url"] = url
            items.append(it)
        if pagina * 100 >= total:
            break
        if anos_set:
            min_ano_batch = min(
                (int(str(x.get("ano") or "9999")[:4]) for x in batch if str(x.get("ano") or "").isdigit()),
                default=9999,
            )
            if min_ano_batch < min(anos_set) - 1:
                break
    return total, items


def _pncp_enriquecer_compra(
    http: HttpClient, cnpj: str, ano: int, seq: str
) -> dict[str, Any]:
    """Busca itens, resultados (fornecedores/valores homologados) e arquivos publicados no PNCP."""
    base = f"https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{seq}"
    itens: list[dict[str, Any]] = []
    resultados: list[dict[str, Any]] = []
    arquivos: list[dict[str, Any]] = []

    try:
        raw_itens = http.get_json(f"{base}/itens")
        if isinstance(raw_itens, list):
            itens = raw_itens
    except Exception:
        itens = []

    # Limita consultas de resultados aos itens com temResultado=True (ate 15 itens por compra)
    itens_com_res = [i for i in itens if i.get("temResultado")]
    for it in itens_com_res[:15]:
        n_item = it.get("numeroItem")
        if n_item is None:
            continue
        try:
            res = http.get_json(f"{base}/itens/{n_item}/resultados")
            if isinstance(res, list):
                resultados.extend(res)
        except Exception:
            continue

    try:
        raw_arqs = http.get_json(f"{base}/arquivos")
        if isinstance(raw_arqs, list):
            arquivos = raw_arqs
    except Exception:
        arquivos = []

    valor_estimado = sum(
        (to_centavos(i.get("valorTotal")) or 0) for i in itens if i.get("valorTotal") is not None
    )
    valor_homologado = sum(
        (to_centavos(r.get("valorTotalHomologado")) or 0)
        for r in resultados
        if r.get("valorTotalHomologado") is not None
    )

    fornecedores = []
    vistos = set()
    for r in resultados:
        doc = normalizar_doc(r.get("niFornecedor"))
        nome = (r.get("nomeRazaoSocialFornecedor") or "").strip() or None
        chave = (doc, normalizar_nome(nome))
        if (doc or nome) and chave not in vistos:
            vistos.add(chave)
            fornecedores.append(
                {
                    "documento": doc,
                    "nome": nome,
                    "tipo_pessoa": r.get("tipoPessoa"),
                    "data_resultado": r.get("dataResultado"),
                }
            )

    return {
        "qtd_itens": len(itens),
        "qtd_itens_com_resultado": len(itens_com_res),
        "valor_estimado_centavos": valor_estimado if itens else None,
        "valor_homologado_centavos": valor_homologado if resultados else None,
        "fornecedores": fornecedores,
        "arquivos": [
            {
                "titulo": a.get("titulo"),
                "tipo": a.get("tipoDocumentoNome"),
                "url": a.get("url") or a.get("uri"),
                "data_publicacao": a.get("dataPublicacaoPncp"),
            }
            for a in arquivos
        ],
        "catalogo_codigos_preenchidos": sum(1 for i in itens if i.get("catalogoCodigoItem")),
        "url_itens": f"{base}/itens",
        "url_arquivos": f"{base}/arquivos",
    }


def coletar_pncp(
    http: HttpClient, anos: list[int]
) -> dict[str, Any]:
    anos_set = set(anos)
    editais_saude: list[dict[str, Any]] = []
    contratos_saude: list[dict[str, Any]] = []
    atas_saude: list[dict[str, Any]] = []
    contagens_brutas: dict[str, dict[str, int]] = {}

    for key, info in IDENTIFICADORES_OFICIAIS["cnpjs"].items():
        cnpj = info["cnpj"]
        org_id = info["id_orgao_pncp"]
        unidades_saude = set(info.get("unidades_saude_pncp", []))
        contagens_brutas[key] = {}

        # Editais / Atos de contratacao direta
        tot_ed, raw_ed = _buscar_pncp_paginas(http, org_id, "edital", anos_set=anos_set)
        contagens_brutas[key]["editais_total_orgao"] = tot_ed
        for it in raw_ed:
            ano_val = int(it["ano"]) if str(it.get("ano") or "").isdigit() else None
            if ano_val not in anos_set:
                continue
            un_cod = str(it.get("unidade_codigo") or "")
            un_nom = it.get("unidade_nome") or ""
            desc = it.get("description") or ""
            is_s = (
                cnpj == "14578805000121"
                or un_cod in unidades_saude
                or eh_saude(un_nom, desc, cnpj)
            )
            if not is_s:
                continue
            item_url = it.get("item_url") or ""
            m_seq = re.search(r"/compras/(\d+)/(\d{4})/(\d+)", item_url)
            enr: dict[str, Any] = {}
            mod_nome = (it.get("modalidade_licitacao_nome") or "").strip()
            eh_direta = any(k in strip_accents(mod_nome).lower() for k in ("dispensa", "inexigibilidade"))
            if m_seq and eh_direta:
                enr = _pncp_enriquecer_compra(http, m_seq.group(1), int(m_seq.group(2)), m_seq.group(3))

            forns = enr.get("fornecedores") or []
            forn_principal = forns[0] if forns else {}
            editais_saude.append(
                {
                    "id": f"pncp-compra-{it.get('numero_controle_pncp') or it.get('id')}",
                    "fonte_sistema": "PNCP",
                    "ano": ano_val,
                    "data_publicacao": it.get("data_publicacao_pncp") or it.get("createdAt"),
                    "modalidade": mod_nome or None,
                    "eh_contratacao_direta": eh_direta,
                    "titulo": it.get("title"),
                    "numero": it.get("numero"),
                    "numero_sequencial": it.get("numero_sequencial"),
                    "numero_controle_pncp": it.get("numero_controle_pncp"),
                    "orgao_cnpj": cnpj,
                    "orgao_nome": it.get("orgao_nome") or info["razao_social"],
                    "unidade_codigo": un_cod or None,
                    "unidade_nome": un_nom or None,
                    "objeto": desc.strip() or None,
                    "situacao": it.get("situacao_nome"),
                    "valor_estimado_centavos": enr.get("valor_estimado_centavos")
                    or to_centavos(it.get("valor_global")),
                    "valor_homologado_centavos": enr.get("valor_homologado_centavos"),
                    "fornecedor_nome": forn_principal.get("nome"),
                    "fornecedor_documento": forn_principal.get("documento"),
                    "fornecedores": forns,
                    "qtd_itens": enr.get("qtd_itens"),
                    "catalogo_codigos_preenchidos": enr.get("catalogo_codigos_preenchidos"),
                    "arquivos_publicados": enr.get("arquivos") or [],
                    "trilha_origem": {
                        "sistema": "PNCP",
                        "url_api": it.get("_search_url"),
                        "url_itens": enr.get("url_itens"),
                        "url_arquivos": enr.get("url_arquivos"),
                        "url_publica": (
                            f"https://pncp.gov.br/app/editais/{m_seq.group(1)}/{m_seq.group(2)}/{m_seq.group(3)}"
                            if m_seq
                            else f"https://pncp.gov.br/app{item_url}"
                        ),
                        "identificador_origem": it.get("numero_controle_pncp") or item_url,
                        "coletado_em": now_iso(),
                    },
                }
            )

        # Contratos
        tot_ct, raw_ct = _buscar_pncp_paginas(http, org_id, "contrato", anos_set=anos_set)
        contagens_brutas[key]["contratos_total_orgao"] = tot_ct
        for it in raw_ct:
            ano_val = int(it["ano"]) if str(it.get("ano") or "").isdigit() else None
            if ano_val not in anos_set:
                continue
            un_cod = str(it.get("unidade_codigo") or "")
            un_nom = it.get("unidade_nome") or ""
            desc = it.get("description") or ""
            is_s = (
                cnpj == "14578805000121"
                or un_cod in unidades_saude
                or eh_saude(un_nom, desc, cnpj)
            )
            if not is_s:
                continue
            item_url = it.get("item_url") or ""
            m_ct = re.search(r"/contratos/(\d+)/(\d{4})/(\d+)", item_url)
            detalhe: dict[str, Any] = {}
            detalhe_url = None
            if m_ct:
                detalhe_url = f"https://pncp.gov.br/api/pncp/v1/orgaos/{m_ct.group(1)}/contratos/{m_ct.group(2)}/{m_ct.group(3)}"
                try:
                    detalhe = http.get_json(detalhe_url) or {}
                except Exception:
                    detalhe = {}
            contratos_saude.append(
                {
                    "id": f"pncp-contrato-{detalhe.get('numeroControlePNCP') or it.get('numero_controle_pncp') or it.get('id')}",
                    "fonte_sistema": "PNCP",
                    "ano": ano_val,
                    "contrato": detalhe.get("numeroContratoEmpenho") or it.get("numero"),
                    "processo": normalizar_processo(detalhe.get("processo")),
                    "assinatura": detalhe.get("dataAssinatura"),
                    "vigencia_inicio": detalhe.get("dataVigenciaInicio"),
                    "vigencia_fim": detalhe.get("dataVigenciaFim"),
                    "data_publicacao": detalhe.get("dataPublicacaoPncp") or it.get("data_publicacao_pncp"),
                    "modalidade": it.get("modalidade_licitacao_nome"),
                    "tipo_contrato": (detalhe.get("tipoContrato") or {}).get("nome"),
                    "categoria": (detalhe.get("categoriaProcesso") or {}).get("nome"),
                    "orgao_cnpj": cnpj,
                    "orgao_nome": (detalhe.get("orgaoEntidade") or {}).get("razaoSocial") or info["razao_social"],
                    "unidade_codigo": (detalhe.get("unidadeOrgao") or {}).get("codigoUnidade") or un_cod,
                    "unidade_nome": (detalhe.get("unidadeOrgao") or {}).get("nomeUnidade") or un_nom,
                    "objeto": (detalhe.get("objetoContrato") or desc or "").strip() or None,
                    "fornecedor_nome": (detalhe.get("nomeRazaoSocialFornecedor") or "").strip() or None,
                    "fornecedor_documento": normalizar_doc(detalhe.get("niFornecedor")),
                    "valor_centavos": to_centavos(detalhe.get("valorGlobal"))
                    or to_centavos(detalhe.get("valorInicial"))
                    or to_centavos(it.get("valor_global")),
                    "numero_controle_pncp": detalhe.get("numeroControlePNCP") or it.get("numero_controle_pncp"),
                    "numero_controle_pncp_compra": detalhe.get("numeroControlePncpCompra"),
                    "trilha_origem": {
                        "sistema": "PNCP",
                        "url_api": detalhe_url or it.get("_search_url"),
                        "url_publica": (
                            f"https://pncp.gov.br/app/contratos/{m_ct.group(1)}/{m_ct.group(2)}/{m_ct.group(3)}"
                            if m_ct
                            else f"https://pncp.gov.br/app{item_url}"
                        ),
                        "identificador_origem": detalhe.get("numeroControlePNCP") or item_url,
                        "coletado_em": now_iso(),
                    },
                }
            )

        # Atas
        tot_at, raw_at = _buscar_pncp_paginas(http, org_id, "ata", anos_set=anos_set)
        contagens_brutas[key]["atas_total_orgao"] = tot_at
        for it in raw_at:
            ano_val = int(it["ano"]) if str(it.get("ano") or "").isdigit() else None
            if ano_val not in anos_set:
                continue
            un_cod = str(it.get("unidade_codigo") or "")
            un_nom = it.get("unidade_nome") or ""
            desc = it.get("description") or ""
            is_s = (
                cnpj == "14578805000121"
                or un_cod in unidades_saude
                or eh_saude(un_nom, desc, cnpj)
            )
            if not is_s:
                continue
            item_url = it.get("item_url") or ""
            atas_saude.append(
                {
                    "id": f"pncp-ata-{it.get('numero_controle_pncp') or it.get('id')}",
                    "fonte_sistema": "PNCP",
                    "ano": ano_val,
                    "titulo": it.get("title"),
                    "numero": it.get("numero"),
                    "data_publicacao": it.get("data_publicacao_pncp") or it.get("createdAt"),
                    "modalidade": it.get("modalidade_licitacao_nome"),
                    "orgao_cnpj": cnpj,
                    "unidade_nome": un_nom or None,
                    "objeto": desc.strip() or None,
                    "numero_controle_pncp": it.get("numero_controle_pncp"),
                    "trilha_origem": {
                        "sistema": "PNCP",
                        "url_api": it.get("_search_url"),
                        "url_publica": f"https://pncp.gov.br/app{item_url}",
                        "identificador_origem": it.get("numero_controle_pncp") or item_url,
                        "coletado_em": now_iso(),
                    },
                }
            )

    return {
        "contagens_brutas": contagens_brutas,
        "editais_saude": editais_saude,
        "contratos_saude": contratos_saude,
        "atas_saude": atas_saude,
    }


# ---------------------------------------------------------------------------
# 2. Coleta Portal da Transparencia de Colatina (colatina-es.portaltp.com.br)
# ---------------------------------------------------------------------------

def coletar_portaltp(http: HttpClient, anos: list[int]) -> dict[str, Any]:
    contratos: list[dict[str, Any]] = []
    diretas: list[dict[str, Any]] = []
    atas: list[dict[str, Any]] = []
    vistos_diretas: set[tuple[Any, ...]] = set()

    for ano in anos:
        # Contratos anuais
        url_ct = f"https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_contratos?ano={ano}"
        rows_ct = http.get_portaltp_json(url_ct)
        for r in rows_ct:
            ug = r.get("unidade_gestora") or ""
            obj = r.get("objeto") or ""
            if not eh_saude(ug, obj):
                continue
            contratos.append(
                {
                    "id": f"portaltp-contrato-{ano}-{r.get('contrato')}-{r.get('processo')}",
                    "fonte_sistema": "PortalTP-Colatina",
                    "ano": ano,
                    "contrato": r.get("contrato"),
                    "processo": normalizar_processo(r.get("processo")),
                    "assinatura": r.get("assinatura"),
                    "vigencia_inicio": None,
                    "vigencia_fim": None,
                    "data_publicacao": r.get("assinatura"),
                    "modalidade": None,
                    "tipo_contrato": r.get("categoria"),
                    "categoria": r.get("categoria"),
                    "orgao_cnpj": "14578805000121" if "FUNDO MUNICIPAL DE SAUDE" in strip_accents(ug).upper() else "27165729000174",
                    "orgao_nome": ug.strip() or None,
                    "unidade_codigo": None,
                    "unidade_nome": ug.strip() or None,
                    "objeto": obj.strip() or None,
                    "situacao": r.get("situacao"),
                    "fornecedor_nome": (r.get("nome_favorecido") or "").strip() or None,
                    "fornecedor_documento": normalizar_doc(r.get("documento_favorecido")),
                    "valor_centavos": to_centavos(r.get("valor")),
                    "trilha_origem": {
                        "sistema": "PortalTP-Colatina",
                        "url_api": url_ct,
                        "url_publica": "https://colatina-es.portaltp.com.br/consultas/saude/contratosSaude.aspx",
                        "identificador_origem": f"{r.get('contrato')}|{r.get('processo')}",
                        "coletado_em": now_iso(),
                    },
                }
            )

        # Atas anuais
        url_at = f"https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_atas?ano={ano}"
        rows_at = http.get_portaltp_json(url_at)
        for r in rows_at:
            ug = r.get("unidade_gestora") or ""
            obj = r.get("objeto") or ""
            if not eh_saude(ug, obj):
                continue
            atas.append(
                {
                    "id": f"portaltp-ata-{ano}-{r.get('contrato')}-{r.get('processo')}-{normalizar_doc(r.get('documento_favorecido'))}",
                    "fonte_sistema": "PortalTP-Colatina",
                    "ano": ano,
                    "ata": r.get("contrato"),
                    "processo": normalizar_processo(r.get("processo")),
                    "assinatura": r.get("assinatura"),
                    "unidade_nome": ug.strip() or None,
                    "fornecedor_nome": (r.get("nome_favorecido") or "").strip() or None,
                    "fornecedor_documento": normalizar_doc(r.get("documento_favorecido")),
                    "objeto": obj.strip() or None,
                    "situacao": r.get("situacao"),
                    "valor_centavos": to_centavos(r.get("valor")),
                    "trilha_origem": {
                        "sistema": "PortalTP-Colatina",
                        "url_api": url_at,
                        "url_publica": "https://colatina-es.portaltp.com.br/consultas/compras/atas.aspx",
                        "identificador_origem": f"{r.get('contrato')}|{r.get('processo')}",
                        "coletado_em": now_iso(),
                    },
                }
            )

        # Dispensas e Inexigibilidades mensais (01..12)
        for mes in range(1, 13):
            mm = f"{mes:02d}"
            url_d = f"https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_dispensas_inexigibilidades?ano={ano}&mes={mm}"
            for r in http.get_portaltp_json(url_d):
                ug = r.get("unidade_gestora") or ""
                obj = r.get("objeto") or ""
                if not eh_saude(ug, obj):
                    continue
                proc = normalizar_processo(r.get("processo"))
                num = normalizar_numero_doc(r.get("dispensa"))
                chave = (ano, r.get("modalidade"), num, proc)
                if chave in vistos_diretas:
                    continue
                vistos_diretas.add(chave)
                diretas.append(
                    {
                        "id": f"portaltp-direta-{ano}-{r.get('dispensa')}-{proc}",
                        "fonte_sistema": "PortalTP-Colatina",
                        "ano": ano,
                        "mes_referencia": f"{ano}-{mm}",
                        "data_publicacao": r.get("homologacao") or r.get("abertura"),
                        "data_abertura": r.get("abertura"),
                        "data_homologacao": r.get("homologacao"),
                        "modalidade": (r.get("modalidade") or "Dispensa").strip(),
                        "numero": r.get("dispensa"),
                        "processo": proc,
                        "orgao_cnpj": "14578805000121" if "FUNDO MUNICIPAL DE SAUDE" in strip_accents(ug).upper() else "27165729000174",
                        "unidade_nome": ug.strip() or None,
                        "objeto": obj.strip() or None,
                        "base_legal": (r.get("base_legal") or "").strip() or None,
                        "situacao": (r.get("situacao") or "").strip() or None,
                        "valor_homologado_centavos": to_centavos(r.get("valor_homologado")),
                        "fornecedor_nome": None,
                        "fornecedor_documento": None,
                        "trilha_origem": {
                            "sistema": "PortalTP-Colatina",
                            "url_api": url_d,
                            "url_publica": "https://colatina-es.portaltp.com.br/consultas/compras/dispensas.aspx",
                            "identificador_origem": f"{r.get('dispensa')}|{proc}",
                            "coletado_em": now_iso(),
                        },
                    }
                )

            url_i = f"https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_inexigibilidade?ano={ano}&mes={mm}"
            for r in http.get_portaltp_json(url_i):
                ug = r.get("unidade_gestora") or ""
                obj = r.get("objeto") or ""
                if not eh_saude(ug, obj):
                    continue
                proc = normalizar_processo(r.get("processo"))
                num = normalizar_numero_doc(r.get("numero"))
                chave = (ano, "Inexigibilidade", num, proc)
                if chave in vistos_diretas:
                    continue
                vistos_diretas.add(chave)
                diretas.append(
                    {
                        "id": f"portaltp-inexig-{ano}-{r.get('numero')}-{proc}",
                        "fonte_sistema": "PortalTP-Colatina",
                        "ano": ano,
                        "mes_referencia": f"{ano}-{mm}",
                        "data_publicacao": r.get("abertura"),
                        "data_abertura": r.get("abertura"),
                        "data_homologacao": None,
                        "modalidade": (r.get("modalidade") or "Inexigibilidade").strip(),
                        "numero": r.get("numero"),
                        "processo": proc,
                        "orgao_cnpj": "14578805000121" if "FUNDO MUNICIPAL DE SAUDE" in strip_accents(ug).upper() else "27165729000174",
                        "unidade_nome": ug.strip() or None,
                        "objeto": obj.strip() or None,
                        "base_legal": (r.get("base_legal") or "").strip() or None,
                        "situacao": (r.get("situacao") or "").strip() or None,
                        "valor_homologado_centavos": to_centavos(r.get("valor")),
                        "fornecedor_nome": None,
                        "fornecedor_documento": None,
                        "trilha_origem": {
                            "sistema": "PortalTP-Colatina",
                            "url_api": url_i,
                            "url_publica": "https://colatina-es.portaltp.com.br/consultas/compras/inexibilidades.aspx",
                            "identificador_origem": f"{r.get('numero')}|{proc}",
                            "coletado_em": now_iso(),
                        },
                    }
                )

    return {
        "contratos": contratos,
        "contratacoes_diretas": diretas,
        "atas": atas,
    }


# ---------------------------------------------------------------------------
# 3. Coleta FNS — Fundo Nacional de Saude (consultafns.saude.gov.br)
# ---------------------------------------------------------------------------

def coletar_fns(http: HttpClient, anos: list[int]) -> dict[str, Any]:
    consolidado_blocos: list[dict[str, Any]] = []
    acoes_detalhadas: list[dict[str, Any]] = []

    for ano in anos:
        url_cons = (
            "https://consultafns.saude.gov.br/recursos/consulta-consolidada/repasse-bloco"
            f"?ano={ano}&sgUf=ES&coMunicipioIbge=320150"
        )
        res_cons = http.get_json(url_cons) or {}
        for bloco in res_cons.get("resultado") or []:
            grupos = []
            for g in bloco.get("repasses") or []:
                grupos.append(
                    {
                        "codigo_grupo": g.get("codigo"),
                        "grupo": g.get("nome"),
                        "valor_bruto_centavos": to_centavos(g.get("vlTotal")),
                        "valor_desconto_centavos": to_centavos(g.get("vlDesconto")),
                        "valor_liquido_centavos": to_centavos(g.get("vlLiquido")),
                    }
                )
            consolidado_blocos.append(
                {
                    "ano": ano,
                    "codigo_bloco": bloco.get("codigo"),
                    "bloco": bloco.get("nome"),
                    "valor_bruto_centavos": to_centavos(bloco.get("vlTotal")),
                    "valor_desconto_centavos": to_centavos(bloco.get("vlDesconto")),
                    "valor_liquido_centavos": to_centavos(bloco.get("vlLiquido")),
                    "grupos": grupos,
                    "trilha_origem": {
                        "sistema": "FNS-ConsultaFNS",
                        "url_api": url_cons,
                        "url_publica": "https://consultafns.saude.gov.br/#/consolidada",
                        "identificador_origem": f"320150-{ano}-bloco-{bloco.get('codigo')}",
                        "coletado_em": now_iso(),
                    },
                }
            )

        url_det = (
            "https://consultafns.saude.gov.br/recursos/consulta-detalhada/detalhe-acao"
            f"?ano={ano}&estado=ES&municipio=320150&cpfCnpjUg=14578805000121&page=1&count=100"
        )
        res_det = http.get_json(url_det) or {}
        dados = (res_det.get("resultado") or {}).get("dados") or []
        for row in dados:
            bloco_obj = row.get("blocoPacto") or {}
            grupo_obj = row.get("grupoAcao") or {}
            comp_obj = row.get("componenteBloco") or {}
            acoes_detalhadas.append(
                {
                    "id": f"fns-acao-{ano}-{row.get('id')}-{bloco_obj.get('id')}-{grupo_obj.get('id')}",
                    "ano": ano,
                    "cnpj_fundo": "14578805000121",
                    "bloco": bloco_obj.get("nome"),
                    "grupo": grupo_obj.get("nome"),
                    "componente": comp_obj.get("nome"),
                    "acao_id": row.get("id"),
                    "acao_finalidade": row.get("descricao") or row.get("nomeResumido"),
                    "sigla": row.get("sigla"),
                    "forma_repasse": row.get("formaRepasse"),
                    "quantidade_parcelas": row.get("quantidadeParcelas"),
                    "valor_bruto_centavos": to_centavos(row.get("valorTotal")),
                    "valor_desconto_centavos": to_centavos(row.get("valorDescontoTotal")),
                    "valor_liquido_centavos": to_centavos(row.get("valorLiquido")),
                    "trilha_origem": {
                        "sistema": "FNS-ConsultaFNS",
                        "url_api": url_det,
                        "url_publica": "https://consultafns.saude.gov.br/#/detalhada",
                        "identificador_origem": f"14578805000121-{ano}-acao-{row.get('id')}",
                        "coletado_em": now_iso(),
                    },
                }
            )

    return {
        "consolidado_blocos": consolidado_blocos,
        "acoes_detalhadas": acoes_detalhadas,
    }


# ---------------------------------------------------------------------------
# 4. Unificacao e chaves de cruzamento (Contratos e Contratacoes Diretas)
# ---------------------------------------------------------------------------

def _tokens_texto(texto: str | None) -> set[str]:
    if not texto:
        return set()
    s = strip_accents(texto).lower()
    toks = re.findall(r"[a-z0-9]{3,}", s)
    return {t for t in toks if t not in STOPWORDS_PT}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def unificar_contratos(
    pncp_contratos: list[dict[str, Any]],
    ptp_contratos: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Consolida contratos do PortalTP e PNCP preservando todas as trilhas de origem."""
    por_chave: dict[tuple[Any, ...], dict[str, Any]] = {}

    def chave_ct(item: dict[str, Any]) -> tuple[Any, ...]:
        ano = item.get("ano")
        num = normalizar_numero_doc(item.get("contrato"), ano=ano)
        proc = normalizar_processo(item.get("processo"))
        if num:
            return ("num", ano, num)
        if proc:
            return ("proc", ano, proc, normalizar_doc(item.get("fornecedor_documento")))
        return ("id", item.get("id"))

    for src in ptp_contratos + pncp_contratos:
        ch = chave_ct(src)
        if ch not in por_chave:
            registro = dict(src)
            registro["fontes_presentes"] = [src["fonte_sistema"]]
            registro["trilhas_origem"] = [src["trilha_origem"]]
            por_chave[ch] = registro
        else:
            ex = por_chave[ch]
            if src["fonte_sistema"] not in ex["fontes_presentes"]:
                ex["fontes_presentes"].append(src["fonte_sistema"])
            ex["trilhas_origem"].append(src["trilha_origem"])
            for k in (
                "processo",
                "assinatura",
                "vigencia_inicio",
                "vigencia_fim",
                "modalidade",
                "tipo_contrato",
                "categoria",
                "fornecedor_nome",
                "fornecedor_documento",
                "valor_centavos",
                "objeto",
                "numero_controle_pncp",
                "numero_controle_pncp_compra",
                "situacao",
            ):
                if not ex.get(k) and src.get(k):
                    ex[k] = src[k]

    lista = list(por_chave.values())
    for item in lista:
        item["chaves_cruzamento"] = {
            "credor_normalizado": normalizar_nome(item.get("fornecedor_nome")),
            "cnpj_cpf": normalizar_doc(item.get("fornecedor_documento")),
            "processo": normalizar_processo(item.get("processo")),
            "contrato_numero": normalizar_numero_doc(item.get("contrato"), ano=item.get("ano")),
            "ano": item.get("ano"),
            "unidade_gestora": normalizar_nome(item.get("unidade_nome") or item.get("orgao_nome")),
            "eh_consorcio_publico": eh_consorcio_publico(item.get("fornecedor_nome")),
        }
    lista.sort(key=lambda x: (x.get("ano") or 0, x.get("assinatura") or "", x.get("contrato") or ""), reverse=True)
    return lista


def unificar_contratacoes_diretas(
    pncp_editais: list[dict[str, Any]],
    ptp_diretas: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Vincula dispensas/inexigibilidades do PortalTP (com base_legal) aos atos do PNCP (com fornecedor/arquivos)."""
    pncp_diretas = [e for e in pncp_editais if e.get("eh_contratacao_direta")]
    usados_pncp: set[str] = set()
    unificados: list[dict[str, Any]] = []

    for d in ptp_diretas:
        d_toks = _tokens_texto(d.get("objeto"))
        d_ano = d.get("ano")
        d_mod = strip_accents(d.get("modalidade") or "").lower()
        melhor_p: dict[str, Any] | None = None
        melhor_score = 0.0
        for p in pncp_diretas:
            if p["id"] in usados_pncp:
                continue
            if p.get("ano") != d_ano:
                continue
            p_mod = strip_accents(p.get("modalidade") or "").lower()
            if ("dispensa" in d_mod) != ("dispensa" in p_mod):
                continue
            # Match exato pelo numero do ato/dispensa ou alta similaridade lexical do objeto
            d_num = normalizar_numero_doc(d.get("numero"))
            p_num = normalizar_numero_doc(p.get("titulo")) or normalizar_numero_doc(p.get("numero"))
            score = _jaccard(d_toks, _tokens_texto(p.get("objeto")))
            if d_num and p_num and d_num == p_num:
                score = max(score, 0.95)
            if score > melhor_score:
                melhor_score = score
                melhor_p = p

        reg = dict(d)
        reg["fontes_presentes"] = ["PortalTP-Colatina"]
        reg["trilhas_origem"] = [d["trilha_origem"]]
        reg["arquivos_publicados"] = []
        reg["numero_controle_pncp"] = None
        reg["valor_estimado_centavos"] = None
        reg["vinculo_pncp_score"] = None

        if melhor_p is not None and melhor_score >= 0.45:
            usados_pncp.add(melhor_p["id"])
            reg["fontes_presentes"].append("PNCP")
            reg["trilhas_origem"].append(melhor_p["trilha_origem"])
            reg["numero_controle_pncp"] = melhor_p.get("numero_controle_pncp")
            reg["arquivos_publicados"] = melhor_p.get("arquivos_publicados") or []
            reg["valor_estimado_centavos"] = melhor_p.get("valor_estimado_centavos")
            reg["vinculo_pncp_score"] = round(melhor_score, 3)
            if not reg.get("fornecedor_nome") and melhor_p.get("fornecedor_nome"):
                reg["fornecedor_nome"] = melhor_p.get("fornecedor_nome")
                reg["fornecedor_documento"] = melhor_p.get("fornecedor_documento")
            if not reg.get("valor_homologado_centavos") and melhor_p.get("valor_homologado_centavos"):
                reg["valor_homologado_centavos"] = melhor_p.get("valor_homologado_centavos")

        reg["justificativa_ou_ato_disponivel"] = bool(
            reg.get("base_legal") or reg.get("arquivos_publicados")
        )
        reg["chaves_cruzamento"] = {
            "credor_normalizado": normalizar_nome(reg.get("fornecedor_nome")),
            "cnpj_cpf": normalizar_doc(reg.get("fornecedor_documento")),
            "processo": normalizar_processo(reg.get("processo")),
            "numero_direta": normalizar_numero_doc(reg.get("numero")),
            "ano": reg.get("ano"),
            "unidade_gestora": normalizar_nome(reg.get("unidade_nome")),
        }
        unificados.append(reg)

    # Adiciona contratacoes diretas presentes apenas no PNCP
    for p in pncp_diretas:
        if p["id"] in usados_pncp:
            continue
        reg = {
            "id": p["id"],
            "fonte_sistema": "PNCP",
            "ano": p.get("ano"),
            "mes_referencia": (p.get("data_publicacao") or "")[:7] or None,
            "data_publicacao": p.get("data_publicacao"),
            "data_abertura": None,
            "data_homologacao": None,
            "modalidade": p.get("modalidade"),
            "numero": p.get("titulo") or p.get("numero"),
            "processo": None,
            "orgao_cnpj": p.get("orgao_cnpj"),
            "unidade_nome": p.get("unidade_nome") or p.get("orgao_nome"),
            "objeto": p.get("objeto"),
            "base_legal": None,
            "situacao": p.get("situacao"),
            "valor_estimado_centavos": p.get("valor_estimado_centavos"),
            "valor_homologado_centavos": p.get("valor_homologado_centavos"),
            "fornecedor_nome": p.get("fornecedor_nome"),
            "fornecedor_documento": p.get("fornecedor_documento"),
            "numero_controle_pncp": p.get("numero_controle_pncp"),
            "arquivos_publicados": p.get("arquivos_publicados") or [],
            "fontes_presentes": ["PNCP"],
            "trilhas_origem": [p["trilha_origem"]],
            "vinculo_pncp_score": 1.0,
            "justificativa_ou_ato_disponivel": bool(p.get("arquivos_publicados")),
            "chaves_cruzamento": {
                "credor_normalizado": normalizar_nome(p.get("fornecedor_nome")),
                "cnpj_cpf": normalizar_doc(p.get("fornecedor_documento")),
                "processo": None,
                "numero_direta": normalizar_numero_doc(p.get("titulo")) or normalizar_numero_doc(p.get("numero")),
                "ano": p.get("ano"),
                "unidade_gestora": normalizar_nome(p.get("unidade_nome") or p.get("orgao_nome")),
            },
        }
        unificados.append(reg)

    unificados.sort(
        key=lambda x: (x.get("ano") or 0, x.get("data_publicacao") or "", x.get("id") or ""),
        reverse=True,
    )
    return unificados


# ---------------------------------------------------------------------------
# 5. Pista: Mobiliario da Saude (2021-2024 e acompanhamento 2025-2026)
# ---------------------------------------------------------------------------

def coletar_pista_mobiliario(http: HttpClient) -> dict[str, Any]:
    """Coleta evidencias publicas para a pista nao verificada sobre mobiliario da Saude (2021-2026)."""
    candidatos_atas_contratos: list[dict[str, Any]] = []
    fns_investimento_2021_2024: list[dict[str, Any]] = []
    resumo_patrimonio_por_ano: list[dict[str, Any]] = []

    for ano in [2021, 2022, 2023, 2024, 2025, 2026]:
        # Atas de mobiliario (FMS ou compras centralizadas da Administracao Municipal)
        url_at = f"https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_atas?ano={ano}"
        for r in http.get_portaltp_json(url_at):
            ug = r.get("unidade_gestora") or ""
            obj = r.get("objeto") or ""
            obj_n = strip_accents(obj)
            if not RE_MOBILIARIO.search(obj_n) or RE_NAO_MOBILIARIO.search(obj_n):
                continue
            escopo_saude = eh_saude(ug, obj)
            escopo_centralizado = "ADMINISTRACAO MUNICIPAL" in obj_n.upper() and "PREFEITURA" in ug.upper()
            if not (escopo_saude or escopo_centralizado):
                continue
            candidatos_atas_contratos.append(
                {
                    "ano": ano,
                    "tipo_instrumento": "Ata de Registro de Precos",
                    "vinculo_saude": "direto_fms" if escopo_saude else "compra_centralizada_prefeitura",
                    "unidade_gestora": ug,
                    "numero": r.get("contrato"),
                    "processo": normalizar_processo(r.get("processo")),
                    "assinatura": r.get("assinatura"),
                    "fornecedor_nome": r.get("nome_favorecido"),
                    "fornecedor_documento": normalizar_doc(r.get("documento_favorecido")),
                    "valor_centavos": to_centavos(r.get("valor")),
                    "objeto": obj.strip(),
                    "trilha_origem": {
                        "url_api": url_at,
                        "url_publica": "https://colatina-es.portaltp.com.br/consultas/compras/atas.aspx",
                    },
                }
            )

        # Contratos de mobiliario/equipamentos na Saude
        url_ct = f"https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_contratos?ano={ano}"
        for r in http.get_portaltp_json(url_ct):
            ug = r.get("unidade_gestora") or ""
            obj = r.get("objeto") or ""
            obj_n = strip_accents(obj)
            if not eh_saude(ug, obj):
                continue
            if not RE_MOBILIARIO.search(obj_n) or RE_NAO_MOBILIARIO.search(obj_n):
                continue
            candidatos_atas_contratos.append(
                {
                    "ano": ano,
                    "tipo_instrumento": "Contrato",
                    "vinculo_saude": "direto_fms",
                    "unidade_gestora": ug,
                    "numero": r.get("contrato"),
                    "processo": normalizar_processo(r.get("processo")),
                    "assinatura": r.get("assinatura"),
                    "fornecedor_nome": r.get("nome_favorecido"),
                    "fornecedor_documento": normalizar_doc(r.get("documento_favorecido")),
                    "valor_centavos": to_centavos(r.get("valor")),
                    "objeto": obj.strip(),
                    "trilha_origem": {
                        "url_api": url_ct,
                        "url_publica": "https://colatina-es.portaltp.com.br/consultas/saude/contratosSaude.aspx",
                    },
                }
            )

        # Patrimonio publicado (json_bens_moveis) — somente FMS mobiliario
        fms_mob = []
        total_ano = 0
        for pg in range(1, 25):
            url_bm = (
                "https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_bens_moveis"
                f"?ano={ano}&pagina={pg}&tamanho=1000"
            )
            rows = http.get_portaltp_json(url_bm)
            if not rows:
                break
            total_ano += len(rows)
            for row in rows:
                if "FUNDO MUNICIPAL DE SAUDE" not in strip_accents(row.get("unidade_gestora") or "").upper():
                    continue
                classe = strip_accents(row.get("classe") or "").upper()
                txt_b = strip_accents((row.get("bem") or "") + " " + (row.get("descricao") or ""))
                if "MOBILIARIO" in classe or RE_MOBILIARIO.search(txt_b):
                    fms_mob.append(row)
            if len(rows) < 1000:
                break

        locs = Counter((x.get("localizacao") or "(sem localizacao)") for x in fms_mob)
        tipos = Counter((x.get("tipo") or "(sem tipo)") for x in fms_mob)
        soma_centavos = sum((to_centavos(x.get("valor")) or 0) for x in fms_mob)
        amostras_af = [
            {
                "tombamento": x.get("tombamento"),
                "data": x.get("data"),
                "tipo": x.get("tipo"),
                "bem": x.get("bem"),
                "localizacao": x.get("localizacao"),
                "valor_centavos": to_centavos(x.get("valor")),
                "descricao": (x.get("descricao") or "")[:220],
            }
            for x in fms_mob
            if "AF " in (x.get("descricao") or "").upper() or "LOCALIZAR" in (x.get("localizacao") or "").upper()
        ][:8]
        if not amostras_af:
            amostras_af = [
                {
                    "tombamento": x.get("tombamento"),
                    "data": x.get("data"),
                    "tipo": x.get("tipo"),
                    "bem": x.get("bem"),
                    "localizacao": x.get("localizacao"),
                    "valor_centavos": to_centavos(x.get("valor")),
                    "descricao": (x.get("descricao") or "")[:220],
                }
                for x in fms_mob[:5]
            ]
        resumo_patrimonio_por_ano.append(
            {
                "ano": ano,
                "total_registros_municipio": total_ano,
                "registros_mobiliario_fms": len(fms_mob),
                "soma_valor_mobiliario_fms_centavos": soma_centavos,
                "por_tipo_movimento": dict(tipos),
                "top_localizacoes": [{"localizacao": k, "quantidade": v} for k, v in locs.most_common(12)],
                "amostras_tombamento": amostras_af,
                "url_api": f"https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_bens_moveis?ano={ano}&pagina=1&tamanho=1000",
                "url_publica": "https://colatina-es.portaltp.com.br/consultas/bens/moveis.aspx",
            }
        )

    # FNS Investimento / Estruturacao 2021-2024 (possivel origem de recursos para equipamentos/mobiliario)
    for ano in [2021, 2022, 2023, 2024]:
        url_fns = (
            "https://consultafns.saude.gov.br/recursos/consulta-detalhada/detalhe-acao"
            f"?ano={ano}&estado=ES&municipio=320150&cpfCnpjUg=14578805000121&page=1&count=100"
        )
        dados = ((http.get_json(url_fns) or {}).get("resultado") or {}).get("dados") or []
        for row in dados:
            bloco = (row.get("blocoPacto") or {}).get("nome") or ""
            desc = row.get("descricao") or ""
            if "ESTRUTUR" in strip_accents(bloco + " " + desc).upper():
                fns_investimento_2021_2024.append(
                    {
                        "ano": ano,
                        "bloco": bloco,
                        "grupo": (row.get("grupoAcao") or {}).get("nome"),
                        "acao": desc,
                        "forma_repasse": row.get("formaRepasse"),
                        "valor_liquido_centavos": to_centavos(row.get("valorLiquido")),
                        "url_api": url_fns,
                    }
                )

    return {
        "status_investigacao": "hipotese_nao_verificada_em_fontes_publicas",
        "aviso": (
            "Pista relatada pelo usuario sobre mobiliario da Saude comprado antes de 2025. "
            "Os registros abaixo sao candidatos publicos para verificacao documental; "
            "nao ha prova publica de desvio de finalidade."
        ),
        "distincao_destino_vs_entrega_logistica": (
            "A presenca de tombamentos em unidades centrais como 'COORD. DE ATENCAO PRIMARIA', "
            "'ALMOXARIFADO SEMUS' ou 'AUDITORIO - SEMUS' pode corresponder a endereco de entrega "
            "logistica, central de distribuicao ou cadastro patrimonial desatualizado, o que difere "
            "juridicamente de descumprimento de destino obrigatorio vinculado em Termo de Referencia "
            "ou portaria de repasse."
        ),
        "candidatos_atas_e_contratos": candidatos_atas_contratos,
        "fns_estruturacao_2021_2024": fns_investimento_2021_2024,
        "resumo_patrimonio_bens_moveis_fms": resumo_patrimonio_por_ano,
        "elos_nao_publicados": [
            "Termo de Referencia/Edital completo com lista de unidades beneficiarias obrigatorias para as ARPs centralizadas (013032/2021, 014883/2022, 010434/2024) e ARP FMS 014334/2025.",
            "Vinculo direto entre numero de processo/contrato/empenho/nota fiscal e o numero de tombamento individual no endpoint json_bens_moveis (apenas parte dos registros menciona AF na descricao textual).",
            "Termo de recebimento definitivo com local efetivo de entrega e ateste.",
            "Historico cronologico de movimentacao/transferencia patrimonial entre unidades (json_bens_moveis publica apenas Aquisicao e Baixas, sem historico de transferencias internas).",
            "Ato formal de autorizacao de remanejamento patrimonial entre setores/unidades.",
            "Publicacao patrimonial de 2026 em json_bens_moveis (0 registros retornados ate a data da coleta).",
        ],
    }


# ---------------------------------------------------------------------------
# 5b. Trilha Prioritaria: Reparacao Rio Doce / Samarco / Anexo 8 na Saude
# ---------------------------------------------------------------------------

def coletar_trilha_rio_doce(
    http: HttpClient,
    anos: list[int],
    fns_data: dict[str, Any],
    contratos: list[dict[str, Any]],
    dados_empenhos_path: Path | None,
) -> dict[str, Any]:
    """Rastreia recursos vinculados de reparacao Rio Doce/Samarco (Anexo 8 / Decreto 12.412/2025) na Saude de Colatina.

    Separa:
    - Plano Estadual (SESA-ES / Complexo de Saude de Colatina) vs Receita Municipal (FMS Colatina);
    - Instrumentos anteriores Fundacao Renova / BANDES (fontes 189901000000/289901000000 e 189901000001/289901000001)
      e Assistencia Social (189901000002 PROFORT SUAS) vs Saude Municipal (189902000001 / 289902000001 ACORDO SAMARCO - SAUDE).

    Regra rigorosa: nunca soma valor como 'aplicado fora da finalidade' sem prova documental simultanea de
    vinculo, gasto, incompatibilidade e regra aplicavel na data da despesa.
    """
    # 1. Repasses FNS Fundo Rio Doce com detalhe de pagamento (Portaria, SEI, OB SIAFI, Banco/Agencia/Conta)
    repasses_fns_rio_doce: list[dict[str, Any]] = []
    for a in fns_data.get("acoes_detalhadas") or []:
        txt = f"{a.get('grupo') or ''} {a.get('acao_finalidade') or ''}".upper()
        if "RIO DOCE" not in txt and "FUNDAO" not in strip_accents(txt).upper():
            continue
        url_pag = (
            "https://consultafns.saude.gov.br/recursos/consulta-detalhada/detalhe-pagamento"
            f"?ano={a['ano']}&estado=ES&municipio=320150&cpfCnpjUg=14578805000121"
            f"&acoes={a['acao_id']}&page=1&count=50"
        )
        rows = ((http.get_json(url_pag) or {}).get("resultado") or {}).get("dados") or []
        for r in rows:
            repasses_fns_rio_doce.append(
                {
                    "ano": a["ano"],
                    "acao_id": a["acao_id"],
                    "bloco": a.get("bloco"),
                    "grupo": a.get("grupo"),
                    "finalidade_acao": a.get("acao_finalidade"),
                    "competencia": r.get("competencia"),
                    "ano_pagamento": r.get("anoPagamento"),
                    "mes_pagamento": r.get("mesPagamento"),
                    "portaria_ms": r.get("nuPortaria"),
                    "processo_sei": (r.get("id") or {}).get("processoFormatado")
                    or (r.get("id") or {}).get("processo"),
                    "tipo_documento_pagamento": r.get("tipoDocumentoPagamento"),
                    "documento_siafi": r.get("numeroDocumentoSiafi"),
                    "data_siafi": r.get("dataCriacaoSiafi"),
                    "banco": r.get("codigoBanco"),
                    "agencia": r.get("codigoAgencia"),
                    "conta_corrente": r.get("contaCorrente"),
                    "valor_liquido_centavos": to_centavos(r.get("valorLiquido")),
                    "trilha_origem": {
                        "url_api": url_pag,
                        "url_publica": "https://consultafns.saude.gov.br/#/detalhada",
                    },
                }
            )

    # 2. Empenhos municipais no PortalTP (189902000001/289902000001 Saude vs Renova anterior vs SUAS)
    empenhos_saude_samarco: list[dict[str, Any]] = []
    outras_fontes_rio_doce_renova: dict[str, dict[str, Any]] = {}
    for ano in anos:
        for mes in range(1, 13):
            mm = f"{mes:02d}"
            url_e = (
                "https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_empenhos"
                f"?ano={ano}&mes={mm}"
            )
            for r in http.get_portaltp_json(url_e):
                ft = (r.get("fonte_recurso") or "").strip()
                ft_u = strip_accents(ft).upper()
                ug = (r.get("unidade_gestora") or "").strip()
                ug_u = strip_accents(ug).upper()
                if not any(k in ft_u for k in ("SAMARCO", "RIO DOCE", "RENOVA", "1899", "2899")):
                    continue
                val_c = to_centavos(r.get("valor")) or 0
                if "FUNDO MUNICIPAL DE SAUDE" in ug_u and ("SAMARCO" in ft_u or "RIO DOCE" in ft_u or "8990200" in ft_u):
                    empenhos_saude_samarco.append(
                        {
                            "ano": ano,
                            "data": (r.get("data") or "")[:10],
                            "empenho": r.get("empenho"),
                            "especie": r.get("especie"),
                            "unidade_gestora": ug,
                            "fonte_recurso": ft,
                            "funcao": r.get("funcao"),
                            "subfuncao": r.get("subfuncao"),
                            "programa": r.get("programa"),
                            "elemento_despesa": r.get("elemento_despesa"),
                            "documento_favorecido": normalizar_doc(r.get("documento_favorecido")),
                            "nome_favorecido": (r.get("nome_favorecido") or "").strip(),
                            "valor_centavos": val_c,
                            "url_api": url_e,
                        }
                    )
                else:
                    chave_outra = f"{ano} | {ug} | {ft}"
                    if chave_outra not in outras_fontes_rio_doce_renova:
                        outras_fontes_rio_doce_renova[chave_outra] = {
                            "ano": ano,
                            "unidade_gestora": ug,
                            "fonte_recurso": ft,
                            "qtd_lancamentos": 0,
                            "valor_liquido_centavos": 0,
                        }
                    outras_fontes_rio_doce_renova[chave_outra]["qtd_lancamentos"] += 1
                    outras_fontes_rio_doce_renova[chave_outra]["valor_liquido_centavos"] += val_c

    # Agrupa empenhos PortalTP por numero de empenho (considerando anulacoes)
    emp_portaltp_agg: dict[str, dict[str, Any]] = {}
    for e in empenhos_saude_samarco:
        key = e["empenho"]
        if key not in emp_portaltp_agg:
            emp_portaltp_agg[key] = {
                "empenho": key,
                "ano": e["ano"],
                "data_emissao": e["data"],
                "fonte_recurso": e["fonte_recurso"],
                "elemento_despesa": e["elemento_despesa"],
                "documento_favorecido": e["documento_favorecido"],
                "nome_favorecido": e["nome_favorecido"],
                "valor_original_centavos": 0,
                "valor_anulado_centavos": 0,
                "valor_liquido_empenhado_centavos": 0,
                "valor_pago_tcees_centavos": 0,
                "competencias_pagamento_tcees": [],
                "acao_orcamentaria_tcees": None,
                "subfuncao_tcees": None,
                "contratos_associados_fornecedor": [],
                "status_compatibilidade_plano": None,
                "url_api": e["url_api"],
            }
        if e["valor_centavos"] >= 0:
            emp_portaltp_agg[key]["valor_original_centavos"] += e["valor_centavos"]
        else:
            emp_portaltp_agg[key]["valor_anulado_centavos"] += abs(e["valor_centavos"])
        emp_portaltp_agg[key]["valor_liquido_empenhado_centavos"] += e["valor_centavos"]

    # 3. Cruzamento somente leitura com pagamentos TCE-ES (dados.json) na Fonte 899 / 0200
    pagamentos_tcees_899_centavos = 0
    qtd_regs_tcees_899 = 0
    if dados_empenhos_path and dados_empenhos_path.exists():
        try:
            d_emp = json.loads(dados_empenhos_path.read_text(encoding="utf-8"))
            for r in d_emp.get("registros") or []:
                if r.get("codigo_fonte_recurso") != "899" and "SAMARCO" not in (r.get("fonte_recurso") or "").upper():
                    continue
                qtd_regs_tcees_899 += 1
                vc = int(r.get("valor_centavos") or 0)
                pagamentos_tcees_899_centavos += vc
                # Normaliza numero do empenho para casar '00002206' + '2026' <-> '0002206/2026'
                num_int = int(re.sub(r"\D", "", str(r.get("empenho") or "0")) or "0")
                ex = str(r.get("exercicio_empenho") or "")
                emp_key = f"{num_int:07d}/{ex}"
                if emp_key not in emp_portaltp_agg:
                    emp_portaltp_agg[emp_key] = {
                        "empenho": emp_key,
                        "ano": int(ex) if ex.isdigit() else None,
                        "data_emissao": None,
                        "fonte_recurso": f"{r.get('codigo_fonte_recurso')}/{r.get('codigo_detalhamento_fonte_recurso')} - {r.get('fonte_recurso')}",
                        "elemento_despesa": None,
                        "documento_favorecido": r.get("cnpj_cpf"),
                        "nome_favorecido": r.get("credor"),
                        "valor_original_centavos": None,
                        "valor_anulado_centavos": None,
                        "valor_liquido_empenhado_centavos": None,
                        "valor_pago_tcees_centavos": 0,
                        "competencias_pagamento_tcees": [],
                        "acao_orcamentaria_tcees": None,
                        "subfuncao_tcees": None,
                        "contratos_associados_fornecedor": [],
                        "status_compatibilidade_plano": None,
                        "url_api": (r.get("fonte") or {}).get("url"),
                    }
                agg = emp_portaltp_agg[emp_key]
                agg["valor_pago_tcees_centavos"] += vc
                comp = r.get("competencia")
                if comp and comp not in agg["competencias_pagamento_tcees"]:
                    agg["competencias_pagamento_tcees"].append(comp)
                agg["acao_orcamentaria_tcees"] = f"{r.get('codigo_acao_orcamentaria')} - {r.get('acao_orcamentaria')}"
                agg["subfuncao_tcees"] = r.get("subfuncao")
        except Exception:
            pass

    # Vincula contratos conhecidos do fornecedor e classifica status sem imputar desvio
    contratos_por_doc: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ct in contratos:
        dc = ct["chaves_cruzamento"].get("cnpj_cpf")
        if dc:
            contratos_por_doc[dc].append(
                {
                    "contrato": ct.get("contrato"),
                    "ano": ct.get("ano"),
                    "processo": ct.get("processo"),
                    "valor_centavos": ct.get("valor_centavos"),
                    "objeto": (ct.get("objeto") or "")[:200],
                }
            )

    empenhos_consolidados = []
    for agg in sorted(
        emp_portaltp_agg.values(),
        key=lambda x: (x.get("valor_pago_tcees_centavos") or 0, x.get("valor_liquido_empenhado_centavos") or 0),
        reverse=True,
    ):
        agg["competencias_pagamento_tcees"].sort()
        dc = agg.get("documento_favorecido")
        if dc and dc in contratos_por_doc:
            agg["contratos_associados_fornecedor"] = contratos_por_doc[dc][:5]
        liq_emp = agg.get("valor_liquido_empenhado_centavos")
        nome_u = normalizar_nome(agg.get("nome_favorecido")) or ""
        if liq_emp == 0 and (agg.get("valor_anulado_centavos") or 0) > 0:
            agg["status_compatibilidade_plano"] = "anulado_integralmente_sem_pagamento"
        elif agg.get("empenho") == "0002207/2026":
            agg["status_compatibilidade_plano"] = (
                "lacuna_demonstracao_especifica_acao_2113_hospitalar_sem_chave_empenho_contrato_tcees"
            )
        elif any(k in nome_u for k in ("CIM NOROESTE", "PRIME CONSULTORIA", "VITORIA PRIME", "RMV LOCACOES")):
            agg["status_compatibilidade_plano"] = (
                "afinidade_textual_com_eixos_plano_pendente_extrato_e_chave_empenho_contrato"
            )
        elif "BELABRU" in nome_u:
            agg["status_compatibilidade_plano"] = (
                "empenhado_capital_unidade_movel_vacinacao_sem_pagamento_tcees_ate_recorte_pendente_conferencia_plano"
            )
        else:
            agg["status_compatibilidade_plano"] = (
                "lacuna_documental_sem_contrato_vinculado_publicado_para_conferencia_de_enquadramento"
            )
        empenhos_consolidados.append(agg)

    # Conta marcadores contabeis especificos em dados.json (FRDC, 899/0200, 899/0100)
    pago_frdc_centavos = 0
    qtd_frdc = 0
    pago_899_0100_centavos = 0
    qtd_899_0100 = 0
    if dados_empenhos_path and dados_empenhos_path.exists():
        try:
            d_emp_m = json.loads(dados_empenhos_path.read_text(encoding="utf-8"))
            for r in d_emp_m.get("registros") or []:
                comp_f = str(r.get("complemento_fonte_recurso") or "").upper()
                cod_f = str(r.get("codigo_fonte_recurso") or "")
                cod_d = str(r.get("codigo_detalhamento_fonte_recurso") or "")
                vc = int(r.get("valor_centavos") or 0)
                if "FRDC" in comp_f:
                    qtd_frdc += 1
                    pago_frdc_centavos += vc
                if cod_f == "899" and cod_d == "0100":
                    qtd_899_0100 += 1
                    pago_899_0100_centavos += vc
        except Exception:
            pass

    tot_fns_2025 = sum((x["valor_liquido_centavos"] or 0) for x in repasses_fns_rio_doce if x["ano"] == 2025)
    tot_fns_2026 = sum((x["valor_liquido_centavos"] or 0) for x in repasses_fns_rio_doce if x["ano"] == 2026)
    tot_fns_custeio = sum(
        (x["valor_liquido_centavos"] or 0)
        for x in repasses_fns_rio_doce
        if "MANUTEN" in strip_accents(x.get("bloco") or "").upper()
    )
    tot_fns_invest = sum(
        (x["valor_liquido_centavos"] or 0)
        for x in repasses_fns_rio_doce
        if "ESTRUTUR" in strip_accents(x.get("bloco") or "").upper()
    )
    tot_emp_liq = sum((x.get("valor_liquido_empenhado_centavos") or 0) for x in empenhos_consolidados)

    camadas_separadas = [
        {
            "marcador": "teto_municipal_divulgado_es",
            "rotulo": "Teto municipal divulgado (SERD/Governo ES — previsto, nao e portaria nem credito)",
            "valor_centavos": 9310000000,
            "status": "previsto_divulgado",
            "esfera": "municipal",
            "fonte": "https://www.es.gov.br/Noticia/rio-doce-cidades-capixabas-impactadas-pelo-desastre-de-mariana-receberao-r-700-milhoes-para-investimento-em-saude",
        },
        {
            "marcador": "plano_municipal_aprovado_cet_62_2025",
            "rotulo": "Plano Municipal de Acao aprovado (Resolucao CMS 11/2025 + Resolucao CET 62/2025)",
            "valor_centavos": 4274658500,
            "status": "aprovado_governanca",
            "esfera": "municipal",
            "fonte": "https://www.gov.br/saude/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/cet-rio-doce/planos-de-acao/colatina-es",
        },
        {
            "marcador": "autorizado_portaria_gm_ms_8118_2025",
            "rotulo": "Autorizado — Portaria GM/MS nº 8.118/2025 (exercicio 2025)",
            "valor_centavos": 2912717176,
            "status": "autorizado_portaria",
            "esfera": "municipal",
            "fonte": "https://bvsms.saude.gov.br/bvs/saudelegis/gm/2025/prt8118_18_09_2025.html",
        },
        {
            "marcador": "autorizado_portaria_gm_ms_11542_2026",
            "rotulo": "Autorizado — Portaria GM/MS nº 11.542/2026 (exercicio 2026)",
            "valor_centavos": 1361941427,
            "status": "autorizado_portaria",
            "esfera": "municipal",
            "fonte": "https://bvsms.saude.gov.br/bvs/saudelegis/gm/2026/prt11542_09_06_2026.html",
        },
        {
            "marcador": "credito_fns_fundo_rio_doce_custeio_cc_0000909025",
            "rotulo": "Credito FNS efetivo — Custeio / Manutencao (BB Ag. 001120 c/c 0000909025, 5 OBs 2025-2026)",
            "valor_centavos": tot_fns_custeio,
            "status": "creditado_fns",
            "esfera": "municipal",
            "fonte": "https://consultafns.saude.gov.br/#/detalhada",
        },
        {
            "marcador": "credito_fns_fundo_rio_doce_investimento_cc_0000909033",
            "rotulo": "Credito FNS efetivo — Investimento / Estruturacao (BB Ag. 001120 c/c 0000909033, 3 OBs 2025-2026)",
            "valor_centavos": tot_fns_invest,
            "status": "creditado_fns",
            "esfera": "municipal",
            "fonte": "https://consultafns.saude.gov.br/#/detalhada",
        },
        {
            "marcador": "credito_fns_fundo_rio_doce_total_2025_2026",
            "rotulo": "Total creditado FNS Fundo Rio Doce ao FMS Colatina (8 OBs: dez/2025 + jun/2026)",
            "valor_centavos": tot_fns_2025 + tot_fns_2026,
            "status": "creditado_fns",
            "esfera": "municipal",
            "fonte": "https://consultafns.saude.gov.br/#/detalhada",
        },
        {
            "marcador": "empenhado_liquido_portaltp_189902000001_289902000001",
            "rotulo": "Empenhado liquido PortalTP (189902000001 / 289902000001 ACORDO SAMARCO - SAUDE, 2026)",
            "valor_centavos": tot_emp_liq,
            "status": "empenhado_municipal",
            "esfera": "municipal",
            "fonte": "https://colatina-es.portaltp.com.br/api/despesas/api-empenhos.aspx",
        },
        {
            "marcador": "executado_pago_tcees_fonte_899_det_0200",
            "rotulo": "Pago TCE-ES — Fonte 899 / Detalhamento 0200 RECURSOS ACORDO SAMARCO (41 linhas, 2026-03 a 2026-10)",
            "valor_centavos": pagamentos_tcees_899_centavos,
            "status": "pago_divergencia_classificacao_frdc",
            "esfera": "municipal",
            "fonte": "https://dados.es.gov.br/dataset/tcees-empenho",
        },
        {
            "marcador": "executado_pago_tcees_complemento_frdc",
            "rotulo": "Pago TCE-ES — Complemento FRDC (Portaria Normativa TCE-ES nº 77/2025)",
            "valor_centavos": pago_frdc_centavos,
            "status": "lacuna_marcacao_contabil",
            "esfera": "municipal",
            "fonte": "https://www.tcees.tc.br/wp-content/uploads/formidable/39/Orientacao-para-classificacao-dos-recursos-oriundos-do-Fundo-Rio-Doce.pdf",
        },
        {
            "marcador": "executado_pago_tcees_fonte_899_det_0100_renova_saude",
            "rotulo": "Pago TCE-ES Saude — Fonte 899 / Detalhamento 0100 Renova (PG-14 / instrumento anterior)",
            "valor_centavos": pago_899_0100_centavos,
            "status": "sem_ocorrencia_na_base_saude",
            "esfera": "municipal",
            "fonte": "https://portalunicoriodoce.es.gov.br/cif/deliberacoes/2024/cif_deliberacao_824_2024.pdf",
        },
        {
            "marcador": "parcela_estadual_anexo_8_es",
            "rotulo": "Parcela Estadual Anexo 8 (alinea d — SESA/ES, inclui Complexo Hospitalar Colatina; NAO e receita municipal)",
            "valor_centavos": 26000000000,
            "status": "esfera_estadual_separada",
            "esfera": "estadual",
            "fonte": "https://www.es.gov.br/Noticia/governador-casagrande-anuncia-plano-estadual-do-programa-especial-de-saude-do-rio-doce",
        },
        {
            "marcador": "valor_documentado_aplicado_fora_da_finalidade",
            "rotulo": "Valor documentado como aplicado fora da finalidade (so soma com vinculo + gasto + incompatibilidade + regra comprovados)",
            "valor_centavos": 0,
            "status": "zero_nao_imputacao",
            "esfera": "municipal",
            "fonte": "RIO-DOCE.md e METODOLOGIA.md",
        },
    ]

    return {
        "reconciliado_com_relatorio": "RIO-DOCE.md",
        "governanca_e_marcos_normativos": {
            "acordo_base": "Acordo Judicial de Reparacao Integral e Definitiva da Bacia do Rio Doce (STF Peticao nº 13.157/DF, celebrado 25/10/2024, homologado 06/11/2024), Anexo 8 (PES Rio Doce) e Anexo 15 (49 municipios).",
            "decreto_fundo_rio_doce": "Decreto Federal nº 12.412, de 18 de marco de 2025 (gestao do Fundo Rio Doce).",
            "resolucao_cet_municipal_colatina": "Resolucao CMS nº 11/2025 (19/09/2025), Plano de Acao publicado em 22/09/2025 (R$ 42.746.585,00) e Resolucao CET nº 62, de 02/10/2025 (Nota Tecnica nº 57).",
            "regra_remanejamento_vigente": "Resolucao CET nº 74, de 20/05/2026 + Instrutivo: veda remanejamento entre dotacoes distintas e troca custeio <-> investimento nos recursos de 2025; admite remanejamento dentro da mesma dotacao e natureza com formalizacao; recursos de 2026 observarao ato normativo proprio.",
            "orientacao_contabil_tcees": "Portaria Normativa TCE-ES nº 77/2025: recursos do Fundo Rio Doce (Decreto 12.412/2025) devem usar fonte de transferencia da Uniao + complemento FRDC; fonte 899/0100 (Renova) e 899/0200 (Samarco) sao orientadas para transferencias diretas.",
            "instrumento_anterior_pg14_renova": "Deliberacao CIF nº 824, de 27/09/2024, aprovou o Plano de Acao de Colatina no PG-14 (Renova/TTAC), sem valor financeiro publicado no PDF e sem pagamento localizado no FMS (0 ocorrencias 899/0100 em 2025-2026; na Prefeitura/SANEAR ha obras sob 189901000000 C.R BANDES 001/2018 e 289901000001 Agenda Integrada Renova).",
            "url_plano_municipal_ms": "https://www.gov.br/saude/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/cet-rio-doce/planos-de-acao/colatina-es",
            "portarias_repasse_fns": [
                "Portaria GM/MS nº 8.118, de 17/09/2025 (autorizado R$ 29.127.171,76; creditado FNS 6 OBs dez/2025 = R$ 29.127.168,56)",
                "Portaria GM/MS nº 11.542, de 08/06/2026 (autorizado e creditado FNS 2 OBs em 29/06/2026 = R$ 13.619.414,27; acao 00XW, fonte 1132, PTRES 264225)",
            ],
            "eixos_plano_municipal_colatina": [
                {"eixo": "Eixo 1 — Atencao a Saude", "orcamento_centavos": 3084228000, "resumo": "Locacao de 12 veiculos c/ motorista/combustivel APS, vans transporte sanitario, 5 ambulancias tipo B, consultas especializadas, medicos via consorcio (CIM-Noroeste), exames laboratoriais/imagem, tablets e dados moveis para 300 ACS."},
                {"eixo": "Eixo 2 — Vigilancia", "orcamento_centavos": 153392200, "resumo": "Locacao de 4 veiculos c/ motorista para vigilancias, tablets e dados moveis para ACE."},
                {"eixo": "Eixo 3 — Infraestrutura", "orcamento_centavos": 1037038300, "resumo": "Construcao UBS Maria Ortiz (R$ 2,56 mi), mobiliario/equipamentos UBS Maria Ortiz (R$ 853,6 mil), rede de fibra optica ~40 unidades (R$ 4,20 mi), microcomputadores/notebooks/monitores/nobreaks (R$ 2,76 mi)."},
            ],
        },
        "camadas_separadas_nao_somaveis": camadas_separadas,
        "divergencia_classificacao_frdc": {
            "tipo": "divergencia_documental_classificacao_contabil",
            "imputa_desvio": False,
            "resumo": (
                "Os repasses federais de R$ 42.746.582,83 ingressaram via FNS sob o rotulo 'Fundo Rio Doce — Decreto 12.412/2025' "
                "(8 OBs nas contas BB 0000909025 e 0000909033), mas a execucao paga no TCE-ES (R$ 12.309.005,18) aparece integralmente "
                "na fonte 899 / detalhamento 0200 ('RECURSOS ACORDO SAMARCO'), com 0 registros no complemento FRDC previsto pela "
                "Portaria Normativa TCE-ES nº 77/2025. Exige reconciliacao contabil receita x despesa e extratos das contas vinculadas."
            ),
            "qtd_registros_frdc": qtd_frdc,
            "pago_frdc_centavos": pago_frdc_centavos,
            "qtd_registros_899_0200": qtd_regs_tcees_899,
            "pago_899_0200_centavos": pagamentos_tcees_899_centavos,
            "qtd_registros_899_0100_saude": qtd_899_0100,
        },
        "empenhos_em_foco_sem_imputacao": [
            {
                "empenho": "0001325/2026",
                "fornecedor": "MAPDATA-TECNOLOGIA,INFORMATICA E COMERCIO LTDA",
                "cnpj": "66582784000111",
                "valor_pago_centavos": 1347200,
                "competencia_tcees": "2026-08",
                "fonte": "189902000001 / TCE-ES 899-0200",
                "elemento_despesa": "44904000000 - SERVICOS DE TECNOLOGIA DA INFORMACAO E COMUNICACAO - PJ",
                "acao_orcamentaria": "2.094 - MANUTENÇÃO DAS AÇÕES ADMINISTRATIVAS DA SEMUS",
                "classificacao": "lacuna",
                "analise": (
                    "Nao foi localizado contrato ou dispensa publicado no PNCP/PortalTP Saude 2025-2026 vinculando "
                    "este pagamento de TI administrativa a item especifico do Plano de Acao (que preve TI como investimento no Eixo 3, Acao 4). "
                    "Registrado como lacuna documental; nao contabilizado como desvio."
                ),
            },
            {
                "empenho": "0002207/2026",
                "fornecedor": "CONSORCIO PUBLICO DA REGIAO NOROESTE - CIM NOROESTE",
                "cnpj": "02236721000120",
                "valor_pago_centavos": 200000000,
                "competencia_tcees": "2026-06",
                "fonte": "289902000001 / TCE-ES 899-0200",
                "elemento_despesa": "33933950000 - SERV.MEDICO-HOSPITAL., ODONTOL .E LABORATORIAIS",
                "acao_orcamentaria": "2.113 - AMPLIAÇÃO E MANUTENÇÃO DA ASSISTÊNCIA HOSPITALAR E AMBULATORIAL",
                "classificacao": "lacuna",
                "analise": (
                    "O CIM Noroeste possui contratos de programa vigentes (000037/2026 R$ 8 mi TVSPS/consultas/exames; "
                    "000027/2026 R$ 5,975 mi servicos medicos UBS/Policlinica/PAM; 000022/2025 R$ 10 mi ambulatorial/hospitalar), "
                    "mas a base TCE-ES nao informa numero do contrato e a rubrica 2.113 ('hospitalar') nao corresponde literalmente "
                    "as linhas do Plano Municipal (consultas, exames e plantoes). Registrado como lacuna de demonstracao especifica; nao imputa desvio."
                ),
            },
        ],
        "separacao_esferas_e_instrumentos": {
            "plano_estadual_es_complexo_colatina": (
                "Parcela estadual do Anexo 8 (alinea d, R$ 260 mi para o ES — SESA/ES e SERD, anuncio 12/02/2026): "
                "inclui o Complexo Hospitalar de Colatina (Hospital Silvio Avidos / SRS / Policlinica). "
                "Execucao estadual — NAO e receita nem despesa do FMS Colatina."
            ),
            "receita_municipal_fms_anexo_8": (
                "Repasses Fundo a Fundo via FNS ao FMS Colatina (CNPJ 14.578.805/0001-21) em duas contas segregadas no "
                "Banco do Brasil (001, Ag. 001120): conta 0000909025 (Manutencao/Custeio, 5 OBs = R$ 30.785.865,51) e "
                "conta 0000909033 (Estruturacao/Investimento, 3 OBs = R$ 11.960.717,32). "
                "Na contabilidade municipal aparecem nas fontes 189902000001 (exercicio) e 289902000001 (superavit anterior) — 'ACORDO SAMARCO - SAUDE' "
                "(no TCE-ES CidadES: fonte 899, detalhamento 0200, sem complemento FRDC)."
            ),
            "instrumentos_anteriores_renova_e_nao_saude_segregados": list(outras_fontes_rio_doce_renova.values()),
        },
        "resumo_financeiro": {
            "teto_municipal_divulgado_centavos": 9310000000,
            "plano_municipal_aprovado_centavos": 4274658500,
            "autorizado_portarias_centavos": 4274658603,
            "repasses_fns_2025_centavos": tot_fns_2025,
            "repasses_fns_2026_centavos": tot_fns_2026,
            "repasses_fns_total_2025_2026_centavos": tot_fns_2025 + tot_fns_2026,
            "repasses_fns_custeio_conta_0000909025_centavos": tot_fns_custeio,
            "repasses_fns_investimento_conta_0000909033_centavos": tot_fns_invest,
            "empenhado_liquido_portaltp_2026_centavos": tot_emp_liq,
            "pago_tcees_fonte_899_0200_2026_centavos": pagamentos_tcees_899_centavos,
            "pago_tcees_complemento_frdc_centavos": pago_frdc_centavos,
            "pago_tcees_fonte_899_0100_renova_saude_centavos": pago_899_0100_centavos,
            "registros_pagos_tcees_fonte_899": qtd_regs_tcees_899,
            "valor_documentado_fora_finalidade_centavos": 0,
            "criterio_nao_soma_desvio": (
                "Valor documentado fora da finalidade mantido em R$ 0,00: nenhum gasto possui comprovacao documental "
                "simultanea de vinculo, incompatibilidade com o Plano de Acao vigente na data da despesa e regra violada. "
                "As camadas (teto, plano, autorizacao, credito FNS e execucao por marcador) sao apresentadas separadamente sem somatorio cruzado."
            ),
        },
        "repasses_fns_detalhados": repasses_fns_rio_doce,
        "empenhos_e_pagamentos_saude_samarco": empenhos_consolidados,
        "lacunas_para_fechamento_probatorio": [
            "Divergencia documental de classificacao contabil: credito FNS entrou como 'Fundo Rio Doce — Decreto 12.412/2025' (8 OBs nas contas BB 0000909025 e 0000909033), mas os R$ 12.309.005,18 pagos no TCE-ES estao na fonte 899/0200 sem o complemento FRDC orientado pela Portaria Normativa TCE-ES nº 77/2025.",
            "Falta extrato bancario publico das contas 0000909025 (custeio) e 0000909033 (investimento) para comprovar de qual conta saiu cada pagamento sob 189902000001/289902000001 e conferir o cumprimento da vedacao custeio <-> investimento da Resolucao CET nº 74/2026.",
            "Empenho 0001325/2026 (MAPDATA-TECNOLOGIA, R$ 13.472,00, elemento 44904000000 TIC, acao 2.094 Administracao SEMUS): sem contrato/dispensa publicado no PNCP/PortalTP vinculando ao Plano de Acao.",
            "Empenho 0002207/2026 (CIM NOROESTE, R$ 2.000.000,00, acao 2.113 Assistencia Hospitalar e Ambulatorial): sem chave empenho -> contrato no TCE-ES e com rotulo 'hospitalar' distinto das linhas nominais do Plano Municipal.",
            "Acoes de investimento do Eixo 3 do Plano (obra UBS Maria Ortiz R$ 2,56 mi, mobiliario UBS R$ 853,6 mil, fibra optica R$ 4,20 mi, computadores/tablets R$ 2,76 mi) nao aparecem pagas sob 899/0200 no recorte TCE-ES ate 2026-10; o empenho 0003314/2026 (Belabru, R$ 632 mil, unidade movel de vacinacao) aparece empenhado sem pagamento homologado ate 2026-10.",
            "Instrumento anterior PG-14/Renova (Deliberacao CIF nº 824/2024): nao ha valor financeiro publicado no PDF da deliberacao nem comprovacao publica de ingresso/pagamento no FMS (0 ocorrencias 899/0100).",
        ],
    }


# ---------------------------------------------------------------------------
# 6. Similaridade de objetos (CPU TF-IDF + GPU local PyTorch/SentenceTransformers)
# ---------------------------------------------------------------------------

def _tfidf_vectors(texts: list[str]) -> tuple[list[str], list[dict[int, float]]]:
    docs = [list(_tokens_texto(t)) for t in texts]
    df: Counter[str] = Counter()
    for d in docs:
        for tok in set(d):
            df[tok] += 1
    vocab = sorted(df.keys())
    idx_map = {w: i for i, w in enumerate(vocab)}
    n = max(len(docs), 1)
    vecs: list[dict[int, float]] = []
    for d in docs:
        tf = Counter(d)
        v: dict[int, float] = {}
        norm_sq = 0.0
        for w, c in tf.items():
            idf = math.log((1 + n) / (1 + df[w])) + 1.0
            val = (c / max(len(d), 1)) * idf
            v[idx_map[w]] = val
            norm_sq += val * val
        norm = math.sqrt(norm_sq) or 1.0
        vecs.append({k: val / norm for k, val in v.items()})
    return vocab, vecs


def _cosine_sparse(a: dict[int, float], b: dict[int, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b[k] for k, v in a.items() if k in b)


def executar_similaridade_e_benchmark_gpu(
    textos: list[str],
    run_gpu: bool = True,
) -> tuple[list[list[float]], dict[str, Any]]:
    """Calcula matriz de similaridade de objetos e benchmark CPU vs GPU local (RTX 3050).

    Toda execucao e 100% local. Nenhum texto e enviado a servicos externos.
    """
    n = len(textos)
    vocab, vecs = _tfidf_vectors(textos)

    # 1. Matriz TF-IDF CPU (referencia deterministica)
    t0_cpu_tfidf = time.perf_counter()
    sim_tfidf = [[0.0] * n for _ in range(n)]
    for i in range(n):
        sim_tfidf[i][i] = 1.0
        for j in range(i + 1, n):
            s = _cosine_sparse(vecs[i], vecs[j])
            sim_tfidf[i][j] = s
            sim_tfidf[j][i] = s
    tfidf_cpu_ms = round((time.perf_counter() - t0_cpu_tfidf) * 1000.0, 2)

    bench: dict[str, Any] = {
        "hardware": "CPU apenas (PyTorch/CUDA nao carregado neste interpretador)",
        "metodo": "TF-IDF cosseno em Python puro",
        "n_textos": n,
        "n_pares": (n * (n - 1)) // 2,
        "tempo_cpu_ms": tfidf_cpu_ms,
        "tempo_gpu_ms": None,
        "speedup": None,
        "observacao": (
            "Execute com o interpretador Python com PyTorch CUDA para embeddings neurais "
            "multilingues e benchmark CPU vs RTX 3050."
        ),
    }

    if not run_gpu or n < 2:
        return sim_tfidf, bench

    try:
        import torch  # type: ignore

        if not torch.cuda.is_available():
            bench["observacao"] = "PyTorch instalado, porem CUDA indisponivel neste ambiente."
            return sim_tfidf, bench

        gpu_name = torch.cuda.get_device_name(0)
        # Tenta embeddings neurais locais (SentenceTransformers) — 100% local na RTX 3050
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore

            model_name = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
            # Benchmark CPU vs GPU em lote real + lote expandido (minimo 256 textos) para medir ganho real de GPU
            batch_bench = list(textos)
            while len(batch_bench) < 256:
                batch_bench.extend(textos)
            batch_bench = batch_bench[:256]

            model_cpu = SentenceTransformer(model_name, device="cpu")
            # Warmup CPU
            _ = model_cpu.encode(textos[: min(4, n)], normalize_embeddings=True, show_progress_bar=False)
            t0 = time.perf_counter()
            emb_cpu_real = model_cpu.encode(
                textos, batch_size=32, normalize_embeddings=True, convert_to_tensor=True, show_progress_bar=False
            )
            _ = torch.matmul(emb_cpu_real, emb_cpu_real.T)
            t_cpu_real_ms = (time.perf_counter() - t0) * 1000.0

            t0_b = time.perf_counter()
            emb_cpu_b = model_cpu.encode(
                batch_bench, batch_size=32, normalize_embeddings=True, convert_to_tensor=True, show_progress_bar=False
            )
            _ = torch.matmul(emb_cpu_b, emb_cpu_b.T)
            t_cpu_batch_ms = (time.perf_counter() - t0_b) * 1000.0
            del model_cpu

            model_gpu = SentenceTransformer(model_name, device="cuda")
            _ = model_gpu.encode(textos[: min(4, n)], normalize_embeddings=True, show_progress_bar=False)
            torch.cuda.synchronize()

            t1 = time.perf_counter()
            emb_gpu_real = model_gpu.encode(
                textos, batch_size=32, normalize_embeddings=True, convert_to_tensor=True, show_progress_bar=False
            )
            sim_gpu_real = torch.matmul(emb_gpu_real, emb_gpu_real.T)
            torch.cuda.synchronize()
            t_gpu_real_ms = (time.perf_counter() - t1) * 1000.0

            t1_b = time.perf_counter()
            emb_gpu_b = model_gpu.encode(
                batch_bench, batch_size=32, normalize_embeddings=True, convert_to_tensor=True, show_progress_bar=False
            )
            _ = torch.matmul(emb_gpu_b, emb_gpu_b.T)
            torch.cuda.synchronize()
            t_gpu_batch_ms = (time.perf_counter() - t1_b) * 1000.0

            sim_neural = sim_gpu_real.detach().cpu().tolist()
            # Combina similaridade neural e TF-IDF (media ponderada 0.65 neural + 0.35 lexical) para reduzir falsos positivos genericos
            sim_comb = [[0.0] * n for _ in range(n)]
            for i in range(n):
                sim_comb[i][i] = 1.0
                for j in range(i + 1, n):
                    val = max(0.0, min(1.0, 0.65 * float(sim_neural[i][j]) + 0.35 * sim_tfidf[i][j]))
                    sim_comb[i][j] = val
                    sim_comb[j][i] = val

            bench = {
                "hardware": f"{gpu_name} (CUDA {torch.version.cuda}, PyTorch {torch.__version__})",
                "metodo": f"Embeddings locais {model_name} + similaridade cosseno (combinado com TF-IDF lexical)",
                "n_textos": n,
                "n_pares": (n * (n - 1)) // 2,
                "tempo_cpu_ms": round(t_cpu_real_ms, 2),
                "tempo_gpu_ms": round(t_gpu_real_ms, 2),
                "speedup": round(t_cpu_real_ms / max(t_gpu_real_ms, 0.01), 2),
                "benchmark_lote_256": {
                    "n_textos": len(batch_bench),
                    "tempo_cpu_ms": round(t_cpu_batch_ms, 2),
                    "tempo_gpu_ms": round(t_gpu_batch_ms, 2),
                    "speedup": round(t_cpu_batch_ms / max(t_gpu_batch_ms, 0.01), 2),
                },
                "observacao": (
                    "Inferencia executada 100% localmente na RTX 3050 para triagem semantica de objetos "
                    "de contratacoes diretas. Nenhum dado foi enviado a servicos externos."
                ),
            }
            return sim_comb, bench
        except Exception as st_err:
            # Fallback GPU: multiplicacao densa TF-IDF em CUDA vs CPU
            d_vocab = max(len(vocab), 1)
            mat_cpu = torch.zeros((n, d_vocab), dtype=torch.float32)
            for i, v in enumerate(vecs):
                for k, val in v.items():
                    mat_cpu[i, k] = val
            t0 = time.perf_counter()
            for _ in range(20):
                _ = torch.matmul(mat_cpu, mat_cpu.T)
            t_cpu_ms = (time.perf_counter() - t0) * 1000.0

            mat_gpu = mat_cpu.to("cuda")
            _ = torch.matmul(mat_gpu, mat_gpu.T)
            torch.cuda.synchronize()
            t1 = time.perf_counter()
            for _ in range(20):
                _ = torch.matmul(mat_gpu, mat_gpu.T)
            torch.cuda.synchronize()
            t_gpu_ms = (time.perf_counter() - t1) * 1000.0
            bench = {
                "hardware": f"{gpu_name} (CUDA {torch.version.cuda}, PyTorch {torch.__version__})",
                "metodo": "Matriz TF-IDF cosseno em PyTorch CUDA (fallback sem SentenceTransformers)",
                "n_textos": n,
                "n_pares": (n * (n - 1)) // 2,
                "tempo_cpu_ms": round(t_cpu_ms, 2),
                "tempo_gpu_ms": round(t_gpu_ms, 2),
                "speedup": round(t_cpu_ms / max(t_gpu_ms, 0.01), 2),
                "observacao": f"Fallback matricial CUDA (motivo SentenceTransformers: {st_err}).",
            }
            return sim_tfidf, bench
    except ImportError:
        return sim_tfidf, bench


# ---------------------------------------------------------------------------
# 7. Indicadores de triagem OCP / avaliacao Cardinal
# ---------------------------------------------------------------------------

def calcular_indicadores(
    anos: list[int],
    contratos: list[dict[str, Any]],
    diretas: list[dict[str, Any]],
    pncp_editais: list[dict[str, Any]],
    fns_data: dict[str, Any],
    dados_empenhos_path: Path | None,
    trilha_rio_doce: dict[str, Any] | None = None,
    run_gpu: bool = True,
) -> dict[str, Any]:
    itens_ind: list[dict[str, Any]] = []

    # ---- Indicador 1: Concentracao de fornecedores em contratos (OCP concentracao / HHI) ----
    tot_ct_val = sum((c.get("valor_centavos") or 0) for c in contratos)
    por_forn_ct: dict[str, dict[str, Any]] = {}
    for c in contratos:
        val = c.get("valor_centavos") or 0
        doc = c["chaves_cruzamento"].get("cnpj_cpf")
        nome = c.get("fornecedor_nome") or "(fornecedor nao informado)"
        chave = doc or normalizar_nome(nome) or "(desconhecido)"
        if chave not in por_forn_ct:
            por_forn_ct[chave] = {
                "fornecedor": nome,
                "documento_fornecedor": doc,
                "eh_consorcio_publico": eh_consorcio_publico(nome),
                "qtd_contratos": 0,
                "valor_centavos": 0,
                "anos": set(),
                "exemplos_url": [],
                "exemplos_ref": [],
            }
        por_forn_ct[chave]["qtd_contratos"] += 1
        por_forn_ct[chave]["valor_centavos"] += val
        if c.get("ano"):
            por_forn_ct[chave]["anos"].add(c["ano"])
        url_o = (c.get("trilhas_origem") or [{}])[0].get("url_publica")
        if url_o and url_o not in por_forn_ct[chave]["exemplos_url"]:
            por_forn_ct[chave]["exemplos_url"].append(url_o)
        por_forn_ct[chave]["exemplos_ref"].append(f"{c.get('contrato') or c.get('id')} ({c.get('ano')})")

    ranking_ct = sorted(por_forn_ct.values(), key=lambda x: x["valor_centavos"], reverse=True)
    shares_ct = [r["valor_centavos"] / tot_ct_val for r in ranking_ct if tot_ct_val > 0]
    hhi_total = round(sum((s * 100) ** 2 for s in shares_ct), 1)

    # Recorte excluindo consorcios publicos (ex.: CIM Noroeste, contrato de programa interfederativo)
    ranking_priv = [r for r in ranking_ct if not r["eh_consorcio_publico"]]
    tot_priv_val = sum(r["valor_centavos"] for r in ranking_priv)
    shares_priv = [r["valor_centavos"] / tot_priv_val for r in ranking_priv if tot_priv_val > 0]
    hhi_privado = round(sum((s * 100) ** 2 for s in shares_priv), 1)

    top1_priv_pct = round((shares_priv[0] * 100) if shares_priv else 0.0, 2)
    top3_priv_pct = round((sum(shares_priv[:3]) * 100) if shares_priv else 0.0, 2)

    itens_ind.append(
        {
            "id": "concentracao_fornecedor_contratos",
            "codigo_ocp": "OCP-concentracao (extensao; Cardinal R048 exige CPV/UNSPSC ausente)",
            "titulo": "Concentracao de fornecedores nos contratos da Saude (2025-2026)",
            "categoria": "concentracao",
            "classificacao": "indicio" if top1_priv_pct >= 25.0 else "informativo",
            "status": "calculado" if contratos else "indisponivel",
            "regra": (
                "Participacao percentual por CNPJ/CPF no valor total contratado e Indice Herfindahl-Hirschman (HHI, 0-10000). "
                "Limiar de triagem OCP para concentracao relevante: fornecedor privado >= 25% do valor contratado privado ou HHI >= 2500. "
                "Contratos de programa com consorcios publicos (ex.: CIM Noroeste) sao segregados para evitar distorcao."
            ),
            "numeros": {
                "total_contratos": len(contratos),
                "total_fornecedores_distintos": len(ranking_ct),
                "valor_total_centavos": tot_ct_val,
                "top1_geral_pct": round((shares_ct[0] * 100) if shares_ct else 0.0, 2),
                "top3_geral_pct": round((sum(shares_ct[:3]) * 100) if shares_ct else 0.0, 2),
                "hhi_geral": hhi_total,
                "valor_fornecedores_privados_centavos": tot_priv_val,
                "fornecedores_privados_distintos": len(ranking_priv),
                "top1_privado_pct": top1_priv_pct,
                "top3_privado_pct": top3_priv_pct,
                "hhi_privado": hhi_privado,
            },
            "evidencias": [
                {
                    "referencia": ", ".join(r["exemplos_ref"][:4]),
                    "ano": max(r["anos"]) if r["anos"] else None,
                    "fornecedor": r["fornecedor"],
                    "documento_fornecedor": r["documento_fornecedor"],
                    "valor_centavos": r["valor_centavos"],
                    "objeto": (
                        f"{r['qtd_contratos']} contrato(s); participacao geral "
                        f"{round(100 * r['valor_centavos'] / tot_ct_val, 2) if tot_ct_val else 0}%"
                        + (" [consorcio publico]" if r["eh_consorcio_publico"] else "")
                    ),
                    "base_legal": None,
                    "similaridade": None,
                    "url_origem": r["exemplos_url"][0] if r["exemplos_url"] else None,
                }
                for r in ranking_ct[:10]
            ],
            "fontes": [
                {
                    "nome": "Portal da Transparencia de Colatina (json_contratos 2025-2026)",
                    "url": "https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_contratos?ano=2026",
                },
                {
                    "nome": "PNCP Contratos FMS/Colatina",
                    "url": "https://pncp.gov.br/app/contratos",
                },
            ],
            "limitacoes": [
                "Valor contratado global representa teto estimado/assinado, nao necessariamente valor efetivamente pago no periodo.",
                "Aditivos contratuais e compras por ata de registro de precos sem termo de contrato formal podem alterar a concentracao real.",
                "Cardinal-rs (R048 - fornecedor heterogeneo) requer codigos hierarquicos de itens (UNSPSC/CPV), ausentes na maioria dos registros PNCP/PortalTP.",
            ],
        }
    )

    # ---- Indicador 2: Concentracao de fornecedores em contratacoes diretas ----
    diretas_com_forn = [d for d in diretas if d.get("fornecedor_nome") or d.get("fornecedor_documento")]
    tot_dir_val_forn = sum(
        (d.get("valor_homologado_centavos") or d.get("valor_estimado_centavos") or 0)
        for d in diretas_com_forn
    )
    por_forn_dir: dict[str, dict[str, Any]] = {}
    for d in diretas_com_forn:
        val = d.get("valor_homologado_centavos") or d.get("valor_estimado_centavos") or 0
        doc = d["chaves_cruzamento"].get("cnpj_cpf")
        nome = d.get("fornecedor_nome") or "(nao informado)"
        chave = doc or normalizar_nome(nome) or "(desconhecido)"
        if chave not in por_forn_dir:
            por_forn_dir[chave] = {
                "fornecedor": nome,
                "documento_fornecedor": doc,
                "qtd": 0,
                "valor_centavos": 0,
                "anos": set(),
                "refs": [],
                "url": None,
                "base_legal": d.get("base_legal"),
            }
        por_forn_dir[chave]["qtd"] += 1
        por_forn_dir[chave]["valor_centavos"] += val
        if d.get("ano"):
            por_forn_dir[chave]["anos"].add(d["ano"])
        por_forn_dir[chave]["refs"].append(f"{d.get('numero') or d.get('id')} ({d.get('ano')})")
        if not por_forn_dir[chave]["url"]:
            por_forn_dir[chave]["url"] = (d.get("trilhas_origem") or [{}])[0].get("url_publica")

    ranking_dir = sorted(por_forn_dir.values(), key=lambda x: (x["qtd"], x["valor_centavos"]), reverse=True)
    recorrentes_dir = [r for r in ranking_dir if r["qtd"] >= 2]
    itens_ind.append(
        {
            "id": "concentracao_fornecedor_diretas",
            "codigo_ocp": "OCP-concentracao-diretas",
            "titulo": "Recorrencia e concentracao de fornecedores em contratacoes diretas (2025-2026)",
            "categoria": "concentracao",
            "classificacao": "indicio" if recorrentes_dir else "lacuna",
            "status": "parcial" if len(diretas_com_forn) < len(diretas) else "calculado",
            "regra": (
                "Agrupa dispensas e inexigibilidades da Saude por CNPJ/CPF do fornecedor homologado no PNCP. "
                "Destaca fornecedores com 2 ou mais contratacoes diretas no bienio 2025-2026 ou >= 25% do valor homologado."
            ),
            "numeros": {
                "total_diretas": len(diretas),
                "diretas_com_fornecedor_identificado": len(diretas_com_forn),
                "diretas_sem_fornecedor_publicado": len(diretas) - len(diretas_com_forn),
                "fornecedores_distintos_identificados": len(ranking_dir),
                "fornecedores_com_2_ou_mais_diretas": len(recorrentes_dir),
                "valor_total_diretas_identificadas_centavos": tot_dir_val_forn,
            },
            "evidencias": [
                {
                    "referencia": ", ".join(r["refs"][:4]),
                    "ano": max(r["anos"]) if r["anos"] else None,
                    "fornecedor": r["fornecedor"],
                    "documento_fornecedor": r["documento_fornecedor"],
                    "valor_centavos": r["valor_centavos"],
                    "objeto": f"{r['qtd']} contratacao(oes) direta(s) identificada(s) no PNCP",
                    "base_legal": r["base_legal"],
                    "similaridade": None,
                    "url_origem": r["url"],
                }
                for r in ranking_dir[:10]
            ],
            "fontes": [
                {
                    "nome": "PNCP Resultados de Itens de Compras FMS Colatina",
                    "url": "https://pncp.gov.br/app/editais",
                },
                {
                    "nome": "PortalTP Colatina (json_dispensas_inexigibilidades e json_inexigibilidade)",
                    "url": "https://colatina-es.portaltp.com.br/consultas/compras/dispensas.aspx",
                },
            ],
            "limitacoes": [
                "O endpoint municipal json_dispensas_inexigibilidades nao traz CNPJ/nome do fornecedor vencedor; o fornecedor so e obtido quando o ato tambem tem resultado homologado publicado no PNCP.",
                "A cobertura parcial de fornecedores impede afirmar concentracao global sobre o subconjunto sem vencedor publicado.",
            ],
        }
    )

    # ---- Indicador 3: Dispensas repetidas com objeto comparavel (GPU + TF-IDF + limites Lei 14.133) ----
    diretas_com_obj = [d for d in diretas if (d.get("objeto") or "").strip()]
    textos_dir = [d["objeto"] for d in diretas_com_obj]
    sim_matrix, benchmark_gpu = executar_similaridade_e_benchmark_gpu(textos_dir, run_gpu=run_gpu)

    limiar_sim = 0.55
    pares_mesmo_ano: list[dict[str, Any]] = []
    pares_entre_anos: list[dict[str, Any]] = []
    grupos_por_ano: dict[int, list[list[int]]] = defaultdict(list)

    # Componentes conexos no mesmo ano (para avaliar somatorio anual art. 75 §1º)
    adj_ano: dict[int, dict[int, set[int]]] = defaultdict(lambda: defaultdict(set))
    for i in range(len(diretas_com_obj)):
        for j in range(i + 1, len(diretas_com_obj)):
            s = sim_matrix[i][j]
            if s < limiar_sim:
                continue
            di, dj = diretas_com_obj[i], diretas_com_obj[j]
            # Evita comparar dois registros de locacao de imoveis distintos quando ambos sao inexigibilidade art. 74 V
            mod_i = strip_accents(di.get("modalidade") or "").lower()
            mod_j = strip_accents(dj.get("modalidade") or "").lower()
            ambos_dispensa = ("dispensa" in mod_i) and ("dispensa" in mod_j)
            val_i = di.get("valor_homologado_centavos") or di.get("valor_estimado_centavos") or 0
            val_j = dj.get("valor_homologado_centavos") or dj.get("valor_estimado_centavos") or 0
            par = {
                "ano_a": di.get("ano"),
                "ano_b": dj.get("ano"),
                "ref_a": di.get("numero") or di.get("id"),
                "ref_b": dj.get("numero") or dj.get("id"),
                "modalidade_a": di.get("modalidade"),
                "modalidade_b": dj.get("modalidade"),
                "ambos_dispensa": ambos_dispensa,
                "fornecedor_a": di.get("fornecedor_nome"),
                "fornecedor_b": dj.get("fornecedor_nome"),
                "valor_a_centavos": val_i,
                "valor_b_centavos": val_j,
                "soma_par_centavos": val_i + val_j,
                "base_legal_a": di.get("base_legal"),
                "base_legal_b": dj.get("base_legal"),
                "objeto_a": di.get("objeto"),
                "objeto_b": dj.get("objeto"),
                "similaridade": round(s, 4),
                "url_a": (di.get("trilhas_origem") or [{}])[0].get("url_publica"),
                "url_b": (dj.get("trilhas_origem") or [{}])[0].get("url_publica"),
            }
            if di.get("ano") == dj.get("ano"):
                pares_mesmo_ano.append(par)
                if ambos_dispensa and di.get("ano") is not None:
                    adj_ano[di["ano"]][i].add(j)
                    adj_ano[di["ano"]][j].add(i)
            else:
                pares_entre_anos.append(par)

    pares_mesmo_ano.sort(key=lambda x: (x["ambos_dispensa"], x["similaridade"], x["soma_par_centavos"]), reverse=True)
    pares_entre_anos.sort(key=lambda x: (x["ambos_dispensa"], x["similaridade"]), reverse=True)

    clusters_dispensa_acima_limite = []
    for ano_c, adj in adj_ano.items():
        visitados: set[int] = set()
        lim = LIMITES_DISPENSA_VALOR.get(ano_c, LIMITES_DISPENSA_VALOR[2026])
        teto_ii = lim["inciso_ii_compras_servicos_centavos"]
        for node in list(adj.keys()):
            if node in visitados:
                continue
            comp = []
            stack = [node]
            while stack:
                cur = stack.pop()
                if cur in visitados:
                    continue
                visitados.add(cur)
                comp.append(cur)
                stack.extend(adj[cur] - visitados)
            if len(comp) >= 2:
                grupos_por_ano[ano_c].append(comp)
                soma_c = sum(
                    (diretas_com_obj[idx].get("valor_homologado_centavos")
                     or diretas_com_obj[idx].get("valor_estimado_centavos") or 0)
                    for idx in comp
                )
                if soma_c > teto_ii:
                    clusters_dispensa_acima_limite.append(
                        {
                            "ano": ano_c,
                            "qtd_dispensas": len(comp),
                            "soma_centavos": soma_c,
                            "limite_art75_ii_centavos": teto_ii,
                            "norma": lim["norma"],
                            "referencias": [diretas_com_obj[idx].get("numero") or diretas_com_obj[idx].get("id") for idx in comp],
                        }
                    )

    evid_pares = []
    for p in pares_mesmo_ano[:10]:
        evid_pares.append(
            {
                "referencia": f"{p['ref_a']} <-> {p['ref_b']} ({p['modalidade_a']}/{p['modalidade_b']})",
                "ano": p["ano_a"],
                "fornecedor": f"{p['fornecedor_a'] or 'n/d'} | {p['fornecedor_b'] or 'n/d'}",
                "documento_fornecedor": None,
                "valor_centavos": p["soma_par_centavos"],
                "objeto": f"A: {(p['objeto_a'] or '')[:120]} || B: {(p['objeto_b'] or '')[:120]}",
                "base_legal": f"A: {p['base_legal_a'] or 'n/d'} | B: {p['base_legal_b'] or 'n/d'}",
                "similaridade": p["similaridade"],
                "url_origem": p["url_a"] or p["url_b"],
            }
        )

    itens_ind.append(
        {
            "id": "dispensas_repetidas_objeto_comparavel",
            "codigo_ocp": "OCP-fracionamento (Lei 14.133/2021 art. 75 §1º)",
            "titulo": "Contratacoes diretas repetidas com objeto comparavel no mesmo exercicio (2025-2026)",
            "categoria": "dispensas_repetidas",
            "classificacao": "indicio" if (clusters_dispensa_acima_limite or any(p["ambos_dispensa"] for p in pares_mesmo_ano)) else "informativo",
            "status": "calculado" if len(diretas_com_obj) >= 2 else "indisponivel",
            "regra": (
                "Compara todos os pares de descricoes de objeto em contratacoes diretas da Saude (limiar de similaridade >= 0,55 "
                "usando embeddings multilingues locais na RTX 3050 combinados com TF-IDF lexical). Para pares de Dispensa no mesmo exercicio, "
                "verifica se a soma excede o teto do art. 75, II da Lei 14.133/2021 (2025: R$ 62.725,59 — Decreto 12.343/2024; "
                "2026: R$ 65.492,11 — Decreto 12.807/2025). Dispensas emergenciais (inciso VIII), judiciais ou inexigibilidades "
                "(ex.: locacao de imoveis distintos) exigem conferencia do enquadramento antes de qualquer conclusao."
            ),
            "numeros": {
                "total_diretas_analisadas": len(diretas_com_obj),
                "limiar_similaridade": limiar_sim,
                "pares_comparaveis_mesmo_ano": len(pares_mesmo_ano),
                "pares_ambos_dispensa_mesmo_ano": sum(1 for p in pares_mesmo_ano if p["ambos_dispensa"]),
                "pares_comparaveis_entre_anos": len(pares_entre_anos),
                "clusters_dispensa_mesmo_ano_soma_acima_art75_ii": len(clusters_dispensa_acima_limite),
                "limite_art75_ii_2025_centavos": LIMITES_DISPENSA_VALOR[2025]["inciso_ii_compras_servicos_centavos"],
                "limite_art75_ii_2026_centavos": LIMITES_DISPENSA_VALOR[2026]["inciso_ii_compras_servicos_centavos"],
            },
            "evidencias": evid_pares,
            "fontes": [
                {
                    "nome": "PNCP Editais/Atos de Contratacao Direta FMS Colatina",
                    "url": "https://pncp.gov.br/app/editais",
                },
                {
                    "nome": "PortalTP Colatina (json_dispensas_inexigibilidades e json_inexigibilidade)",
                    "url": "https://colatina-es.portaltp.com.br/consultas/compras/dispensas.aspx",
                },
            ],
            "limitacoes": [
                "Similaridade textual/semantica e ferramenta de triagem: objetos parecidos podem ter hipoteses legais autonomas (ex.: ordem judicial, emergencia art. 75 VIII, imoveis em bairros distintos art. 74 V) ou ramos de atividade distintos (PDM/CNAE).",
                "A afericao juridica de fracionamento (art. 75 §1º) exige verificar a unidade gestora, o ramo de atividade padronizado e se houve dispensa por valor (inciso I/II) versus outras hipoteses legais.",
                "Registros com situacao 'Revogada' ou 'Fracassada' no PortalTP podem inflar somatorios brutos se nao filtrados na revisao documental.",
            ],
        }
    )

    # ---- Indicador 4: Cobertura de fundamento legal e justificativa em contratacoes diretas ----
    com_base_legal = [d for d in diretas if d.get("base_legal")]
    com_arquivos = [d for d in diretas if d.get("arquivos_publicados")]
    sem_nenhum_fundamento = [d for d in diretas if not d.get("base_legal") and not d.get("arquivos_publicados")]
    bases_counter = Counter((d.get("base_legal") or "(ausente na API)") for d in diretas)

    itens_ind.append(
        {
            "id": "cobertura_fundamento_legal_diretas",
            "codigo_ocp": "OCP-justificativa-direta",
            "titulo": "Fundamento legal e ato/justificativa publicados em contratacoes diretas (2025-2026)",
            "categoria": "justificativa_fundamento",
            "classificacao": "lacuna" if sem_nenhum_fundamento or len(com_base_legal) < len(diretas) else "informativo",
            "status": "calculado" if diretas else "indisponivel",
            "regra": (
                "Verifica, para cada dispensa ou inexigibilidade da Saude (2025-2026), a presenca do campo estruturado "
                "'base_legal' (PortalTP) e de documentos anexos publicados no PNCP (ex.: Ato que autoriza a Contratacao Direta / TR). "
                "Ausencia de base_legal estruturada e classificada como lacuna de transparencia."
            ),
            "numeros": {
                "total_diretas": len(diretas),
                "com_base_legal_estruturada": len(com_base_legal),
                "pct_com_base_legal": round(100 * len(com_base_legal) / len(diretas), 2) if diretas else 0.0,
                "com_arquivos_pncp_anexos": len(com_arquivos),
                "pct_com_arquivos_pncp": round(100 * len(com_arquivos) / len(diretas), 2) if diretas else 0.0,
                "sem_base_legal_nem_arquivo": len(sem_nenhum_fundamento),
                "distribuicao_base_legal": dict(bases_counter.most_common(12)),
            },
            "evidencias": [
                {
                    "referencia": f"{d.get('numero') or d.get('id')} ({d.get('modalidade')})",
                    "ano": d.get("ano"),
                    "fornecedor": d.get("fornecedor_nome"),
                    "documento_fornecedor": d.get("fornecedor_documento"),
                    "valor_centavos": d.get("valor_homologado_centavos") or d.get("valor_estimado_centavos"),
                    "objeto": (d.get("objeto") or "")[:180],
                    "base_legal": d.get("base_legal") or "(ausente no campo estruturado; verificar anexo PNCP)",
                    "similaridade": None,
                    "url_origem": (
                        (d.get("arquivos_publicados") or [{}])[0].get("url")
                        or (d.get("trilhas_origem") or [{}])[0].get("url_publica")
                    ),
                }
                for d in (sem_nenhum_fundamento[:5] + com_base_legal[:5])
            ],
            "fontes": [
                {
                    "nome": "PortalTP Colatina (json_dispensas_inexigibilidades e json_inexigibilidade)",
                    "url": "https://colatina-es.portaltp.com.br/consultas/compras/dispensas.aspx",
                },
                {
                    "nome": "PNCP Arquivos de Compras (/api/pncp/v1/orgaos/.../arquivos)",
                    "url": "https://pncp.gov.br/app/editais",
                },
            ],
            "limitacoes": [
                "O endpoint /api/consulta/v1/orgaos/{cnpj}/compras/{ano}/{seq} do PNCP (que devolve o objeto JSON amparoLegal) apresentou timeout durante a verificacao, exigindo combinacao com o campo base_legal do PortalTP e com os PDFs anexos de /arquivos no PNCP.",
                "A existencia de base_legal no cadastro nao substitui a leitura integral da justificativa de preco e da razao de escolha do fornecedor nos autos/anexos.",
            ],
        }
    )

    # ---- Indicador 5: Proporcao de procedimentos diretos vs competitivos no PNCP ----
    mod_counts = Counter((e.get("modalidade") or "(nao informada)") for e in pncp_editais)
    n_diretas_pncp = sum(1 for e in pncp_editais if e.get("eh_contratacao_direta"))
    n_comp_pncp = len(pncp_editais) - n_diretas_pncp
    pct_direta_qtd = round(100 * n_diretas_pncp / len(pncp_editais), 2) if pncp_editais else 0.0

    itens_ind.append(
        {
            "id": "proporcao_contratacao_direta_pncp",
            "codigo_ocp": "OCP-nao-competitivo",
            "titulo": "Proporcao de contratacoes diretas vs licitacoes competitivas no PNCP Saude (2025-2026)",
            "categoria": "justificativa_fundamento",
            "classificacao": "indicio" if pct_direta_qtd >= 50.0 else "informativo",
            "status": "calculado" if pncp_editais else "indisponivel",
            "regra": (
                "Calcula a fatia de procedimentos nao competitivos (Dispensa + Inexigibilidade) sobre o total de "
                "editais/atos publicados pela Saude de Colatina no PNCP em 2025-2026. "
                "Limiar de triagem informativo: >= 50% por contagem exige verificacao do peso financeiro e das hipoteses legais."
            ),
            "numeros": {
                "total_publicacoes_pncp_saude": len(pncp_editais),
                "contratacoes_diretas_pncp": n_diretas_pncp,
                "procedimentos_competitivos_pncp": n_comp_pncp,
                "pct_contratacoes_diretas_qtd": pct_direta_qtd,
                "por_modalidade": dict(mod_counts.most_common()),
            },
            "evidencias": [
                {
                    "referencia": f"Modalidade: {m}",
                    "ano": None,
                    "fornecedor": None,
                    "documento_fornecedor": None,
                    "valor_centavos": None,
                    "objeto": f"{cnt} publicacao(oes) no PNCP Saude 2025-2026",
                    "base_legal": None,
                    "similaridade": None,
                    "url_origem": "https://pncp.gov.br/app/editais",
                }
                for m, cnt in mod_counts.most_common(6)
            ],
            "fontes": [
                {
                    "nome": "PNCP Busca Publica (orgaos=13376 FMS e unidades Saude de orgaos=75976)",
                    "url": "https://pncp.gov.br/app/editais",
                },
            ],
            "limitacoes": [
                "A contagem de atos nao reflete diretamente a participacao no gasto total (pregoes de medicamentos/servicos costumam concentrar maior valor financeiro que dispensas pontuais).",
                "Compras da Saude eventualmente feitas por adesao a atas centralizadas da Prefeitura (CNPJ 27.165.729/0001-74) sem mencao a 'Saude' no resumo podem nao entrar no filtro textual.",
            ],
        }
    )

    # ---- Indicador 6: Repasses federais FNS por bloco/finalidade (2025-2026) ----
    tot_fns_por_ano: dict[int, int] = defaultdict(int)
    tot_fns_por_bloco: dict[str, int] = defaultdict(int)
    evid_fns = []
    for b in fns_data.get("consolidado_blocos") or []:
        vl = b.get("valor_liquido_centavos") or 0
        tot_fns_por_ano[b["ano"]] += vl
        tot_fns_por_bloco[f"{b['ano']} - {b['bloco']}"] += vl
        for g in b.get("grupos") or []:
            evid_fns.append(
                {
                    "referencia": f"FNS {b['ano']} - {b['bloco']} / {g['grupo']}",
                    "ano": b["ano"],
                    "fornecedor": "Fundo Nacional de Saude -> FMS Colatina (14.578.805/0001-21)",
                    "documento_fornecedor": "14578805000121",
                    "valor_centavos": g.get("valor_liquido_centavos"),
                    "objeto": f"Bloco: {b['bloco']} | Grupo: {g['grupo']}",
                    "base_legal": "Transferencia Fundo a Fundo SUS (Portaria de Consolidacao GM/MS nº 6/2017)",
                    "similaridade": None,
                    "url_origem": b["trilha_origem"]["url_api"],
                }
            )
    evid_fns.sort(key=lambda x: x.get("valor_centavos") or 0, reverse=True)

    itens_ind.append(
        {
            "id": "repasses_fns_por_bloco",
            "codigo_ocp": None,
            "titulo": "Repasses federais do FNS para o FMS Colatina por bloco e grupo (2025-2026)",
            "categoria": "repasses",
            "classificacao": "informativo",
            "status": "calculado" if evid_fns else "indisponivel",
            "regra": (
                "Consolida transferencias liquidas do Fundo Nacional de Saude (FNS) para Colatina (IBGE 6 digitos 320150, "
                "FMS 14.578.805/0001-21) por bloco de financiamento (Manutencao/Custeio vs Estruturacao/Investimento) e grupo de acao."
            ),
            "numeros": {
                "total_liquido_2025_centavos": tot_fns_por_ano.get(2025, 0),
                "total_liquido_2026_centavos": tot_fns_por_ano.get(2026, 0),
                "total_acoes_detalhadas": len(fns_data.get("acoes_detalhadas") or []),
                "por_ano_bloco_centavos": dict(tot_fns_por_bloco),
            },
            "evidencias": evid_fns[:10],
            "fontes": [
                {
                    "nome": "FNS Consulta Consolidada (repasse-bloco 2025-2026)",
                    "url": "https://consultafns.saude.gov.br/#/consolidada",
                },
                {
                    "nome": "FNS Consulta Detalhada (detalhe-acao 2025-2026)",
                    "url": "https://consultafns.saude.gov.br/#/detalhada",
                },
            ],
            "limitacoes": [
                "O FNS informa a finalidade do repasse (bloco, grupo, acao e portaria/ordem bancaria), mas nao informa quais empenhos ou fornecedores municipais foram pagos com cada conta bancaria.",
                "A ligacao repasse -> despesa exige cruzar a fonte/detalhamento de recurso e o extrato da conta vinculada municipal.",
            ],
        }
    )

    # ---- Indicador 7: Cruzamento contratos/diretas x empenhos municipais (dados.json somente leitura) ----
    n_emp = 0
    credores_emp: set[str] = set()
    emp_valor_por_credor: Counter[str] = Counter()
    if dados_empenhos_path and dados_empenhos_path.exists():
        try:
            d_emp = json.loads(dados_empenhos_path.read_text(encoding="utf-8"))
            regs = d_emp.get("registros") or []
            n_emp = len(regs)
            for r in regs:
                cn = normalizar_nome(r.get("credor"))
                if cn:
                    credores_emp.add(cn)
                    emp_valor_por_credor[cn] += int(r.get("valor_centavos") or 0)
        except Exception:
            n_emp = 0

    forn_contratos = {
        c["chaves_cruzamento"]["credor_normalizado"]
        for c in contratos
        if c["chaves_cruzamento"].get("credor_normalizado")
    }
    forn_diretas = {
        d["chaves_cruzamento"]["credor_normalizado"]
        for d in diretas
        if d["chaves_cruzamento"].get("credor_normalizado")
    }
    forn_todos = forn_contratos | forn_diretas
    casados = sorted(forn_todos & credores_emp) if n_emp > 0 else []

    itens_ind.append(
        {
            "id": "cruzamento_contratos_empenhos",
            "codigo_ocp": None,
            "titulo": "Cruzamento de fornecedores de contratos/diretas com empenhos pagos (TCE-ES)",
            "categoria": "cruzamento",
            "classificacao": "informativo" if n_emp > 0 else "lacuna",
            "status": "calculado" if n_emp > 0 else "parcial",
            "regra": (
                "Cruza credores normalizados (sem acento/pontuacao) presentes em contratos e contratacoes diretas 2025-2026 "
                "com os credores de empenhos pagos em dados.json (TCE-ES CidadES). Como o CSV do TCE-ES nao traz numero de contrato "
                "nem processo, o cruzamento e por credor normalizado e exige conferencia documental por empenho."
            ),
            "numeros": {
                "registros_empenhos_lidos": n_emp,
                "credores_distintos_empenhos": len(credores_emp),
                "fornecedores_distintos_contratos_diretas": len(forn_todos),
                "fornecedores_casados_por_nome": len(casados),
                "taxa_casamento_fornecedores_pct": round(100 * len(casados) / len(forn_todos), 2)
                if (forn_todos and n_emp > 0)
                else None,
            },
            "evidencias": [
                {
                    "referencia": f"Credor casado: {cn}",
                    "ano": None,
                    "fornecedor": cn,
                    "documento_fornecedor": None,
                    "valor_centavos": emp_valor_por_credor[cn],
                    "objeto": "Presente simultaneamente em contratos/diretas (PNCP/PortalTP) e empenhos pagos (TCE-ES)",
                    "base_legal": None,
                    "similaridade": None,
                    "url_origem": "https://dados.es.gov.br/dataset/tcees-empenho",
                }
                for cn in sorted(casados, key=lambda x: emp_valor_por_credor[x], reverse=True)[:10]
            ],
            "fontes": [
                {
                    "nome": "TCE-ES CidadES Empenhos (dados.json, somente leitura)",
                    "url": "https://dados.es.gov.br/dataset/tcees-empenho",
                },
                {
                    "nome": "PortalTP Colatina (json_empenhos tem CNPJ do favorecido como ponte complementar)",
                    "url": "https://colatina-es.portaltp.com.br/api/despesas/api-empenhos.aspx",
                },
            ],
            "limitacoes": [
                "O CSV aberto de empenhos do TCE-ES (CidadES) nao informa numero do contrato, numero do processo administrativo nem objeto detalhado; a juncao direta por chave primaria e inviavel apenas com esse arquivo.",
                "O cruzamento por razao social normalizada pode falhar em grafias abreviadas, alteracoes de nome empresarial ou filiais com CNPJs distintos.",
                "Se dados.json ainda estiver vazio (placeholder) no momento da execucao, o indicador permanece em status 'parcial' ate reexecucao apos coletar.py.",
            ],
        }
    )

    # ---- Indicador 8: Trilha Prioritaria Reparacao Rio Doce / Samarco (Anexo 8) ----
    if trilha_rio_doce:
        rf = trilha_rio_doce["resumo_financeiro"]
        emps_rd = trilha_rio_doce["empenhos_e_pagamentos_saude_samarco"]
        camadas = trilha_rio_doce["camadas_separadas_nao_somaveis"]
        itens_ind.append(
            {
                "id": "trilha_reparacao_rio_doce_saude",
                "codigo_ocp": "Anexo-8-Rio-Doce (Decreto 12.412/2025 / CET 62/2025 e 74/2026 / TCE-ES 77/2025)",
                "titulo": "Rastreio Rio Doce/Samarco na Saude: teto, autorizacao, credito FNS e execucao 899/0200 vs FRDC",
                "categoria": "repasses",
                "classificacao": "divergencia_documentada",
                "status": "calculado",
                "regra": (
                    "Lista em linhas separadas sem duplicacao ou somatorio cruzado: teto divulgado ES (R$ 93,1 mi), "
                    "Plano Municipal aprovado (CET 62/2025: R$ 42,75 mi), autorizado em Portarias GM/MS 8.118/2025 e 11.542/2026 "
                    "(R$ 42,75 mi), creditado no FNS em 8 OBs nas contas BB Ag. 001120 c/c 0000909025 custeio e c/c 0000909033 investimento "
                    "(R$ 42,75 mi), e execucao TCE-ES por marcador: fonte 899/0200 (R$ 12,31 mi), complemento FRDC (R$ 0,00) e 899/0100 Renova (R$ 0,00). "
                    "Registra a divergencia contabil 899/0200 vs FRDC e as lacunas dos empenhos 0001325/2026 (Mapdata) e 0002207/2026 (CIM Noroeste) "
                    "sem somar qualquer valor como aplicado fora da finalidade (R$ 0,00)."
                ),
                "numeros": {
                    "teto_municipal_divulgado_centavos": rf["teto_municipal_divulgado_centavos"],
                    "plano_municipal_aprovado_centavos": rf["plano_municipal_aprovado_centavos"],
                    "autorizado_portarias_centavos": rf["autorizado_portarias_centavos"],
                    "credito_fns_2025_centavos": rf["repasses_fns_2025_centavos"],
                    "credito_fns_2026_centavos": rf["repasses_fns_2026_centavos"],
                    "credito_fns_total_centavos": rf["repasses_fns_total_2025_2026_centavos"],
                    "credito_fns_custeio_cc_0000909025_centavos": rf["repasses_fns_custeio_conta_0000909025_centavos"],
                    "credito_fns_investimento_cc_0000909033_centavos": rf["repasses_fns_investimento_conta_0000909033_centavos"],
                    "empenhado_liquido_portaltp_2026_centavos": rf["empenhado_liquido_portaltp_2026_centavos"],
                    "pago_tcees_fonte_899_0200_centavos": rf["pago_tcees_fonte_899_0200_2026_centavos"],
                    "pago_tcees_complemento_frdc_centavos": rf["pago_tcees_complemento_frdc_centavos"],
                    "pago_tcees_fonte_899_0100_renova_saude_centavos": rf["pago_tcees_fonte_899_0100_renova_saude_centavos"],
                    "valor_documentado_fora_finalidade_centavos": rf["valor_documentado_fora_finalidade_centavos"],
                    "empenhos_em_foco_lacuna": 2,
                },
                "evidencias": [
                    {
                        "referencia": c["rotulo"],
                        "ano": None,
                        "fornecedor": f"Esfera: {c['esfera']} | Status: {c['status']}",
                        "documento_fornecedor": None,
                        "valor_centavos": c["valor_centavos"],
                        "objeto": f"Marcador: {c['marcador']} (nao somar entre camadas distintas)",
                        "base_legal": "Anexo 8 Acordo Rio Doce; Decreto 12.412/2025; CET 62/2025 e 74/2026; TCE-ES 77/2025",
                        "similaridade": None,
                        "url_origem": c["fonte"],
                    }
                    for c in camadas
                ],
                "fontes": [
                    {
                        "nome": "FNS Detalhe de Pagamento Fundo Rio Doce (8 OBs, Portarias 8.118/2025 e 11.542/2026)",
                        "url": "https://consultafns.saude.gov.br/#/detalhada",
                    },
                    {
                        "nome": "Plano Municipal de Acao Colatina-ES (CET/MS)",
                        "url": "https://www.gov.br/saude/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/cet-rio-doce/planos-de-acao/colatina-es",
                    },
                    {
                        "nome": "Orientacao TCE-ES Fundo Rio Doce (Portaria Normativa 77/2025 — FRDC vs 899/0200)",
                        "url": "https://www.tcees.tc.br/wp-content/uploads/formidable/39/Orientacao-para-classificacao-dos-recursos-oriundos-do-Fundo-Rio-Doce.pdf",
                    },
                ],
                "limitacoes": trilha_rio_doce["lacunas_para_fechamento_probatorio"],
            }
        )

    return {
        "gerado_em": now_iso(),
        "escopo": {
            "municipio": "Colatina - ES",
            "anos": anos,
            "base_contratos": len(contratos),
            "base_contratacoes_diretas": len(diretas),
            "metodologia": (
                "Triagem reproduzivel inspirada no guia OCP Red Flags for Integrity e avaliacao tecnica "
                "do OCDS Cardinal (github.com/open-contracting/cardinal-rs), restrita aos indicadores "
                "sustentados pelos campos reais disponiveis no PNCP, PortalTP Colatina e FNS."
            ),
            "aviso_nao_imputacao": AVISO_NAO_IMPUTACAO,
        },
        "avaliacao_cardinal_rs": {
            "repositorio": "https://github.com/open-contracting/cardinal-rs",
            "indicadores_implementados_no_cardinal": [
                "R003 (Short submission period)",
                "R018 (Single bid received)",
                "R024 (Price close to winning bid)",
                "R025 (Excessive unsuccessful bids)",
                "R028 (Identical bid prices)",
                "R030 (Late bid won)",
                "R035 (All except winning bid disqualified)",
                "R036 (Lowest bid disqualified)",
                "R038 (Excessive disqualified bids)",
                "R048 (Heterogeneous supplier)",
                "R058 (Heavily discounted bid)",
            ],
            "diagnostico_aderencia": (
                "Dos 11 indicadores nativos do cardinal-rs, 9 exigem lances individuais de todos os licitantes "
                "(/bids/details[] com valores, datas e status de desclassificacao), 1 (R048) exige classificacao "
                "hierarquica padronizada de itens (UNSPSC/CPV) e 1 (R003) exige janela de abertura/encerramento "
                "de propostas em certames competitivos. Como PNCP/PortalTP nao publicam /bids/details[] abertos "
                "e mantem catalogoCodigoItem nulo na maior parte dos itens, a execucao literal do binario OCDS "
                "nao cobriria concentracao de fornecedores nem fracionamento de dispensas. Por isso, implementamos "
                "os indicadores OCP sustentados pelos campos reais (concentracao, dispensas repetidas com objeto "
                "comparavel e cobertura de fundamento legal/justificativa)."
            ),
        },
        "itens": itens_ind,
        "benchmark_gpu": benchmark_gpu,
    }


def gravar_atomico(destino: Path, payload: dict[str, Any]) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=destino.parent,
        prefix=f".{destino.name}.",
        suffix=".tmp",
        delete=False,
    ) as tmp_file:
        tmp_path = Path(tmp_file.name)
        json.dump(payload, tmp_file, ensure_ascii=False, indent=2)
        tmp_file.write("\n")
        tmp_file.flush()
        try:
            os.fsync(tmp_file.fileno())
        except OSError:
            pass
    tmp_path.replace(destino)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--anos",
        nargs="+",
        type=int,
        default=[2025, 2026],
        help="Anos de cobertura principal (padrao: 2025 2026)",
    )
    parser.add_argument(
        "--saida",
        type=Path,
        default=None,
        help="Caminho do JSON de saida (padrao: cruzamentos.json ao lado deste script)",
    )
    parser.add_argument(
        "--cache",
        type=Path,
        default=None,
        help="Diretorio de cache HTTP (padrao: .cache/cruzamentos)",
    )
    parser.add_argument(
        "--sem-cache",
        action="store_true",
        help="Desabilita leitura do cache HTTP local e reconsulta todas as APIs",
    )
    parser.add_argument(
        "--sem-pista-mobiliario",
        action="store_true",
        help="Nao executa a coleta historica 2021-2026 da pista de mobiliario",
    )
    parser.add_argument(
        "--sem-gpu",
        action="store_true",
        help="Desativa embeddings/benchmark em GPU local e usa apenas TF-IDF em CPU",
    )
    args = parser.parse_args()

    anos = sorted(set(args.anos))
    root = Path(__file__).resolve().parent
    destino = args.saida or (root / "cruzamentos.json")
    cache_dir = args.cache or (root / ".cache" / "cruzamentos")
    dados_json_path = root / "dados.json"

    http = HttpClient(cache_dir=cache_dir, use_cache=not args.sem_cache, timeout=35)
    t_start = time.perf_counter()

    print(f"[1/6] Verificando orgaos e unidades de Colatina no PNCP...")
    orgaos_pncp = coletar_pncp_orgaos_unidades(http)

    print(f"[2/6] Coletando editais, contratacoes diretas, contratos e atas no PNCP ({anos})...")
    pncp_data = coletar_pncp(http, anos)

    print(f"[3/6] Coletando contratos, dispensas, inexigibilidades e atas no PortalTP Colatina ({anos})...")
    ptp_data = coletar_portaltp(http, anos)

    print(f"[4/6] Coletando repasses federais consolidados e por acao no FNS ({anos})...")
    fns_data = coletar_fns(http, anos)

    contratos_unif = unificar_contratos(pncp_data["contratos_saude"], ptp_data["contratos"])
    diretas_unif = unificar_contratacoes_diretas(
        pncp_data["editais_saude"], ptp_data["contratacoes_diretas"]
    )

    pista_mob = None
    if not args.sem_pista_mobiliario:
        print("[5/6] Investigando pista historica de mobiliario da Saude (2021-2026)...")
        pista_mob = coletar_pista_mobiliario(http)
    else:
        print("[5/6] Pista historica de mobiliario ignorada (--sem-pista-mobiliario).")

    print("[5.5/6] Rastreando trilha prioritaria Rio Doce / Samarco / Anexo 8 na Saude...")
    trilha_rd = coletar_trilha_rio_doce(
        http=http,
        anos=anos,
        fns_data=fns_data,
        contratos=contratos_unif,
        dados_empenhos_path=dados_json_path,
    )

    print("[6/6] Calculando indicadores OCP/Cardinal e benchmark CPU vs GPU...")
    indicadores = calcular_indicadores(
        anos=anos,
        contratos=contratos_unif,
        diretas=diretas_unif,
        pncp_editais=pncp_data["editais_saude"],
        fns_data=fns_data,
        dados_empenhos_path=dados_json_path,
        trilha_rio_doce=trilha_rd,
        run_gpu=not args.sem_gpu,
    )

    cobertura_por_ano = []
    for a in anos:
        cobertura_por_ano.append(
            {
                "ano": a,
                "contratos_saude": sum(1 for c in contratos_unif if c.get("ano") == a),
                "contratacoes_diretas_saude": sum(1 for d in diretas_unif if d.get("ano") == a),
                "editais_pncp_saude": sum(1 for e in pncp_data["editais_saude"] if e.get("ano") == a),
                "atas_portaltp_saude": sum(1 for x in ptp_data["atas"] if x.get("ano") == a),
                "repasses_fns_acoes": sum(1 for x in fns_data["acoes_detalhadas"] if x.get("ano") == a),
                "repasses_fns_liquido_centavos": sum(
                    (b.get("valor_liquido_centavos") or 0)
                    for b in fns_data["consolidado_blocos"]
                    if b.get("ano") == a
                ),
            }
        )

    saida = {
        "meta": {
            "gerado_em": now_iso(),
            "tempo_execucao_segundos": round(time.perf_counter() - t_start, 2),
            "requisicoes_http": http.requests_count,
            "cache_hits": http.cache_hits,
            "identificadores_oficiais": IDENTIFICADORES_OFICIAIS,
            "anos_solicitados": anos,
            "cobertura_efetiva": cobertura_por_ano,
            "fontes_verificadas": [
                {
                    "nome": "PNCP — API de Orgaos/Unidades, Busca e Detalhes v1",
                    "status": "operacional",
                    "endpoints_confirmados": [
                        "https://pncp.gov.br/api/pncp/v1/orgaos/14578805000121",
                        "https://pncp.gov.br/api/pncp/v1/orgaos/14578805000121/unidades",
                        "https://pncp.gov.br/api/pncp/v1/orgaos/27165729000174/unidades",
                        "https://pncp.gov.br/api/search/?tipos_documento={edital|contrato|ata}&status=todos&orgaos={13376|75976}",
                        "https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/contratos/{ano}/{seq}",
                        "https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{seq}/itens",
                        "https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{seq}/itens/{n}/resultados",
                        "https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{seq}/arquivos",
                    ],
                    "observacoes": (
                        "Os endpoints /api/consulta/v1/contratacoes/publicacao, /api/consulta/v1/contratos "
                        "e /api/consulta/v1/orgaos/{cnpj}/compras/{ano}/{seq} apresentaram timeout de leitura "
                        "(e /api/consulta/v1/contratos exige janela <= 365 dias). A coleta utiliza os endpoints "
                        "oficiais /api/search/ e /api/pncp/v1/ que responderam com 200 OK."
                    ),
                },
                {
                    "nome": "Portal da Transparencia de Colatina — Dados Abertos (CC-BY 4.0)",
                    "status": "operacional",
                    "endpoints_confirmados": [
                        "https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_contratos?ano={YYYY}",
                        "https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_dispensas_inexigibilidades?ano={YYYY}&mes={MM}",
                        "https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_inexigibilidade?ano={YYYY}&mes={MM}",
                        "https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_atas?ano={YYYY}",
                        "https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_bens_moveis?ano={YYYY}&pagina={P}&tamanho=1000",
                        "https://colatina-es.portaltp.com.br/api/transparencia.asmx/json_empenhos?ano={YYYY}&mes={MM}",
                    ],
                    "observacoes": (
                        "Retorna JSON encapsulado em elemento XML <string xmlns='http://tempuri.org/'>. "
                        "Fornece o campo 'base_legal' em dispensas/inexigibilidades e CNPJ do favorecido em contratos, atas e empenhos."
                    ),
                },
                {
                    "nome": "Fundo Nacional de Saude (FNS) — Consulta Consolidada e Detalhada",
                    "status": "operacional",
                    "endpoints_confirmados": [
                        "https://consultafns.saude.gov.br/recursos/anos",
                        "https://consultafns.saude.gov.br/recursos/municipios/uf/ES",
                        "https://consultafns.saude.gov.br/recursos/consulta-consolidada/repasse-bloco?ano={YYYY}&sgUf=ES&coMunicipioIbge=320150",
                        "https://consultafns.saude.gov.br/recursos/consulta-detalhada/detalhe-acao?ano={YYYY}&estado=ES&municipio=320150&cpfCnpjUg=14578805000121&page=1&count=100",
                    ],
                    "observacoes": (
                        "Usa codigo IBGE de 6 digitos (320150) e CNPJ do FMS (14578805000121). "
                        "Fornece finalidade do repasse por bloco, grupo, componente e acao detalhada."
                    ),
                },
                {
                    "nome": "Diario Oficial dos Municipios do ES (DOM/ES — IOES/AMUNES)",
                    "status": "parcial_instavel",
                    "endpoints_confirmados": [
                        "https://ioes.dio.es.gov.br/dom",
                    ],
                    "observacoes": (
                        "https://diariomunicipal.es.gov.br apresentou erro de certificado autoassinado; "
                        "https://ioes.dio.es.gov.br/dom respondeu 200 OK, mas a rota /dom/buscanova retornou HTTP 500 durante o teste."
                    ),
                },
            ],
            "aviso": AVISO_NAO_IMPUTACAO,
        },
        "orgaos_pncp": orgaos_pncp,
        "contratos": contratos_unif,
        "contratacoes_diretas": diretas_unif,
        "editais_pncp_saude": pncp_data["editais_saude"],
        "atas_saude": {
            "portaltp": ptp_data["atas"],
            "pncp": pncp_data["atas_saude"],
        },
        "repasses_fns": fns_data,
        "trilha_rio_doce_samarco": trilha_rd,
        "indicadores": indicadores,
        "pista_mobiliario_2021_2024": pista_mob,
        "limitacoes_juncao": [
            "Despesa TCE-ES CidadES (coletar.py/dados.json) nao contem numero de contrato, numero de processo administrativo, objeto detalhado nem garantia de CNPJ/CPF do credor; o cruzamento direto fica limitado ao nome normalizado do credor e competencia/valor.",
            "PortalTP Colatina json_empenhos contem documento_favorecido (CNPJ/CPF) e elemento/fonte, funcionando como ponte auxiliar para vincular credores sem alterar o coletor TCE-ES.",
            "No PNCP, a Saude de Colatina publica compras tanto sob o CNPJ do Fundo Municipal de Saude (14.578.805/0001-21, orgao 13376) quanto em unidades da Prefeitura (27.165.729/0001-74, orgao 75976, unidades 015, 27165729000174-015 e 5943), alem de ARPs centralizadas.",
            "No PortalTP Colatina, json_dispensas_inexigibilidades traz 'base_legal' e 'processo', mas nao traz CNPJ/razao social do vencedor; ja o PNCP traz fornecedor em /itens/N/resultados, mas nao expoe o numero do processo municipal no indice /api/search/.",
            "No FNS, os repasses sao detalhados ate bloco/grupo/acao/ordem bancaria destinada ao FMS, sem chave direta para o numero de empenho municipal ou contrato pago com o recurso.",
            "No patrimonio municipal (json_bens_moveis), nao ha chave estruturada ligando tombamento a contrato/processo/nota fiscal nem historico de transferencias internas entre unidades de saude.",
        ],
    }

    gravar_atomico(destino, saida)
    print(f"Concluido em {saida['meta']['tempo_execucao_segundos']}s -> {destino}")
    for c in cobertura_por_ano:
        print(
            f"  Ano {c['ano']}: contratos={c['contratos_saude']}, "
            f"diretas={c['contratacoes_diretas_saude']}, "
            f"editais_pncp={c['editais_pncp_saude']}, "
            f"fns_acoes={c['repasses_fns_acoes']}, "
            f"fns_liq=R$ {c['repasses_fns_liquido_centavos']/100:,.2f}"
        )
    print(f"  Indicadores gerados: {len(indicadores['itens'])}")
    print(f"  Benchmark GPU: {indicadores['benchmark_gpu']}")


if __name__ == "__main__":
    main()
