"""Aba PPR: segmentações (R9), linhas com as regras R1–R7, total da cesta
(R5) e título (ds_titulo_desempenho).

Mesma saída de `PprService` da gestao-api — os campos têm os mesmos nomes
para que a tela reproduza a de lá.

Tudo parte da base que o usuário pode ver: um novembro ou um dezembro ainda
não liberado não existe para ele (ver fechamento.py).
"""
import math

from app.services.ppr import repository
from app.services.ppr.fechamento import (
    VisaoFechamento,
    campos_fechamento,
    exigir_visivel,
    sem_meses_ocultos,
)
from app.services.ppr.formatting import arredondar_pct, format_pct, js_round, to_fixed
from app.services.ppr.periodo import (
    ANO_MINIMO_FILTRO,
    MESES_PT,
    capitalizar,
    construir_lookup_meta_anual,
    mes_mais_recente,
    meta_anual_de,
    ultimo_periodo_com_dados,
)
from app.services.ppr.rules import (
    CODIGO_SUSPENSO,
    MENSAGEM_SUSPENSO,
    calcular_desempenho,
    calcular_resultado,
    peso_percentual,
    status_desempenho,
    texto_real_exibicao,
)


def _json(numero):
    """NaN/Infinity não existem em JSON — o JSON.stringify da gestão os
    escrevia como null."""
    if numero is None or (isinstance(numero, float) and not math.isfinite(numero)):
        return None
    return numero


def cestas_disponiveis() -> list[str]:
    """Cestas presentes no PPR, na ordem do painel."""
    ordem: dict[str, int] = {}
    for registro in repository.listar_ppr():
        if registro.cesta and registro.cesta not in ordem:
            ordem[registro.cesta] = registro.ordem_cesta if registro.ordem_cesta is not None else 999
    return [cesta for cesta, _ in sorted(ordem.items(), key=lambda item: (item[1], item[0]))]


def filtros(visao: VisaoFechamento) -> dict:
    """Anos e meses dos slicers, mais o período inicial sugerido.

    O período inicial é o mesmo da gestão — calculado sobre todas as cestas —
    para que as duas plataformas abram no mesmo mês.
    """
    dados = [
        r for r in sem_meses_ocultos(repository.listar_ppr(), visao)
        if r.ano is None or r.ano >= ANO_MINIMO_FILTRO
    ]
    anos = sorted({r.ano for r in dados if r.ano is not None})

    # Seleção inicial = último período com dado realizado (espelha o painel).
    default_ano, default_mes = ultimo_periodo_com_dados(dados)
    if default_ano is None:
        default_ano = anos[-1] if anos else None
        default_mes = mes_mais_recente(dados, default_ano)

    return {
        'anos': [{'valor': str(ano), 'rotulo': str(ano)} for ano in anos],
        'meses': [{'valor': str(mes), 'rotulo': capitalizar(MESES_PT[mes])} for mes in range(1, 13)],
        'default_ano': default_ano,
        'default_mes': default_mes,
        **campos_fechamento(visao, anos),
    }


