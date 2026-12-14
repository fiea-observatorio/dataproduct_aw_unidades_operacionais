"""PPR — Programa de Participação nos Resultados.

Porte da aba PPR da Plataforma de Gestão Estratégica (gestao-api, módulo
`ppr`), que por sua vez substituiu o painel Power BI
`DIGEST - AW018 - TELA 11 (PPR)`. As regras (R1–R9) e os textos são os
mesmos de lá, para que as duas plataformas mostrem os mesmos números:

- `rules.py`       colunas calculadas e medidas DAX (desempenho, resultado,
                   peso, ícone e texto da coluna Real)
- `formatting.py`  número <-> texto no padrão pt-BR
- `periodo.py`     meses, meta anual e seleção inicial do período
- `transform.py`   linha bruta da fato -> Registro
- `repository.py`  leitura do dw e do banco próprio do PPR, com cache
- `service.py`     filtros e tabela de uma cesta
- `fechamento.py`  novembro e dezembro ocultos até a liberação de cada mês
- `depara.py`      perfil + negócio desta plataforma -> cesta do PPR

Diferenças em relação à gestão:
- Não há mapa de acessos por e-mail nem área de administração: quem está
  logado numa unidade vê o PPR dela. Pesos, ordens, marcações de "Sem
  Mensuração" e a liberação de novembro e dezembro continuam sendo feitos na
  gestão e chegam aqui porque as duas plataformas leem as mesmas tabelas.
- Sem administradores, ninguém aqui vê novembro ou dezembro antes de a
  gestão liberar aquele mês.
- A cesta não é escolhida pelo usuário: sai do de-para da unidade logada.
- A aba Gatilhos e o relatório em PDF não foram trazidos.
"""
