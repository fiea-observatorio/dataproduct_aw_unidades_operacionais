"""Linha bruta de `fato_planejamento_indicadores` -> `Registro`.

Cesta, ordem, peso e polaridade de referência não são mapeamentos fixos:
saem de `dbo.mapa_indicadores` (banco próprio do PPR). Nome do indicador,
meta e realizado continuam vindo da própria fato.

As constantes de leitura (planejamentos, etapas, limpeza de nomes e
exclusões) foram herdadas do Power Query do painel
`DIGEST - AW018 - TELA 11 (PPR)`, via gestao-api.
"""
import calendar
import math
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from app.services.ppr.formatting import format_number, js_round, parse_br_number

# Planejamentos válidos para a aba PPR (WHERE ds_planejamentotitulo IN ...).
DS_PLANEJAMENTOTITULO_VALIDOS = [
    'Planejamento Estratégico Regional SESI SENAI 2023 - 2025',
    'Planejamento Estratégico Regional SESI SENAI 2026 - 2028',
    'Programa de Eficiência da Gestão SESI SENAI 2024 - 2026',
    'Cadeia de Valor SESI SENAI',
    'PPR - Programa de Participação dos Resultados',
]

# Etapas de fechamento trimestral e linhas-modelo não entram na apuração.
NM_NOMEETAPA_EXCLUIDOS = [
    '2025.1', '2025.2', '2025.3', '2025.4',
    '2026.1', '2026.2', '2026.3', '2026.4',
    'Modelo',
]

# Limpeza de `nm_indicador` — substituições encadeadas, na ordem em que o
# Power Query as aplicava.
SUBSTITUICOES_NOME = [
    ('SENAI PPR ', ''),
    ('SESI PPR ', ''),
    ('SENAI PEG PPR ', ''),
    ('SESI PEG PPR ', ''),
    ('- ', ''),
    ('SENAI PEG ', ''),
    ('SENAI ', ''),
    ('PPR ', ''),
]

# Combinações indicador+etapa conhecidas como inválidas (lista "Excluir" do
# Power Query: estes 6 indicadores nos meses 01 a 11 de 2025, no último dia
# do mês).
CODIGOS_EXCLUSAO_2025 = [1640, 1631, 1638, 181, 1634, 1643]
_CHAVES_EXCLUIDAS = frozenset(
    (codigo, 2025, mes, calendar.monthrange(2025, mes)[1])
    for codigo in CODIGOS_EXCLUSAO_2025
    for mes in range(1, 12)
)

_DATA_ISO = re.compile(r'^(\d{4})-(\d{2})-(\d{2})', re.ASCII)
_DATA_BR = re.compile(r'^(\d{2})/(\d{2})/(\d{4})', re.ASCII)


@dataclass
class Registro:
    """Linha da fato já normalizada, para uma cesta em que o indicador participa."""
    cd_indicador: int | None
    nm_indicador: str
    cesta: str | None
    ano: int | None
    mes: int | None
    data: str | None  # ISO yyyy-MM-dd
    polaridade: str | None  # "Maior, melhor" | "Menor, melhor"
    unidade: str | None
    peso: float | None  # valor absoluto, ex.: 30
    alvo_num: float | None
    real_num: float | None
    alvo_txt: str | None
    real_txt: str | None
    real_txt_bruto: str | None
    ordem_ind: int | None
    ordem_cesta: int | None
    sem_mensuracao_manual: bool = False


@dataclass(frozen=True)
class ParticipacaoMapa:
    """Participação de um indicador numa cesta, vinda de dbo.mapa_indicadores."""
    cesta: str
    polaridade: str | None
    peso: float | None
    ordem_ind: int | None
    ordem_cesta: int | None


def limpar_nome_indicador(nome: str) -> str:
    for antigo, novo in SUBSTITUICOES_NOME:
        nome = nome.replace(antigo, novo)
    return nome


def formatar_valor_texto(valor, unidade):
    """Formata o valor bruto ("58.6", "-45.08", "58,6") no padrão pt-BR
    ("58,60%", "-45,08%", "894"). Não sendo numérico, devolve como veio."""
    if valor is None:
        return None
    numero = parse_br_number(valor)
    if numero is None:
        return valor

    sinal = '-' if numero < 0 else ''
    inteiro = abs(numero - js_round(numero)) < 1e-9
    texto = format_number(abs(numero), 0 if inteiro else 2)

    if unidade == 'Percentual':
        return f'{sinal}{texto}%'
    if unidade == 'R$':
        return f'{sinal}R$ {texto}'
    return f'{sinal}{texto}'


