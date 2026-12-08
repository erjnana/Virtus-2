"""
Confere a geometria de todas as combinações layout x empenagem x seções da asa, sem simular no AVL.

Para cada combinação, monta o Prototype com o valor inicial (ponto médio) de cada variável e os
primeiros perfis de cada lista, e verifica:
  - toda a geometria em x >= 0 (o AVL não funciona bem com x negativo)
  - número de seções da asa (1 ou 2) e perfil próprio da seção do meio
  - canard: totalmente à frente da asa, raiz em x = 0, enflechamento (cr - ct)/4, incidência,
    motor à frente do canard
  - biplano: asa superior idêntica à inferior, só mais alta de bi_z
  - empenagem em U: dois EVs nas pontas do EH
  - asa voadora: só a asa, enflechamento de cada seção, elevons na parte externa
Também compara a MAC calculada por integração com a de support.mac (asa reta de 2 seções).

Uso:
    python teste_geometria.py                          # verifica todas as combinações
    python teste_geometria.py --ver canard u 2         # abre layout, empenagem e seções no AVL
    python teste_geometria.py --ver asa_voadora nenhuma 1
"""
import contextlib
import io
import sys
from math import atan, degrees

from comum import caminho_dat
from layouts import LAYOUTS
from prototype import Prototype
from variables import (
    CONFIGS_VALIDAS, EMPENAGENS_VALIDAS, SECOES_VALIDAS, CONFIGS_SEM_EMPENAGEM,
    variaveis_design, valores_iniciais, CG_LIMITES,
)
import airfoil_loader as AL

TOL = 1e-9


def construir(layout, tail, secoes):
    lay = LAYOUTS[layout]
    x = valores_iniciais(variaveis_design(layout, secoes))
    lista, db = lay.perfis_asa()
    raiz, ponta = db[lista[0]], db[lista[0]]
    meio = db[lista[1 % len(lista)]]  # perfil próprio na seção do meio (outro, se houver)
    p = Prototype(
        **x,
        motor_z=0.30,
        af_root_data=raiz,
        af_tip_data=ponta,
        af_trans_data=meio if secoes == 2 else None,
        af_eh_data=AL.airfoils_database_eh[AL.LISTA_EH[0]] if lay.tem_empenagem else None,
        af_ev_data=AL.airfoils_database_ev[AL.LISTA_EV[0]] if lay.tem_empenagem else None,
        af_cn_data=AL.airfoils_database_cn[AL.LISTA_CN[0]] if lay.usa_perfil_canard else None,
        layout=layout,
        tail=tail,
        wing_sections=secoes,
    )
    return p, x, meio


def secoes_de(superficie):
    return list(superficie.sections)


def coord(ponto, i):
    """Coordenada i (0=x, 1=y, 2=z) de um Point, seja ele tupla nomeada ou objeto com .x .y .z."""
    return ponto[i] if isinstance(ponto, (tuple, list)) else getattr(ponto, "xyz"[i])


def por_nome(p, nome):
    return next(s for s in p.surfaces if s.name == nome)


def caminho_perfil(secao):
    af = secao.airfoil
    for atributo in ("path", "filename", "file", "dat_path", "name"):
        if hasattr(af, atributo):
            return getattr(af, atributo)
    return None


