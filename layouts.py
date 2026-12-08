"""
Layouts da aeronave: monoplano, monoplano com canard, biplano e asa voadora.

Cada layout acrescenta ao avião base uma lista de "extras" (canard, segunda asa...) e declara
algumas propriedades (tem empenagem? usa elevons? qual lista de perfis da asa?). Cada extra sabe
construir a própria superfície no AVL, a própria parte de massa e a própria checagem de estol.
O Prototype só percorre a lista e consulta as propriedades, sem testar qual é o layout.

As variáveis de design de cada layout (nomes e limites) ficam no variables.py.

Para criar um layout novo: escreva a classe do extra (se houver), a classe do layout e registre
em LAYOUTS (o nome do registro é o valor de AIRCRAFT_CONFIG no variables.py).

Referenciais:
- "frame da asa": bordo de ataque da raiz da asa em x = 0 (canard fica em x negativo).
- "frame do AVL": deslocado por p.x0 para que TODA a geometria fique em x >= 0.
  Use p.x_avl(x) para converter.
"""
from avlwrapper import Section, Point, Surface, Spacing, FileAirfoil

import airfoil_loader as AL
from comum import CANARD_SURFACE, WING2_SURFACE, ChecagemEstol, caminho_dat
from mass import parte_asa, parte_canard


class Extra:
    """Interface de um item adicional do layout."""

    def superficie(self, p):
        raise NotImplementedError

    def parte_massa(self, p):
        raise NotImplementedError

    def checagens_estol(self, p):
        return []


# ------------------------------------------------------------------
# CANARD
# ------------------------------------------------------------------
class Canard(Extra):
    """
    Superfície horizontal totalmente à frente da asa. Enflechada de modo que a linha de 25% da
    corda fique reta (bordo de ataque da ponta recuado de (cr - ct)/4).

    Variáveis: cn_cr, cn_ct (fração da raiz), cn_b, cn_z (altura em relação ao solo),
    cn_x (distância LIVRE entre o bordo de fuga do canard e o bordo de ataque da asa, >= 0),
    cn_d (diedro) e cn_inc (incidência).

    Como cn_x é a folga entre o bordo de fuga e a asa, o canard nunca invade a asa: a ponta
    do canard recua menos que a raiz, então o ponto mais atrás é o bordo de fuga da raiz.
    """

    def __init__(self, cn_cr, cn_ct, cn_b, cn_z, cn_x, cn_d, cn_inc, af):
        if af is None:
            raise ValueError("Canard precisa de af_cn_data (perfil do canard).")
        self.cr = cn_cr
        self.ct = cn_ct * cn_cr
        self.b = cn_b
        self.z = cn_z
        self.folga = cn_x
        self.x = -(cn_x + cn_cr)   # frame da asa: bordo de ataque da raiz do canard
        self.d = cn_d
        self.inc = cn_inc
        self.af = af
        self.area = cn_b * (self.cr + self.ct) / 2
        self.clmax = af['cl_max']

    def superficie(self, p):
        x_raiz = p.x_avl(self.x)  # = 0 por construção (canard é o ponto mais à frente)
        raiz = Section(
            leading_edge_point=Point(x_raiz, 0, self.z),
            chord=self.cr,
            airfoil=FileAirfoil(caminho_dat(self.af)),
            angle=self.inc,
        )
        ponta = Section(
            leading_edge_point=Point(x_raiz + (self.cr - self.ct) / 4,
                                     self.b / 2,
                                     self.z + p.altura_diedro(self.b / 2, self.d)),
            chord=self.ct,
            airfoil=FileAirfoil(caminho_dat(self.af)),
            angle=self.inc,
        )
        return Surface(
            name=CANARD_SURFACE,
            n_chordwise=8,
            chord_spacing=Spacing.cosine,
            n_spanwise=10,
            span_spacing=Spacing.equal,
            y_duplicate=0.0,
            sections=[raiz, ponta],
        )

    def parte_massa(self, p):
        return parte_canard(self.area, self.x, self.cr, self.z)

    def checagens_estol(self, p):
        limite = abs(self.clmax)
        if limite <= 0:
            return []
        return [ChecagemEstol(CANARD_SURFACE, self.b, lambda y, c=limite: c, "modulo")]


