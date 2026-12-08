"""
Tipos de empenagem: convencional, em U e nenhuma (asa voadora).

O EH é igual em todos os tipos com empenagem. O que muda é a geometria do(s) estabilizador(es)
vertical(is) (EV): cada tipo é uma função (ev_convencional, ev_u) que devolve uma GeometriaEV.
Quem monta a aeronave (Prototype) só conversa com a interface abaixo, sem saber qual é o tipo:
    boom_l, partes_massa, volumes, superficies, checagens_estol, descrever_perfis
Para criar um tipo novo, escreva a função do EV e registre em TIPOS_EMPENAGEM
(o nome do registro é o valor de TAIL_TYPE no variables.py).

Referencial: o mesmo do Prototype (bordo de ataque da raiz da asa em x = 0).
"""
from dataclasses import dataclass

from avlwrapper import Section, Point, Surface, Spacing, FileAirfoil, Control

from comum import (EH_SURFACE, EV_SURFACE, ChecagemEstol, nome_perfil, caminho_dat,
                   sht, svt, ar, lht, vht, lvt, vvt, l_boom)
from mass import parte_estabilizador


# ------------------------------------------------------------------
# GEOMETRIA DO(S) EV
# ------------------------------------------------------------------
@dataclass(frozen=True)
class GeometriaEV:
    n: int      # quantidade de EVs (1 = convencional, 2 = empenagem em U)
    cr: float   # corda da raiz de cada EV [m]
    ct: float   # corda da ponta de cada EV [m]
    b: float    # altura (envergadura) de cada EV [m]
    x: float    # x do bordo de ataque da raiz de cada EV [m]
    y: float    # posição lateral de cada EV (0 = linha de centro; com n=2, EVs em +y e -y) [m]
    z: float    # z do bordo de ataque da raiz de cada EV [m]


def ev_convencional(eh_x, eh_z, eh_cr, eh_ct, eh_b, ev_b, ev_ct):
    """
    EV único, na linha de centro, apoiado na raiz do EH.
    O EV tem a mesma corda, x e z da raiz do EH.
    ev_ct chega como fração da corda da raiz do EV.
    """
    cr = eh_cr
    return GeometriaEV(n=1, cr=cr, ct=ev_ct * cr, b=ev_b, x=eh_x, y=0.0, z=eh_z)


def ev_u(eh_x, eh_z, eh_cr, eh_ct, eh_b, ev_b, ev_ct):
    """
    Empenagem em U: dois EVs, um em cada ponta do EH, subindo a partir dele.
    A raiz de cada EV tem a corda da ponta do EH e encosta no bordo de ataque dessa ponta.
    ev_ct chega como fração da corda da raiz do EV.
    """
    cr = eh_ct
    x_ponta_eh = eh_x + (eh_cr - eh_ct) / 4  # mesmo enflechamento usado na ponta do EH
    return GeometriaEV(n=2, cr=cr, ct=ev_ct * cr, b=ev_b, x=x_ponta_eh, y=eh_b / 2, z=eh_z)


