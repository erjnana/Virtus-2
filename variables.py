"""
Variáveis de design e ajustes para a otimização do MDO.

Aqui estão todos os dados que precisam ser ajustados antes de rodar o MDO.
A configuração da aeronave é escolhida em AIRCRAFT_CONFIG (layout), TAIL_TYPE (empenagem)
e WING_SECTIONS (número de seções da asa).
"""

# =========================
# CONFIGURAÇÃO DA AERONAVE
# =========================
# Layout:
#   "monoplano"   : asa + empenagem
#   "canard"      : monoplano com uma superfície horizontal (canard) totalmente à frente da asa
#   "biplano"     : duas asas idênticas, a segunda acima da primeira
#   "asa_voadora" : só a asa (sem empenagem), enflechada, com elevons e perfis assimétricos/reflexos
AIRCRAFT_CONFIG = "monoplano"

# Tipo de empenagem (vale para monoplano, canard e biplano; é ignorado na asa voadora):
#   "convencional" : EH + um EV na linha de centro
#   "u"            : EH + dois EVs, um em cada ponta do EH
TAIL_TYPE = "convencional"

# Número de seções (trapézios) da asa:
#   1 : raiz -> ponta
#   2 : raiz -> transição -> ponta (a seção do meio pode ter perfil próprio: trans_af)
WING_SECTIONS = 2

CONFIGS_VALIDAS = ("monoplano", "canard", "biplano", "asa_voadora")
EMPENAGENS_VALIDAS = ("convencional", "u")
SECOES_VALIDAS = (1, 2)
CONFIGS_SEM_EMPENAGEM = ("asa_voadora",)
if AIRCRAFT_CONFIG not in CONFIGS_VALIDAS:
    raise ValueError(f"AIRCRAFT_CONFIG='{AIRCRAFT_CONFIG}' inválido. Use um de {CONFIGS_VALIDAS}.")
if TAIL_TYPE not in EMPENAGENS_VALIDAS:
    raise ValueError(f"TAIL_TYPE='{TAIL_TYPE}' inválido. Use um de {EMPENAGENS_VALIDAS}.")
if WING_SECTIONS not in SECOES_VALIDAS:
    raise ValueError(f"WING_SECTIONS={WING_SECTIONS} inválido. Use um de {SECOES_VALIDAS}.")

# Empenagem que de fato vale: a asa voadora não tem
TAIL_EFETIVA = "nenhuma" if AIRCRAFT_CONFIG in CONFIGS_SEM_EMPENAGEM else TAIL_TYPE

# Alias antigo, mantido só por compatibilidade com arquivos que ainda importam P_CONFIG
# (stability.py, performance.py...). Pode ser removido quando esses arquivos forem conferidos.
P_CONFIG = AIRCRAFT_CONFIG

# =========================
# IDENTIDADE DO PROJETO
# =========================
NAME = "banana"  # Nome do projeto usado em logs, resultados e relatórios
PROJECT_NAME = f"{NAME}_{AIRCRAFT_CONFIG}_{TAIL_EFETIVA}_{WING_SECTIONS}sec"

# ============================================================
# CONFIGURAÇÕES DO OTIMIZADOR
# ============================================================
OPTIMIZER_POP_SIZE = 40            # Tamanho da população
OPTIMIZER_MAX_GEN = 105            # Número máximo de gerações
OPTIMIZER_PENALTY_PARAM = 2500.0   # Parâmetro de penalização das restrições
OPTIMIZER_PENALTY_EXP = 2.0        # Expoente de penalização das restrições
OPTIMIZER_DRIVER = "Differential Evolution Driver"  # Tipo de driver

# =========================
# PONTUAÇÃO ESTIMADA
# =========================
NR_DEFAULT = 130.00  # Nota de relatório estimada
PEE_FACTOR = 50      # Fator de pontuação eficiência estrutural
APRESENTACAO = 32.00 # Nota da apresentação
VIDEOVOO = 30.0      # Nota do vídeo de voo

# O que o otimizador maximiza:
#   "pvoo"            : só a pontuação de voo (PVOO), como era antes;
#   "pontuacao_final" : PVOO + apresentação + vídeo + relatórios + bonificação de pouso.
# O PVOO NÃO inclui a bonificação de pouso; as notas fixas (apresentação, vídeo, relatórios) só
# deslocam o valor e não mudam qual aeronave é a melhor.
OBJETIVO_OTIMIZACAO = "pontuacao_final"