def parse_data(valor):
    """(iso, ano, mes, dia) ou None.

    Aceita date/datetime (o driver devolve DATE/DATETIME já convertido) ou
    texto — em produção `dt_datareferenciaetapa` é varchar "dd/MM/yyyy".
    """
    if valor is None:
        return None

    if isinstance(valor, (datetime, date)):
        return (f'{valor.year:04d}-{valor.month:02d}-{valor.day:02d}',
                valor.year, valor.month, valor.day)

    texto = str(valor).strip()
    if not texto:
        return None

    # "yyyy-MM-dd" (com ou sem hora) — coluna DATE/DATETIME real.
    partes = _DATA_ISO.match(texto)
    if partes:
        ano, mes, dia = partes.groups()
        return f'{ano}-{mes}-{dia}', int(ano), int(mes), int(dia)

    # "dd/MM/yyyy" (com ou sem hora) — formato usado em produção (varchar).
    partes = _DATA_BR.match(texto)
    if partes:
        dia, mes, ano = partes.groups()
        return f'{ano}-{mes}-{dia}', int(ano), int(mes), int(dia)

    return None


def texto_ou_nulo(valor):
    """`String(valor).trim()` do JS, que a gestão aplica ao valor do driver.

    O driver do Node devolve DECIMAL/FLOAT como number, e `String(58.6)` é
    "58.6"; o pyodbc devolve Decimal("58.600"), que lido como texto viraria
    58.600 -> 58600 em `parse_br_number` (ponto de milhar). Por isso número
    vira texto aqui do jeito que o JS escreveria.
    """
    if valor is None:
        return None
    if isinstance(valor, bool):
        return 'true' if valor else 'false'
    if isinstance(valor, int):
        return str(valor)
    if isinstance(valor, (float, Decimal)):
        numero = float(valor)
        if math.isnan(numero):
            return 'NaN'
        if math.isinf(numero):
            return 'Infinity' if numero > 0 else '-Infinity'
        if numero.is_integer() and abs(numero) < 1e21:
            return str(int(numero))
        return repr(numero)
    return str(valor).strip()


def numero_ou_nulo(valor):
    """`Number(valor)` do JS, preservando o null."""
    if valor is None:
        return None
    if isinstance(valor, (int, float, Decimal)):
        return float(valor)
    texto = str(valor).strip()
    if texto == '':
        return 0.0
    try:
        return float(texto)
    except ValueError:
        return math.nan


def _codigo(valor):
    numero = numero_ou_nulo(valor)
    if numero is None or not math.isfinite(numero) or not numero.is_integer():
        return None
    return int(numero)


def transformar_linha(row, mapa: dict[int, list[ParticipacaoMapa]]) -> list[Registro]:
    """Uma linha bruta vira uma linha por cesta em que o indicador participa.

    Devolve lista vazia quando a linha deve ser descartada (indicador fora do
    mapa, ou combinação indicador+etapa excluída).

    `polaridade` sai de `nm_polaridade` (a própria fato), e não do mapa: é o
    que a coluna calculada 1pbix_pc_execucao usava, e o valor da planilha às
    vezes está desatualizado.
    """
    cd_indicador = _codigo(row['cd_codigo'])
    participacoes = mapa.get(cd_indicador) if cd_indicador is not None else None
    if not participacoes:
        return []

    data = parse_data(row['dt_datareferenciaetapa'])
    if data is not None and (cd_indicador, data[1], data[2], data[3]) in _CHAVES_EXCLUIDAS:
        return []

    unidade = row['nm_unidademedida']
    alvo_bruto = texto_ou_nulo(row['qt_alvo'])
    real_bruto = texto_ou_nulo(row['vl_resultado'])
    nome = limpar_nome_indicador((row['nm_indicador'] or '').strip())

    return [
        Registro(
            cd_indicador=cd_indicador,
            nm_indicador=nome,
            cesta=info.cesta,
            ano=data[1] if data else None,
            mes=data[2] if data else None,
            data=data[0] if data else None,
            polaridade=row['nm_polaridade'],
            unidade=unidade,
            peso=info.peso,
            alvo_num=numero_ou_nulo(row['qt_alvoajustado']),
            real_num=numero_ou_nulo(row['vl_resultadoajustado']),
            alvo_txt=formatar_valor_texto(alvo_bruto, unidade),
            real_txt=formatar_valor_texto(real_bruto, unidade),
            real_txt_bruto=real_bruto,
            ordem_ind=info.ordem_ind,
            ordem_cesta=info.ordem_cesta,
        )
        for info in participacoes
    ]