# ------------------------------------------------------------------
# SEGUNDA ASA (BIPLANO)
# ------------------------------------------------------------------
class SegundaAsa(Extra):
    """
    Asa superior do biplano: cópia exata da asa principal (mesma geometria, perfis, incidência,
    washout e diedro), deslocada para cima de bi_z em relação à primeira.
    """

    def __init__(self, bi_z):
        self.dz = bi_z

    def superficie(self, p):
        return p.construir_asa(WING2_SURFACE, dz=self.dz, com_elevons=False)

    def parte_massa(self, p):
        return parte_asa(p.s_ref, p.x_asa_cg, p.w_z + self.dz, nome="asa_superior")

    def checagens_estol(self, p):
        return [ChecagemEstol(WING2_SURFACE, p.w_bt, p.clmax_asa_local, "asa")]


# ------------------------------------------------------------------
# LAYOUTS
# ------------------------------------------------------------------
class Layout:
    nome = ""
    tem_empenagem = True          # False: não há EH nem EV
    elevons = False               # True: a asa carrega o controle "elevator" (elevons)
    restricoes_sem_cauda = False  # True: o otimizador restringe Cnb e a deflexão do elevon
    usa_perfil_canard = False     # True: precisa escolher o perfil do canard

    def perfis_asa(self):
        """(lista, database) dos perfis que a asa pode usar neste layout."""
        return AL.LISTA_ASA, AL.airfoils_database_asa

    def x_origem(self, extra):
        """Deslocamento do frame da asa para o frame do AVL (mantém tudo em x >= 0)."""
        return 0.0

    def x_frente(self, extra):
        """x (frame da asa) do ponto mais à frente da sustentação: referência da posição do motor."""
        return 0.0

    def x_estrutural_asa(self, p):
        """x do CG estrutural da asa (frame da asa)."""
        return p.w_cr / 3

    def referencia_cg(self, p):
        """(x de referência, corda de referência) para expressar o CG como fração da corda."""
        return 0.0, p.w_cr

    def criar_extras(self, extra, af_cn_data):
        return []


class Monoplano(Layout):
    nome = "monoplano"


class MonoplanoCanard(Layout):
    nome = "canard"
    usa_perfil_canard = True

    def x_origem(self, extra):
        return extra["cn_x"] + extra["cn_cr"]    # canard em x = 0 no AVL; asa em x = folga + corda

    def x_frente(self, extra):
        return -(extra["cn_x"] + extra["cn_cr"])  # bordo de ataque do canard, no frame da asa

    def criar_extras(self, extra, af_cn_data):
        chaves = ("cn_cr", "cn_ct", "cn_b", "cn_z", "cn_x", "cn_d", "cn_inc")
        return [Canard(**{k: extra[k] for k in chaves}, af=af_cn_data)]


class Biplano(Layout):
    nome = "biplano"

    def criar_extras(self, extra, af_cn_data):
        return [SegundaAsa(extra["bi_z"])]


class AsaVoadora(Layout):
    """
    Só a asa: sem EH, EV nem tailboom. A estabilidade e o trim vêm do enflechamento, do washout,
    dos perfis (assimétricos ou reflexos) e dos elevons (controle "elevator" na asa).
    O CG é expresso como fração da corda média aerodinâmica, a partir do bordo de ataque dela.
    """
    nome = "asa_voadora"
    tem_empenagem = False
    elevons = True
    restricoes_sem_cauda = True

    def perfis_asa(self):
        if not AL.LISTA_REFLEXO:
            print("⚠️ Nenhum perfil reflexo em ./airfoils/reflex: a asa voadora usará só perfis assimétricos.")
        return AL.LISTA_VOADORA, AL.airfoils_database_voadora

    def x_estrutural_asa(self, p):
        return p.x_mac_le + p.mac / 3  # 1/3 da MAC, a partir do bordo de ataque dela

    def referencia_cg(self, p):
        return p.x_mac_le, p.mac


LAYOUTS = {layout.nome: layout for layout in (Monoplano(), MonoplanoCanard(), Biplano(), AsaVoadora())}