# ============================================================
# RESTRIÇÕES DE DESEMPENHO
# ============================================================
c_pista = 55    # Comprimento da pista de decolagem (m)
h_decol = 0.9   # Altura do obstáculo (m)
pot = 600.0     # Potência máxima do motor (W)

# ============================================================
# POUSO (bonificação na pontuação final; regulamento 2026)
# ============================================================
# Se a aeronave pousar e parar completamente antes de D_POUSO_MAX, recebe Bpo = BONUS_POUSO_FATOR x EE,
# onde EE = carga paga / peso vazio. Não é restrição da otimização e não entra no PVOO.
D_POUSO_MAX = 100.0         # Distância máxima de pouso para ganhar a bonificação (m)
BONUS_POUSO_FATOR = 2.0     # Bpo = BONUS_POUSO_FATOR x EE
GAMA_POUSO = 5.0            # Ângulo de descida (°)
H_OBST_POUSO = h_decol      # Altura do obstáculo no pouso (m): confirme no regulamento
K_TRANSICAO_POUSO = 0.1512  # Raio de transição: R = K x V_estol²
# ATENÇÃO: o atrito é o que define a rolagem. Com rolamento puro (0.03, o da decolagem) uma aeronave
# de ~16 m/s de estol precisa de mais de 400 m para parar; para alcançar 100 m é preciso freio
# (atrito efetivo da ordem de 0.15 ou mais). Ajuste conforme a equipe pretende frear.
MU_POUSO = 0.03             # Coeficiente de atrito na rolagem do pouso (rolamento + freio)

# ============================================================
# PERFIS DO AVIÃO
# (nome da pasta do perfil para manter fixo, ou "random" para otimizar)
# ============================================================
root_af = 'random'                 # Perfil da raiz da asa
trans_af = 'root'                  # Perfil da seção do meio da asa (só com WING_SECTIONS = 2):
                                   #   'root' = igual ao da raiz (comportamento anterior) | 'random' | nome
tip_af = 'random'                  # Perfil da ponta da asa
eh_af = 'NACA4412_i_MOD2016'       # Perfil do EH
ev_af = 'NACA0012'                 # Perfil do EV
cn_af = 'random'                   # Perfil do canard (só usado na configuração "canard")

# ============================================================
# INDIVÍDUO: LIMITES DAS VARIÁVEIS DE DESIGN
# ============================================================
# Número de superfícies horizontais por layout
Nhor_POR_CONFIG = {"monoplano": 2, "canard": 3, "biplano": 3, "asa_voadora": 1}
Nhor_DEFAULT = Nhor_POR_CONFIG[AIRCRAFT_CONFIG]

# Variáveis da asa (comuns a todas as configurações) e do motor.
# A descrição de cada uma está no comentário.
VARIAVEIS_ASA = {
    'w_bt':    {'lower': 1.5,   'upper': 2.8},   # envergadura da asa [m]
    'w_cr':    {'lower': 0.25,  'upper': 0.60},  # corda da raiz da asa [m]
    'w_z':     {'lower': 0.15,  'upper': 0.3},   # altura da asa [m]
    'w_inc':   {'lower': -2.0,  'upper': 2.0},   # incidência da asa [°]
    'w_wo':    {'lower': -2.0,  'upper': 2.0},   # washout da asa [°]
    'w_d':     {'lower': 0.0,   'upper': 5.0},   # diedro da asa [°]
    # Posição do motor em relação ao bordo de ataque da superfície mais à frente
    # (asa, ou canard na configuração "canard"). Negativo = motor à frente.
    'motor_x': {'lower': -0.6,  'upper': -0.20}, # [m]
}

# Variáveis que dependem do número de seções da asa
VARIAVEIS_POR_SECOES = {
    1: {
        'w_ct':  {'lower': 0.3,  'upper': 0.9},  # corda da ponta (% da corda da raiz)
    },
    2: {
        'w_baf': {'lower': 0.6,  'upper': 0.9},  # região de transição (% da envergadura)
        'w_ci':  {'lower': 0.60, 'upper': 0.90}, # corda da transição (% da raiz)
        'w_ct':  {'lower': 0.5,  'upper': 0.9},  # corda da ponta (% da corda da transição)
    },
}

