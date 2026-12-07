"""Regras de negócio do PPR (conversão das colunas calculadas DAX).

Cópia fiel de `gestao-api/src/app/modules/ppr/domain/ppr.rules.ts`. Cada
função referencia a coluna/medida DAX de origem no painel
`DIGEST - AW018 - TELA 11 (PPR)`. Ao mudar uma regra lá, mude aqui também:
as duas plataformas precisam mostrar o mesmo número.
"""

# Indicadores que exibem "Sem Medição" na coluna Real nos meses em que o
# realizado é zero. Origem: variável vIndicadorSemMensuracao da medida [HTML],
# comparada em LOWER(TRIM(...)).
#
# No painel a lista valia para o ano inteiro; aqui ela vale mês a mês: havendo
# realizado no mês selecionado, o indicador é exibido e calculado normalmente
# (ver `texto_real_exibicao`).
INDICADORES_SEM_MEDICAO = frozenset({
    'idap desempenho da avaliação profissional',
    'percentual de conclusão fic presencial',
    'percentual de conclusão tec presencial',
    'percentual de conclusão fic semipresencial e ead',
    'percentual de conclusão tec semipresencial e ead',
    'percentual de conclusão dos cursos tec semipresencial',
    'percentual de conclusão dos cursos tec presencial',
    # "percentual de conclusão dos cursos fic presencial" (2225) saiu em 07/2026:
    # a validação de junho/2026 confirmou medição real (78%).
    # "percentual de conclusão dos cursos fic semipresencial" (2227/2231/2235)
    # saiu em 27/07/2026 pelo mesmo motivo (96,90%/100%/100%).
})

# Indicador suspenso em 2025 por falta de oferta na modalidade. A validação de
# junho/2026 confirmou que a suspensão não vale mais — -1 nunca casa com um
# cd_indicador real, então a regra fica inerte, mantida como referência.
CODIGO_SUSPENSO = -1
MENSAGEM_SUSPENSO = (
    'Observação: Percentual de conclusão dos cursos TEC semipresencial foi '
    'suspenso, pois não houve oferta para essa modalidade em 2025.'
)

# Indicador que mostra "Sem Mensuração" quando o realizado é zero.
# Origem: IF([Codigo] = 897 && vRealZerado, "Sem Mensuração", [Real]).
CODIGO_SEM_MENSURACAO_SE_ZERO = 897


def calcular_desempenho(alvo, realizado, polaridade):
    """R1 — coluna calculada `1pbix_pc_execucao` (a coluna "Desempenho").

    DAX original:
      VAR PercentualRelativo = DIVIDE(ABS(Realizado), ABS(Alvo))
      SWITCH(TRUE(),
          Polaridade = "Maior, melhor" && Alvo >= 0, DIVIDE(Realizado, Alvo),
          Polaridade = "Maior, melhor" && Alvo <  0, 2 - DIVIDE(Realizado, Alvo),
          Polaridade = "Menor, melhor",               1 - (PercentualRelativo - 1),
          BLANK())

    DIVIDE devolve BLANK quando o denominador é 0 — aqui, None.
    """
    if alvo is None or realizado is None or polaridade is None:
        return None

    pol = polaridade.strip()

    if pol == 'Maior, melhor' and alvo >= 0:
        if alvo == 0:
            return None  # DIVIDE(x, 0) = BLANK
        return realizado / alvo

    if pol == 'Maior, melhor' and alvo < 0:
        return 2 - realizado / alvo

    if pol == 'Menor, melhor':
        if alvo == 0:
            return None
        percentual_relativo = abs(realizado) / abs(alvo)
        return 1 - (percentual_relativo - 1)

    return None


def calcular_resultado(execucao, peso):
    """R2 — coluna calculada `1pbix_pc_resultado` (Resultado da Cesta x Desempenho).

    DAX original:
      SWITCH(TRUE(),
          execucao >= 1.2, 1.2 * PESO,
          execucao <  0.8, 0,
          execucao >= 0.8, execucao * PESO,
          BLANK()) / 100

    Teto de 120%, piso de 80% (zera). PESO é absoluto (ex.: 30).
    """
    if execucao is None or peso is None:
        return None

    if execucao >= 1.2:
        bruto = 1.2 * peso
    elif execucao < 0.8:
        bruto = 0
    elif execucao >= 0.8:
        bruto = execucao * peso
    else:
        return None  # NaN — espelha o BLANK() final do SWITCH

    return bruto / 100


def peso_percentual(peso):
    """R3 — coluna calculada `Peso%` = PESO / 100."""
    if peso is None:
        return None
    return peso / 100


def status_desempenho(execucao, resultado) -> str:
    """R6 — ícone/face do indicador. Origem: coluna calculada `link`.

    DAX original (SWITCH):
      ISBLANK || ISERROR        -> Img_BlankOuErro
      execucao = 0              -> Img_ExecucaoZero
      execucao >= 1.000         -> Img_AcimaDe100   (excelente)
      execucao >= 0.8           -> Img_AcimaDe80    (bom)
      execucao >= 0 || res <= 0 -> Img_NaoPositivo  (ruim)
    """
    if execucao is None:
        return 'nulo'
    if execucao == 0:
        return 'zero'
    if execucao >= 1:
        return 'excelente'
    if execucao >= 0.8:
        return 'bom'
    if execucao >= 0 or (resultado is not None and resultado <= 0):
        return 'ruim'
    return 'nulo'


def real_zerado(real_texto_bruto) -> bool:
    """Auxiliar de R7. Origem: variável vRealZerado da medida [HTML]
    (vl_resultado_txt == "0" ou "0,00")."""
    if real_texto_bruto is None:
        return False
    return real_texto_bruto.strip() in ('0', '0,00')


def texto_real_exibicao(codigo, nome_indicador, real_txt, real_txt_bruto,
                        sem_mensuracao_manual=False) -> str:
    """R7 — texto exibido na coluna "Real", com as exceções de mensuração.

    Origem: bloco da coluna 'real' dentro da medida [HTML]:
      IF(ISBLANK(Real), "-",
        IF(semMensuracao, "Sem Medição",
          IF(Codigo = 897 && realZerado, "Sem Mensuração", Real)))

    Diferente do DAX, nenhuma das exceções vale sem `real_zerado`: a falta de
    mensuração é do mês, e não do indicador. Um mês posterior que já tenha
    realizado mostra o valor, sem herdar o rótulo dos meses anteriores.
    """
    if real_txt is None or real_txt.strip() == '':
        return '-'

    if not real_zerado(real_txt_bruto):
        return real_txt

    if nome_indicador.strip().lower() in INDICADORES_SEM_MEDICAO:
        return 'Sem Medição'

    if codigo == CODIGO_SEM_MENSURACAO_SE_ZERO or sem_mensuracao_manual:
        return 'Sem Mensuração'

    return real_txt
