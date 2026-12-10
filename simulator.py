import avlwrapper as _avl
from avlwrapper import *
from prototype import *
from variables import a_trim_max, a_trim_min, x_cg_p_max, x_cg_p_min
from variables import (APRESENTACAO, VIDEOVOO, NR_DEFAULT, D_POUSO_MAX, BONUS_POUSO_FATOR,
                       GAMA_POUSO, H_OBST_POUSO, K_TRANSICAO_POUSO, MU_POUSO)
from performance import *
from stability import *
from performance import pouso_detalhado, bonus_pouso  # (já vêm do import * acima; explícito por clareza)
import numpy as np
import re
import sys
import traceback
from competition_score import compute_competition_score, MAX_WEIGHT


def _checar_avlwrapper():
    """
    O código foi escrito para o avlwrapper 0.1.x e funciona também com as versões novas
    (>= 0.3.4, que exigem AVL >= 3.40), por meio de criar_parametro() e executar_avl().
    Se o avlwrapper não tiver nenhuma das duas formas de rodar o AVL, para aqui com uma mensagem
    clara, em vez de deixar cada simulação falhar em silêncio (todos os indivíduos com score 0).
    """
    if hasattr(Session, "get_results") or hasattr(Session, "run_all_cases"):
        return
    try:
        from importlib.metadata import version
        instalada = version("avlwrapper")
    except Exception:
        instalada = "desconhecida"
    raise ImportError(
        f"avlwrapper {instalada} não tem Session.get_results() nem Session.run_all_cases().\n"
        f"Python em uso: {sys.executable}\n"
        f"Confira com: pip show avlwrapper (use 0.1.x com AVL 3.3x ou 0.5+/0.6 com AVL >= 3.40)."
    )


_checar_avlwrapper()


def criar_parametro(name, setting, value):
    """Parameter(setting=...) nas versões >= 0.2.0; Parameter(constraint=...) na 0.1.x."""
    try:
        return Parameter(name=name, setting=setting, value=value)
    except TypeError:
        return Parameter(name=name, constraint=setting, value=value)


# Parâmetros de Case cuja grafia pode variar entre as versões do avlwrapper (0.1.x: Mach, X_cg, Z_cg).
# As versões novas (>= 0.4.1) validam os nomes ao rodar a Session e rejeitam os desconhecidos com
# InputError ("'Mach' in case 'a' is not a case parameter..."). Só estes podem ser renomeados ou
# omitidos: o Mach (0 = incompressível, o padrão) e o CG, que já é o ponto de referência da geometria.
_PARAMETROS_RENOMEAVEIS = ("Mach", "X_cg", "Y_cg", "Z_cg")
_REJEICAO = re.compile(r"'([^']+)' in case '[^']*' is not a case parameter")
_TRADUCAO = {}   # parâmetro (grafia 0.1.x) -> grafia aceita; None = omitido
_TENTADAS = {}   # parâmetro -> grafias já tentadas


def _proxima_grafia(chave):
    """Próxima grafia a tentar para um parâmetro rejeitado; None quando acabarem (omitir)."""
    tentadas = _TENTADAS.setdefault(chave, {chave})
    for candidata in (chave.lower(), chave.lower().replace("_", ""), chave.upper()):
        if candidata not in tentadas:
            tentadas.add(candidata)
            return candidata
    return None


def executar_avl(session, nomes):
    """
    Roda o AVL e devolve os resultados no formato da 0.1.x: {nome do caso: {"Totals": ...,
    "StripForces": ..., "StabilityDerivatives": ...}}, que é o que o resto do simulator espera.
    - 0.1.x: Session.get_results() já devolve nesse formato.
    - >= 0.3.4: Session.run_all_cases() indexa os casos por número (a partir de 1), na ordem em
      que foram passados; `nomes` é essa lista de nomes de caso.
    """
    if hasattr(session, "get_results"):
        return session.get_results()
    resultados = session.run_all_cases()
    return {nome: resultados[i] for i, nome in enumerate(nomes, start=1)}


USAR_OPCOES_AVL = True   # o diagnostico_avl.py liga/desliga isto para comparar


