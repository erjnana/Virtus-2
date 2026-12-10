from scipy import *
from scipy.integrate import quad
from scipy.optimize import root_scalar
from math import *
import matplotlib.pyplot as plt
import numpy as np
from variables import *

'''
Módulo que inclui todos os cálculos de desempenho necessários à otimização do modelo
'''

def alt(p, t):
    alti= (288.15/0.0065)*(1-((p/1013.25)/((t+273.15)/288.15))**0.234959)
    return alti

def rho(p, t):
    #alti=1500
    alti= alt(p,t)
    rho= 1.2250177777777773-0.00011760273526795266*alti+4.359717577108174e-9*(alti)**2-9.65009064952006e-14*alti**3
    return rho

def tracd(p, t, v, pot):
    trac600= (37.3458 - 0.7823*v - 0.018*(v**2))*(rho(p,t)/rho(p=1013.25, t=15))
    trac650= (42.2297 - 1.2787*v - 0.0098*(v**2))*(rho(p,t)/rho(p=1013.25, t=15))
    if pot >= 600 and pot <= 650:
        tracd= (trac600*(650-pot) + trac650*(pot-600))/50
    return tracd

def tracr(cld ,cdd , m):
    #Calcula tração requerida
    tracr= m*9.81*(cdd/cld)
    return tracr

def q(p, t, v):
    #Calcula pressão dinâmica
    dens= rho(p,t)
    q= (dens*v**2)/2
    return q

def lift(p, t, v, s, cl):
    #Calcula sustentação
    qp= q(p, t, v)
    lift= qp*s*cl
    return lift

def drag(p, t, v, s, cd):
    #Calcula arrasto
    qp= q(p, t, v)
    drag= qp*s*cd
    return drag

def v_estol(p, t, m, s, clmax, g=9.81):
    #Calcula velocidade de estol
    dens= rho(p,t)
    v_estol= sqrt(abs((2*m*g)/(dens*s*clmax)))
    return v_estol

def fric(p, t, m, s, clc, clmax, v, g= 9.81, mu= 0.03):
    #Calcula força de atrito no solo
    if v <= 1.2*v_estol(p, t, m, s, clmax, g=9.81):
        lift_c= lift(p, t, v, s, clc)
        fric= mu*(m*g-lift_c)
    else:
        fric= 0
    return fric

def acel_dec(p, t, v, m, s, clc, clmax, cdc, pot, g= 9.81, mu= 0.03):
    #Calcula aceleração na decolagem
    tracdisp= tracd(p,t,v,pot)
    atrito= fric(p, t, m, s, clc, clmax, v, g= 9.81, mu= 0.03)
    dragc= drag(p, t, v, s, cdc)
    acel_dec= (tracdisp-dragc-atrito)/m
    return acel_dec

def f_d_sol(v, p, t, m, s, clc, clmax, cdc, pot, g= 9.81, mu= 0.03):
    #Calcula a função para integração da distância de solo
    f= v/acel_dec(p, t, v, m, s, clc, clmax, cdc, pot, g, mu)
    return f

def d_sol(p, t, v, m, s, clc, clmax, cdc, pot, g= 9.81, mu= 0.03):
    #Calcula distância de solo
    v_est= v_estol(p, t, m, s, clmax, g)
    v_decol= 1.2*v_est
    d_sol, d_sol_res= quad(f_d_sol, 0, v_decol, args=(p, t, m, s, clc, clmax, cdc, pot, g, mu), limit= 100)
    return d_sol

def d_rot(p, t, m, s, clmax, g= 9.81):
    #Calcula distância de rotação
    v_est= v_estol(p, t, m, s, clmax, g)
    d_rot= 1.2*v_est/3
    return d_rot

def r_trans(p, t, m, s, clmax, g= 9.81, n= 1.2):
    #Calcula raio de transição
    v_est= v_estol(p, t, m, s, clmax, g)
    r_trans= (1.15*v_est)**2/(g*(n-1))
    return r_trans

def g_cl(p, t, m, s, clmax, cdt, pot, g=9.81):
    #Calcula ângulo onde a transição termina
    v_est= v_estol(p, t, m, s, clmax, g)
    tracdisp= tracd(p, t, v_est,pot)
    drag_t= drag(p, t, v_est, s, cdt)
    g_cl= (tracdisp-drag_t)/(m*g) #em rad
    return g_cl

def h_trans(p, t, m, s, clmax, cdt, pot, g= 9.81, n= 1.2):
    #Calcula altura de transição
    r_t= r_trans(p, t, m, s, clmax, g, n)
    g_cl_rad= g_cl(p, t, m, s, clmax, cdt, pot, g)
    ht= r_t*(1-cos(g_cl_rad))
    return ht

