from dataclasses import dataclass

import openmdao.api as om

import airfoil_loader as AL
from prototype import Prototype
from simulator import Simulator
from layouts import LAYOUTS
from asa import TIPOS_ASA
from comum import nome_perfil
from variables import *


@dataclass(frozen=True)
class EscolhaPerfil:
    chave: str        # "root" | "trans" | "tip" | "eh" | "ev" | "cn"
    instrucao: str    # "random" | "root" | nome do perfil (valor vindo do variables.py)
    idx_name: str     # entrada do Individual que carrega o índice escolhido pelo otimizador
    lista: list       # nomes dos perfis disponíveis
    database: dict    # nome -> dados do perfil
    label: str        # nome do componente, para o log


def escolhas_de_perfis(layout, usa_transicao):
    """
    Perfis que a configuração `layout` precisa escolher (usa_transicao: asa de 2 seções).
    Usada pelo Individual e pelo optimizer, para os dois sempre concordarem.
    """
    lista_asa, db_asa = layout.perfis_asa()
    escolhas = [EscolhaPerfil("root", root_af, "idx_asa_root", lista_asa, db_asa, "Raiz da Asa")]
    if usa_transicao:
        escolhas.append(EscolhaPerfil("trans", trans_af, "idx_asa_trans", lista_asa, db_asa,
                                      "Seção do Meio da Asa"))
    escolhas.append(EscolhaPerfil("tip", tip_af, "idx_asa_tip", lista_asa, db_asa, "Ponta da Asa"))
    if layout.tem_empenagem:
        escolhas.append(EscolhaPerfil("eh", eh_af, "idx_eh", AL.LISTA_EH,
                                      AL.airfoils_database_eh, "EH"))
        escolhas.append(EscolhaPerfil("ev", ev_af, "idx_ev", AL.LISTA_EV,
                                      AL.airfoils_database_ev, "EV"))
    if layout.usa_perfil_canard:
        escolhas.append(EscolhaPerfil("cn", cn_af, "idx_cn", AL.LISTA_CN,
                                      AL.airfoils_database_cn, "Canard"))
    return escolhas


LAYOUT = LAYOUTS[AIRCRAFT_CONFIG]

# Perfis que esta configuração precisa escolher (raiz, [meio], ponta, [EH, EV], [canard])
ESCOLHAS = escolhas_de_perfis(LAYOUT, TIPOS_ASA[WING_SECTIONS].usa_perfil_transicao)

# Índices dos perfis (usados quando o perfil está como "random" em variables.py)
_AIRFOIL_INPUTS = ['idx_asa_root', 'idx_asa_trans', 'idx_asa_tip', 'idx_eh', 'idx_ev', 'idx_cn']

# Saídas do indivíduo
_OUTPUTS = {
    'score': 0.0,
    'eh_z_const': 0.06,
    # Métricas aerodinâmicas / geométricas
    'vht': 0.0, 'vvt': 0.0, 'ar': 0.0, 'eh_ar': 0.0,
    # Estabilidade / trim
    'a_trim': 0.0, 'me': 0.0,
    'cnb': 0.0,     # estabilidade direcional (restringida só nas configurações sem empenagem)
    'deflex': 0.0,  # deflexão do profundor/elevon para trimar em alfa = 0 [°] (idem)
    # Centro de gravidade
    'low_cg': 0.0, 'x_cg_p': 0.0,
    # Carga propulsiva
    'cp': 0.0,
    # Pouso e pontuação final (a bonificação de pouso não entra no PVOO, que continua em 'score')
    'd_pouso': 999.0,
    'bonus_pouso': 0.0,
    'pontuacao_final': 0.0,
}


