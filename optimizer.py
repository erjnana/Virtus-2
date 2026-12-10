"""
Programa principal do MDO.

Responsabilidades deste arquivo:
- Criar o problema OpenMDAO
- Definir o driver de otimização
- Registrar variáveis, objetivo e restrições
- Executar o processo de otimização
"""
import os
import sys
from datetime import datetime

import openmdao.api as om

from individual import Individual, LAYOUT, ESCOLHAS
from variables import *

SEP = "=" * 175


def print_log_header():
    """Cabeçalho do log em texto: banner, perfis, valores iniciais, limites e restrições."""
    print("\n\n" + SEP)
    print("\n Simulação Realizada em:", datetime.now().strftime("%d/%m/%Y às %H:%M"))
    print("\n" + SEP)
    print(r""" ____ ____.__ __ ________

\ \ / /|__|_______/ |_ __ __ ______ \_____ \

\ Y / | \_ __ \ __\ | \/ ___/ / ____/

\ / | || | \/| | | | /\___ \ / \

\___/ |__||__| |__| |____//______/ \________|""",
          "\n Bem-vindo ao MDO Virtus da Minerva Aerodesign!",
          "\n Ver. 2.0.1 de 25/02/2026",
          "\n Autores: Lucas A. da Rosa e Ana Luiza S. Duarte")
    print("\n" + SEP)

    print("\n ==== Configurações de Indivíduo ====",
          "\n\n==== Configuração de projeto:", AIRCRAFT_CONFIG.upper(),
          "| Empenagem:", TAIL_EFETIVA.upper(),
          "| Seções da asa:", WING_SECTIONS,
          "\n\n=== Perfil dos componentes ====\n")
    for escolha in ESCOLHAS:
        print(f"Perfil - {escolha.label}:", escolha.instrucao)

    print("\n\n=== Objetivo da otimização:", OBJETIVO_OTIMIZACAO, "===",
          "\nBonificação de pouso: Bpo =", BONUS_POUSO_FATOR, "x EE se parar antes de", D_POUSO_MAX, "m",
          "(atrito de pouso mu =", MU_POUSO, ") - entra só na pontuação final, não é restrição")
    print("\n\n=== Variáveis de design: valor inicial e limites ====\n")
    print(f"{'variável':<10}{'inicial':>12}{'mínimo':>12}{'máximo':>12}")
    for name, bounds in DESIGN_VARIABLES.items():
        print(f"{name:<10}{DEFAULT_VALUES[name]:>12}{bounds['lower']:>12}{bounds['upper']:>12}")

    print("\n\n=== Restrições de Estabilidade ====\n",
          "\n==== Estabilidade longitudinal:",
          "\nVolume de cauda horizontal (vht): mínimo", vht_min, "- máximo", vht_max,
          "(só com empenagem)",
          "\nCm0: mínimo", cm0_min,
          "\nCma: máximo", cma_max,
          "\nÂngulo de trim (a_trim): mínimo", a_trim_min, "° - máximo", a_trim_max, "°",
          "\nMargem estática (me): mínimo", me_min, "- máximo", me_max,
          "\n\n==== Estabilidade direcional:",
          "\nVolume de cauda vertical (vvt): mínimo", vvt_min, "- máximo", vvt_max,
          "\nCnb: mínimo", cnb_min, "(só restringido sem empenagem)")
    if LAYOUT.restricoes_sem_cauda:
        print("Deflexão do elevon em alfa = 0: +/-", ELEVON_DEFL_MAX, "°")
    print("\n" + SEP)

    print("\n ==== Configurações do Otimizador ====",
          "\n\n=== Configurações de otimização:",
          "\nTamanho da população:", OPTIMIZER_POP_SIZE,
          "\nNúmero máximo de gerações:", OPTIMIZER_MAX_GEN,
          "\nParâmetro de penalização das restrições:", OPTIMIZER_PENALTY_PARAM,
          "\nExpoente de penalização das restrições:", OPTIMIZER_PENALTY_EXP,
          "\nDriver:", OPTIMIZER_DRIVER)
    print("\n" + SEP)


# =========================
# CRIAÇÃO DO PROBLEMA
# =========================
prob = om.Problem()

prob.model.add_subsystem(
    'individual_scorer',
    Individual(),
    promotes_inputs=INDIVIDUAL_INPUTS
)

# Valores iniciais de cada variável de design ("primeiro indivíduo" da população)
for var_name, default_value in DEFAULT_VALUES.items():
    prob.model.set_input_defaults(var_name, default_value)

# Valores iniciais dos índices de perfis
for idx_name in ['idx_asa_root', 'idx_asa_trans', 'idx_asa_tip', 'idx_eh', 'idx_ev', 'idx_cn']:
    prob.model.set_input_defaults(f'individual_scorer.{idx_name}', 0.0)

