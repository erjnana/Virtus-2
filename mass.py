"""
Módulo dedicado a estimar as propriedades de massa de cada protótipo.

A aeronave é descrita como uma lista de "partes" (massa + posição do CG da parte).
Cada configuração (monoplano, canard, biplano...) só acrescenta ou remove partes da lista;
total_m() e cg() não precisam saber qual é a configuração.

Referencial: bordo de ataque da raiz da asa em x = 0 (x positivo para trás, z para cima).
"""
from dataclasses import dataclass

# Dados de densidade das estruturas do avião

dens_w = 1.3025     # kg/m2 - Considerando Asa + Longarina (Jacurutu usado como exemplo)
dens_fus = 0.700    # kg/m2 - Considerando DivinyCell com 2 camadas de carbono em cada lado e com alívios - Exemplo Jacurutu
dens_boom = 0.237   # kg/m  - Considerando um tubo de carbono de 40mm de diâmetro e 2mm de parede
dens_stab = 0.555   # kg/m2 - Valor médio entre densidade do EH e densidade do EV
dens_canard = 0.208 # kg/m2 - Valor da densidade do EH do jacurutu (sem profundor e servos)

# Dados de massa dos componentes principais em kg

m_batt = 0.600      # kg - Bateria + componentes elétricos
m_motor = 0.292     # kg - Motor + hélice
m_tdp = 0.250       # kg - TDP + Rodas e rolamentos
m_beq = 0.230       # kg - Garfo de aço + Rodas e Rolamentos + Mancais e rolamentos do mecanismo

# Noctua:
# dens_w = 0.812      # kg/m2 - Asa + Longarina (Noctua)
# dens_fus = 2.35     # kg/m2 - DivinyCell com 2 camadas de carbono em cada lado
# dens_boom = 0.15    # kg/m  - Tubo de carbono de 40mm de diâmetro e 3mm de parede
# dens_stab = 0.63775 # kg/m2 - Valor médio entre densidade do EH e densidade do EV
# m_batt = 0.500
# m_motor = 0.500
# m_tdp = 0.740
# m_beq = 0.220


@dataclass(frozen=True)
class Parte:
    nome: str
    massa: float  # [kg]
    x: float      # posição x do CG da parte [m]
    z: float      # posição z do CG da parte [m]


def parte_asa(area, x, z, nome="asa"):
    """
    Asa. x é a posição do CG estrutural da asa; quem monta a aeronave decide (nas asas retas,
    1/3 da corda da raiz, aproximação usada desde a versão original).
    """
    return Parte(nome, dens_w * area, x, z)


def parte_estabilizador(nome, area, x_le, cr, z):
    """EH ou EV: CG em 1/3 da corda da raiz a partir do bordo de ataque da raiz."""
    return Parte(nome, dens_stab * area, x_le + cr / 3, z)


def parte_canard(area, x_le, cr, z):
    """Canard: CG em 1/3 da corda da raiz a partir do bordo de ataque da raiz."""
    return Parte("canard", dens_canard * area, x_le + cr / 3, z)


def partes_fuselagem(fus_z, fus_h, fus_l, l_boom, eh_z, motor_x, motor_z, dx=0.0):
    """
    Fuselagem, tailboom e componentes fixos (bateria, motor, TDP, bequilha).
    dx desloca para trás a fuselagem, a bateria, o TDP e a bequilha (usado na asa voadora para
    balancear o CG); o motor (motor_x) e o boom não são deslocados.
    """
    fus_z_cg = fus_z + 0.5 * fus_h
    return [
        Parte("fuselagem", 2 * dens_fus * fus_h * fus_l, fus_l * 0.10 + dx, fus_z_cg),
        Parte("boom", dens_boom * l_boom, l_boom * 0.33 + fus_l * 0.35,
              fus_z_cg * 0.67 + eh_z * 0.33),
        Parte("bateria", m_batt, fus_l * 0.00 + dx, fus_z_cg - 0.25 * fus_h),
        Parte("motor", m_motor, motor_x, motor_z),
        Parte("tdp", m_tdp, fus_l * 0.30 + dx, fus_z_cg - 0.75 * fus_h),
        Parte("bequilha", m_beq, -fus_l * 0.2 + dx, fus_z_cg - 0.5 * fus_h),
    ]


def total_m(partes):
    """Massa total da aeronave vazia [kg]."""
    return sum(p.massa for p in partes)


def cg(partes):
    """Posição [x_cg, z_cg] do CG da aeronave vazia (no referencial da asa)."""
    mt = total_m(partes)
    x_cg = sum(p.massa * p.x for p in partes) / mt
    z_cg = sum(p.massa * p.z for p in partes) / mt
    return [x_cg, z_cg]