p = "juego/guardianes.py"
s = open(p, encoding="utf-8").read()

def cambiar(viejo, nuevo, nombre):
    global s
    assert s.count(viejo) == 1, "no coincide: " + nombre + " (no se escribio nada)"
    s = s.replace(viejo, nuevo)

BLOQUE = r'''PTS_CELDA = 1            # puntos del bombero por celda en llamas apagada (provisional)
PTS_ANIMAL = 20          # puntos de la veterinaria por animal rescatado (provisional)
DESAFIO_FOCO_MS = 25000  # cada cuanto aparece un foco nuevo (tiempo de juego real)
DUELOS_RUTA = "output/duelos.json"
# Mapa propio del desafio. Reutiliza el id "yacuiba" solo para las tablas de dialogos; el mapa sale de n y semilla_mapa.
NIVEL_DESAFIO = dict(id="yacuiba", zona=1, nombre="Valle del Desafío", n=96, semilla_mapa=2026, focos=2,
                     semilla=2026, viento_ang=45.0, viento_fuerza=0.7, animales=30,
                     dialogos="medio", dificultad=2)
DESAFIO = {"min": 5, "acum_ms": 0, "t_ult": None, "celdas": 0, "sig_foco": None, "rng": random.Random()}

def desafio_reset():
    DESAFIO.update(acum_ms=0, t_ult=None, celdas=0, sig_foco=None)

def desafio_puntos(est):
    pb = DESAFIO["celdas"] * PTS_CELDA
    pv = sum(1 for a in est["animales"] if a[2] == "salvo") * PTS_ANIMAL
    return pb, pv

def desafio_contar(est, envio):
    # El bombero suma por cada orden de apagado sobre una celda que de verdad esta en llamas.
    if MODO_ESP["id"] != "desafio":
        return
    n = est["n"]
    for tipo, x, y in envio:
        if tipo == "APAGAR" and 0 <= x < n and 0 <= y < n and est["estado"][y * n + x] == 2:
            DESAFIO["celdas"] += 1

def desafio_nuevo_foco(est):
    # Enciende un parche de 3x3 lejos del refugio, escribiendolo en el archivo del mapa del motor.
    n = est["n"]
    e = est["estado"]
    rx, ry, rw, rh = est["refugio"]
    cx, cy = rx + rw // 2, ry + rh // 2
    cand = [i for i in range(n * n)
            if e[i] == 1 and 2 <= i % n < n - 2 and 2 <= i // n < n - 2
            and abs(i % n - cx) + abs(i // n - cy) > 25]
    if not cand:
        return False
    c = DESAFIO["rng"].choice(cand)
    x0, y0 = c % n, c // n
    cambios = [(y0 + dy) * n + (x0 + dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1)
               if e[(y0 + dy) * n + (x0 + dx)] == 1]
    try:
        with open(MAPA_JUEGO, "r+b") as f:
            hdr = f.read(8)
            if hdr[:4] != b"FIRE" or int.from_bytes(hdr[4:8], "little") != n:
                return False
            for i in cambios:
                f.seek(8 + i)
                f.write(bytes([2]))
    except Exception:
        return False
    nuevo = bytearray(e)
    for i in cambios:
        nuevo[i] = 2
    est["estado"] = nuevo
    est["msg"] = "¡Nuevo foco de incendio!"
    try:
        sonar("alerta_avanzada")
    except Exception:
        pass
    return True

def desafio_tick(est, ahora):
    # Reloj del duelo, focos nuevos y fin por tiempo. Devuelve True si cambio el mapa (hay que redibujar).
    if MODO_ESP["id"] != "desafio" or est.get("ver_eval"):
        return False
    D = DESAFIO
    t0 = D["t_ult"]
    D["t_ult"] = ahora
    if t0 is None or est["tick"]["pausa"]:
        return False
    D["acum_ms"] += min(max(0, ahora - t0), 100)
    if D["acum_ms"] >= D["min"] * 60000:
        est["ver_eval"] = True
        acc = desafio_pantalla_final(pygame.display.get_surface(), est)
        est["accion_fin"] = {"otra": "reintentar", "menu": "menu", "salir": "salir"}.get(acc, "menu")
        D["t_ult"] = None
        est["tick"]["t_fin"] = pygame.time.get_ticks()
        return False
    if D["sig_foco"] is None:
        D["sig_foco"] = D["acum_ms"] + DESAFIO_FOCO_MS
    sin_fuego = est["estado"].count(2) == 0
    if est["tick"]["res"] is None and (sin_fuego or D["acum_ms"] >= D["sig_foco"]):
        D["sig_foco"] = D["acum_ms"] + DESAFIO_FOCO_MS
        return desafio_nuevo_foco(est)
    return False

def desafio_hud(pantalla, est, vista_w):
    if MODO_ESP["id"] != "desafio":
        return
    rest = max(0, DESAFIO["min"] * 60000 - DESAFIO["acum_ms"])
    pb, pv = desafio_puntos(est)
    f = pygame.font.Font(None, 30)
    col = (255, 90, 90) if rest < 30000 else (255, 230, 120)
    t1 = f.render(f"Tiempo {rest // 60000:02d}:{rest // 1000 % 60:02d}", True, col)
    t2 = f.render(f"Bombero {pb}   Veterinaria {pv}", True, (255, 255, 255))
    r = pygame.Rect(0, 0, max(t1.get_width(), t2.get_width()) + 20, 56)
    r.midtop = (vista_w // 2, 6)
    marco_dorado(pantalla, r)
    pantalla.blit(t1, (r.x + 10, r.y + 6))
    pantalla.blit(t2, (r.x + 10, r.y + 30))

def desafio_guardar(ganador, pb, pv, ruleta):
    import json, time
    try:
        with open(DUELOS_RUTA, encoding="utf-8") as f:
            d = json.load(f)
        if not (isinstance(d, dict) and isinstance(d.get("duelos"), list)):
            d = {"version": 1, "duelos": []}
    except Exception:
        d = {"version": 1, "duelos": []}
    d["duelos"].append(dict(fecha=time.strftime("%Y-%m-%d %H:%M"), minutos=DESAFIO["min"],
                            bombero=pb, veterinaria=pv,
                            ganador={"b": "bombero", "v": "veterinaria"}.get(ganador, "empate"),
                            ruleta=bool(ruleta), ia=MODO["ia"] or "dos"))
    try:
        os.makedirs(os.path.dirname(DUELOS_RUTA) or ".", exist_ok=True)
        with open(DUELOS_RUTA, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def _ruleta_giro(pantalla, fondo):
    # Ruleta de dos mitades con las caras de los personajes. Devuelve "b", "v" o "salir".
    import math
    w, h = pantalla.get_size()
    cx, cy = w // 2, h // 2 + 30
    R = min(w, h) // 3
    ganador = random.choice(("b", "v"))
    u = random.uniform(30, 150) + (0 if ganador == "b" else 180)
    target = 360 * 5 + (270 - u) % 360
    DUR = 4500
    cols = {"b": (200, 80, 45), "v": (50, 150, 95)}
    caras = {}
    for k in ("b", "v"):
        try:
            caras[k] = pygame.transform.smoothscale(retrato(k, "normal"), (int(R * 0.7), int(R * 0.7)))
        except Exception:
            caras[k] = None
    f_l = pygame.font.Font(None, 70)
    reloj = pygame.time.Clock()
    t0 = pygame.time.get_ticks()
    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return "salir"
        t = min(1.0, (pygame.time.get_ticks() - t0) / DUR)
        theta = target * (1 - (1 - t) ** 3)
        pantalla.blit(fondo, (0, 0))
        for k, a0 in (("b", theta), ("v", theta + 180)):
            pts = [(cx, cy)] + [(cx + R * math.cos(math.radians(a0 + d)), cy + R * math.sin(math.radians(a0 + d)))
                                for d in range(0, 181, 6)]
            pygame.draw.polygon(pantalla, cols[k], pts)
            am = math.radians(a0 + 90)
            fx, fy = cx + 0.55 * R * math.cos(am), cy + 0.55 * R * math.sin(am)
            if caras[k] is not None:
                pantalla.blit(caras[k], caras[k].get_rect(center=(fx, fy)))
            else:
                l = f_l.render("B" if k == "b" else "V", True, (255, 255, 255))
                pantalla.blit(l, l.get_rect(center=(fx, fy)))
        pygame.draw.circle(pantalla, (255, 200, 120), (cx, cy), R, 4)
        pygame.draw.polygon(pantalla, (255, 255, 255), [(cx - 16, cy - R - 28), (cx + 16, cy - R - 28), (cx, cy - R + 6)])
        pygame.display.flip()
        reloj.tick(60)
        if t >= 1.0:
            pygame.time.wait(900)
            return ganador

def desafio_pantalla_final(pantalla, est):
    # Fin del duelo. Devuelve "otra", "menu" o "salir".
    pb, pv = desafio_puntos(est)
    pendiente = (pb == pv)
    ganador = None if pendiente else ("b" if pb > pv else "v")
    ruleta = False
    guardado = [False]
    nombres = {"b": "Bombero", "v": "Veterinaria"}

    def guardar():
        if not guardado[0]:
            guardado[0] = True
            desafio_guardar(ganador, pb, pv, ruleta)

    if not pendiente:
        guardar()
    w, h = pantalla.get_size()
    fondo = pantalla.copy()
    velo = pygame.Surface((w, h), pygame.SRCALPHA)
    velo.fill((4, 8, 6, 225))
    f_t, f_m, f_b = pygame.font.Font(None, 72), pygame.font.Font(None, 48), pygame.font.Font(None, 34)
    reloj = pygame.time.Clock()
    while True:
        if pendiente:
            btns = [("Ruleta (R)", "ruleta"), ("Otra partida (Enter)", "otra")]
        else:
            btns = [("Otra partida (Enter)", "otra"), ("Menú (Esc)", "menu")]
        rects = [pygame.Rect(w // 2 - 320 + i * 340, h - 130, 300, 56) for i in range(2)]
        accion = None
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                guardar()
                return "salir"
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    accion = "menu"
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    accion = "otra"
                elif e.key == pygame.K_r and pendiente:
                    accion = "ruleta"
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                for r, (_, a) in zip(rects, btns):
                    if r.collidepoint(e.pos):
                        accion = a
        if accion == "ruleta":
            g = _ruleta_giro(pantalla, fondo)
            if g == "salir":
                guardar()
                return "salir"
            ganador, ruleta, pendiente = g, True, False
            guardar()
            continue
        if accion in ("otra", "menu"):
            guardar()
            return accion
        pantalla.blit(fondo, (0, 0))
        pantalla.blit(velo, (0, 0))
        def centrado(txt, fnt, col, y):
            r_ = fnt.render(txt, True, col)
            pantalla.blit(r_, r_.get_rect(center=(w // 2, y)))
        centrado("¡Se acabó el tiempo!", f_t, (255, 170, 60), 110)
        centrado(f"Bombero  {pb}", f_m, (255, 255, 255), 220)
        centrado(f"Veterinaria  {pv}", f_m, (255, 255, 255), 275)
        if ganador:
            centrado("Ganó " + nombres[ganador] + (" (por ruleta)" if ruleta else ""), f_m, (120, 230, 140), 360)
        else:
            centrado("¡Empate!", f_m, (255, 220, 100), 360)
        mp = pygame.mouse.get_pos()
        for r, (txt, a) in zip(rects, btns):
            pygame.draw.rect(pantalla, (0, 0, 0), r.move(0, 3), border_radius=8)
            pygame.draw.rect(pantalla, (255, 87, 34) if r.collidepoint(mp) else (45, 66, 52), r, border_radius=8)
            pygame.draw.rect(pantalla, (255, 200, 120), r, 2, border_radius=8)
            tt = f_b.render(txt, True, (255, 255, 255))
            pantalla.blit(tt, tt.get_rect(center=r.center))
        pygame.display.flip()
        reloj.tick(30)

def elegir_duracion(pantalla, fuente):
    # Devuelve 3, 5 o 10 (minutos), None si vuelve, "salir" si cierra la ventana.
    opciones = (3, 5, 10)
    w, h = pantalla.get_size()
    f_tit = pygame.font.Font(None, 56)
    rects = [pygame.Rect(w // 2 - 200, 220 + i * 80, 400, 56) for i in range(3)]
    reloj = pygame.time.Clock()
    sel = 1
    while True:
        elegido = None
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return "salir"
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    sonar("ui_volver")
                    return None
                elif e.key == pygame.K_UP:
                    sel = (sel - 1) % 3; sonar("ui_mover")
                elif e.key == pygame.K_DOWN:
                    sel = (sel + 1) % 3; sonar("ui_mover")
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    elegido = sel
            elif e.type == pygame.MOUSEMOTION:
                for i, r in enumerate(rects):
                    if r.collidepoint(e.pos):
                        sel = i
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                for i, r in enumerate(rects):
                    if r.collidepoint(e.pos):
                        sel = i; elegido = i
        if elegido is not None:
            sonar("ui_aceptar")
            return opciones[elegido]
        pantalla.blit(fondo_marca(w, h), (0, 0))
        t = f_tit.render("Duración del duelo", True, (255, 170, 60))
        pantalla.blit(t, t.get_rect(center=(w // 2, 120)))
        for i, r in enumerate(rects):
            _dibujar_boton_px(pantalla, r, f"{opciones[i]} minutos", i == sel, False, False, i,
                              con_tecla=False, icono="Jugar")
        _cursor_px(pantalla, rects[sel], pygame.time.get_ticks())
        v = fuente.render("Arriba/Abajo: elegir   Enter: continuar   Esc: volver", True, (170, 170, 170))
        pantalla.blit(v, v.get_rect(center=(w // 2, h - 40)))
        pygame.display.flip()
        reloj.tick(30)

'''