# ------------------------------------------------------------------
# EMPENAGEM COM EH + EV(s)
# ------------------------------------------------------------------
class EmpenagemComEH:
    tem_empenagem = True

    def __init__(self, x, af_eh_data, af_ev_data, ev_builder):
        self.eh_b = x['eh_b']
        self.eh_cr = x['eh_cr']
        self.eh_ct = x['eh_ct'] * self.eh_cr   # chega como fração da corda da raiz do EH
        self.eh_inc = x['eh_inc']
        self.eh_x = x['eh_x']
        self.eh_z = x['eh_z']
        self.ev_b = x['ev_b']
        self.ev = ev_builder(self.eh_x, self.eh_z, self.eh_cr, self.eh_ct, self.eh_b,
                             self.ev_b, x['ev_ct'])

        self.eh_af = af_eh_data
        self.ev_af = af_ev_data
        self.eh_clmax = af_eh_data['cl_max'] if af_eh_data else 0.0
        self.ev_clmax = af_ev_data['cl_max'] if af_ev_data else 0.0

        self.sht = sht(self.eh_b, self.eh_cr, self.eh_ct)
        self.svt = self.ev.n * svt(self.ev.cr, self.ev.ct, self.ev_b)  # área TOTAL de EV
        self.eh_ar = ar(self.eh_b, self.sht)
        self.elevator = Control(name="elevator", gain=1.0, x_hinge=0.4, duplicate_sign=1.0)

    def boom_l(self, fus_l):
        return l_boom(fus_l, self.eh_x)

    def z_boom(self, p):
        """Altura de referência da ponta do tailboom (usada no CG do boom)."""
        return self.eh_z

    def partes_massa(self, p):
        return [parte_estabilizador("eh", self.sht, self.eh_x, self.eh_cr, self.eh_z),
                parte_estabilizador("ev", self.svt, self.ev.x, self.ev.cr, self.ev.z)]

    def volumes(self, p):
        """Braços e volumes de cauda (precisa de p.x_cg_w, p.mac, p.s_ref e p.w_bt já calculados)."""
        l_vt = lvt(self.ev.x, self.ev.cr, p.x_cg_w)
        l_ht = lht(self.eh_x, self.eh_cr, p.x_cg_w)
        return dict(
            lvt=l_vt,
            vvt=vvt(l_vt, self.svt, p.w_bt, p.s_ref),
            lht=l_ht,
            vht=vht(l_ht, self.sht, p.mac, p.s_ref),
            eh_z_const=self.eh_z - p.w_z,  # restrição geométrica: EH acima da asa
        )

    def superficies(self, p):
        # --- EH ---
        eh_raiz = Section(
            leading_edge_point=Point(p.x_avl(self.eh_x), 0, self.eh_z),
            chord=self.eh_cr,
            airfoil=FileAirfoil(caminho_dat(self.eh_af)),
            controls=[self.elevator],
            angle=self.eh_inc
        )
        eh_ponta = Section(
            leading_edge_point=Point(p.x_avl(self.eh_x + (self.eh_cr - self.eh_ct) / 4),
                                     self.eh_b / 2, self.eh_z),
            chord=self.eh_ct,
            airfoil=FileAirfoil(caminho_dat(self.eh_af)),
            controls=[self.elevator],
            angle=self.eh_inc
        )
        eh = Surface(
            name=EH_SURFACE,
            n_chordwise=8,
            chord_spacing=Spacing.cosine,
            n_spanwise=10,
            span_spacing=Spacing.equal,
            y_duplicate=0.0,
            sections=[eh_raiz, eh_ponta],
        )

        # --- EV (1 na linha de centro, ou 2 nas pontas do EH, conforme o tipo) ---
        # OBS: o perfil das seções do EV é o do EH (af_ev_data só informa clmax).
        # Para usar o perfil do EV (ev_af), troque eh_af por ev_af na linha abaixo.
        ev_dat = caminho_dat(self.eh_af)
        ev = self.ev
        ev_raiz = Section(
            leading_edge_point=Point(p.x_avl(ev.x), ev.y, ev.z),
            chord=ev.cr,
            airfoil=FileAirfoil(ev_dat)
        )
        ev_ponta = Section(
            leading_edge_point=Point(p.x_avl(ev.x + (ev.cr - ev.ct) / 4), ev.y, ev.z + self.ev_b),
            chord=ev.ct,
            airfoil=FileAirfoil(ev_dat)
        )
        ev_kwargs = dict(
            name=EV_SURFACE,
            n_chordwise=8,
            chord_spacing=Spacing.cosine,
            n_spanwise=8,
            span_spacing=Spacing.equal,
            sections=[ev_raiz, ev_ponta]
        )
        if ev.n == 2:
            ev_kwargs["y_duplicate"] = 0.0  # espelha o EV em y -> -y (empenagem em U)
        return [eh, Surface(**ev_kwargs)]

    def checagens_estol(self, p):
        if abs(self.eh_clmax) <= 0:
            return []
        # O EH trabalha em geral com Cl negativo: compara em módulo
        return [ChecagemEstol(EH_SURFACE, self.eh_b,
                              lambda y, c=abs(self.eh_clmax): c, "modulo")]

    def descrever_perfis(self):
        return [f"Perfil do EH: {nome_perfil(self.eh_af)} | Alpha CLmax: {self.eh_af['alpha_cl_max']}°",
                f"Perfil do EV: {nome_perfil(self.ev_af)} | Alpha CLmax: {self.ev_af['alpha_cl_max']}°"]


# ------------------------------------------------------------------
# SEM EMPENAGEM (asa voadora)
# ------------------------------------------------------------------
class SemEmpenagem:
    tem_empenagem = False
    sht = svt = eh_ar = 0.0
    eh_clmax = ev_clmax = 0.0
    eh_af = ev_af = None

    def boom_l(self, fus_l):
        return 0.0  # sem tailboom

    def z_boom(self, p):
        return p.w_z

    def partes_massa(self, p):
        return []

    def volumes(self, p):
        return dict(lvt=0.0, vvt=0.0, lht=0.0, vht=0.0, eh_z_const=0.0)

    def superficies(self, p):
        return []

    def checagens_estol(self, p):
        return []

    def descrever_perfis(self):
        return []


# ------------------------------------------------------------------
# REGISTRO
# ------------------------------------------------------------------
def _com_eh(ev_builder):
    return lambda x, af_eh, af_ev: EmpenagemComEH(x, af_eh, af_ev, ev_builder)


TIPOS_EMPENAGEM = {
    "convencional": _com_eh(ev_convencional),
    "u": _com_eh(ev_u),
    "nenhuma": lambda x, af_eh, af_ev: SemEmpenagem(),
}