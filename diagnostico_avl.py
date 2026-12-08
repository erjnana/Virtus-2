"""
Diagnóstico do AVL: roda as mesmas chamadas do simulator com a configuração atual (variables.py)
e confere se o resultado traz tudo o que o MDO lê.

Rode com o MESMO Python do ambiente do MDO, a partir da raiz do projeto:  python diagnostico_avl.py

Etapas:
  0. Python, versão do avlwrapper, forma de rodar o AVL e saídas (Output) disponíveis;
  1. os arquivos de perfil existem a partir da pasta atual;
  2. os três tipos de caso do simulator (alfa fixo com profundor trimado, efeito solo e trimagem)
     rodam no AVL pedindo só as saídas que o MDO lê, e o resultado tem as chaves esperadas;
  3. se a etapa 2 falhar: o mesmo com as opções padrão do avlwrapper (todas as saídas);
  4. se as duas falharem: a mesma aeronave com TODOS os perfis iguais (um único .dat);
  5. verificação física: CL em alfa 0 e 5° com o caminho original dos perfis, com cópias de nome único
     (como o MDO roda agora) e com todos os perfis simétricos. Perfis assimétricos devem dar CL > 0
     em alfa 0; CL(0°) = 0 sem controles significa que o AVL não está aplicando a curvatura.

Na primeira falha, o script:
  - salva a saída COMPLETA do AVL em  avl_saida.txt  (a mensagem do erro só mostra o final dela);
  - exporta os arquivos de entrada (.avl, casos) para a pasta  avl_debug/ , para você abrir no AVL
    à mão:  avl352.exe  e depois  LOAD avl_debug\\Prototype.avl , OPER , X .
Me envie o avl_saida.txt (e, se puder, o Prototype.avl) para eu ver o que o AVL reclamou.
"""
import importlib.metadata
import inspect
import os
import sys
import traceback
from pathlib import Path

import avlwrapper
from avlwrapper import Session

import comum
import airfoil_loader as AL

print("0. Ambiente:")
print(f"  Python: {sys.executable}")
try:
    versao = importlib.metadata.version("avlwrapper")
except Exception:
    versao = "?"
print(f"  avlwrapper {versao} em {avlwrapper.__file__}")
try:
    from avlwrapper import Parameter
    campos = inspect.signature(Parameter.__init__).parameters
    print(f"  Parameter aceita: {[c for c in ('constraint', 'setting') if c in campos]}")
except Exception:
    pass
print(f"  forma de rodar o AVL: "
      f"{'get_results (0.1.x)' if hasattr(Session, 'get_results') else 'run_all_cases (>= 0.3.4)' if hasattr(Session, 'run_all_cases') else 'NENHUMA'}")
if hasattr(avlwrapper, "Output"):
    try:
        print(f"  saídas (Output) do avlwrapper: {[m.name for m in avlwrapper.Output]}")
    except Exception:
        pass

try:
    import simulator as SIM
    from simulator import criar_parametro, rodar_caso, montar_sessao, _TRADUCAO
    from prototype import Prototype
    from teste_geometria import construir
    from variables import AIRCRAFT_CONFIG, TAIL_EFETIVA, WING_SECTIONS
except Exception:
    print("\n  ERRO ao importar o MDO (a mensagem abaixo diz o que falta):")
    traceback.print_exc()
    sys.exit(1)

opcoes = SIM._opcoes_avl()
print(f"  saídas pedidas pelo simulator: "
      f"{sorted(m.name for m in getattr(opcoes, 'outputs', []))if opcoes is not None else 'padrão do avlwrapper (todas)'}")

print(f"\nConfiguração: {AIRCRAFT_CONFIG} | empenagem: {TAIL_EFETIVA} | seções da asa: {WING_SECTIONS}")
print(f"Pasta atual: {os.getcwd()}\n")

p, x, _ = construir(AIRCRAFT_CONFIG, TAIL_EFETIVA, WING_SECTIONS)

print("1. Arquivos de perfil usados:")
for af in (p.root_af, p.trans_af, p.tip_af, p.eh_af, p.ev_af, p.cn_af):
    if af:
        caminho = Path(af["dat_path"])
        print(f"  {'existe' if caminho.exists() else 'NÃO EXISTE'}: {caminho}  ->  {caminho.resolve()}")


_detalhado = False


