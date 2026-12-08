"""Gera dados.json com a execução mensal da função Saúde de Colatina no CidadES/TCE-ES."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import shutil
import tempfile
import time
import zipfile
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


CATALOGO = "https://dados.es.gov.br/dataset/tcees-empenho"
API = "https://dados.es.gov.br/api/3/action/package_show?id=tcees-empenho"
PAGAMENTOS = {
    "Paga": "despesa_orcamentaria",
    "RPNPPago": "restos_a_pagar_nao_processados",
    "RPPPago": "restos_a_pagar_processados",
}
AVISO = (
    "Valores pagos declarados ao TCE-ES por referência mensal, empenho e "
    "classificação orçamentária. A base não informa data individual de pagamento "
    "nem número da ordem bancária. Cada linha não equivale a um pagamento individual. "
    "A cobertura depende das remessas homologadas no catálogo público."
)
UA = "painel-saude-colatina-local/1.0 (+coleta publica TCE-ES)"


def http_json(url: str):
    req = Request(url, headers={"User-Agent": UA})
    with urlopen(req, timeout=120) as resposta:
        return json.load(resposta)


def http_download(url: str, destino: Path) -> None:
    req = Request(url, headers={"User-Agent": UA})
    with urlopen(req, timeout=300) as resposta, destino.open("wb") as saida:
        shutil.copyfileobj(resposta, saida)


def recursos(ano: int):
    catalogo = http_json(API)["result"]
    padrao = re.compile(rf"municipios-despesas-empenhos-(\d+)-{ano}$")
    encontrados = sorted(
        (int(partes[1]), item["url"], item["name"])
        for item in catalogo["resources"]
        if (partes := padrao.fullmatch(item["name"]))
        and str(item.get("format", "")).upper() == "ZIP"
    )
    return encontrados


def coletar_recurso(url: str, ano: int, zip_path: Path):
    with zipfile.ZipFile(zip_path) as pacote:
        csvs = [nome for nome in pacote.namelist() if nome.lower().endswith(".csv")]
        if len(csvs) != 1:
            raise ValueError(f"ZIP sem CSV único: {url} -> {csvs}")
        with pacote.open(csvs[0]) as dados:
            leitor = csv.DictReader(io.TextIOWrapper(dados, encoding="cp1252"), delimiter=";")
            for linha in leitor:
                if (
                    linha["EsferaAdministrativa"].strip() != "Colatina"
                    or linha["CodigoFuncao"].strip() != "10"
                    or int(linha["AnoReferencia"]) != ano
                ):
                    continue
                mes = date(ano, int(linha["MesReferencia"]), 1).isoformat()[:7]
                for campo, tipo in PAGAMENTOS.items():
                    valor = Decimal(linha[campo].replace(",", ".")) * 100
                    if valor != valor.to_integral_value():
                        raise ValueError(
                            f"Valor com fração de centavo na linha {leitor.line_num}"
                        )
                    if valor:
                        yield registro(linha, url, leitor.line_num, mes, tipo, int(valor))


def registro(linha, url, numero_linha, mes, tipo, valor):
    chave = hashlib.sha256(f"{url}#{numero_linha}:{tipo}".encode()).hexdigest()
    return {
        "id": chave,
        "data_pagamento": None,
        "competencia": mes,
        "credor": linha["NomeCredorFornecedor"].strip(),
        "cnpj_cpf": (linha.get("DocumentoCredor") or linha.get("CpfCnpj") or "").strip()
        or None,
        "valor_centavos": valor,
        "documento": None,
        "tipo_valor_pago": tipo,
        "empenho": linha["NumeroEmpenho"],
        "exercicio_empenho": linha["AnoEmpenho"],
        "unidade_gestora": linha["UnidadeGestora"],
        "codigo_unidade_gestora": linha["CodigoUnidadeGestora"],
        "unidade_orcamentaria": linha["NomeUnidadeOrcamentaria"],
        "codigo_unidade_orcamentaria": linha["CodigoUnidadeOrcamentaria"],
        "fonte_recurso": linha["NomeFonteReduzida"],
        "codigo_fonte_recurso": linha["CodigoFonteReduzida"],
        "grupo_fonte_recurso": linha["NomeGrupoFonte"],
        "codigo_grupo_fonte_recurso": linha["CodigoGrupoFonte"],
        "detalhamento_fonte_recurso": linha["NomeDetalhamento"],
        "codigo_detalhamento_fonte_recurso": linha["CodigoDetalhamento"],
        "complemento_fonte_recurso": linha[
            "CodigoComplementoFontesDestinacoesRecursos"
        ],
        "acao_orcamentaria": linha["NomeAcao"],
        "codigo_acao_orcamentaria": linha["CodigoAcao"],
        "programa": linha["NomePrograma"],
        "codigo_programa": linha["CodigoPrograma"],
        "subfuncao": linha["DescricaoSubFuncao"],
        "codigo_subfuncao": linha["CodigoSubFuncao"],
        "fonte": {
            "url": url,
            "titulo": "Empenhos dos municípios capixabas",
            "orgao": "Tribunal de Contas do Estado do Espírito Santo",
            "tipo": "CSV em ZIP",
            "linha_csv": numero_linha,
        },
        "lacunas": [
            "data_pagamento individual ausente na fonte TCE-ES",
            "documento/ordem de pagamento individual ausente na fonte TCE-ES",
            "objeto e contrato não constam neste CSV de empenhos",
        ],
    }


def cobertura_anos(registros, anos_solicitados):
    por_ano = defaultdict(set)
    for r in registros:
        comp = r.get("competencia") or ""
        if len(comp) >= 4 and comp[:4].isdigit():
            por_ano[int(comp[:4])].add(comp)
    saida = []
    for ano in anos_solicitados:
        meses = sorted(por_ano.get(ano, set()))
        esperados = [f"{ano}-{m:02d}" for m in range(1, 13)]
        faltando = [m for m in esperados if m not in meses]
        saida.append(
            {
                "ano": ano,
                "competencias_presentes": meses,
                "meses_ausentes_no_recorte": faltando,
                "registros": sum(
                    1
                    for r in registros
                    if (r.get("competencia") or "").startswith(f"{ano}-")
                ),
                "soma_valor_centavos": sum(
                    int(r["valor_centavos"])
                    for r in registros
                    if (r.get("competencia") or "").startswith(f"{ano}-")
                ),
            }
        )
    return saida


def gravar_atomico(destino: Path, saida: dict) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=destino.parent,
        prefix=f".{destino.name}.",
        suffix=".tmp",
        delete=False,
    ) as arquivo:
        temporario = Path(arquivo.name)
        json.dump(saida, arquivo, ensure_ascii=False, separators=(",", ":"))
        arquivo.write("\n")
        arquivo.flush()
        try:
            import os

            os.fsync(arquivo.fileno())
        except OSError:
            pass
    temporario.replace(destino)


def coletar_anos(anos, cache_dir: Path, destino: Path) -> dict:
    cache_dir.mkdir(parents=True, exist_ok=True)
    registros = []
    recursos_usados = []
    timings = []
    for ano in anos:
        t0 = time.perf_counter()
        origens = recursos(ano)
        if not origens:
            raise ValueError(f"Nenhum ZIP de empenhos encontrado no catálogo para {ano}.")
        for parte, url, nome in origens:
            zip_path = cache_dir / f"{nome}.zip"
            if not zip_path.exists() or zip_path.stat().st_size == 0:
                print(f"Baixando {nome}…")
                tmp = zip_path.with_suffix(".partial")
                http_download(url, tmp)
                tmp.replace(zip_path)
            else:
                print(f"Reusando cache {zip_path.name}")
            tamanho = zip_path.stat().st_size
            if tamanho < 2048:
                print(
                    f"Aviso: {nome} tem só {tamanho} bytes no catálogo "
                    "(provável placeholder sem CSV útil); pulando."
                )
                recursos_usados.append(
                    {
                        "ano": ano,
                        "parte": parte,
                        "nome": nome,
                        "url": url,
                        "registros_novos": 0,
                        "pulado": True,
                        "motivo": "arquivo_muito_pequeno",
                        "bytes": tamanho,
                    }
                )
                continue
            n_antes = len(registros)
            try:
                registros.extend(coletar_recurso(url, ano, zip_path))
            except (zipfile.BadZipFile, ValueError, KeyError) as erro:
                print(f"Aviso: falha ao ler {nome}: {erro}; pulando recurso.")
                recursos_usados.append(
                    {
                        "ano": ano,
                        "parte": parte,
                        "nome": nome,
                        "url": url,
                        "registros_novos": 0,
                        "pulado": True,
                        "motivo": str(erro),
                        "bytes": tamanho,
                    }
                )
                continue
            recursos_usados.append(
                {
                    "ano": ano,
                    "parte": parte,
                    "nome": nome,
                    "url": url,
                    "registros_novos": len(registros) - n_antes,
                    "bytes": tamanho,
                }
            )
        timings.append({"ano": ano, "segundos": round(time.perf_counter() - t0, 3)})

    if not registros:
        raise ValueError("Nenhum valor pago da Saúde de Colatina encontrado.")

    # IDs já são hash da origem; garantir unicidade
    ids = [r["id"] for r in registros]
    if len(ids) != len(set(ids)):
        raise ValueError("IDs duplicados na coleta.")

    registros.sort(key=lambda item: (item["competencia"], item["id"]))
    cob = cobertura_anos(registros, anos)
    saida = {
        "meta": {
            "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "fonte_coleta": CATALOGO,
            "aviso": AVISO,
            "anos_solicitados": anos,
            "competencias_disponiveis": sorted({r["competencia"] for r in registros}),
            "cobertura_por_ano": cob,
            "recursos": recursos_usados,
            "tempos_coleta_s": timings,
            "granularidade": "referencia_mensal_por_empenho_e_tipo_valor_pago",
            "rotulo_valores": "valores_pagos_declarados_por_referencia_mensal",
        },
        "registros": registros,
    }
    gravar_atomico(destino, saida)
    return saida


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--anos",
        nargs="+",
        type=int,
        default=[2025, 2026],
        help="Anos de referência a coletar (padrão: 2025 2026)",
    )
    parser.add_argument(
        "--ano",
        type=int,
        help="Atalho para um único ano (sobrescreve --anos se informado)",
    )
    parser.add_argument(
        "--saida",
        type=Path,
        default=None,
        help="Caminho de saída (padrão: dados.json ao lado deste script)",
    )
    parser.add_argument(
        "--cache",
        type=Path,
        default=None,
        help="Diretório de cache dos ZIPs (padrão: .cache/tcees-empenho)",
    )
    args = parser.parse_args()
    anos = [args.ano] if args.ano is not None else list(args.anos)
    anos = sorted(set(anos))
    root = Path(__file__).resolve().parent
    destino = args.saida or (root / "dados.json")
    cache_dir = args.cache or (root / ".cache" / "tcees-empenho")
    try:
        saida = coletar_anos(anos, cache_dir, destino)
    except (URLError, OSError, ValueError, KeyError, zipfile.BadZipFile) as erro:
        parser.exit(1, f"Falha na coleta: {erro}\n")
    print(f"{len(saida['registros'])} registros gravados em {destino}")
    for c in saida["meta"]["cobertura_por_ano"]:
        print(
            f"  {c['ano']}: {c['registros']} regs, "
            f"soma_centavos={c['soma_valor_centavos']}, "
            f"meses={','.join(c['competencias_presentes']) or 'nenhum'}, "
            f"faltando={','.join(c['meses_ausentes_no_recorte']) or 'nenhum'}"
        )


if __name__ == "__main__":
    main()
