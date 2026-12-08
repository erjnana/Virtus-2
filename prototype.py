from avlwrapper import *
from mass import *
from support import *
from math import *
from airfoil_loader import *
from variables import *
from comum import *
from layouts import LAYOUTS
from asa import TIPOS_ASA, clmax_local
from empenagem import TIPOS_EMPENAGEM


# Funções da asa mantidas por compatibilidade com quem importa de prototype
# (a geometria da asa agora é calculada em asa.py).
def h_const(ev_z, ev_b):
    """Restrição geométrica: ev_z[m] + ev_b[m] -> g_const[m]"""
    return ev_z + ev_b


def s_ref(w_cr, w_ci, w_baf, w_ct, w_bt):
    """
    Área alar de uma asa com dois afilamentos.
    Atenção em simulações simétricas (meia aeronave).
    [m] -> [m^2]
    """
    return (((w_cr + w_ci) * w_baf / 2) + ((w_ci + w_ct) / 2) * (w_bt - w_baf))


def c_med(s_ref, w_bt):
    """Corda média de uma asa trapezoidal."""
    return s_ref / w_bt


def ref_span(w_baf, mac, w_cr, w_bt):
    """Envergadura de referência (distância entre cordas médias) de uma asa reto-trapezoidal."""
    return w_baf + (mac / w_cr) * (w_bt - w_baf)


