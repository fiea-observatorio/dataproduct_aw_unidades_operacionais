"""Nomes de meses, meta anual (R4) e escolha do período inicial."""
import math

# Anos anteriores a este ficam fora dos filtros (dropdown e seleção padrão).
# É ajuste de interface: uma consulta explícita por `?ano=` continua valendo.
ANO_MINIMO_FILTRO = 2026

MESES_PT = [
    '', 'janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho',
    'agosto', 'setembro', 'outubro', 'novembro', 'dezembro',
]


def capitalizar(texto: str) -> str:
    return texto[:1].upper() + texto[1:]


def _tem_valor(numero) -> bool:
    """Verdade no sentido do JS: nem None, nem 0, nem NaN."""
    return numero is not None and not (isinstance(numero, float) and math.isnan(numero)) and numero != 0


def construir_lookup_meta_anual(registros) -> dict[tuple[int, int], str]:
    """R4 — coluna calculada `1pbix_vl_metaanual`.

    Para cada indicador, o MAX de 1pbix_vl_alvo_txt onde MONTH = 12 e
    YEAR = ano selecionado (a meta de dezembro).
    """
    lookup: dict[tuple[int, int], str] = {}
    for registro in registros:
        if registro.mes != 12 or registro.cd_indicador is None or registro.ano is None:
            continue
        alvo = registro.alvo_txt
        if not alvo:
            continue
        chave = (registro.cd_indicador, registro.ano)
        atual = lookup.get(chave)
        # MAX(): mantém o maior texto, espelhando o comportamento do DAX.
        if atual is None or alvo > atual:
            lookup[chave] = alvo
    return lookup


def meta_anual_de(lookup, codigo, ano):
    if codigo is None or ano is None:
        return None
    return lookup.get((codigo, ano))


def ultimo_periodo_com_dados(registros, limiar: float = 0.5):
    """(ano, mes) mais recentes com reporte substancial, ou (None, None).

    A fonte traz linhas-modelo e futuras (realizado zerado) e o mês corrente
    ainda em apuração (poucos indicadores reportados). Para a seleção inicial
    abrir no último mês "fechado", como o painel publicado, contamos as linhas
    com realizado != 0 por período e ficamos com o mês mais recente cuja
    contagem alcance `limiar` do pico.
    """
    contagem: dict[tuple[int, int], int] = {}
    for registro in registros:
        if registro.ano is None or registro.mes is None:
            continue
        if registro.real_num is None or registro.real_num == 0:
            continue
        chave = (registro.ano, registro.mes)
        contagem[chave] = contagem.get(chave, 0) + 1

    if not contagem:
        return None, None

    pico = max(contagem.values())
    candidatos = sorted(chave for chave, total in contagem.items() if total >= limiar * pico)
    return candidatos[-1]


def mes_mais_recente(registros, ano):
    """Maior mês com dado realizado no ano; sem nenhum, o maior mês existente."""
    if ano is None:
        return None

    com_dados = [r.mes for r in registros if r.ano == ano and r.mes and _tem_valor(r.real_num)]
    if com_dados:
        return max(com_dados)

    todos = [r.mes for r in registros if r.ano == ano and r.mes]
    return max(todos) if todos else None
