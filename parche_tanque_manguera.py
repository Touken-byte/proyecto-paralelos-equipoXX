#!/usr/bin/env python3
"""Fase 2: la manguera (G) tiene su propio tanque (est["agua_g"]); la mochila sigue con est["agua"]."""
import sys
ruta = "juego/guardianes.py"
s = open(ruta, encoding="utf-8").read()
assert "agua_g" not in s, "la Fase 2 ya parece aplicada"
assert "_EQ_CACHE" in s, "primero hay que aplicar parche_equipo_visual.py"

def cambiar(viejo, nuevo, veces=1):
    global s
    assert s.count(viejo) == veces, "no coincide (%d de %d): %s" % (s.count(viejo), veces, viejo.strip()[:70])
    s = s.replace(viejo, nuevo)

# 1) capacidad del tanque de la manguera
cambiar('''def tanque_max():
    return TANQUE_DESAFIO if MODO_ESP["id"] == "desafio" else TANQUE_BASE
''', '''def tanque_max():
    return TANQUE_DESAFIO if MODO_ESP["id"] == "desafio" else TANQUE_BASE

TANQUE_G_BASE = 8            # cargas de la manguera (tanque propio, aparte de la mochila)
TANQUE_G_DESAFIO = 4         # Desafío: manguera reducida

def tanque_g_max():
    return TANQUE_G_DESAFIO if MODO_ESP["id"] == "desafio" else TANQUE_G_BASE
''')

# 2) memoria de que focos pendientes salieron de la manguera (para devolver la carga al tanque correcto)
cambiar('_EQ = {"id": None, "eq": None, "pv": set()}', '_EQ = {"id": None, "eq": None, "pv": set(), "g": set()}')
cambiar('_EQ["id"] = id(est); _EQ["eq"] = None; _EQ["pv"] = set()', '_EQ["id"] = id(est); _EQ["eq"] = None; _EQ["pv"] = set(); _EQ["g"] = set()')
cambiar('    _EQ["pv"].update(obj)\n', '    _EQ["pv"].update(obj)\n    if tipo == "G":\n        _EQ["g"].update(obj)\n')
cambiar('    _EQ["pv"] = set(act)\n', '    _EQ["pv"] = set(act)\n    _EQ["g"] &= act\n')

# 3) tanque propio al empezar la partida
cambiar('est["agua"] = tanque_max(); est["t_cf"] = -99999;', 'est["agua"] = tanque_max(); est["agua_g"] = tanque_g_max(); est["t_cf"] = -99999;')

# 4) tecla G (jugador o IA): consume del tanque de la manguera
cambiar('''        if est["agua"] <= 0:
            est["msg"] = "Tanque vacío: recárgalo junto al río"; return
        ya = {''', '''        if est["agua_g"] <= 0:
            est["msg"] = "Manguera sin agua: recárgala junto al río"; return
        ya = {''')
cambiar('cand = cand[:min(MANGUERA_MAX, est["agua"])]', 'cand = cand[:min(MANGUERA_MAX, est["agua_g"])]')
cambiar('est["pend"].append(("APAGAR", x, y)); est["agua"] -= 1', 'est["pend"].append(("APAGAR", x, y)); est["agua_g"] -= 1')
cambiar('''!= "listo" or est["agua"] < minimo:''', '''!= "listo" or est["agua_g"] < minimo:''')

# 5) Backspace: devuelve la carga al tanque del que salio
cambiar('''                    t_, _, _ = est["pend"].pop()
                    if t_ == "APAGAR":
                        est["agua"] = min(tanque_max(), est["agua"] + 1)
''', '''                    t_, _bk_x, _bk_y = est["pend"].pop()
                    if t_ == "APAGAR":
                        if (_bk_x, _bk_y) in _EQ["g"]:
                            _EQ["g"].discard((_bk_x, _bk_y))
                            est["agua_g"] = min(tanque_g_max(), est["agua_g"] + 1)
                        else:
                            est["agua"] = min(tanque_max(), est["agua"] + 1)
''')

# 6) apoyo de la veterinaria: +2 al tanque que este mas vacio (en proporcion)
cambiar('''    est["agua"] = min(tanque_max(), est["agua"] + 2)
    est["vida"]["b"]''', '''    if est["agua_g"] / max(1, tanque_g_max()) < est["agua"] / max(1, tanque_max()):
        est["agua_g"] = min(tanque_g_max(), est["agua_g"] + 2)
    else:
        est["agua"] = min(tanque_max(), est["agua"] + 2)
    est["vida"]["b"]''')
cambiar('est["agua"] <= ia_param("apoyo_agua")', 'min(est["agua"], est["agua_g"]) <= ia_param("apoyo_agua")', 2)

# 7) rio: recarga los dos tanques
cambiar('and est["agua"] < tanque_max() and ahora - est["t_rec"] >= RECARGA_MS:',
        'and (est["agua"] < tanque_max() or est["agua_g"] < tanque_g_max()) and ahora - est["t_rec"] >= RECARGA_MS:')
cambiar('''                est["agua"] += 1; est["t_rec"] = ahora
''', '''                if est["agua"] < tanque_max():
                    est["agua"] += 1
                if est["agua_g"] < tanque_g_max():
                    est["agua_g"] += 1
                est["t_rec"] = ahora
''')

# 8) barra de estado
cambiar("Agua {est['agua']}/{tanque_max()}  ", "Agua {est['agua']}/{tanque_max()}  Mang {est['agua_g']}/{tanque_g_max()}  ")

# 9) textos del cuaderno (opcionales: si no coinciden solo avisa)
for viejo, nuevo in (
    ('"El tanque tiene 6 cargas y se recarga junto al río."', '"La mochila tiene su propio tanque de 6 cargas, aparte del de la manguera. Se recarga junto al río."'),
    ('"Apunta a varios focos cercanos a la vez y gasta una carga de agua por foco."', '"Apunta a varios focos cercanos a la vez y gasta una carga de su tanque propio (8) por foco. Se recarga junto al río."'),
    ('le da +2 de agua y +15 de vida."', 'le da +2 de agua (al tanque más vacío) y +15 de vida."'),
):
    if s.count(viejo) == 1:
        s = s.replace(viejo, nuevo)
    else:
        print("aviso: no cambié un texto del cuaderno:", viejo[:40])

open(ruta, "w", encoding="utf-8").write(s)
print("OK: tanque propio de la manguera aplicado")