# 1) Funciones y constantes nuevas
cambiar('def seleccionar_modo_especial(pantalla, fuente):',
        BLOQUE + 'def seleccionar_modo_especial(pantalla, fuente):', "insertar bloque")

# 2) El desafio usa su propio mapa
cambiar('def nivel_actual():\n    return NIVELES[NIVEL_SEL["i"]]',
        'def nivel_actual():\n    if MODO_ESP["id"] == "desafio":\n        return NIVEL_DESAFIO\n    return NIVELES[NIVEL_SEL["i"]]',
        "nivel_actual")

# 3) Menu: sin selector de nivel y con selector de duracion
cambiar('k = 0 if me == "record" else seleccionar_nivel(pantalla, fuente)',
        'k = 0 if me in ("record", "desafio") else seleccionar_nivel(pantalla, fuente)', "menu nivel")
cambiar('                            MODO_ESP["id"] = me\n                            if me == "record":\n                                carrera_iniciar(MODO["ia"])\n                            return True',
        '                            MODO_ESP["id"] = me\n                            if me == "record":\n                                carrera_iniciar(MODO["ia"])\n'
        '                            ok_ = True\n'
        '                            if me == "desafio":\n'
        '                                _dur = elegir_duracion(pantalla, fuente)\n'
        '                                if _dur == "salir":\n'
        '                                    return False\n'
        '                                if _dur is None:\n'
        '                                    ok_ = False; MODO_ESP["id"] = None\n'
        '                                else:\n'
        '                                    DESAFIO["min"] = _dur\n'
        '                            if ok_:\n'
        '                                return True', "menu duracion")