def consultar(cesta: str, ano: int | None, mes: int | None, visao: VisaoFechamento) -> dict:
    """Tabela de indicadores e total da cesta, já calculados.

    Levanta `FechamentoRestrito` para um mês ainda oculto ao usuário.
    """
    exigir_visivel(visao, ano, mes)

    todos = repository.listar_ppr()
    # A meta anual é o alvo de dezembro, mas é meta — divulgada o ano inteiro
    # na coluna "Meta <ano>" —, não resultado: sai da base completa.
    lookup_meta = construir_lookup_meta_anual(todos)
    dados = sem_meses_ocultos(todos, visao)

    # R9 — as segmentações do Power BI.
    filtrados = [
        r for r in dados
        if r.cesta == cesta
        and (ano is None or r.ano == ano)
        and (mes is None or r.mes == mes)
    ]
    # Ordem dos indicadores na tabela (1pbix_nr_ordem_indicador).
    filtrados.sort(key=lambda r: (
        r.ordem_ind if r.ordem_ind is not None else 999999,
        r.cd_indicador if r.cd_indicador is not None else 0,
    ))

    linhas = []
    total = 0.0
    houve_resultado = False
    houve_indicador_sem_medicao = False

    for registro in filtrados:
        linha = _montar_linha(registro, ano, lookup_meta)
        linhas.append(linha)

        if linha.get('resultado') is not None:
            total += linha['resultado']
            houve_resultado = True
        if linha['status'] in ('nulo', 'zero') and not linha['is_mensagem']:
            houve_indicador_sem_medicao = True

    total_final = total if houve_resultado else None

    # Havendo qualquer indicador com ícone "?" — "nulo" (sem medição) ou
    # "zero" (execução zerada, mesmo ícone) — o card da cesta também exibe
    # "?", mesmo que o total já tenha sido somado com os indicadores restantes.
    #
    # A face segue o percentual exibido no card (sem casas decimais), e não a
    # soma bruta: 99,6% aparece como "100%" e por isso recebe a face azul.
    total_exibido = arredondar_pct(total_final, 0)
    total_status = 'nulo' if houve_indicador_sem_medicao else status_desempenho(total_exibido, total_exibido)

    return {
        'cesta': cesta,
        'ano': ano,
        'mes': mes,
        'titulo': _titulo(mes, ano),
        'total': _json(total_final),
        'total_display': format_pct(total_final, 0) if total_final is not None else '-',
        'total_status': total_status,
        'linhas': linhas,
    }


def _montar_linha(registro, ano, lookup_meta) -> dict:
    codigo = registro.cd_indicador if registro.cd_indicador is not None else 0
    nome = registro.nm_indicador
    ordem = registro.ordem_ind if registro.ordem_ind is not None else 0

    # R7 — indicador suspenso vira uma linha de mensagem ocupando a tabela toda.
    if codigo == CODIGO_SUSPENSO:
        return {
            'codigo': codigo,
            'indicador': nome,
            'ordem': ordem,
            'peso_display': '-',
            'meta_anual_display': '-',
            'meta_mensal_display': '-',
            'real_display': '-',
            'desempenho_display': '-',
            'resultado_display': '-',
            'status': 'nulo',
            'is_mensagem': True,
            'mensagem': MENSAGEM_SUSPENSO,
        }

    # R7 — texto da coluna Real, calculado antes do desempenho.
    real_display = texto_real_exibicao(
        codigo, nome, registro.real_txt, registro.real_txt_bruto, registro.sem_mensuracao_manual,
    )
    # R1 — sem medição, o Power BI devolvia BLANK no desempenho.
    sem_medicao = real_display in ('Sem Medição', 'Sem Mensuração')
    execucao = calcular_desempenho(
        registro.alvo_num, None if sem_medicao else registro.real_num, registro.polaridade,
    )
    # R2 — resultado da cesta x desempenho.
    resultado = calcular_resultado(execucao, registro.peso)
    # R3 — peso.
    peso = peso_percentual(registro.peso)

    return {
        'codigo': codigo,
        'indicador': nome,
        'ordem': ordem,
        'peso': _json(peso),
        'peso_display': _formatar_peso(peso),
        # R4 — meta anual (a de dezembro).
        'meta_anual_display': meta_anual_de(lookup_meta, codigo, ano) or '-',
        'meta_mensal_display': registro.alvo_txt if registro.alvo_txt is not None else '-',
        'real_display': real_display,
        'desempenho': _json(execucao),
        'desempenho_display': format_pct(execucao, 2),
        'resultado': _json(resultado),
        'resultado_display': format_pct(resultado, 2),
        # R6 — ícone/face.
        'status': status_desempenho(execucao, resultado),
        'is_mensagem': False,
        'mensagem': None,
    }


def _formatar_peso(peso) -> str:
    """Peso inteiro quando exato, com 2 casas quando não."""
    if peso is None:
        return '-'
    percentual = peso * 100
    if abs(percentual - js_round(percentual)) < 1e-6:
        return f'{js_round(percentual)}%'
    return to_fixed(percentual, 2).replace('.', ',', 1) + '%'


def _titulo(mes, ano) -> str:
    """Medida `ds_titulo_desempenho`."""
    if mes and 1 <= mes <= 12 and ano:
        return f'Desempenho da cesta de indicadores parcial {MESES_PT[mes]}/{ano}'
    return 'Desempenho da cesta de indicadores parcial'
