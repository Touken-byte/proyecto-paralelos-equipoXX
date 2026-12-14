p = "juego/guardianes.py"
s = open(p, encoding="utf-8").read()

def cambiar(viejo, nuevo, nombre):
    global s
    assert s.count(viejo) == 1, "no coincide: " + nombre + " (no se escribio nada)"
    s = s.replace(viejo, nuevo)

BLOQUE = '''CARRERAS_RUTA = "output/carreras.json"
CARRERA = {"activa": False, "idx": 0, "tiempos": [], "acum_ms": 0, "t_ult": None, "ia": None}

def carrera_on():
    return MODO_ESP["id"] == "record" and CARRERA["activa"]

def carrera_iniciar(ia):
    CARRERA.update(activa=True, idx=0, tiempos=[], acum_ms=0, t_ult=None, ia=ia)

def carrera_tick(est, ahora):
    # Cronometro: solo suma con la partida corriendo. Cada cuadro aporta como maximo 100 ms,
    # asi los dialogos y menus bloqueantes no inflan el tiempo.
    if not carrera_on():
        return
    t0 = CARRERA["t_ult"]
    CARRERA["t_ult"] = ahora
    if t0 is None or est["tick"]["pausa"] or est.get("ver_eval") or est.get("evaluacion") is not None:
        return
    CARRERA["acum_ms"] += min(max(0, ahora - t0), 100)

def fmt_tiempo(ms):
    ms = int(ms)
    return f"{ms // 60000:02d}:{ms // 1000 % 60:02d}.{ms % 1000 // 100}"

def cargar_carreras():
    import json
    try:
        with open(CARRERAS_RUTA, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("carreras"), list):
            return d
    except Exception:
        pass
    return {"version": 1, "carreras": []}

def carrera_fin_nivel(est, ev):
    # Se llama una vez por nivel terminado. Pierdes: se descarta el intento. Ganas: se guarda el tiempo.
    import json, time
    est["record_msg"] = ""
    cumplida = str(ev.get("titulo", "")).startswith("MISION CUMPLIDA") and not est.get("derrota")
    ms = CARRERA["acum_ms"]
    CARRERA["acum_ms"] = 0; CARRERA["t_ult"] = None
    if not cumplida:
        return
    CARRERA["tiempos"].append(ms)
    CARRERA["idx"] += 1
    if CARRERA["idx"] < len(NIVELES):
        return
    total = sum(CARRERA["tiempos"])
    d = cargar_carreras()
    mejor = min((c.get("total_ms", 0) for c in d["carreras"]), default=None)
    d["carreras"].append(dict(
        fecha=time.strftime("%Y-%m-%d %H:%M"), total_ms=total, ia=CARRERA["ia"] or "dos",
        niveles=[dict(id=nv["id"], nombre=nv["nombre"], zona=nv["zona"], ms=t)
                 for nv, t in zip(NIVELES, CARRERA["tiempos"])]))
    try:
        os.makedirs(os.path.dirname(CARRERAS_RUTA) or ".", exist_ok=True)
        with open(CARRERAS_RUTA, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    if mejor is None or total < mejor:
        est["record_msg"] = "Nuevo récord"
    CARRERA["activa"] = False

def carrera_hud(pantalla, vista_w):
    if not carrera_on():
        return
    f = pygame.font.Font(None, 30)
    t1 = f.render(f"Nivel {CARRERA['idx'] + 1}/{len(NIVELES)}   {fmt_tiempo(CARRERA['acum_ms'])}", True, (255, 230, 120))
    t2 = f.render("Total " + fmt_tiempo(sum(CARRERA["tiempos"]) + CARRERA["acum_ms"]), True, (255, 255, 255))
    r = pygame.Rect(0, 0, max(t1.get_width(), t2.get_width()) + 20, 56)
    r.midtop = (vista_w // 2, 6)
    marco_dorado(pantalla, r)
    pantalla.blit(t1, (r.x + 10, r.y + 6))
    pantalla.blit(t2, (r.x + 10, r.y + 30))

'''

# 1) Funciones nuevas, antes del selector de modos especiales
cambiar('def seleccionar_modo_especial(pantalla, fuente):',
        BLOQUE + 'def seleccionar_modo_especial(pantalla, fuente):', "insertar bloque")

# 2) Descripcion en el menu
cambiar('"Mismo mapa y misma semilla siempre: consigue la mejor puntuación en un nivel."',
        '"Carrera completa: todos los niveles en orden, contra el cronómetro."', "descripcion")

# 3) registrar_record delega en la carrera
cambiar('    est["record_msg"] = ""\n    if MODO_ESP["id"] not in ("record", "desafio")',
        '    est["record_msg"] = ""\n    if MODO_ESP["id"] == "record":\n        carrera_fin_nivel(est, ev)\n        return\n    if MODO_ESP["id"] not in ("record", "desafio")',
        "registrar_record")

# 4) Menu: sin selector de nivel en record, e inicio de carrera
cambiar('                    if m is not None:\n                        k = seleccionar_nivel(pantalla, fuente)\n',
        '                    if m is not None:\n                        k = 0 if me == "record" else seleccionar_nivel(pantalla, fuente)\n',
        "menu nivel")
cambiar('                            MODO_ESP["id"] = me\n                            return True',
        '                            MODO_ESP["id"] = me\n                            if me == "record":\n                                carrera_iniciar(MODO["ia"])\n                            return True',
        "menu inicio")

# 5) Avanzar de nivel en carrera: basta con cumplir (1 estrella)
cambiar('def puede_siguiente(est):\n',
        'def puede_siguiente(est):\n    if carrera_on():\n        _ev = est.get("evaluacion") or {}\n        return (not est.get("derrota") and str(_ev.get("titulo", "")).startswith("MISION CUMPLIDA")\n                and CARRERA["idx"] < len(NIVELES))\n',
        "puede_siguiente")

# 6) Reiniciar descarta el intento
cambiar('    def reiniciar():\n',
        '    def reiniciar():\n        CARRERA["acum_ms"] = 0; CARRERA["t_ult"] = None\n', "reiniciar")

# 7) Cronometro en el bucle principal y HUD
cambiar('        ahora = pygame.time.get_ticks()\n        tk = est["tick"]\n        if tk["res"] is None:',
        '        ahora = pygame.time.get_ticks()\n        carrera_tick(est, ahora)\n        tk = est["tick"]\n        if tk["res"] is None:',
        "bucle")
cambiar('        cuenta_grande(pantalla, est, vista_w)\n',
        '        cuenta_grande(pantalla, est, vista_w)\n        carrera_hud(pantalla, vista_w)\n', "hud")

# 8) Panel final: en record solo "Nuevo récord", sin texto de relleno
cambiar('    if MODO_ESP["id"] in ("record", "desafio"):\n        centrado(est.get("record_msg") or "Solo cuenta si cumples la misión.",',
        '    if MODO_ESP["id"] in ("record", "desafio") and est.get("record_msg"):\n        centrado(est["record_msg"],', "panel final")

open(p, "w", encoding="utf-8").write(s)
print("ok")
