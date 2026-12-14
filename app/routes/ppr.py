"""PPR — Programa de Participação nos Resultados da unidade logada.

Mesmo cálculo da aba PPR da Plataforma de Gestão, sem o mapa de acessos de lá:
quem está logado numa unidade vê o PPR dela. A cesta não é escolhida pelo
usuário — sai do de-para perfil + negócio -> cesta (app/services/ppr/depara.py).

Novembro e dezembro seguem a liberação feita na gestão, mês a mês: até lá,
não aparecem aqui (app/services/ppr/fechamento.py).
"""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from app.middleware.auth import get_current_user
from app.models import Unit
from app.services.ppr import fechamento, service
from app.services.ppr.depara import cesta_da_unidade

bp = Blueprint('ppr', __name__)


def _resolver_unidade():
    """(contexto, None) ou (None, resposta de erro).

    O contexto traz a unidade e a cesta do PPR dela, já conferida contra os
    dados do PPR.
    """
    unit_id = request.args.get('unit_id', type=int)
    if not unit_id:
        return None, (jsonify({'error': 'unit_id é obrigatório'}), 400)

    user = get_current_user()
    if not user:
        return None, (jsonify({'error': 'Usuário não encontrado'}), 404)

    unit = Unit.query.get(unit_id)
    if not unit:
        return None, (jsonify({'error': 'Unidade não encontrada'}), 404)

    if user not in unit.users:
        return None, (jsonify({'error': 'Acesso negado a esta unidade'}), 403)

    cesta = cesta_da_unidade(user.username, unit.name)
    if not cesta:
        return None, (jsonify({'error': 'O PPR não está disponível para esta unidade.'}), 404)

    disponiveis = service.cestas_disponiveis()
    if not disponiveis:
        return None, (jsonify({'error': 'Os dados do PPR estão indisponíveis no momento.'}), 503)
    if cesta not in disponiveis:
        return None, (jsonify({'error': f'A cesta "{cesta}" não foi encontrada no PPR.'}), 404)

    return {
        'unit_id': unit.id,
        'unit_name': unit.name,
        'cesta': cesta,
        # Acento de cor da tela: SENAI laranja, SESI verde.
        'entidade': 'SENAI' if unit.name.upper().startswith('SENAI') else 'SESI',
    }, None


@bp.route('/filtros', methods=['GET'])
@jwt_required()
def get_filtros():
    """
    Cesta da unidade, anos e meses do PPR e o período inicial sugerido
    ---
    tags:
      - PPR
    security:
      - Bearer: []
    parameters:
      - in: query
        name: unit_id
        type: integer
        required: true
        description: ID do negócio logado (junto com o perfil, define a cesta)
    responses:
      200:
        description: >
          Cesta, entidade, opções de ano e mês, o período inicial e os
          meses ({ano, mes}) ocultos ao usuário (meses_ocultos) por ainda
          aguardarem liberação na gestão (meses_pendentes)
      400:
        description: unit_id ausente
      403:
        description: Usuário não tem acesso à unidade
      404:
        description: Unidade sem de-para para o PPR, ou cesta ausente no PPR
      503:
        description: Banco do PPR inacessível
    """
    contexto, erro = _resolver_unidade()
    if erro:
        return erro
    return jsonify({**contexto, **service.filtros(fechamento.visao_usuario())}), 200


@bp.route('', methods=['GET'])
@jwt_required()
def get_ppr():
    """
    Tabela de indicadores e total da cesta da unidade, já calculados
    ---
    tags:
      - PPR
    security:
      - Bearer: []
    parameters:
      - in: query
        name: unit_id
        type: integer
        required: true
      - in: query
        name: ano
        type: integer
        required: false
        description: Sem ano e mês, usa o período inicial sugerido
      - in: query
        name: mes
        type: integer
        required: false
    responses:
      200:
        description: Linhas da tabela, total e título do card
      400:
        description: unit_id ausente
      403:
        description: >
          Usuário não tem acesso à unidade, ou o mês pedido é um novembro
          ou dezembro ainda não liberado
      404:
        description: Unidade sem de-para para o PPR, ou cesta ausente no PPR
      503:
        description: Banco do PPR inacessível
    """
    contexto, erro = _resolver_unidade()
    if erro:
        return erro

    visao = fechamento.visao_usuario()
    ano = request.args.get('ano', type=int)
    mes = request.args.get('mes', type=int)
    # Sem período a consulta somaria todos os meses — cai no inicial.
    if ano is None or mes is None:
        padrao = service.filtros(visao)
        ano = padrao['default_ano'] if ano is None else ano
        mes = padrao['default_mes'] if mes is None else mes

    try:
        return jsonify(service.consultar(contexto['cesta'], ano, mes, visao)), 200
    except fechamento.FechamentoRestrito as restrito:
        return jsonify({'error': str(restrito)}), 403
