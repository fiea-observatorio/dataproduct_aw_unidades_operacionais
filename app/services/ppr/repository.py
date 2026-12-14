"""Camada de dados do PPR — somente leitura.

Duas fontes, as mesmas da Plataforma de Gestão:

- dw corporativo (`DATABASE_URL_DW`): `fato_planejamento_indicadores`, a
  fonte bruta de nome, meta e realizado.
- banco próprio do PPR (`DATABASE_URL_PPR`, hoje `aplicacaopprprod`):
  `dbo.mapa_indicadores` diz em que cesta cada indicador entra, com peso e
  ordem; as demais tabelas guardam as customizações feitas na área de
  administração da gestão (pesos, ordens, marcações de "Sem Mensuração" e a
  liberação do fechamento anual).

Esta plataforma nunca escreve em nenhuma das duas. Montar a lista custa uma
leitura da fato e cinco consultas pequenas, e o resultado só muda quando o dw
recarrega (uma vez ao dia) ou quando alguém edita na gestão — por isso fica
em cache por `PPR_CACHE_MINUTOS`. Uma edição feita na gestão aparece aqui em
até esse tempo.
"""
import re
import threading
import time

from flask import current_app
from sqlalchemy import bindparam, create_engine, text

from app.services.ppr.transform import (
    DS_PLANEJAMENTOTITULO_VALIDOS,
    NM_NOMEETAPA_EXCLUIDOS,
    ParticipacaoMapa,
    transformar_linha,
)

# Schema.tabela — vem da configuração e é interpolado na consulta, então só
# aceita identificadores simples.
_NOME_TABELA = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*$')

_MAPA_INDICADORES = text(
    'SELECT cd_indicador, cesta, polaridade, peso, ordem_ind, ordem_cesta '
    'FROM dbo.mapa_indicadores'
)
_PESOS_CUSTOMIZADOS = text('SELECT cesta, cd_indicador, peso FROM dbo.pesos_indicadores')
_ORDEM_CESTAS = text('SELECT cesta, ordem FROM dbo.ordem_cestas')
_ORDEM_INDICADORES = text('SELECT cesta, cd_indicador, ordem FROM dbo.ordem_indicadores')
_SEM_MENSURACAO = text('SELECT cd_indicador, ano, mes FROM dbo.indicadores_sem_mensuracao')
# Liberação dos resultados de novembro e de dezembro, por ano e mês, gravada
# pela administração da gestão. Ver app/services/ppr/fechamento.py.
_FECHAMENTO_ANUAL = text('SELECT ano, mes, liberado FROM dbo.fechamento_anual WHERE painel = :painel')

_lock = threading.Lock()
_cache = {'registros': None, 'expira_em': 0.0}
_ppr_engine = None


def _engine_ppr():
    global _ppr_engine
    if _ppr_engine is None:
        url = current_app.config.get('PPR_DATABASE_URL')
        if not url:
            raise RuntimeError('DATABASE_URL_PPR não configurada.')
        _ppr_engine = create_engine(url, pool_pre_ping=True)
    return _ppr_engine


def _consulta_fato(tabela: str):
    if not _NOME_TABELA.match(tabela):
        raise RuntimeError(f'PPR_FATO_TABELA inválida: {tabela!r}')
    return text(f"""
        SELECT DISTINCT
            cd_codigo, nm_indicador, dt_datareferenciaetapa, nm_unidademedida, nm_polaridade,
            nr_peso, qt_alvo, vl_resultado, qt_alvoajustado, vl_resultadoajustado
        FROM {tabela}
        WHERE cd_codigo IN :codigos
          AND ds_planejamentotitulo IN :titulos
          AND nm_nomeetapa NOT IN :etapas
    """).bindparams(
        bindparam('codigos', expanding=True),
        bindparam('titulos', expanding=True),
        bindparam('etapas', expanding=True),
    )