class Prototype:
    """
    Constrói a geometria completa da aeronave no AVL: asa + empenagem + extras do layout.

    As variáveis de design chegam por nome (**x), conforme variaveis_design() do variables.py:
    - w_*  : asa (w_sw_* : enflechamento e fus_dx: deslocamento da fuselagem/cargas, só na asa voadora)
    - eh_* : estabilizador horizontal
    - ev_* : estabilizador vertical
    - cn_* : canard (layout "canard")
    - bi_* : segunda asa (layout "biplano")
    - motor_x

    Referenciais:
    - frame da asa: bordo de ataque da raiz da asa em x = 0. Massa, CG e volumes de cauda
      são calculados nele.
    - frame do AVL: o mesmo, deslocado de self.x0 para que toda a geometria fique em x >= 0
      (o AVL não funciona bem com superfícies em x negativo). Use self.x_avl(x).
    """

    def __init__(
        self,
        # ---------------- MOTOR ----------------
        motor_z=0.30,
        # ---------------- PERFIS ----------------
        af_root_data=None,
        af_tip_data=None,
        af_trans_data=None,   # perfil da seção do meio (None = igual ao da raiz)
        af_eh_data=None,
        af_ev_data=None,
        af_cn_data=None,
        # ---------------- CONFIGURAÇÃO ----------------
        layout=None,          # "monoplano" | "canard" | "biplano" | "asa_voadora" (padrão: AIRCRAFT_CONFIG)
        tail=None,            # "convencional" | "u" | "nenhuma" (padrão: depende do layout)
        wing_sections=None,   # 1 | 2 (padrão: WING_SECTIONS)
        ge=False,
        # ---------------- VARIÁVEIS DE DESIGN ----------------
        **x
    ):
        self.layout = LAYOUTS[layout or AIRCRAFT_CONFIG]
        self.sections = wing_sections or WING_SECTIONS
        self.tail_name = tail or (TAIL_TYPE if self.layout.tem_empenagem else "nenhuma")

        esperadas, recebidas = set(variaveis_design(self.layout.nome, self.sections)), set(x)
        if esperadas != recebidas:
            raise ValueError(
                f"Variáveis de design não conferem com layout '{self.layout.nome}' e "
                f"{self.sections} seção(ões): faltando {sorted(esperadas - recebidas)}, "
                f"sobrando {sorted(recebidas - esperadas)}. "
                f"Confira AIRCRAFT_CONFIG e WING_SECTIONS no variables.py."
            )
        self.x = x

        # ----------------- ASA -----------------
        self.w_bt = x['w_bt']    # Envergadura total
        self.w_cr = x['w_cr']    # Corda da raiz
        self.w_z = x['w_z']      # Altura da asa em relação ao chão
        self.w_inc = x['w_inc']  # Incidência da asa
        self.w_wo = x['w_wo']    # Washout na ponta
        self.w_d = x['w_d']      # Diedro
        self.asa = TIPOS_ASA[self.sections].construir(x)
        self.w_baf = self.asa.w_baf  # Ponto de transição da envergadura (= w_bt com 1 seção)
        self.w_ci = self.asa.w_ci    # Corda intermediária (= corda da ponta com 1 seção)
        self.w_ct = self.asa.w_ct    # Corda da ponta

        # ----------------- REFERENCIAIS -----------------
        self.x0 = self.layout.x_origem(x)         # frame da asa -> frame do AVL
        self.x_frente = self.layout.x_frente(x)   # superfície mais à frente (frame da asa)

        # ----------------- EMPENAGEM (convencional, em U ou nenhuma) -----------------
        self.cauda = TIPOS_EMPENAGEM[self.tail_name](x, af_eh_data, af_ev_data)
        self.ev = getattr(self.cauda, 'ev', None)
        self.sht = self.cauda.sht
        self.svt = self.cauda.svt      # área TOTAL de EV
        self.eh_ar = self.cauda.eh_ar
        self.eh_clmax = self.cauda.eh_clmax
        self.ev_clmax = self.cauda.ev_clmax
        self.eh_af = self.cauda.eh_af
        self.ev_af = self.cauda.ev_af

        # ----------------- MOTOR -----------------
        # motor_x é medido a partir do bordo de ataque da superfície mais à frente
        # (asa; ou canard, quando existe). Negativo: motor à frente dela.
        self.motor_x = self.x_frente + x['motor_x']   # frame da asa
        self.motor_z = motor_z
        self.pot = pot          # Potência do motor [W] (variables.py)

        # ----------------- FUSELAGEM E BOOM -----------------
        fus_h = self.w_cr * 0.12  # Placas da fuselagem: retângulos de altura = 12% da corda da raiz
        fus_l = 1.25 * self.w_cr  # 125% da corda da raiz, mas não menor que 50 cm
        self.fus_h = fus_h
        self.fus_l = max(fus_l, 0.5)
        self.fus_z = self.w_z - fus_h * 0.5  # Centro da fuselagem coincidente com a asa
        self.boom_l = self.cauda.boom_l(self.fus_l)

        # ----------------- GRANDEZAS DE REFERÊNCIA -----------------
        # As referências do AVL são as de UMA asa (mesmo no biplano e com canard):
        # o Simulator usa o mesmo s_ref para converter CL em sustentação, então fica consistente.
        self.s_ref = self.asa.s_ref
        self.c_med = c_med(self.s_ref, self.w_bt)
        self.mac = self.asa.mac
        self.x_mac_le = self.asa.x_mac_le
        self.ref_span = self.asa.ref_span
        self.ar = ar(self.w_bt, self.s_ref)

        # ----------------- PERFIS (carregados do banco) -----------------
        self.root_af = af_root_data
        self.tip_af = af_tip_data
        self.trans_af = af_trans_data if af_trans_data is not None else af_root_data
        self.cn_af = af_cn_data

        self.w_root_clmax = self.root_af['cl_max'] if self.root_af else 1.2
        self.w_tip_clmax = self.tip_af['cl_max'] if self.tip_af else 1.2
        self.w_trans_clmax = self.trans_af['cl_max'] if self.trans_af else 1.2
        self._clmax_perfil = {"raiz": self.w_root_clmax,
                              "transicao": self.w_trans_clmax,
                              "ponta": self.w_tip_clmax}

        # ----------------- EXTRAS DO LAYOUT (canard, segunda asa...) -----------------
        self.extras = self.layout.criar_extras(x, af_cn_data)

        # ----------------- MASSA E CG (frame da asa) -----------------
        self.x_asa_cg = self.layout.x_estrutural_asa(self)
        self.partes = (
            partes_fuselagem(self.fus_z, self.fus_h, self.fus_l, self.boom_l,
                             self.cauda.z_boom(self), self.motor_x, self.motor_z,
                             dx=x.get('fus_dx', 0.0))
            + [parte_asa(self.s_ref, self.x_asa_cg, self.w_z)]
            + self.cauda.partes_massa(self)
            + [e.parte_massa(self) for e in self.extras]
        )
        self.pv = total_m(self.partes)

        self.x_cg_w, self.z_cg = cg(self.partes)  # x_cg_w: frame da asa
        self.x_cg = self.x_cg_w + self.x0         # frame do AVL (usado pelo Simulator)
        x_ref, c_ref = self.layout.referencia_cg(self)
        self.x_cg_p = (self.x_cg_w - x_ref) / c_ref  # CG como fração da corda de referência

        vol = self.cauda.volumes(self)
        self.lvt, self.vvt = vol['lvt'], vol['vvt']
        self.lht, self.vht = vol['lht'], vol['vht']
        self.eh_z_const = vol['eh_z_const']
        self.low_cg = self.w_z - self.z_cg  # Restrição: CG abaixo da asa

        # ----------------- SUPERFÍCIES -----------------
        # Elevons (asa voadora): controle "elevator", para o Simulator trimar como nos outros layouts
        self.elevon = Control(name="elevator", gain=1.0, x_hinge=ELEVON_X_HINGE, duplicate_sign=1.0)
        self.wing_surface = self.construir_asa(WING_SURFACE)
        self.surfaces = ([self.wing_surface]
                         + self.cauda.superficies(self)
                         + [e.superficie(self) for e in self.extras])

        # ----------------- CHECAGENS DE ESTOL (usadas pelo Simulator) -----------------
        self.checagens_estol = (
            [ChecagemEstol(WING_SURFACE, self.w_bt, self.clmax_asa_local, "asa")]
            + self.cauda.checagens_estol(self)
        )
        for e in self.extras:
            self.checagens_estol += e.checagens_estol(self)

        # ----------------- GEOMETRIA FINAL -----------------
        self.geometry = self._build_geometry("Prototype", ground_effect=ge)

    # ====================================================
    # AUXILIARES DE REFERENCIAL E PERFIS
    # ====================================================
    def x_avl(self, x):
        """Converte x do frame da asa para o frame do AVL (toda a geometria em x >= 0)."""
        return x + self.x0

    def altura_diedro(self, b, d):
        return z_d(b, d)

    def clmax_asa_local(self, y):
        """Clmax da asa a |y| da raiz: interpolado entre os perfis das estações (raiz, transição, ponta)."""
        return clmax_local(self.asa.estacoes, self._clmax_perfil, y)

    # ====================================================
    # CONSTRUÇÃO DA ASA
    # ====================================================
    def construir_asa(self, nome, dz=0.0, com_elevons=None):
        """
        Asa de 2 ou 3 seções do AVL (1 ou 2 seções de projeto), conforme asa.py.
        dz desloca a asa para cima (segunda asa do biplano).
        com_elevons: carrega o controle "elevator" na parte externa (padrão: o do layout).
        """
        com_elevons = self.layout.elevons if com_elevons is None else com_elevons
        perfis = {"raiz": self.root_af, "transicao": self.trans_af, "ponta": self.tip_af}
        angulos = {"raiz": self.w_inc, "transicao": self.w_inc, "ponta": self.w_wo + self.w_inc}

        secoes = []
        for i, e in enumerate(self.asa.estacoes):
            kwargs = dict(
                leading_edge_point=Point(self.x_avl(e.x_le), e.y, self.w_z + dz + e.dz),
                chord=e.corda,
                airfoil=FileAirfoil(caminho_dat(perfis[e.perfil])),
                angle=angulos[e.perfil],
            )
            if com_elevons and i >= self.asa.estacao_elevon:
                kwargs["controls"] = [self.elevon]
            secoes.append(Section(**kwargs))

        return Surface(
            name=nome,
            n_chordwise=12,
            chord_spacing=Spacing.cosine,
            n_spanwise=22,
            span_spacing=Spacing.neg_sine,
            y_duplicate=0.0,
            sections=secoes,
        )

    # ====================================================
    # GEOMETRIA (com ou sem efeito solo - método das imagens)
    # ====================================================
    def _build_geometry(self, name, ground_effect):
        kwargs = dict(
            name=name,
            reference_area=self.s_ref,
            reference_chord=self.mac,
            reference_span=self.ref_span,
            reference_point=Point(self.x_cg, 0, self.z_cg),
            surfaces=self.surfaces,
        )
        if ground_effect:
            kwargs.update(z_symmetry=Symmetry.symmetric, z_symmetry_plane=0.00)
        return Aircraft(**kwargs)

    def get_geometry(self, ground_effect=False):
        """Retorna a geometria; com ground_effect=True, a versão com plano de simetria no solo."""
        if ground_effect:
            return self._build_geometry("Prototype_GE", ground_effect=True)
        return self.geometry

    # Mostra a geometria na interface gráfica do AVL
    def show_geometry(self):
        geometry_session = Session(geometry=self.geometry, cases=[])
        geometry_session.show_geometry()

    # ====================================================
    # PRINT DA GEOMETRIA E PERFIS
    # ====================================================
    def print_geometry_info(self):
        print(f"\n--- Configuração: {self.layout.nome} | Empenagem: {self.tail_name} "
              f"| Seções da asa: {self.sections} ---")
        print("\n--- Perfis escolhidos ---")
        perfis_asa = [("Raiz", self.root_af)]
        if TIPOS_ASA[self.sections].usa_perfil_transicao:
            perfis_asa.append(("Meio", self.trans_af))
        perfis_asa.append(("Ponta", self.tip_af))
        for nome, af in perfis_asa:
            print(f"Perfil da {nome}: {nome_perfil(af)} | Alpha CLmax: {af['alpha_cl_max']}°")
        for linha in self.cauda.descrever_perfis():
            print(linha)
        if self.cn_af:
            print(f"Perfil do Canard: {nome_perfil(self.cn_af)} | Alpha CLmax: {self.cn_af['alpha_cl_max']}°")
        print()