# =========================
# DRIVER DE OTIMIZAÇÃO
# =========================
prob.driver = om.DifferentialEvolutionDriver()
prob.driver.options['debug_print'] = ['desvars']  # variáveis de design a cada geração
prob.driver.options['pop_size'] = OPTIMIZER_POP_SIZE
prob.driver.options['penalty_parameter'] = OPTIMIZER_PENALTY_PARAM
prob.driver.options['penalty_exponent'] = OPTIMIZER_PENALTY_EXP
prob.driver.options['run_parallel'] = False  # execução paralela (MPI)
prob.driver.options['max_gen'] = OPTIMIZER_MAX_GEN

# =========================
# RECORDER (LOG DA OTIMIZAÇÃO)
# =========================
log_dir = "log/evolutions"
os.makedirs(log_dir, exist_ok=True)

start_time = datetime.now().strftime("%Y_%m_%d_%H%M")  # AAAA_MM_DD_HHMM
log_path = os.path.join(log_dir, f"{PROJECT_NAME}_{start_time}.db")
log_path_txt = os.path.join(log_dir, f"{PROJECT_NAME}_{start_time}.txt")

prob.driver.add_recorder(om.SqliteRecorder(log_path))
prob.driver.recording_options['includes'] = ['*']
prob.driver.recording_options['record_objectives'] = True
prob.driver.recording_options['record_constraints'] = True
prob.driver.recording_options['record_desvars'] = True

# =========================
# VARIÁVEIS DE DESIGN
# =========================
# Perfis: só entram na otimização quando estão como "random" em variables.py
for escolha in ESCOLHAS:
    if escolha.instrucao.lower() == "random":
        prob.model.add_design_var(f'individual_scorer.{escolha.idx_name}',
                                  lower=0, upper=len(escolha.lista) - 1)

for var_name, bounds in DESIGN_VARIABLES.items():
    prob.model.add_design_var(var_name, lower=bounds['lower'], upper=bounds['upper'])

# =========================
# FUNÇÃO OBJETIVO
# =========================
# Maximizar a pontuação (OBJETIVO_OTIMIZACAO no variables.py: só o PVOO, ou a pontuação final com a
# bonificação de pouso). OpenMDAO sempre minimiza, então minimizamos o negativo.
prob.model.add_subsystem(
    'score_passthrough',
    om.ExecComp('neg_score = -score'),
    promotes_inputs=[('score', f'individual_scorer.{OBJETIVO_SAIDA}')],
    promotes_outputs=['neg_score']
)
prob.model.add_objective('neg_score')

# =========================
# RESTRIÇÕES
# =========================
prob.model.add_constraint('individual_scorer.score', upper=200)

# Razão de aspecto mínima da asa
prob.model.add_constraint('individual_scorer.ar', lower=ar_min)

# Restrições da empenagem (só nas configurações que têm EH e EV)
if LAYOUT.tem_empenagem:
    # Razão de aspecto máxima do estabilizador horizontal
    prob.model.add_constraint('individual_scorer.eh_ar', upper=ar_eh_max)
    # Volumes de cauda
    prob.model.add_constraint('individual_scorer.vht', lower=vht_min, upper=vht_max)
    prob.model.add_constraint('individual_scorer.vvt', lower=vvt_min, upper=vvt_max)
    # Distância mínima da empenagem horizontal ao eixo
    prob.model.add_constraint('individual_scorer.eh_z_const', lower=0.05)

# Estabilidade sem empenagem (asa voadora): direcional (Cnb >= cnb_min) e autoridade do elevon
if LAYOUT.restricoes_sem_cauda:
    prob.model.add_constraint('individual_scorer.cnb', lower=cnb_min)
    prob.model.add_constraint('individual_scorer.deflex', lower=-ELEVON_DEFL_MAX, upper=ELEVON_DEFL_MAX)

# Ângulo de trimagem (scaler = 0 evita penalização exagerada)
prob.model.add_constraint('individual_scorer.a_trim', lower=a_trim_min, upper=a_trim_max, scaler=0.0)

# Margem estática
prob.model.add_constraint('individual_scorer.me', lower=me_min, upper=me_max)

# Centro de gravidade não pode estar muito baixo
prob.model.add_constraint('individual_scorer.low_cg', lower=-0.03)

# Posição do CG (% da corda de referência: raiz da asa, ou MAC na asa voadora)
prob.model.add_constraint('individual_scorer.x_cg_p', lower=x_cg_p_min, upper=x_cg_p_max, scaler=0.0)

# =========================
# SETUP E EXECUÇÃO
# =========================
# Redireciona TODA a saída para o arquivo de log; try/finally garante que o
# stdout volte ao normal mesmo se a otimização falhar.
original_stdout = sys.stdout
log_file = open(log_path_txt, 'w', encoding='utf-8')
sys.stdout = log_file
try:
    print("\n--- INICIANDO SETUP ---")
    prob.setup()
    print_log_header()
    print("\n--- SETUP CONCLUÍDO. INICIANDO OTIMIZAÇÃO ---\n")
    prob.run_driver()
finally:
    sys.stdout = original_stdout
    log_file.close()