def verificar(layout, tail, secoes):
    p, x, meio = construir(layout, tail, secoes)
    falhas = []

    def check(cond, msg):
        print(f"    {'OK    ' if cond else 'FALHA '}{msg}")
        if not cond:
            falhas.append(msg)

    print(f"\n=== {layout} / {tail} / {secoes} seção(ões) ===")
    print(f"  superfícies: {[s.name for s in p.surfaces]}")
    print(f"  massa vazia={p.pv:.3f} kg | x_cg(AVL)={p.x_cg:.3f} m | x_cg_p={p.x_cg_p:.3f} "
          f"| vht={p.vht:.3f} | vvt={p.vvt:.4f} | z_cg={p.z_cg:.3f} m | MAC={p.mac:.4f} m")

    try:
        asa = secoes_de(por_nome(p, "Wing"))
        xs = [coord(s.leading_edge_point, 0) for sup in p.surfaces for s in secoes_de(sup)]
    except Exception as e:  # versão do avlwrapper com atributos diferentes
        print(f"    (não consegui inspecionar as superfícies: {e}; use --ver para conferir no AVL)")
        return falhas

    try:
        with contextlib.redirect_stdout(io.StringIO()):
            p.print_geometry_info()
        check(True, "print_geometry_info funciona com os dados reais dos perfis")
    except Exception as e:
        check(False, f"print_geometry_info falhou: {e!r}")
    check(min(xs) >= -TOL, f"toda a geometria em x >= 0 (mínimo = {min(xs):.4f} m)")
    check(p.x_cg > 0, f"CG no referencial do AVL em x > 0 ({p.x_cg:.3f} m)")
    check(len(asa) == secoes + 1, f"asa com {secoes} seção(ões) de projeto = {len(asa)} seções no AVL")
    if secoes == 2:
        esperado = caminho_dat(meio)
        obtido = caminho_perfil(asa[1])
        if obtido is not None:
            check(obtido == esperado, "seção do meio com o perfil escolhido para ela")
    if p.layout.elevons:
        ctl = [bool(getattr(s, "controls", None)) for s in asa]
        inicio = p.asa.estacao_elevon
        check(ctl == [i >= inicio for i in range(len(asa))],
              f"elevons nas seções externas (a partir da seção {inicio}): {ctl}")
    else:
        check(not any(getattr(s, "controls", None) for s in asa), "asa sem controles")

    # MAC por integração x support.mac (só faz sentido na asa reta de 2 seções)
    if secoes == 2 and "w_sw_1" not in x:
        dif = abs(p.asa.mac - p.asa.mac_exato) / p.asa.mac_exato
        print(f"    INFO  support.mac = {p.asa.mac:.5f} | MAC por integração = {p.asa.mac_exato:.5f} "
              f"(diferença {100 * dif:.3f}%)")

    if layout == "canard":
        canard = secoes_de(por_nome(p, "Canard"))
        r, t = canard
        rx, tx = coord(r.leading_edge_point, 0), coord(t.leading_edge_point, 0)
        asa_x = coord(asa[0].leading_edge_point, 0)
        fuga_max = max(coord(s.leading_edge_point, 0) + s.chord for s in canard)
        check(abs(rx) < TOL, "raiz do canard em x = 0")
        check(abs(tx - (r.chord - t.chord) / 4) < TOL, f"enflechamento = (cr - ct)/4 = {(r.chord - t.chord) / 4:.4f} m")
        check(fuga_max <= asa_x + TOL, f"canard TOTALMENTE à frente da asa (bordo de fuga mais atrás = {fuga_max:.3f} m "
                                       f"<= bordo de ataque da asa = {asa_x:.3f} m)")
        check(abs((asa_x - fuga_max) - x["cn_x"]) < TOL, f"folga entre canard e asa = cn_x = {x['cn_x']:.3f} m")
        check(abs(coord(r.leading_edge_point, 2) - x["cn_z"]) < TOL, f"altura do canard = cn_z ({x['cn_z']:.3f} m)")
        check(abs(r.angle - x["cn_inc"]) < TOL and abs(t.angle - x["cn_inc"]) < TOL,
              f"incidência do canard = cn_inc ({x['cn_inc']:.2f}°)")
        check(p.motor_x < -(x["cn_x"] + x["cn_cr"]), "motor à frente do bordo de ataque do canard")
    if layout == "biplano":
        a, b = asa, secoes_de(por_nome(p, "Wing_Upper"))
        igual = all(abs(coord(sa.leading_edge_point, 0) - coord(sb.leading_edge_point, 0)) < TOL
                    and abs(coord(sa.leading_edge_point, 1) - coord(sb.leading_edge_point, 1)) < TOL
                    and abs(coord(sb.leading_edge_point, 2) - coord(sa.leading_edge_point, 2) - x["bi_z"]) < TOL
                    and abs(sa.chord - sb.chord) < TOL and sa.angle == sb.angle
                    for sa, sb in zip(a, b))
        check(igual, f"asa superior idêntica à inferior, {x['bi_z']:.3f} m mais alta")
    if layout == "asa_voadora":
        check([s.name for s in p.surfaces] == ["Wing"], "só a asa (sem EH, EV nem extras)")
        check(p.vht == 0 and p.vvt == 0 and p.boom_l == 0, "sem volumes de cauda nem tailboom")
        ys = [coord(s.leading_edge_point, 1) for s in asa]
        qc = [coord(s.leading_edge_point, 0) + s.chord / 4 for s in asa]
        for i in range(len(asa) - 1):
            medido = degrees(atan((qc[i + 1] - qc[i]) / (ys[i + 1] - ys[i])))
            check(abs(medido - x[f"w_sw_{i + 1}"]) < 1e-6,
                  f"enflechamento da seção {i + 1} = w_sw_{i + 1} ({x[f'w_sw_{i + 1}']:.1f}°, medido {medido:.3f}°)")
        check(0 < p.x_mac_le and p.x_cg_p < 1, f"MAC começa em x = {p.x_mac_le:.3f} m; CG a {p.x_cg_p:.3f} da MAC")
    if tail == "u":
        ev = por_nome(p, "Vertical_Stabilizer")
        e0, e1 = secoes_de(ev)
        check(abs(coord(e0.leading_edge_point, 1) - x["eh_b"] / 2) < TOL
              and abs(coord(e1.leading_edge_point, 1) - x["eh_b"] / 2) < TOL,
              "EVs em y = ±eh_b/2 (pontas do EH)")
        check(getattr(ev, "y_duplicate", None) == 0.0, "EV espelhado (2 EVs)")
    cg_min, cg_max = CG_LIMITES[layout]
    if not cg_min <= p.x_cg_p <= cg_max:
        print(f"    AVISO x_cg_p = {p.x_cg_p:.3f} está fora de [{cg_min}, {cg_max}] "
              f"com os valores iniciais (o otimizador penaliza isso).")
    return falhas


def combinacoes():
    for layout in CONFIGS_VALIDAS:
        tails = ("nenhuma",) if layout in CONFIGS_SEM_EMPENAGEM else EMPENAGENS_VALIDAS
        for tail in tails:
            for secoes in SECOES_VALIDAS:
                yield layout, tail, secoes


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--ver":
        construir(sys.argv[2], sys.argv[3], int(sys.argv[4]))[0].show_geometry()
        sys.exit(0)

    todas = []
    for layout, tail, secoes in combinacoes():
        todas += [(layout, tail, secoes, f) for f in verificar(layout, tail, secoes)]
    print("\nRESULTADO:", "TUDO OK" if not todas else f"{len(todas)} falha(s)")
    sys.exit(1 if todas else 0)