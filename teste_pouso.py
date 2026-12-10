"""
Testes do cálculo de pouso (seção POUSO do performance.py), sem AVL:
  1. confere o porte vetorizado contra uma tradução literal do laço do código da equipe;
  2. confere a rolagem contra a solução analítica da integral;
  3. confere o comportamento (atrito, peso, bonificação, casos limite);
  4. mostra quanto o atrito muda a distância de pouso de uma aeronave típica.

Uso:  python teste_pouso.py
"""
import math
import sys

import numpy as np

from performance import bonus_pouso, d_pouso, pouso_detalhado, rho, v_estol

falhas = []
P, T = 905.5, 25          # pressão [hPa] e temperatura [°C], como no Simulator
RHO = rho(P, T)


def check(cond, msg):
    print(f"  {'OK    ' if cond else 'FALHA '}{msg}")
    if not cond:
        falhas.append(msg)


def referencia_literal(m, s, clmax, clc, cdc, mu, h_obst, gama_deg=5.0, g=9.81, n=600):
    """Tradução literal do código da equipe (laço for e máscara com NaN)."""
    v_est = math.sqrt(2 * m * g / (RHO * s * clmax))
    h_tr = 0.1512 * v_est ** 2 * (1 - math.cos(math.radians(gama_deg)))
    s_tr = 0.1512 * v_est ** 2 * math.sin(math.radians(gama_deg))
    s_desc = (h_obst - h_tr) / math.tan(math.radians(gama_deg))
    v_fit = np.linspace(0, 1.5 * v_est, n)     # grade maior que V_estol: a máscara descarta o excesso
    a_p = np.zeros(n)
    for k in range(n):
        lift = 0.5 * RHO * v_fit[k] ** 2 * s * clc
        drag = 0.5 * RHO * v_fit[k] ** 2 * s * cdc
        a_p[k] = (-drag - mu * (m * g - lift)) / m
    mask = v_fit <= v_est
    v_pouso = v_fit.copy()
    a_pouso = a_p.copy()
    v_pouso[~mask] = np.nan
    a_pouso[~mask] = np.nan
    dv2 = np.abs(np.diff(v_pouso ** 2))
    ds2 = dv2 / (2 * np.abs(a_pouso[1:]))
    ds2[np.isnan(ds2)] = 0
    return s_desc, s_tr, ds2.sum()


def rolagem_analitica(m, s, v0, clc, cdc, mu, g=9.81):
    """∫ V dV / |a(V)| com a(V) = -(A V² + B)/m  ->  (m / 2A) ln((A V0² + B) / B)."""
    A = 0.5 * RHO * s * (cdc - mu * clc)
    B = mu * m * g
    return m * v0 ** 2 / (2 * B) if abs(A) < 1e-12 else m / (2 * A) * math.log((A * v0 ** 2 + B) / B)


# aeronave de teste: 12 kg, S = 0.75 m², CLmax 1.4, CL/CD na corrida 0.6 / 0.05, obstáculo de 0,9 m
M, S, CLMAX, CLC, CDC, H = 12.0, 0.75, 1.4, 0.6, 0.05, 0.9
VEST = v_estol(P, T, M, S, CLMAX)

print("1. Porte vetorizado x tradução literal do código da equipe:")
for mu in (0.03, 0.15, 0.4):
    r = pouso_detalhado(P, T, M, S, CLC, CLMAX, CDC, mu=mu, h_obst=H)
    desc, tr, rol = referencia_literal(M, S, CLMAX, CLC, CDC, mu, H)
    check(abs(r["d_desc"] - desc) < 1e-9 and abs(r["d_tr"] - tr) < 1e-9, f"mu={mu}: transição e descida iguais")
    # a grade do literal é maior que V_estol, então a de rolagem não coincide ponto a ponto: 1% basta
    check(abs(r["d_rol"] - rol) / rol < 0.01, f"mu={mu}: rolagem {r['d_rol']:.1f} m x {rol:.1f} m (literal)")

print("\n2. Rolagem x solução analítica:")
for mu in (0.03, 0.15, 0.4):
    r = pouso_detalhado(P, T, M, S, CLC, CLMAX, CDC, mu=mu, h_obst=H)
    ana = rolagem_analitica(M, S, r["v_estol"], CLC, CDC, mu)
    check(abs(r["d_rol"] - ana) / ana < 0.01, f"mu={mu}: {r['d_rol']:.1f} m (numérico) x {ana:.1f} m (analítico)")

print("\n3. Comportamento:")
r1 = pouso_detalhado(P, T, M, S, CLC, CLMAX, CDC, mu=0.1, h_obst=H)
r2 = pouso_detalhado(P, T, M, S, CLC, CLMAX, CDC, mu=0.3, h_obst=H)
check(r2["d_rol"] < r1["d_rol"], "mais atrito -> rolagem menor")
check(pouso_detalhado(P, T, M + 4, S, CLC, CLMAX, CDC, mu=0.1, h_obst=H)["d_rol"] > r1["d_rol"], "mais peso -> rolagem maior")
check(pouso_detalhado(P, T, M, S, CLC, CLMAX + 0.3, CDC, mu=0.1, h_obst=H)["v_estol"] < r1["v_estol"], "mais CLmax -> estol menor")
check(abs(r1["total"] - (r1["d_desc"] + r1["d_tr"] + r1["d_rol"])) < 1e-9, "total = descida + transição + rolagem")
check(abs(d_pouso(P, T, M, S, CLC, CLMAX, CDC, mu=0.1, h_obst=H) - r1["total"]) < 1e-12, "d_pouso() = total do pouso_detalhado()")
check(pouso_detalhado(P, T, M, S, CLC, CLMAX, CDC, mu=0.1, h_obst=0.0)["d_desc"] == 0.0, "obstáculo baixo: descida nunca negativa")
check(math.isinf(pouso_detalhado(P, T, M, S, 3.0, CLMAX, CDC, mu=0.1, h_obst=H)["total"]),
      "sustentação maior que o peso na corrida: nunca para (inf), sem erro")

print("\n   Bonificação (Bpo = 2 x EE, só se parar antes de 100 m):")
check(bonus_pouso(1.5, 99.9) == 3.0, "99,9 m com EE = 1,5 -> 3,0")
check(bonus_pouso(1.5, 100.0) == 0.0, "100 m exatos não é 'antes de 100 m' -> 0")
check(bonus_pouso(1.5, math.inf) == 0.0, "nunca para -> 0")
check(bonus_pouso(2.0, 50.0, d_max=60.0, fator=3.0) == 6.0, "limite e fator configuráveis")

print(f"\n4. Quanto o atrito importa (mesma aeronave: 12 kg, estol {VEST:.1f} m/s):")
print(f"   {'mu':>5} {'rolagem [m]':>12} {'total [m]':>10}  bonificação")
for mu in (0.03, 0.05, 0.10, 0.15, 0.20, 0.30, 0.50):
    r = pouso_detalhado(P, T, M, S, CLC, CLMAX, CDC, mu=mu, h_obst=H)
    print(f"   {mu:>5.2f} {r['d_rol']:>12.1f} {r['total']:>10.1f}  {'SIM' if r['total'] < 100 else 'não'}")

print("\nRESULTADO:", "TUDO OK" if not falhas else f"{len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)