# Empenagem (todas as configurações, exceto as de CONFIGS_SEM_EMPENAGEM)
VARIAVEIS_EMPENAGEM = {
    'eh_b':    {'lower': 0.4,   'upper': 1.0},   # envergadura do EH [m]
    'eh_cr':   {'lower': 0.15,  'upper': 0.35},  # corda da raiz do EH [m]
    'eh_ct':   {'lower': 0.6,   'upper': 1.0},   # corda da ponta do EH (% da raiz)
    'eh_inc':  {'lower': -3,    'upper': 3},     # incidência do EH [°]
    'eh_x':    {'lower': 0.50,  'upper': 1.3},   # distância do EH ao bordo de ataque da asa [m]
    'eh_z':    {'lower': 0.18,  'upper': 0.6},   # altura do EH [m]
    'ev_b':    {'lower': 0.3,   'upper': 0.5},   # altura de cada EV [m]
    'ev_ct':   {'lower': 0.7,   'upper': 0.95},  # corda da ponta do EV (% da raiz)
}

# Variáveis acrescentadas por cada layout.
# 'secoes': (opcional) só existe para esses números de seções da asa.
VARIAVEIS_CANARD = {
    'cn_cr':   {'lower': 0.15,  'upper': 0.35},  # corda da raiz do canard [m]
    'cn_ct':   {'lower': 0.6,   'upper': 1.0},   # corda da ponta do canard (% da raiz)
    'cn_b':    {'lower': 0.4,   'upper': 1.2},   # envergadura do canard [m]
    'cn_z':    {'lower': 0.15,  'upper': 0.5},   # altura do canard em relação ao solo [m]
    # Distância LIVRE entre o bordo de fuga do canard (na raiz) e o bordo de ataque da asa [m].
    # Sendo >= 0, o canard fica sempre totalmente à frente da asa.
    'cn_x':    {'lower': 0.10,  'upper': 0.60},
    'cn_d':    {'lower': 0.0,   'upper': 5.0},   # diedro do canard [°]
    'cn_inc':  {'lower': -2.0,  'upper': 6.0},   # incidência do canard [°]
}
VARIAVEIS_BIPLANO = {
    'bi_z':    {'lower': 0.20,  'upper': 0.60},  # altura da asa superior em relação à inferior [m]
}
VARIAVEIS_ASA_VOADORA = {
    # Enflechamento da linha de 25% da corda de cada seção, positivo para trás [°]
    'w_sw_1':  {'lower': 0.0,   'upper': 30.0},  # seção interna (ou única)
    'w_sw_2':  {'lower': 0.0,   'upper': 40.0, 'secoes': (2,)},  # seção externa
    # Sem cauda para balancear, o CG se ajusta deslocando a fuselagem e as cargas (bateria, TDP,
    # bequilha) para trás, em relação à posição padrão (referida à raiz da asa) [m].
    # O motor não entra: tem a própria variável (motor_x).
    'fus_dx':  {'lower': 0.0,   'upper': 0.6},
}
VARIAVEIS_POR_CONFIG = {
    "monoplano": {},
    "canard": VARIAVEIS_CANARD,
    "biplano": VARIAVEIS_BIPLANO,
    "asa_voadora": VARIAVEIS_ASA_VOADORA,
}

# Limites que substituem os da asa em um layout específico
AJUSTES_POR_CONFIG = {
    # Sem cauda, o washout (torção) é uma das principais fontes de estabilidade em arfagem
    "asa_voadora": {'w_wo': {'lower': -8.0, 'upper': 0.0}},
}


def variaveis_design(config, secoes=None):
    """Limites das variáveis de design da configuração `config` com `secoes` seções de asa."""
    secoes = WING_SECTIONS if secoes is None else secoes
    v = dict(VARIAVEIS_ASA)
    v.update(VARIAVEIS_POR_SECOES[secoes])
    if config not in CONFIGS_SEM_EMPENAGEM:
        v.update(VARIAVEIS_EMPENAGEM)
    v.update(VARIAVEIS_POR_CONFIG[config])
    for nome, ajuste in AJUSTES_POR_CONFIG.get(config, {}).items():
        v[nome] = {**v[nome], **ajuste}
    return {nome: b for nome, b in v.items() if secoes in b.get('secoes', (secoes,))}