def f_g_tr(gamma, p, t, m, s, clmax, g= 9.81, n= 1.2):
    #Cálculo da função para encontrar o ângulo de transição
    r_t= r_trans(p, t, m, s, clmax, g, n)
    f= h_decol- (r_t*(1-cos(gamma)))
    return f

def g_tr(gamma, p, t, m, s, clmax, g= 9.81, n= 1.2):
    #Calcula ângulo de transição
    g_tr= root_scalar(f_g_tr, args= (p, t, m, s, clmax, g, n), method='bisect', bracket=[0,pi/4])
    if g_tr.flag == 'converged':
        result = g_tr.root #em radianos
    else:
        print('g_tr não convergiu, continuando assim mesmo')
        result = g_tr.root
    return result

def d_trans(p, t, m, s, clmax, cdt, pot, g= 9.81, n= 1.2, gamma=0):
    #Calcula distância de transição
    h_t= h_trans(p, t, m, s, clmax, cdt, pot, g, n)
    r_t= r_trans(p, t, m, s, clmax, g, n)
    if h_t < h_decol:
        gamma_cl= g_cl(p, t, m, s, clmax, cdt, pot, g)
        d_t= r_t*sin(gamma_cl)
    else:
        gamma_tr= g_tr(gamma, p, t, m, s, clmax, g, n)
        d_t= r_t*sin(gamma_tr)
    return d_t

def d_sub(p, t, m, s, clmax, cdt, pot, g= 9.81, n= 1.2 ):
    #Calcula distância de subida
    h_t= h_trans(p, t, m, s, clmax, cdt, pot, g, n)
    gamma_cl= g_cl(p, t, m, s, clmax, cdt, pot, g)
    if h_t < h_decol:
        d_sub= (h_decol-h_t)/tan(gamma_cl)
    else:
        d_sub= 0
    return d_sub

def d_decol(p, t, v, m, s, clc, clmax, cdc, cdt, pot, g= 9.81, mu= 0.03, n= 1.2, gamma= 0):
    #Calcula distância total de decolagem
    dist_solo= d_sol(p, t, v, m, s, clc, clmax, cdc, pot, g, mu)
    dist_rot= d_rot(p, t, m, s, clmax, g)
    dist_trans= d_trans(p, t, m, s, clmax, cdt, pot, g, n, gamma)
    dist_sub= d_sub(p, t, m, s, clmax, cdt, pot, g, n)
    dist_decol= dist_solo + dist_rot + dist_trans + dist_sub
    return dist_decol

def f_mtow(m, p, t, v, s, clc, clmax, cdc, cdt, pot, g= 9.81, mu= 0.03, n= 1.2, gamma= 0):
    #Cálculo da função para encontrar o MTOW
    f= c_pista - d_decol(p, t, v, m, s, clc, clmax, cdc, cdt, pot, g, mu, n, gamma)
    return f

def mtow(p, t, v, m, s, clc, clmax, cdc, cdt, pot, g= 9.81, mu= 0.03, n= 1.2, gamma= 0):
    #Calcula MTOW
    #Usa método de bisecção para encontrar raiz da função f_mtow
    f_low = f_mtow(5, p, t, v, s, clc, clmax, cdc, cdt, pot, g, mu, n, gamma)
    f_high = f_mtow(20, p, t, v, s, clc, clmax, cdc, cdt, pot, g, mu, n, gamma)
    #if f_low * f_high < 0:
    mtow = root_scalar(f_mtow, args= (p, t, v, s, clc, clmax, cdc, cdt, pot, g, mu, n, gamma), method='bisect', bracket=[5,30])
    result = mtow.root
    # elif f_low > 0 and f_high > 0:
    #     # Can take off with more mass, return max
    #     result = 20
    # elif f_low < 0 and f_high < 0:
    #     # Can't take off even with min mass, return 0
    #     result = 0
    # else:
    #     # Edge case, return midpoint or something
    #     result = 12.5
    return result

#def mtow():

# ============================================================
# POUSO (regulamento 2026): bonificação na pontuação final
# ============================================================
# Se a aeronave pousar e parar completamente antes de D_POUSO_MAX, recebe Bpo = BONUS_POUSO_FATOR x EE
# (EE = carga paga / peso vazio). Não é restrição da otimização e não entra no PVOO.
# Constantes (GAMA_POUSO, H_OBST_POUSO, MU_POUSO...) ficam no variables.py.
#
# Distância de pouso = descida + transição + rolagem:
#   transição: arredondamento do ângulo de descida até a trajetória horizontal;
#   descida:   reta ao ângulo de descida, da altura do obstáculo até o início da transição;
#   rolagem:   da velocidade de toque (a de estol) até parar, por Torricelli em cada intervalo
#              de velocidade, com sustentação e arrasto da corrida (efeito solo) e atrito.