def detalhar_falha(e, proto, geometria, nome, kwargs):
    """Na primeira falha: salva a saída completa do AVL e exporta os arquivos de entrada."""
    global _detalhado
    if _detalhado:
        return
    _detalhado = True
    causa = e if hasattr(e, "output") else getattr(e, "__cause__", None)
    saida = getattr(e, "output", None) or getattr(causa, "output", None)
    if saida:
        Path("avl_saida.txt").write_text(str(saida), encoding="utf-8")
        linhas = str(saida).splitlines()
        print(f"        saída completa do AVL salva em avl_saida.txt ({len(linhas)} linhas). Início:")
        for linha in linhas[:40]:
            print(f"        | {linha}")
        if len(linhas) > 40:
            print(f"        | ... ({len(linhas) - 40} linhas a mais no arquivo)")
    else:
        print("        (o erro não traz a saída do AVL; traceback abaixo)")
        traceback.print_exc()
    try:
        destino = Path("avl_debug")
        destino.mkdir(exist_ok=True)
        montar_sessao(geometry_de(proto, geometria), nome, **kwargs).export_run_files(str(destino))
        print(f"        arquivos de entrada do AVL exportados em {destino.resolve()}")
    except Exception as e2:
        print(f"        (não consegui exportar os arquivos de entrada: {e2!r})")


def geometry_de(proto, tipo):
    return proto.get_geometry(ground_effect=True) if tipo == "solo" else proto.geometry


def faltando(resultado, exigidas):
    """Lista as chaves de `exigidas` ({tabela: [chaves]}) que não existem em `resultado`."""
    falta = []
    for tabela, chaves in exigidas.items():
        try:
            conteudo = resultado[tabela]
        except Exception:
            falta.append(f"tabela '{tabela}'")
            continue
        for chave in chaves:
            try:
                conteudo[chave]
            except Exception:
                falta.append(f"{tabela}['{chave}']")
    return falta


def caso(proto, nome, geometria, exigidas, **kwargs):
    """Roda um caso como o simulator roda e confere as chaves."""
    base = dict(density=1.1, Mach=0.0, velocity=10.0, X_cg=proto.x_cg, Z_cg=proto.z_cg, **kwargs)
    try:
        res = rodar_caso(geometry_de(proto, geometria), nome, **base)[nome]
    except Exception as e:
        resumo = (str(e).splitlines() or [""])[0]
        print(f"  ERRO  caso '{nome}': {type(e).__name__}: {resumo}")
        detalhar_falha(e, proto, geometria, nome, base)
        return False
    falta = faltando(res, exigidas)
    if falta:
        print(f"  FALTAM CHAVES no caso '{nome}': {falta}")
        try:
            print(f"        tabelas disponíveis: {list(res)}")
            for tabela in exigidas:
                print(f"        '{tabela}': {list(res[tabela])[:25]}")
        except Exception:
            pass
        return False
    print(f"  OK    caso '{nome}'  (CLtot = {res['Totals']['CLtot']:.4f})")
    return True


def bateria(proto):
    superficies = {c.superficie: ["cl", "Yle"] for c in proto.checagens_estol}
    elevador = dict(elevator=criar_parametro("elevator", "Cm", 0.0))
    a_ok = caso(proto, "a", "normal",
                {"Totals": ["CLtot", "CDtot", "Cmtot", "elevator"],
                 "StabilityDerivatives": ["Cma", "Cnb"]},
                alpha=0.0, **elevador)
    if a_ok:  # StripForces: uma tabela por superfície (a checagem de estol lê 'cl' e 'Yle')
        strips = rodar_caso(proto.geometry, "a", density=1.1, Mach=0.0, velocity=10.0, X_cg=proto.x_cg,
                            Z_cg=proto.z_cg, alpha=0.0, **elevador)["a"]["StripForces"]
        falta = [f"StripForces['{s}']['{k}']" for s, ks in superficies.items() for k in ks
                 if s not in strips or k not in strips[s]]
        if falta:
            print(f"  FALTAM CHAVES em StripForces: {falta}\n        superfícies disponíveis: {list(strips)}")
            a_ok = False
        else:
            print(f"  OK    StripForces com {list(superficies)}")
    ge_ok = caso(proto, "ge", "solo", {"Totals": ["CLtot", "CDtot"]}, alpha=0.0)
    trim_ok = caso(proto, "trimmed", "normal",
                   {"Totals": ["Alpha"], "StabilityDerivatives": ["Xnp"]},
                   alpha=criar_parametro("alpha", "Cm", 0.0))
    return a_ok and ge_ok and trim_ok


resumo = {}
print("\n2. Aeronave como está, pedindo só as saídas que o MDO lê:")
SIM.USAR_OPCOES_AVL = True
resumo["saídas limitadas"] = bateria(p)

if not resumo["saídas limitadas"]:
    print("\n3. Aeronave como está, com as opções padrão do avlwrapper (todas as saídas):")
    SIM.USAR_OPCOES_AVL = False
    resumo["opções padrão"] = bateria(p)
    SIM.USAR_OPCOES_AVL = True

