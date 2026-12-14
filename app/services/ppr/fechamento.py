"""Liberação dos resultados de fim de ano do PPR — porte de
utilities/ppr.fechamento.ts e services/ppr.fechamento.service.ts da gestao-api.

Os resultados de novembro e de dezembro (o fechamento anual) de um ano ficam
restritos aos administradores do PPR na gestão até a área de administração de
lá liberá-los a todos, o que só acontece depois da auditoria e da validação dos
resultados. Cada mês tem a sua liberação: dá para abrir novembro e manter
dezembro restrito. Ela é gravada por painel, ano e mês em
`dbo.fechamento_anual`, no banco próprio do PPR; sem linha para o mês, o mês
fica bloqueado.

Esta plataforma não tem administradores do PPR: quem entra aqui é tratado como
um usuário comum da gestão. Então novembro e dezembro só aparecem depois que a
gestão os libera, e quem libera ou volta a bloquear é sempre a gestão.

A restrição vale para os dados, não só para a tela. Os registros de um mês
ainda oculto saem da base antes de qualquer cálculo (opções dos filtros,
período inicial, total), e a consulta direta a esse mês é recusada com
`FechamentoRestrito` (403 na rota). Enquanto nada é liberado, o período
inicial para em outubro. A meta anual, que é o alvo de dezembro, continua
visível: é meta, não resultado.
"""
import threading
import time
from dataclasses import dataclass

from flask import current_app

from app.services.ppr import repository
from app.services.ppr.periodo import MESES_PT

# Linhas de dbo.fechamento_anual deste painel; o Painel do Presidente grava
# com painel = 'presidente' na mesma tabela.
PAINEL = 'ppr'

# Primeiro ano sob este controle. Os anteriores já tinham sido divulgados
# quando ele entrou em vigor e continuam abertos a todos.
ANO_INICIO_CONTROLE_FECHAMENTO = 2026

# Meses cujos resultados dependem de liberação: novembro e dezembro.
MESES_SOB_LIBERACAO = (11, 12)

# Validade das liberações em memória: é o atraso máximo para uma liberação
# (ou um novo bloqueio) feita na gestão valer aqui. O mesmo prazo da gestão.
CACHE_SEGUNDOS = 60


@dataclass(frozen=True)
class VisaoFechamento:
    """O que um usuário pode ver dos meses sob liberação do PPR."""
    # O administrador vê todos os meses, liberados ou não. Aqui é sempre
    # False; o campo existe para manter as regras iguais às da gestão.
    administrador: bool
    # Meses já liberados a todos os usuários, como pares (ano, mes).
    liberados: frozenset[tuple[int, int]]


class FechamentoRestrito(Exception):
    """Consulta direta a um mês ainda não liberado."""

    def __init__(self, ano: int, mes: int):
        super().__init__(
            f'Os resultados de {MESES_PT[mes]} de {ano} ainda não foram liberados para consulta.'
        )
        self.ano = ano
        self.mes = mes


def mes_sob_liberacao(ano: int | None, mes: int | None) -> bool:
    """O mês depende de liberação — novembro ou dezembro, a partir do
    primeiro ano controlado?"""
    return (
        ano is not None and mes is not None
        and ano >= ANO_INICIO_CONTROLE_FECHAMENTO
        and mes in MESES_SOB_LIBERACAO
    )


def liberacao_pendente(visao: VisaoFechamento, ano: int | None, mes: int | None) -> bool:
    """Os resultados do mês ainda aguardam liberação?"""
    return mes_sob_liberacao(ano, mes) and (ano, mes) not in visao.liberados


def mes_oculto(visao: VisaoFechamento, ano: int | None, mes: int | None) -> bool:
    """O mês está oculto para este usuário?"""
    return not visao.administrador and liberacao_pendente(visao, ano, mes)


def sem_meses_ocultos(registros: list, visao: VisaoFechamento) -> list:
    """A base sem os meses que o usuário ainda não pode ver."""
    if visao.administrador:
        return registros
    return [r for r in registros if not mes_oculto(visao, r.ano, r.mes)]


def campos_fechamento(visao: VisaoFechamento, anos: list[int]) -> dict:
    """Campos que os filtros devolvem sobre a liberação, como listas de
    {ano, mes}. O front tira do seletor os meses de `meses_ocultos`."""
    pendentes = [
        {'ano': ano, 'mes': mes}
        for ano in anos
        for mes in MESES_SOB_LIBERACAO
        if liberacao_pendente(visao, ano, mes)
    ]
    return {
        'meses_pendentes': pendentes,
        'meses_ocultos': [] if visao.administrador else pendentes,
    }


def exigir_visivel(visao: VisaoFechamento, ano: int | None, mes: int | None) -> None:
    """Recusa a consulta direta a um mês ainda oculto. O front nem oferece
    esse mês; isto fecha o acesso pela API."""
    if mes_oculto(visao, ano, mes):
        raise FechamentoRestrito(ano, mes)


_lock = threading.Lock()
_cache = {'liberados': None, 'expira_em': 0.0}


def visao_usuario() -> VisaoFechamento:
    """A visão de quem usa esta plataforma: nunca administrador do PPR."""
    return VisaoFechamento(administrador=False, liberados=_liberados())


def _liberados() -> frozenset[tuple[int, int]]:
    """Meses liberados do PPR. Na dúvida, fica bloqueado: sem conseguir ler a
    tabela (ou com ela ainda sem a coluna `mes`), nenhum mês conta como
    liberado. A falha também fica em cache, para não repetir a mesma consulta
    e o mesmo aviso no log a cada requisição."""
    with _lock:
        if _cache['liberados'] is not None and _cache['expira_em'] > time.monotonic():
            return _cache['liberados']

        try:
            liberados = repository.obter_meses_liberados(PAINEL)
        except Exception as erro:  # noqa: BLE001 — qualquer falha mantém os meses bloqueados
            current_app.logger.warning(
                'PPR: não foi possível ler dbo.fechamento_anual (%s) — '
                'novembro e dezembro ficam ocultos até a leitura voltar a funcionar.',
                erro,
            )
            liberados = frozenset()

        _cache['liberados'] = liberados
        _cache['expira_em'] = time.monotonic() + CACHE_SEGUNDOS
        return liberados
