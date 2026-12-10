import openmdao.api as om
import os
import sys
from datetime import datetime

from variables import *
from layouts import LAYOUTS

LAYOUT = LAYOUTS[AIRCRAFT_CONFIG]

# 1. Definição do path do input
# INSIRA NOME DO ARQUIVO A SER ANALISADO AQUI.
# ATENÇÃO: AIRCRAFT_CONFIG, TAIL_TYPE e WING_SECTIONS do variables.py devem ser os mesmos usados
# na otimização desse arquivo (o nome do .db traz a configuração:
# nome_layout_empenagem_NNsec_data.db).
db_path = './log/evolutions/banana_monoplano_convencional_2sec_2026_02_24_1831.db'

# 2. Nome do log: post_(nome_do_arquivo).txt
db_filename = os.path.basename(db_path)
raw_name = os.path.splitext(db_filename)[0]  # Remove o '.db'
log_name = f"post_{raw_name}.txt"
log_dir = './log/post_processing/'
os.makedirs(log_dir, exist_ok=True)
log_path = os.path.join(log_dir, log_name)


class Logger(object):
    """Duplica a saída (terminal + arquivo)."""

    def __init__(self, filename):
        self.terminal = sys.stdout
        self.log = open(filename, "w", encoding="utf-8")

    def write(self, message):
        self.terminal.write(message)
        self.log.write(message)

    def flush(self):
        pass


SEP = "=" * 175


def individuo_valido(out):
    """
    True se o indivíduo atende aos critérios POST_* do variables.py.
    Os critérios de empenagem só valem nas configurações com empenagem; Cnb e deflexão do elevon
    só nas sem empenagem.
    OBS: POST_AR_EH_MAX é impresso no cabeçalho, mas o filtro original nunca o aplicou
    (comportamento preservado). Para aplicar, acrescente a condição
        out['individual_scorer.eh_ar'] <= POST_AR_EH_MAX
    """
    ok = (
        POST_A_TRIM_MIN <= out['individual_scorer.a_trim'] <= POST_A_TRIM_MAX
        and POST_X_CG_P_MIN <= out['individual_scorer.x_cg_p'] <= POST_X_CG_P_MAX
        and POST_ME_MIN <= out['individual_scorer.me'] <= POST_ME_MAX
        and out['individual_scorer.ar'] >= POST_AR_MIN
        and out['individual_scorer.cp'] >= POST_CP_MIN
        and out['individual_scorer.score'] >= POST_SCORE_MIN
    )
    if LAYOUT.tem_empenagem:
        ok = ok and (out['individual_scorer.vht'] <= POST_VHT_MAX
                     and out['individual_scorer.vvt'] >= POST_VVT_MIN)
    if LAYOUT.restricoes_sem_cauda:
        ok = ok and (out['individual_scorer.cnb'] >= cnb_min
                     and abs(out['individual_scorer.deflex']) <= ELEVON_DEFL_MAX)
    return ok


def valor(case, nome):
    return float(case.outputs[nome][0])


def valor_ou_none(case, nome):
    """Como valor(), mas devolve None para saídas que não existem em .db antigos."""
    try:
        return valor(case, nome)
    except Exception:
        return None


# Ativa o redirecionamento; try/finally garante que o stdout seja restaurado
sys.stdout = Logger(log_path)
try:
    print("\n\n" + SEP)
    print("\n Processamento final Realizado em:", datetime.now().strftime("%d/%m/%Y às %H:%M"))
    print(" Arquivo de otimizacão:", db_path)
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
    print("\n ==== Configuração:", AIRCRAFT_CONFIG.upper(), "| Empenagem:", TAIL_EFETIVA.upper(),
          "| Seções da asa:", WING_SECTIONS, "====")
    print("\n ==== Critérios de Validacão de Indivíduo ====")
    print(" Ângulo de Trimagem Máximo =", POST_A_TRIM_MAX)
    print(" Ângulo de Trimagem Mínimo =", POST_A_TRIM_MIN)
    print(" Posicão horizontal máxima do GC =", POST_X_CG_P_MAX)
    print(" Posicão horizontal mínima do GC =", POST_X_CG_P_MIN)
    print(" Margem Estática Máxima =", POST_ME_MAX)
    print(" Margem Estática Mínima =", POST_ME_MIN)
    print(" AR Mínimo =", POST_AR_MIN)
    print(" AR do EH Máximo =", POST_AR_EH_MAX)
    if LAYOUT.tem_empenagem:
        print(" Volume horizontal de cauda máximo =", POST_VHT_MAX)
        print(" Volume vertical de cauda mínimo =", POST_VVT_MIN)
    if LAYOUT.restricoes_sem_cauda:
        print(" Cnb mínimo =", cnb_min)
        print(" Deflexão máxima do elevon =", ELEVON_DEFL_MAX)
    print(" Carga Paga Mínima =", POST_CP_MIN)
    print(" Pontuacão de Voo Mínima =", POST_SCORE_MIN)
    print(SEP)

    # --- Processamento dos Casos ---
    n_procs = 1  # >1 se a otimização foi rodada em paralelo (um .db por processo: nome + índice)
    if n_procs > 1:
        proc_case = [om.CaseReader(db_path + str(p)).get_cases() for p in range(n_procs)]
    else:
        proc_case = [om.CaseReader(db_path).get_cases()]

    for proc_n, cases in enumerate(proc_case):
        for case in cases[-19900:]:  # filtro de população (últimos 19900)
            out = case.outputs
            if not individuo_valido(out):
                continue

            print('-------------- PROTOTIPO:', case.name[-4:] + '-' + str(proc_n) + ' --------------\n')

            variaveis = ', '.join(f"{nome}= {valor(case, nome)}" for nome in INDIVIDUAL_INPUTS)
            print(' Variaveis de design: (', variaveis, ')', sep='')

            print('\n Objetivos\n',
                  ' Pontuação de voo (PVOO) =', valor(case, 'individual_scorer.score'))
            for rotulo, chave in (('Bonificação de pouso', 'bonus_pouso'),
                                  ('Distância de pouso [m]', 'd_pouso'),
                                  ('Pontuação final', 'pontuacao_final')):
                v = valor_ou_none(case, f'individual_scorer.{chave}')
                if v is not None:  # .db anteriores ao cálculo de pouso não têm essas saídas
                    print(f'  {rotulo} =', v)

            restricoes = [('Gap do CG', 'low_cg'), ('AR', 'ar'), ('CG em', 'x_cg_p'),
                          ('Angulo de trimagem', 'a_trim'), ('Margem Estatica', 'me')]
            if LAYOUT.tem_empenagem:
                restricoes = ([('Gap do EH', 'eh_z_const'), ('VHT', 'vht'), ('VVT', 'vvt'),
                               ('AR do EH', 'eh_ar')] + restricoes)
            if LAYOUT.restricoes_sem_cauda:
                restricoes += [('Cnb', 'cnb'), ('Deflexao do elevon', 'deflex')]
            print('\n Restricoes')
            for nome, chave in restricoes:
                print(f"  {nome}=", valor(case, f'individual_scorer.{chave}'))
            print()
finally:
    sys.stdout.log.close()
    sys.stdout = sys.stdout.terminal

print(f"\n>>> Log salvo em: {log_path}")