def h_tr_pouso(p, t, m, s, clmax, g= 9.81, gama= GAMA_POUSO, k_tr= K_TRANSICAO_POUSO):
    #Calcula altura da transição do pouso
    v_est= v_estol(p, t, m, s, clmax, g)
    h_tr= k_tr*(v_est**2)*(1-cos(radians(gama)))
    return h_tr

def d_trans_pouso(p, t, m, s, clmax, g= 9.81, gama= GAMA_POUSO, k_tr= K_TRANSICAO_POUSO):
    #Calcula distância horizontal da transição do pouso
    v_est= v_estol(p, t, m, s, clmax, g)
    d_tr= k_tr*(v_est**2)*sin(radians(gama))
    return d_tr

def d_desc_pouso(p, t, m, s, clmax, g= 9.81, gama= GAMA_POUSO, h_obst= H_OBST_POUSO, k_tr= K_TRANSICAO_POUSO):
    #Calcula distância de descida (altura do obstáculo até o início da transição); nunca negativa
    h_tr= h_tr_pouso(p, t, m, s, clmax, g, gama, k_tr)
    d_desc= max(0, (h_obst-h_tr)/tan(radians(gama)))
    return d_desc

def d_rol_pouso(p, t, m, s, clc, clmax, cdc, g= 9.81, mu= MU_POUSO, n_pontos= 600):
    #Calcula distância de rolagem e parada, de 0 até a velocidade de estol
    #Desaceleração: a = (-arrasto - mu*(peso - sustentação))/m; se nunca desacelera, devolve inf
    v_est= v_estol(p, t, m, s, clmax, g)
    dens= rho(p, t)
    v= np.linspace(0, v_est, n_pontos)
    liftc= 0.5*dens*v**2*s*clc
    dragc= 0.5*dens*v**2*s*cdc
    acel= (-dragc-mu*(m*g-liftc))/m
    desacel= -acel[1:]
    if np.any(desacel <= 0):
        return float('inf')
    dv2= np.abs(np.diff(v**2))
    return float(np.sum(dv2/(2*desacel)))

def pouso_detalhado(p, t, m, s, clc, clmax, cdc, g= 9.81, mu= MU_POUSO, gama= GAMA_POUSO, h_obst= H_OBST_POUSO, k_tr= K_TRANSICAO_POUSO):
    #Calcula as parcelas da distância de pouso (descida, transição e rolagem) e o total
    d_desc= d_desc_pouso(p, t, m, s, clmax, g, gama, h_obst, k_tr)
    d_tr= d_trans_pouso(p, t, m, s, clmax, g, gama, k_tr)
    d_rol= d_rol_pouso(p, t, m, s, clc, clmax, cdc, g, mu)
    return {
        'v_estol': v_estol(p, t, m, s, clmax, g),
        'h_tr': h_tr_pouso(p, t, m, s, clmax, g, gama, k_tr),
        'd_desc': d_desc,
        'd_tr': d_tr,
        'd_rol': d_rol,
        'total': d_desc + d_tr + d_rol,
    }

def d_pouso(p, t, m, s, clc, clmax, cdc, g= 9.81, mu= MU_POUSO, gama= GAMA_POUSO, h_obst= H_OBST_POUSO, k_tr= K_TRANSICAO_POUSO):
    #Calcula distância total de pouso, do obstáculo até a parada
    return pouso_detalhado(p, t, m, s, clc, clmax, cdc, g, mu, gama, h_obst, k_tr)['total']

def bonus_pouso(ee, d, d_max= D_POUSO_MAX, fator= BONUS_POUSO_FATOR):
    #Calcula a bonificação de pouso: fator x EE se a aeronave parar completamente antes de d_max
    return fator*ee if d < d_max else 0.0

if __name__ == '__main__':
    print(alt(905,25))
    print(rho(1013,26))
    print(tracd(1013,26,8,601))
    #print(v_estol(10,1013,26,0.8,2.04,9.81))
    #print(d_sol(1013,26,10,10,0.8,1.2,2.04,0.2))
    #print(g_tr(0,1013,26,10,0.8,2.04,9.81,1.2))
    #print(d_trans(1013, 26, 10, 0.8, 2.04, 0.2))
    #print(d_sub(1013, 26, 10, 0.8, 2.04, 0.2))
    #print(d_decol(1013, 26, 10, 10.6, 0.8, 1.2, 2.04, 0.2, 0.3))
    print(mtow(1013, 26, 10, 20, 0.8, 1.2, 2.04, 0.2, 0.3, 601))
    print(pouso_detalhado(1013, 26, 12, 0.8, 0.6, 1.4, 0.05))