def definir_perfil(escolha, idx_float, dados_raiz=None):
    """
    Escolhe o perfil de um componente (escolha: EscolhaPerfil).
    - instrução "random": usa o índice vindo do otimizador para escolher da lista.
    - instrução "root": usa o mesmo perfil da raiz (seção do meio da asa).
    - caso contrário: usa o perfil fixo com esse nome.
    Retorna (dados do perfil, mensagem de log).
    """
    instrucao = escolha.instrucao
    if instrucao.lower() == "root":
        if dados_raiz is None:
            raise ValueError(f"'{escolha.label}': instrução 'root' sem perfil de raiz.")
        return dados_raiz, f"✅ [IGUAL À RAIZ] {escolha.label}: Usando o perfil '{nome_perfil(dados_raiz)}'"
    if instrucao.lower() == "random":
        i = int(round(float(idx_float[0])))
        i = max(0, min(i, len(escolha.lista) - 1))
        chosen_name = escolha.lista[i]
        msg = f"🎲 [OTIMIZANDO] {escolha.label}: Selecionado o perfil '{chosen_name}'"
    else:
        chosen_name = instrucao
        if chosen_name not in escolha.database:
            raise KeyError(f"❌ Erro: Perfil '{chosen_name}' não encontrado para {escolha.label} "
                           f"(configuração {AIRCRAFT_CONFIG}).")
        msg = f"✅ [FIXO] {escolha.label}: Usando o perfil '{chosen_name}'"
    return escolha.database[chosen_name], msg


class Individual(om.ExplicitComponent):
    """
    Componente OpenMDAO que representa UM indivíduo do MDO.
    A configuração (layout, empenagem e seções da asa) vem de AIRCRAFT_CONFIG, TAIL_TYPE
    e WING_SECTIONS, no variables.py.

    - Recebe variáveis de design (inputs)
    - Constrói o avião (Prototype)
    - Simula seu desempenho (Simulator)
    - Retorna score e métricas para otimização
    """

    def setup(self):
        for name in INDIVIDUAL_INPUTS:
            self.add_input(name, val=DEFAULT_VALUES[name])  # ponto médio dos limites (variables.py)

        for name in _AIRFOIL_INPUTS:
            self.add_input(name, val=0.0)

        for name, val in _OUTPUTS.items():
            self.add_output(name, val=val)

        self.declare_partials(of='*', wrt='*', method='fd')

    def compute(self, inputs, outputs):
        # Variáveis de design -> floats
        x = {name: float(inputs[name][0]) for name in INDIVIDUAL_INPUTS}

        # ======= PERFIS =======
        dados = {}
        for escolha in ESCOLHAS:  # a raiz vem primeiro (o meio da asa pode copiá-la)
            dados[escolha.chave], msg = definir_perfil(escolha, inputs[escolha.idx_name],
                                                       dados.get('root'))
            print(msg)
        print(f"🛩️ Configuração: {AIRCRAFT_CONFIG.upper()} | Empenagem: {TAIL_EFETIVA.upper()} "
              f"| Seções da asa: {WING_SECTIONS}")

        # ======= CONSTRUÇÃO DO AVIÃO =======
        prototype = Prototype(
            **x,
            motor_z=0.30,
            af_root_data=dados['root'],
            af_tip_data=dados['tip'],
            af_trans_data=dados.get('trans'),
            af_eh_data=dados.get('eh'),
            af_ev_data=dados.get('ev'),
            af_cn_data=dados.get('cn'),
        )

        # ======= SIMULAÇÃO =======
        simulator = Simulator(prototype)
        score = simulator.scorer()[1]

        # ======= OUTPUTS =======
        outputs['score'] = score
        outputs['vht'] = getattr(prototype, 'vht', 0.0)
        outputs['vvt'] = getattr(prototype, 'vvt', 0.0)
        outputs['ar'] = getattr(prototype, 'ar', 0.0)
        outputs['eh_ar'] = getattr(prototype, 'eh_ar', 0.0)
        outputs['a_trim'] = getattr(simulator, 'a_trim', 0.0)
        outputs['me'] = getattr(simulator, 'me', 0.0)
        outputs['cnb'] = getattr(simulator, 'cnb', {}).get(0, 0.0)
        outputs['deflex'] = getattr(simulator, 'deflex', {}).get(0, 0.0)
        outputs['low_cg'] = getattr(prototype, 'low_cg', 0.0)
        outputs['x_cg_p'] = getattr(prototype, 'x_cg_p', 0.0)
        outputs['cp'] = getattr(simulator, 'cp', 0.0)
        outputs['d_pouso'] = getattr(simulator, 'd_pouso', 999.0)
        outputs['bonus_pouso'] = getattr(simulator, 'bonus_pouso', 0.0)
        outputs['pontuacao_final'] = getattr(simulator, 'pontuacao_final', 0.0)
        outputs['eh_z_const'] = getattr(prototype, 'eh_z_const', 0.0)