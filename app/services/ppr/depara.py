"""De-para: perfil + negócio desta plataforma -> cesta do PPR.

Na gestão a cesta é um filtro livre; aqui ela sai da unidade logada. Cada
perfil (User.username) com cada negócio (Unit.name) a que tem acesso aponta
para a cesta do PPR daquela unidade física.

Nomes conferidos em 2026-12-07 contra `aplicacaopprprod.dbo.mapa_indicadores`
e contra as tabelas `users`/`units` de produção. Para conferir de novo depois
de criar um perfil ou renomear uma cesta: `flask ppr depara`.
"""

DEPARA_CESTAS = {
    ('senai.poco', 'SENAI Educação Profissional e STI'): 'Unidade Senai Poço',
    ('sesi.saude.cambona', 'SESI Saúde'): 'Unidade Sesi Cambona',
    ('sesi.centro', 'SESI Educação Básica'): 'Escola Sesi Centro',
    ('sesi.senai.arapiraca', 'SESI Saúde'): 'Unidade Sesi Agreste Sertão',
    ('sesi.senai.arapiraca', 'SENAI Educação Profissional e STI'): 'Unidade Senai Agreste Sertão',
    ('sesi.senai.benedito', 'SESI Educação Básica'): 'Escola Sesi Benedito Bentes',
    ('sesi.senai.benedito', 'SENAI Educação Profissional e STI'): 'Unidade Senai Benedito Bentes',
    ('sesi.saude.tabuleiro', 'SESI Saúde'): 'Unidade Sesi Tabuleiro',
}

_INDICE = {
    (perfil.casefold(), negocio.strip().casefold()): cesta
    for (perfil, negocio), cesta in DEPARA_CESTAS.items()
}


def cesta_da_unidade(username: str, unit_name: str):
    """Cesta do PPR do perfil no negócio, ou None quando não há de-para."""
    return _INDICE.get(((username or '').strip().casefold(), (unit_name or '').strip().casefold()))