def _consultar_customizacao(consulta, descricao: str):
    """Sem o banco do PPR o painel ainda responde: pesos e ordens voltam a ser
    os da própria fonte. A exceção é o mapa de indicadores, sem o qual não há
    cesta nenhuma (tratado em `listar_ppr`)."""
    try:
        with _engine_ppr().connect() as conexao:
            return [dict(linha._mapping) for linha in conexao.execute(consulta)]
    except Exception as erro:  # noqa: BLE001 — qualquer falha cai no valor original
        current_app.logger.warning(
            'PPR: não foi possível ler %s (%s) — usando os valores originais da fonte.',
            descricao, erro,
        )
        return []


def obter_meses_liberados(painel: str) -> frozenset[tuple[int, int]]:
    """Meses liberados, como pares (ano, mes). Falhas sobem: quem chama decide
    o que fazer sem a tabela (o PPR mantém novembro e dezembro bloqueados)."""
    with _engine_ppr().connect() as conexao:
        linhas = conexao.execute(_FECHAMENTO_ANUAL, {'painel': painel})
        return frozenset((int(linha.ano), int(linha.mes)) for linha in linhas if linha.liberado)


def obter_mapa_indicadores() -> dict[int, list[ParticipacaoMapa]]:
    mapa: dict[int, list[ParticipacaoMapa]] = {}
    for linha in _consultar_customizacao(_MAPA_INDICADORES, 'o mapa de indicadores'):
        mapa.setdefault(int(linha['cd_indicador']), []).append(ParticipacaoMapa(
            cesta=linha['cesta'],
            polaridade=linha['polaridade'],
            peso=None if linha['peso'] is None else float(linha['peso']),
            ordem_ind=linha['ordem_ind'],
            ordem_cesta=linha['ordem_cesta'],
        ))
    return mapa


def listar_ppr():
    """Todos os registros do PPR, já com as customizações aplicadas."""
    with _lock:
        if _cache['registros'] is not None and _cache['expira_em'] > time.monotonic():
            return _cache['registros']

        mapa = obter_mapa_indicadores()
        if not mapa:
            current_app.logger.error(
                'PPR: dbo.mapa_indicadores está vazio ou inacessível — '
                'sem ele não há indicadores de PPR para exibir.'
            )
            return []

        # Importado aqui: carregar app.dw_models reflete as tabelas do dw.
        from app.dw_models import dw_engine

        with dw_engine.connect() as conexao:
            linhas = [dict(linha._mapping) for linha in conexao.execute(
                _consulta_fato(current_app.config['PPR_FATO_TABELA']),
                {
                    'codigos': list(mapa.keys()),
                    'titulos': DS_PLANEJAMENTOTITULO_VALIDOS,
                    'etapas': NM_NOMEETAPA_EXCLUIDOS,
                },
            )]

        pesos = {
            (l['cesta'], int(l['cd_indicador'])): float(l['peso'])
            for l in _consultar_customizacao(_PESOS_CUSTOMIZADOS, 'os pesos customizados')
        }
        ordem_cestas = {
            l['cesta']: l['ordem']
            for l in _consultar_customizacao(_ORDEM_CESTAS, 'a ordem das cestas')
        }
        ordem_indicadores = {
            (l['cesta'], int(l['cd_indicador'])): l['ordem']
            for l in _consultar_customizacao(_ORDEM_INDICADORES, 'a ordem dos indicadores')
        }
        # A marcação vale só para o período escolhido: chave (indicador, ano, mês).
        sem_mensuracao = {
            (int(l['cd_indicador']), l['ano'], l['mes'])
            for l in _consultar_customizacao(
                _SEM_MENSURACAO, 'os indicadores marcados como sem mensuração'
            )
        }

        registros = []
        for linha in linhas:
            for registro in transformar_linha(linha, mapa):
                chave = (registro.cesta, registro.cd_indicador)
                registro.peso = pesos.get(chave, registro.peso)
                registro.ordem_cesta = ordem_cestas.get(registro.cesta, registro.ordem_cesta)
                registro.ordem_ind = ordem_indicadores.get(chave, registro.ordem_ind)
                registro.sem_mensuracao_manual = (
                    registro.cd_indicador is not None
                    and (registro.cd_indicador, registro.ano, registro.mes) in sem_mensuracao
                )
                registros.append(registro)

        minutos = current_app.config['PPR_CACHE_MINUTOS']
        _cache['registros'] = registros
        _cache['expira_em'] = time.monotonic() + minutos * 60
        return registros
