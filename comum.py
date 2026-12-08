"""
Constantes e funções compartilhadas por prototype.py, layouts.py, empenagem.py e asa.py
(ficam aqui para os módulos não importarem uns aos outros em círculo).
"""
import shutil
import tempfile
from dataclasses import dataclass
from math import tan, radians
from pathlib import Path
from typing import Callable

# Nomes das superfícies no AVL. O Simulator usa os mesmos nomes (via ChecagemEstol)
# para achar cada superfície nos resultados (StripForces).
WING_SURFACE = "Wing"
WING2_SURFACE = "Wing_Upper"
EH_SURFACE = "Horizontal_Stabilizer"
EV_SURFACE = "Vertical_Stabilizer"
CANARD_SURFACE = "Canard"


@dataclass(frozen=True)
class ChecagemEstol:
    """Como o Simulator deve checar o estol de uma superfície."""
    superficie: str                        # nome da superfície no AVL
    span: float                            # envergadura [m]
    clmax_local: Callable[[float], float]  # Clmax em função de |y|
    modo: str                              # "asa": semi-asa, Cl com sinal | "modulo": todos os painéis, |Cl|


USAR_COPIAS_DAT = True   # o diagnostico_avl.py liga/desliga isto para comparar


def caminho_dat(af):
    """
    Caminho do .dat que vai para o AVL.

    O airfoil_loader entrega todos os perfis como "airfoils/<categoria>/<perfil>/geometry.dat": mesmo
    nome de arquivo, caminho relativo e, na máquina de vocês, com espaço ("Virtus 2"). O AVL roda numa
    pasta temporária; se o avlwrapper copiar os arquivos pelo nome, perfis diferentes se sobrescrevem
    (todas as superfícies passariam a usar o último copiado); se passar o caminho como está, o AVL pode
    não achar o arquivo. Nos dois casos o resultado são placas planas (CL = 0 em alfa = 0).
    Por isso cada perfil vai para uma cópia de nome único ("<categoria>_<perfil>.dat"), com caminho
    absoluto, numa pasta temporária do sistema.
    """
    origem = Path(af["dat_path"])
    if not USAR_COPIAS_DAT:
        return str(origem)
    pasta = Path(tempfile.gettempdir()) / "virtus_airfoils"
    pasta.mkdir(exist_ok=True)
    destino = pasta / f"{origem.parent.parent.name}_{origem.parent.name}.dat"
    if not destino.exists() or destino.stat().st_mtime < origem.stat().st_mtime:
        shutil.copyfile(origem, destino)
    return str(destino.resolve())


def nome_perfil(af):
    """Nome de um perfil carregado pelo airfoil_loader (a pasta onde está o geometry.dat)."""
    return af.get('name') or Path(af['dat_path']).parent.name


def z_d(w_b, w_d):
    """Altura de uma seção na envergadura w_b[m] dado o diedro w_d[°], partindo da raiz."""
    return w_b * tan(radians(w_d))


def lvt(ev_x, ev_cr, x_cg):
    """Distância entre o EV e o CG (centro aerodinâmico do perfil em 25% da corda)."""
    return (ev_x + (ev_cr / 4)) - x_cg


def svt(ev_cr, ev_ct, ev_b):
    """Área de um EV trapezoidal."""
    return (ev_cr + ev_ct) * ev_b / 2


def vvt(lvt, svt, w_bt, s_ref):
    """Volume de cauda vertical (svt = área total de EV)."""
    return (lvt * svt) / (w_bt * s_ref)


def sht(eh_b, eh_cr, eh_ct):
    """Área de um EH trapezoidal."""
    return eh_b * (eh_cr + eh_ct) / 2


def lht(eh_x, eh_cr, x_cg):
    """Distância entre o EH e o CG."""
    return (eh_x + (eh_cr / 4)) - x_cg


def vht(lht, sht, mac, s_ref):
    """Volume de cauda horizontal."""
    return (lht * sht) / (mac * s_ref)


def ar(b, s):
    """Razão de aspecto de uma superfície (envergadura b, área s)."""
    return (b ** 2) / s


def l_boom(fus_l, eh_x):
    """Comprimento do tailboom. Assume o início do boom a 80% da fuselagem."""
    return eh_x - fus_l * 0.8  # (possível ponto de discussão)