def _opcoes_avl():
    """
    Options do avlwrapper >= 0.5 pedindo só as saídas que o MDO lê: totais, derivadas de estabilidade
    e forças por faixa (StripForces). Sem isso, o wrapper pede todas as saídas (inclusive variantes
    em eixos do corpo), e uma saída que o AVL instalado não gera derruba a simulação inteira
    ("AVL did not produce the expected output"). Pedir menos também deixa cada simulação mais rápida.
    Devolve None nas versões antigas ou se não achar as três saídas pelo nome.
    """
    if not USAR_OPCOES_AVL or not (hasattr(_avl, "Options") and hasattr(_avl, "Output")):
        return None
    try:
        saidas = set()
        for membro in _avl.Output:
            n = membro.name.upper()
            if any(ruim in n for ruim in ("BODY", "SHEAR", "PRESSURE")):
                continue
            if n.startswith("TOTAL") or ("STABILITY" in n and "DERIV" in n) or ("STRIP" in n and "FORCE" in n):
                saidas.add(membro)
        categorias = [any(m.name.upper().startswith("TOTAL") for m in saidas),
                      any("STABILITY" in m.name.upper() for m in saidas),
                      any("STRIP" in m.name.upper() for m in saidas)]
        if not all(categorias):
            return None
        return _avl.Options(outputs=saidas)
    except Exception:
        return None


def montar_sessao(geometria, nome, **parametros):
    """Session com UM caso, usando a grafia de parâmetros já descoberta (_TRADUCAO) e as saídas do MDO."""
    kwargs = {}
    for chave, valor in parametros.items():
        usada = _TRADUCAO.get(chave, chave)
        if usada is not None:
            kwargs[usada] = valor
    opcoes = _opcoes_avl()
    extra = {"options": opcoes} if opcoes is not None else {}
    return Session(geometry=geometria, cases=[Case(name=nome, **kwargs)], **extra)


def rodar_caso(geometria, nome, **parametros):
    """
    Roda UM caso no AVL e devolve {nome: resultados}.
    Se a versão do avlwrapper rejeitar a grafia de Mach/X_cg/Z_cg, tenta outras (mach, x_cg...) e, se
    nenhuma servir, omite o parâmetro. A grafia que funcionou fica guardada para as próximas chamadas.
    A validação do Case acontece antes de o AVL rodar, então cada tentativa extra é barata.
    """
    for _ in range(3 * len(parametros) + 3):
        try:
            return executar_avl(montar_sessao(geometria, nome, **parametros), [nome])
        except Exception as e:
            achado = _REJEICAO.search(str(e))
            rejeitado = achado.group(1) if achado else None
            original = next((k for k in parametros if _TRADUCAO.get(k, k) == rejeitado), None)
            if original is None or original not in _PARAMETROS_RENOMEAVEIS:
                raise
            _TRADUCAO[original] = _proxima_grafia(original)
            if _TRADUCAO[original] is None:
                print(f"⚠️ O avlwrapper instalado não aceita '{original}' no Case: parâmetro omitido "
                      f"(valor padrão; o CG já é o ponto de referência da geometria).")
    raise RuntimeError(f"Não consegui montar o Case '{nome}' para esta versão do avlwrapper.")


_AVISADAS = set()
_ERROS_DETALHADOS = set()


def relatar_erro(etapa, e):
    """
    Mostra o erro real de uma etapa da simulação. O scorer não pode abortar (uma aeronave que
    falha só recebe score 0), mas também não deve esconder a causa: imprime o tipo e a mensagem
    do erro sempre, e o traceback completo na primeira vez de cada etapa.
    """
    print(f"    ⚠️ Erro em {etapa}: {type(e).__name__}: {e}")
    if etapa not in _ERROS_DETALHADOS:
        _ERROS_DETALHADOS.add(etapa)
        print(traceback.format_exc())


def warn_missing_surfaces(strips, nomes):
    """Avisa (uma vez) se o AVL não devolveu alguma superfície que seria checada no estol."""
    for nome in nomes:
        if nome not in strips and nome not in _AVISADAS:
            _AVISADAS.add(nome)
            print(f"⚠️ Superfície '{nome}' não veio nos StripForces do AVL "
                  f"(vieram: {list(strips)}). A checagem de estol dela foi ignorada.")


