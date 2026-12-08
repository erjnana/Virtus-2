"""
Planta da asa: uma ou duas seções (trapézios), com enflechamento opcional.

Cada tipo é uma função que recebe as variáveis de design (dict x) e devolve uma GeometriaAsa:
uma lista de "estações" (raiz, [transição], ponta) mais as grandezas de referência (área, MAC...).
Para criar um tipo novo, escreva a função e registre em TIPOS_ASA
(a chave é o valor de WING_SECTIONS no variables.py).

Referencial: bordo de ataque da raiz da asa em x = 0 (x positivo para trás);
y é medido a partir da raiz, em uma semi-asa; dz é a elevação devida ao diedro.
"""
from dataclasses import dataclass
from math import tan, radians

from support import mac as mac_legado


@dataclass(frozen=True)
class Estacao:
    y: float        # posição na semi-envergadura [m]
    corda: float    # corda [m]
    x_le: float     # x do bordo de ataque [m]
    dz: float       # elevação em relação à raiz (diedro) [m]
    perfil: str     # "raiz" | "transicao" | "ponta": qual perfil usar nessa estação


@dataclass(frozen=True)
class GeometriaAsa:
    estacoes: tuple
    s_ref: float          # área alar [m²]
    mac: float            # corda média aerodinâmica usada como referência [m]
    mac_exato: float      # MAC calculada por integração (para conferência com support.mac)
    x_mac_le: float       # x do bordo de ataque da MAC [m]
    ref_span: float       # envergadura de referência do AVL [m]
    w_baf: float          # posição da transição (envergadura total, em m); = envergadura com 1 seção
    w_ci: float           # corda da transição [m]; = corda da ponta com 1 seção
    w_ct: float           # corda da ponta [m]
    estacao_elevon: int   # índice da primeira estação que carrega o elevon (asa voadora)


@dataclass(frozen=True)
class TipoAsa:
    construir: object              # função (x) -> GeometriaAsa
    usa_perfil_transicao: bool     # se a seção do meio pode ter perfil próprio


def _integrais(estacoes):
    """
    Integrais, na semi-asa, de c, c² e x_le*c. Cada painel é linear em y,
    então as integrais são exatas. Devolve (área da semi-asa, ∫c², ∫x_le*c).
    """
    area = i_c2 = i_xc = 0.0
    for e1, e2 in zip(estacoes[:-1], estacoes[1:]):
        b = e2.y - e1.y
        c1, c2 = e1.corda, e2.corda
        x1, dx, dc = e1.x_le, e2.x_le - e1.x_le, c2 - c1
        area += b * (c1 + c2) / 2
        i_c2 += b * (c1 * c1 + c1 * c2 + c2 * c2) / 3
        i_xc += b * (x1 * c1 + (x1 * dc + dx * c1) / 2 + dx * dc / 3)
    return area, i_c2, i_xc


def _mac_exata(estacoes):
    area, i_c2, i_xc = _integrais(estacoes)
    return i_c2 / area, i_xc / area  # (MAC, x do bordo de ataque da MAC)


def asa_2_secoes(x):
    """
    Raiz -> transição -> ponta.
    O enflechamento (w_sw_1, w_sw_2, opcionais) é o da linha de 25% da corda de cada seção;
    com 0° (padrão), a linha de 25% fica reta, como sempre foi.
    """
    w_bt, w_cr, w_d = x['w_bt'], x['w_cr'], x['w_d']
    w_ci = x['w_ci'] * w_cr    # fração da corda da raiz
    w_ct = x['w_ct'] * w_ci    # fração da corda da transição
    w_baf = x['w_baf'] * w_bt  # fração da envergadura total
    sw1, sw2 = x.get('w_sw_1', 0.0), x.get('w_sw_2', 0.0)

    y1, y2 = w_baf / 2, w_bt / 2
    x1 = (w_cr - w_ci) / 4 + y1 * tan(radians(sw1))
    x2 = x1 + (w_ci - w_ct) / 4 + (y2 - y1) * tan(radians(sw2))
    estacoes = (
        Estacao(0.0, w_cr, 0.0, 0.0, "raiz"),
        Estacao(y1, w_ci, x1, y1 * tan(radians(w_d)), "transicao"),
        Estacao(y2, w_ct, x2, y2 * tan(radians(w_d)), "ponta"),
    )

    s_ref = (((w_cr + w_ci) * w_baf / 2) + ((w_ci + w_ct) / 2) * (w_bt - w_baf))
    mac_exato, x_mac_le = _mac_exata(estacoes)
    # Asa reta (linha de 25% reta): mantém a função original do projeto, para os resultados
    # não mudarem. Com enflechamento, o valor exato (a função antiga não considera a flecha).
    mac = mac_legado(0, w_bt, w_baf, w_cr, w_ct) if (sw1 == 0 and sw2 == 0) else mac_exato
    ref_span = w_baf + (mac / w_cr) * (w_bt - w_baf)
    return GeometriaAsa(estacoes, s_ref, mac, mac_exato, x_mac_le, ref_span,
                        w_baf, w_ci, w_ct, estacao_elevon=1)


def asa_1_secao(x):
    """Raiz -> ponta, em um único trapézio. w_ct é fração da corda da raiz."""
    w_bt, w_cr, w_d = x['w_bt'], x['w_cr'], x['w_d']
    w_ct = x['w_ct'] * w_cr
    sw1 = x.get('w_sw_1', 0.0)

    y2 = w_bt / 2
    x2 = (w_cr - w_ct) / 4 + y2 * tan(radians(sw1))
    estacoes = (
        Estacao(0.0, w_cr, 0.0, 0.0, "raiz"),
        Estacao(y2, w_ct, x2, y2 * tan(radians(w_d)), "ponta"),
    )

    s_ref = (w_cr + w_ct) * w_bt / 2
    mac, x_mac_le = _mac_exata(estacoes)
    # Sem transição: a "transição" coincide com a ponta e o elevon ocupa a envergadura inteira
    return GeometriaAsa(estacoes, s_ref, mac, mac, x_mac_le, w_bt,
                        w_baf=w_bt, w_ci=w_ct, w_ct=w_ct, estacao_elevon=0)


TIPOS_ASA = {
    1: TipoAsa(asa_1_secao, usa_perfil_transicao=False),
    2: TipoAsa(asa_2_secoes, usa_perfil_transicao=True),
}


def clmax_local(estacoes, clmax_por_perfil, y):
    """
    Clmax a |y| da raiz, interpolado linearmente entre os perfis das estações.
    clmax_por_perfil: {"raiz": ..., "transicao": ..., "ponta": ...}.
    """
    for e1, e2 in zip(estacoes[:-1], estacoes[1:]):
        if y <= e2.y:
            a, b = clmax_por_perfil[e1.perfil], clmax_por_perfil[e2.perfil]
            return a + (b - a) * ((y - e1.y) / (e2.y - e1.y))
    return clmax_por_perfil[estacoes[-1].perfil]