if not any(resumo.values()):
    print("\n4. Mesma aeronave, todos os perfis iguais (um único .dat):")
    raiz = p.root_af
    uniforme = Prototype(
        **x, motor_z=0.30,
        af_root_data=raiz, af_tip_data=raiz,
        af_trans_data=raiz if WING_SECTIONS == 2 else None,
        af_eh_data=raiz if p.layout.tem_empenagem else None,
        af_ev_data=raiz if p.layout.tem_empenagem else None,
        af_cn_data=raiz if p.layout.usa_perfil_canard else None,
        layout=AIRCRAFT_CONFIG, tail=TAIL_EFETIVA, wing_sections=WING_SECTIONS,
    )
    resumo["perfil único"] = bateria(uniforme)

# ---------------------------------------------------------------------------------------------
print("\n5. Verificação física (CL com os controles em zero):")


def cl_em(proto, alfa):
    t = rodar_caso(proto.geometry, "a", density=1.1, Mach=0.0, velocity=10.0, X_cg=proto.x_cg,
                   Z_cg=proto.z_cg, alpha=float(alfa))["a"]["Totals"]
    return t["CLtot"], t["Cmtot"]


def linha(rotulo, proto):
    try:
        c0, m0 = cl_em(proto, 0)
        c5, _ = cl_em(proto, 5)
    except Exception as e:
        print(f"  {rotulo:<46} ERRO: {type(e).__name__}: {(str(e).splitlines() or [''])[0]}")
        return None
    print(f"  {rotulo:<46} CL(0°) = {c0:+.4f} | CL(5°) = {c5:+.4f} | dCL/dalfa = {(c5 - c0) / 5:.4f}/° | Cm(0°) = {m0:+.4f}")
    return c0, c5


simetrico = AL.airfoils_database_ev[AL.LISTA_EV[0]]
def todos_simetricos():
    return Prototype(
        **x, motor_z=0.30, af_root_data=simetrico, af_tip_data=simetrico,
        af_trans_data=simetrico if WING_SECTIONS == 2 else None,
        af_eh_data=simetrico if p.layout.tem_empenagem else None,
        af_ev_data=simetrico if p.layout.tem_empenagem else None,
        af_cn_data=simetrico if p.layout.usa_perfil_canard else None,
        layout=AIRCRAFT_CONFIG, tail=TAIL_EFETIVA, wing_sections=WING_SECTIONS)


comum.USAR_COPIAS_DAT = True
com_copias = linha("cópias de nome único (como o MDO roda agora)", construir(AIRCRAFT_CONFIG, TAIL_EFETIVA, WING_SECTIONS)[0])
comum.USAR_COPIAS_DAT = False
caminho_orig = linha("caminho original dos perfis (geometry.dat)", construir(AIRCRAFT_CONFIG, TAIL_EFETIVA, WING_SECTIONS)[0])
comum.USAR_COPIAS_DAT = True
simetricos = linha("todos os perfis simétricos (referência)", todos_simetricos())

if com_copias and caminho_orig and simetricos:
    if abs(com_copias[0] - caminho_orig[0]) > 0.02 and abs(caminho_orig[0] - simetricos[0]) < 0.02:
        print("  -> Era isso: pelo caminho original o AVL não usava a curvatura dos perfis (arquivos com o mesmo\n"
              "     nome se sobrescrevem ou o caminho não é achado). As cópias de nome único resolveram.")
    elif abs(com_copias[0] - simetricos[0]) < 0.02:
        print("  -> Mesmo com cópias únicas, o CL em alfa 0 é igual ao do avião simétrico: o AVL não está aplicando\n"
              "     a curvatura dos perfis. Me envie avl_debug/Prototype.avl (e a lista de arquivos de avl_debug/).")
    else:
        print("  -> Os perfis assimétricos estão sendo aplicados (CL em alfa 0 difere do avião simétrico).")
    if (com_copias[1] - com_copias[0]) / 5 < 0.03:
        print("  -> ATENÇÃO: dCL/dalfa muito baixo (esperado ~0.06 a 0.10 por grau): a geometria pode estar errada.")

try:  # sempre deixa os arquivos de entrada do AVL à mão
    destino = Path("avl_debug")
    destino.mkdir(exist_ok=True)
    montar_sessao(p.geometry, "a", density=1.1, Mach=0.0, velocity=10.0, X_cg=p.x_cg, Z_cg=p.z_cg,
                  alpha=5.0).export_run_files(str(destino))
    print(f"\n  arquivos de entrada do AVL (aeronave atual, alfa 5°) exportados em {destino.resolve()}")
except Exception as e:
    print(f"\n  (não consegui exportar os arquivos de entrada: {e!r})")

print(f"\nAjustes de grafia dos parâmetros de Case (None = omitido): {_TRADUCAO or 'nenhum'}")
print("Resumo:", resumo)
if resumo.get("saídas limitadas") is False and resumo.get("opções padrão"):
    print("-> Só as saídas limitadas falharam: me avise, o simulator precisa de outra saída.")
elif resumo.get("saídas limitadas") is False and not any(resumo.values()):
    print("-> O AVL não rodou em nenhuma variante: me envie o avl_saida.txt e o avl_debug/Prototype.avl.")