cambiar('"Tanque de agua reducido y un máximo de rondas: hazlo con menos recursos."',
        '"Duelo por tiempo: bombero contra veterinaria en el Valle del Desafío."', "descripcion")

# 4) Sin tanque reducido, y sin fin por "no quedan focos" ni cuenta regresiva
cambiar('    return TANQUE_DESAFIO if MODO_ESP["id"] == "desafio" else TANQUE_BASE', '    return TANQUE_BASE', "tanque")
cambiar('    return TANQUE_G_DESAFIO if MODO_ESP["id"] == "desafio" else TANQUE_G_BASE', '    return TANQUE_G_BASE', "tanque g")
cambiar('    if quem == 0 or (est["cuenta"] is not None and est["cuenta"] <= 0 and est["evaluacion"] is None):',
        '    if MODO_ESP["id"] != "desafio" and (quem == 0 or (est["cuenta"] is not None and est["cuenta"] <= 0 and est["evaluacion"] is None)):',
        "fin natural")

# 5) Bucle principal, conteo de apagados, reinicio y HUD
cambiar('        carrera_tick(est, ahora)\n',
        '        carrera_tick(est, ahora)\n        if desafio_tick(est, ahora):\n            redibujar()\n', "bucle")
cambiar('                envio, est["pend"] = est["pend"], []\n',
        '                envio, est["pend"] = est["pend"], []\n                desafio_contar(est, envio)\n', "conteo")
cambiar('        CARRERA["acum_ms"] = 0; CARRERA["t_ult"] = None\n',
        '        CARRERA["acum_ms"] = 0; CARRERA["t_ult"] = None\n        desafio_reset()\n', "reiniciar")
cambiar('        carrera_hud(pantalla, vista_w)\n',
        '        carrera_hud(pantalla, vista_w)\n        desafio_hud(pantalla, est, vista_w)\n', "hud")
cambiar('f"Desafío: {META_SALVOS} animales y {META_BOSQUE}% bosque en {LIMITE_DESAFIO} rondas"',
        '"Desafío: bombero contra veterinaria"', "texto meta")

open(p, "w", encoding="utf-8").write(s)
print("ok")
