"""Parsing e formatação no padrão brasileiro.

Os dados chegam do SQL Server com vírgula decimal ("7,5", "-45,75",
"R$0,00"). Toda conversão número <-> texto mora aqui, para que as regras
trabalhem com números e o front receba strings prontas.

O arredondamento reproduz o do JavaScript da gestão (`toFixed` e
`toLocaleString`): metade para longe do zero, sobre o valor exato do float.
O `round()` e o `format()` do Python arredondam metade para o par, e
divergiriam em empates como 1,125 -> "1,13".
"""
import math
import re
from decimal import ROUND_HALF_UP, Decimal

_NUM_LIMPEZA = re.compile(r'[^\d,.\-]', re.ASCII)
_SO_MILHAR = re.compile(r'^-?\d{1,3}(\.\d{3})+$', re.ASCII)


def _arredondar(valor: float, casas: int) -> Decimal:
    # Decimal(float) é o valor binário exato — o mesmo sobre o qual o
    # JavaScript decide o arredondamento.
    return Decimal(valor).quantize(Decimal(1).scaleb(-casas), rounding=ROUND_HALF_UP)


def to_fixed(valor: float, casas: int) -> str:
    """`Number.prototype.toFixed`: ponto decimal, sem separador de milhar."""
    if math.isnan(valor):
        return 'NaN'
    if math.isinf(valor):
        return 'Infinity' if valor > 0 else '-Infinity'
    if valor == 0:
        valor = 0.0  # -0 vira "0", como no JS
    return str(_arredondar(valor, casas))


def js_round(valor: float) -> int:
    """`Math.round`: metade para cima (-2,5 -> -2)."""
    return math.floor(valor + 0.5)


def parse_br_number(valor):
    """Converte texto pt-BR em número; None quando vazio ou inválido.

    "7,5" -> 7.5 | "1.234,56" -> 1234.56 | "" -> None | "R$0,00" -> 0
    """
    if valor is None:
        return None
    if isinstance(valor, (int, float, Decimal)) and not isinstance(valor, bool):
        return float(valor)

    texto = str(valor).strip()
    if texto == '' or texto.lower() in ('none', 'null', 'nan'):
        return None

    # Fora dígitos, vírgula, ponto e sinal, tudo é ruído (R$, %, espaços).
    texto = _NUM_LIMPEZA.sub('', texto)
    if texto in ('', '-', ',', '.'):
        return None

    if ',' in texto:
        # Formato brasileiro: ponto é milhar, vírgula é decimal.
        texto = texto.replace('.', '').replace(',', '.', 1)
    elif _SO_MILHAR.match(texto):
        # Inteiro só com separador de milhar ("1.267", "230.288"): sem vírgula
        # não há ambiguidade, já que todo grupo após o primeiro ponto tem 3
        # dígitos.
        texto = texto.replace('.', '')
    # Senão, o ponto único é decimal mesmo ("894.0", "-45.08", "58.6").

    try:
        numero = float(texto)
    except ValueError:
        return None
    return numero if math.isfinite(numero) else None


def format_pct(fracao, casas: int = 2) -> str:
    """Formata uma fração (0.9703) como percentual ("97,03%"); "-" quando None."""
    if fracao is None:
        return '-'
    return to_fixed(fracao * 100, casas).replace('.', ',', 1) + '%'


def arredondar_pct(fracao, casas: int = 2):
    """Fração arredondada como `format_pct` a exibe (0.9965 com 0 casas -> 1).

    Serve para classificar um valor pelo número que o usuário vê na tela.
    """
    if fracao is None:
        return None
    return float(to_fixed(fracao * 100, casas)) / 100


def format_number(valor, casas: int = 0) -> str:
    """Formata número com separador de milhar no padrão pt-BR ("1.234")."""
    if valor is None:
        return '-'
    texto = f'{_arredondar(valor, casas):,.{casas}f}'
    # en-US (1,234.56) -> pt-BR (1.234,56)
    return texto.replace(',', 'X').replace('.', ',').replace('X', '.')