def valores_iniciais(variaveis):
    """Valor inicial de cada variável: ponto médio entre o limite inferior e o superior."""
    return {nome: (b['lower'] + b['upper']) / 2 for nome, b in variaveis.items()}


# Saída do Individual que o otimizador maximiza (ver OBJETIVO_OTIMIZACAO)
_OBJETIVOS = {"pvoo": "score", "pontuacao_final": "pontuacao_final"}
if OBJETIVO_OTIMIZACAO not in _OBJETIVOS:
    raise ValueError(f"OBJETIVO_OTIMIZACAO='{OBJETIVO_OTIMIZACAO}' inválido. Use um de {tuple(_OBJETIVOS)}.")
OBJETIVO_SAIDA = _OBJETIVOS[OBJETIVO_OTIMIZACAO]

DESIGN_VARIABLES = variaveis_design(AIRCRAFT_CONFIG)
DEFAULT_VALUES = valores_iniciais(DESIGN_VARIABLES)
INDIVIDUAL_INPUTS = list(DESIGN_VARIABLES)  # entradas do componente Individual

# ============================================================
# RESTRIÇÕES USADAS PELO OTIMIZADOR E PELO SIMULATOR
# ============================================================
# (optimizer.py cria as restrições; simulator.py aplica penalidades de a_trim e x_cg_p)

# --- Estabilidade longitudinal ---
vht_min = 0.3      # Volume de cauda horizontal mínimo
vht_max = 0.8      # Volume de cauda horizontal máximo
cm0_min = 0        # Cm0 mínimo
cma_max = 0        # Cma máximo
a_trim_min = -1.0  # Ângulo de trimagem mínimo [°]
a_trim_max = 5.0   # Ângulo de trimagem máximo [°]
me_min = 0.05      # Margem estática mínima (normalizada pela corda média)
me_max = 0.15      # Margem estática máxima (normalizada pela corda média)

# --- Estabilidade direcional ---
vvt_min = 0.04     # Volume de cauda vertical mínimo
vvt_max = 0.05     # Volume de cauda vertical máximo
cnb_min = 0        # Cnb mínimo (só restringido nas configurações sem empenagem)

# --- Asa voadora: elevons ---
ELEVON_X_HINGE = 0.75    # Posição da dobradiça (fração da corda): elevon ocupa os 25% finais
ELEVON_DEFL_MAX = 10.0   # Deflexão máxima do elevon para trimar em alfa = 0 [°] (+/-)

# --- Centro de gravidade ---
# Fração da corda da raiz da asa (monoplano, canard, biplano) ou da corda média aerodinâmica,
# medida a partir do bordo de ataque dela (asa voadora).
# Vale para a restrição do otimizador e para a penalidade do simulator.
CG_LIMITES = {
    "monoplano": (0.25, 0.35),
    "canard": (0.25, 0.35),
    "biplano": (0.25, 0.35),
    "asa_voadora": (0.10, 0.30),
}
x_cg_p_min, x_cg_p_max = CG_LIMITES[AIRCRAFT_CONFIG]

# --- Geometria ---
ar_min = 4.8       # Razão de aspecto mínima da asa
ar_eh_max = 5.0    # Razão de aspecto máxima do EH

# ============================================================
# CRITÉRIOS DE VALIDAÇÃO DE INDIVÍDUOS (post_proccessing.py)
# ============================================================
# Independentes das restrições acima: aqui você decide o que conta como
# "indivíduo válido" ao filtrar o .db, sem mexer no que o otimizador usa.
POST_A_TRIM_MIN = -1.0
POST_A_TRIM_MAX = 5.0
POST_X_CG_P_MIN = x_cg_p_min
POST_X_CG_P_MAX = round(x_cg_p_max + 0.05, 6)  # 0.40 no monoplano
POST_ME_MIN = 0.05
POST_ME_MAX = 0.15
POST_AR_MIN = 4.8
POST_AR_EH_MAX = 5.0
POST_VHT_MAX = 0.8
POST_VVT_MIN = 0.04
POST_CP_MIN = 5.0         # Carga paga mínima
POST_SCORE_MIN = 100.00   # Pontuação mínima