class Simulator():
    """
    Classe responsável por criar os casos e realizar simulações no AVL.
    Cada indivíduo corresponde a uma aeronave completa, incluindo:
    - Simulação com e sem efeito solo
    - Coleta de coeficientes aerodinâmicos (CL, CD, CM)
    - Estimativa de ângulo de estol, trimagem e margem estática
    - Cálculo de MTOW, carga paga e pontuação de voo da competição
    """

    def __init__(self, prototype, p=905.5, t=25, v=10, mach=0.0):
        self.prototype = prototype
        self.p = p
        self.t = t
        self.v = v
        self.mach = mach
        self.rho = rho(p=p, t=t)
        self.deflex = {}
        self.cl = {}
        self.cd = {}
        self.cm = {}
        self.cma = {}
        self.cnb = {}
        self.cl_ge = {}
        self.cd_ge = {}
        self.a_trim = -20
        self.me = -0.2
        self.score = 0
        self.cp = 0
        self.stall_constraint = None
        self.competition_score = 0
        # Pouso (bonificação na pontuação final; não entra no PVOO nem é restrição)
        self.d_pouso = 999.0   # distância de pouso [m]; 999 = não calculada (falha na simulação)
        self.ee = 0.0          # eficiência estrutural = carga paga / peso vazio
        self.bonus_pouso = 0.0
        self.pontuacao_final = 0.0

    ###########################################################################
    # MÉTODOS DE CHECAGEM DE ESTOL
    ###########################################################################

    def check_stall(self, results):
        """
        Verifica estol local (Cl de um painel >= Clmax do perfil) em cada superfície listada em
        prototype.checagens_estol (asa, EH e, conforme o layout, canard ou asa superior).
        Retorna (estolou, superfície, % da semi-envergadura onde ocorreu).
        """
        strips = results['a']['StripForces']
        checagens = self.prototype.checagens_estol
        warn_missing_surfaces(strips, [c.superficie for c in checagens])

        for chk in checagens:
            if chk.superficie not in strips:
                continue
            cl_list = strips[chk.superficie]['cl']
            yle_list = strips[chk.superficie]['Yle']

            if chk.modo == "asa":
                # Semi-asa, andando em y da raiz para a ponta; compara o Cl com sinal
                for panel_n in range(int(len(yle_list) / 2) - 1, -1, -1):
                    y_abs = abs(yle_list[panel_n])
                    if cl_list[panel_n] >= chk.clmax_local(y_abs):
                        return True, chk.superficie, (y_abs / (chk.span / 2)) * 100
            else:
                # Todos os painéis, da ponta para a raiz, comparando em módulo
                panels = sorted(zip(cl_list, yle_list),
                                key=lambda panel: abs(panel[1]),
                                reverse=True)
                for cl_local, y_pos in panels:
                    if abs(cl_local) >= chk.clmax_local(abs(y_pos)):
                        return True, chk.superficie, (abs(y_pos) / (chk.span / 2)) * 100

        return False, None, 0.0

    ###########################################################################
    # MÉTODOS DE SIMULAÇÃO
    ###########################################################################
    def run_a(self, a=0):
        a_results = rodar_caso(
            self.prototype.geometry,
            'a',
            alpha=float(a),
            density=self.rho,
            Mach=self.mach,
            velocity=self.v,
            X_cg=self.prototype.x_cg,
            Z_cg=self.prototype.z_cg,
            elevator=criar_parametro('elevator', 'Cm', 0.0)
        )
        self.last_results = a_results

        try:
            stall, surf_stall, perc_stall = self.check_stall(a_results)
            if not stall:
                self.deflex[a] = a_results['a']['Totals']['elevator']
                self.cl[a] = a_results['a']['Totals']['CLtot']
                print(f"    ✈️ CL Voo Livre (alpha={a}): {self.cl[a]:.4f}")
                self.cd[a] = a_results['a']['Totals']['CDtot']
                self.cm[a] = a_results['a']['Totals']['Cmtot']
                self.cma[a] = a_results['a']['StabilityDerivatives']['Cma']
                self.cnb[a] = a_results['a']['StabilityDerivatives']['Cnb']
            else:
                raise RuntimeError(f"\nEstol detectado em alfa={a}")
            return a_results
        except Exception as e:
            stall, surf_stall, perc_stall = self.check_stall(a_results)
            print(f'    ⚠️Estol em {surf_stall} na posição {perc_stall:.2f}% da envergadura')
            raise e

    def run_ge(self):
        print('⌛Calculando coeficientes em efeito solo')
        ge_geometry = self.prototype.get_geometry(ground_effect=True)
        a_results = rodar_caso(
            ge_geometry,
            'a',
            alpha=0.0,
            density=self.rho,
            Mach=self.mach,
            velocity=self.v,
            X_cg=self.prototype.x_cg,
            Z_cg=self.prototype.z_cg
        )
        
        self.cl_ge[0] = a_results['a']['Totals']['CLtot']
        print(f"    🛫 CL Efeito Solo: {self.cl_ge[0]:.4f}")
        self.cd_ge[0] = a_results['a']['Totals']['CDtot']
        return a_results

    def run_stall(self):
        for a in np.arange(5, 12, 2):
            try:
                self.run_a(a)
            except Exception as e:
                if (a - 2) not in self.cl:
                    raise RuntimeError(f"nenhum caso válido em alfa={a - 2}° para definir o CLmax "
                                       f"(falha em alfa={a}°)") from e
                self.a_stall = a - 2
                self.clmax = self.cl[a - 2]
                print(f'    ⚠️ Ângulo de estol entre {a-2} e {a} graus')
                return False
        for a in np.arange(12, 31, 1):
            try:
                self.run_a(a)
            except Exception as e:
                if (a - 1) not in self.cl:
                    raise RuntimeError(f"nenhum caso válido em alfa={a - 1}° para definir o CLmax "
                                       f"(falha em alfa={a}°)") from e
                self.a_stall = a - 1
                self.clmax = self.cl[a - 1]
                print(f'    ⚠️ Ângulo de estol entre {a-1} e {a} graus')
                break
        #self.prototype.ALPHA_STALL_MIN_DEGREE = self.a_stall
        #self.stall_constraint = self.prototype.ALPHA_STALL_MIN_DEGREE

    def run_trim(self):
        trim_results = rodar_caso(
            self.prototype.geometry,
            'trimmed',
            alpha=criar_parametro('alpha', 'Cm', 0.0),
            X_cg=self.prototype.x_cg,
            Z_cg=self.prototype.z_cg
        )
        self.last_results = trim_results

        self.a_trim = trim_results['trimmed']['Totals']['Alpha']
        self.xnp = trim_results['trimmed']['StabilityDerivatives']['Xnp']
        self.me = me(self.xnp, self.prototype.x_cg, self.prototype.mac)

    def get_max_cl_surface(self, surface_name):
        """
        Extrai o Cl máximo de uma superfície específica.
        """
        if not hasattr(self, 'last_results'):
            return 0.0
            
        # Tenta encontrar os dados de força no caso 'trimmed' ou no caso 'a'
        case_name = 'trimmed' if 'trimmed' in self.last_results else 'a'
        
        try:
            forces = self.last_results[case_name]['StripForces']
            if surface_name in forces:
                cls = forces[surface_name]['cl']
                return max(cls) if len(cls) > 0 else 0.0
        except KeyError:
            pass
            
        return 0.0
    
    def print_coeffs(self):
        p = self.prototype
        tem_cauda = p.layout.tem_empenagem
        print('--------------OUTPUTS-----------------\n')
        print(f'Configuração= {p.layout.nome} | empenagem= {p.tail_name} | seções da asa= {p.sections}')
        print('--------------Aerodinâmica-----------------')
        print('CL em corrida=', self.cl_ge.get(0, 'N/A'))
        print('CD em corrida=', self.cd_ge.get(0, 'N/A'))

        if p.sections == 2:
            print('Transição=', round(p.w_baf / p.w_bt, 3) * 100, '% da envergadura')
        if tem_cauda:
            print('Altura do EH com relação à asa=', round(p.eh_z_const, 3), 'm')
        print('Área alar=', round(p.s_ref, 3), 'm^2')
        print('AR=', round(p.ar, 2))
        if tem_cauda:
            print('AR do EH=', round(p.eh_ar, 2))
        print('M.A.C.=', round(p.mac, 3), 'm')

        print('\n--------------Controle e Estabilidade-----------------')
        if tem_cauda:
            print('VHT=', round(p.vht, 4))
            print('VVT=', round(p.vvt, 4))
        print('X_CG=', round(p.x_cg_p, 3), '% da corda de referência (raiz da asa; MAC na asa voadora)')
        print('Z_CG=', round(p.z_cg, 3), 'm do chão')
        print('CG=', round(p.low_cg, 3), 'm abaixo da asa')
        print('Ângulo de trimagem=', round(self.a_trim, 2), 'graus')
        print('Margem Estática=', round(self.me, 3))
        print('Cnb=', round(self.cnb.get(0, 0.0), 4))
        print('Deflexão do profundor/elevon em alfa 0=', round(self.deflex.get(0, 0.0), 2), 'graus')

        print('\n--------------Pontuação-----------------')
        print('Distância de pouso=', round(self.d_pouso, 1), 'm (limite para a bonificação:', D_POUSO_MAX, 'm)')
        print('EE=', round(self.ee, 3), '| Bonificação de pouso=', round(self.bonus_pouso, 3))
        print('PVOO=', round(self.competition_score, 3), '| Pontuação final=', round(self.pontuacao_final, 3))

    ###########################################################################
    # MÉTODO PRINCIPAL DE PONTUAÇÃO
    ###########################################################################
    def scorer(self):
        try:
            self.run_a(0)
            print('✅CASO ALFA 0 CONCLUIDO')
        except Exception as e:
            print('❌FALHA NA SIMULAÇÃO DE ALFA 0')
            relatar_erro('alfa 0', e)
            self.score = 0

        try:
            self.run_ge()
            print('✅CASO EFEITO SOLO CONCLUIDO')
        except Exception as e:
            print('❌FALHA NA SIMULAÇÃO EM EFEITO SOLO')
            relatar_erro('efeito solo', e)
            self.score = 0

        try:
            self.run_stall()
            print('✅CASO ESTOL CONCLUIDO')
        except Exception as e:
            print('❌FALHA NA SIMULAÇÃO ATÉ O ESTOL')
            relatar_erro('estol', e)
            self.score = 0

        try:
            self.run_trim()
            print('✅CASO TRIMADO CONCLUIDO')
        except Exception as e:
            print('❌FALHA NA SIMULAÇÃO DE TRIMAGEM')
            relatar_erro('trimagem', e)
            self.score = 0
            self.a_trim = 0

        # MTOW e carga paga
        try:
            self.mtow = mtow(
                self.p, self.t, self.v, self.prototype.pv, self.prototype.s_ref,
                self.cl_ge[0], self.clmax, self.cd_ge[0], self.cd[0],
                self.prototype.pot, g=9.81, mu=0.03, n=1.2, gamma=0
            )
            self.prototype.m = self.mtow
            self.cp = self.mtow - self.prototype.pv
            self.score = self.cp
        except Exception as e:
            print('❌FALHA NA SIMULAÇÃO DE MTOW')
            print(f"    ⚠️Erro: {e}")
            self.score = 0
            self.cp = 0

        # PONTUAÇÃO DA COMPETIÇÃO
        try:
            comp_score_dict = compute_competition_score(self.prototype.pv, self.cp, self.prototype.w_bt)
            self.competition_score = comp_score_dict["PVOO"]
            print(f"\n🏆 Pontuação de voo final (PVOO): {self.competition_score:.3f}\n")
        except Exception as e:
            print("\n⚠️ Erro ao calcular a pontuação da competição:\n", e)
            self.competition_score = 0

        # POUSO: bonificação de 2 x EE se parar antes de D_POUSO_MAX (vai para a pontuação final)
        try:
            pv = self.prototype.pv
            carga_paga = max(0.0, min(self.cp, MAX_WEIGHT - pv))  # mesmo limite de 20 kg do PVOO
            pouso = pouso_detalhado(
                self.p, self.t, m=pv + carga_paga, s=self.prototype.s_ref,
                clc=self.cl_ge[0], clmax=self.clmax, cdc=self.cd_ge[0], mu=MU_POUSO,
                gama=GAMA_POUSO, h_obst=H_OBST_POUSO, k_tr=K_TRANSICAO_POUSO)
            self.d_pouso = pouso["total"]
            self.ee = carga_paga / pv
            self.bonus_pouso = bonus_pouso(self.ee, self.d_pouso, D_POUSO_MAX, BONUS_POUSO_FATOR)
            print(f"🛬 Pouso: estol {pouso['v_estol']:.2f} m/s | transição {pouso['d_tr']:.1f} m + "
                  f"descida {pouso['d_desc']:.1f} m + rolagem {pouso['d_rol']:.1f} m = "
                  f"{self.d_pouso:.1f} m | bonificação = {self.bonus_pouso:.2f}")
        except Exception as e:
            print('❌FALHA NO CÁLCULO DO POUSO')
            relatar_erro('pouso', e)
            self.d_pouso, self.ee, self.bonus_pouso = 999.0, 0.0, 0.0
        self.pontuacao_final = (self.competition_score + APRESENTACAO + VIDEOVOO + NR_DEFAULT
                                + self.bonus_pouso)

        # Penalidades
        a_trim_pen = 0
        x_cg_p_pen = 0
        if self.a_trim > a_trim_max:
            a_trim_pen = 2 + 10 * (self.a_trim - a_trim_max)
        if self.a_trim < a_trim_min:
            a_trim_pen = 2 + 10 * (a_trim_min - self.a_trim)
        if self.prototype.x_cg_p > x_cg_p_max:
            x_cg_p_pen = 2 + 10 * (self.prototype.x_cg_p - x_cg_p_max)
        if self.prototype.x_cg_p < x_cg_p_min:
            x_cg_p_pen = 2 + 10 * (x_cg_p_min - self.prototype.x_cg_p)

        pen = a_trim_pen + x_cg_p_pen
        self.score -= pen

        self.print_coeffs()

        return self.score, self.competition_score