p = "juego/guardianes.py"
s = open(p, encoding="utf-8").read()

def cambiar(viejo, nuevo, nombre):
    global s
    assert s.count(viejo) == 1, "no coincide: " + nombre + " (no se escribio nada)"
    s = s.replace(viejo, nuevo)

BLOQUE = r'''def salon_alternar(S):
    # Abre o cierra el detalle de la carrera seleccionada.
    if S["sel"] in S["abiertas"]:
        S["abiertas"].discard(S["sel"])
    else:
        S["abiertas"].add(S["sel"])

def salon_mover(S, modo, d):
    S["seguir"] = True
    if modo == "record":
        S["sel"] = max(0, min(max(0, S.get("n", 0) - 1), S["sel"] + d))
    else:
        S["scroll"] += d

def salon_extra(pantalla, modo, caja, S, filas_r, f_t, f_p):
    # Contenido de las paginas Record (carreras desplegables) y Desafio (historial y victorias).
    if modo not in ("record", "desafio"):
        return
    if S["modo"] != modo:
        S.update(modo=modo, sel=0, scroll=0, abiertas=set(), seguir=False)
    gris = (190, 190, 190)
    filas = []   # (tipo, texto, indice)
    if modo == "record":
        cs = sorted(cargar_carreras()["carreras"], key=lambda c: c.get("total_ms", 0))
        S["n"] = len(cs)
        if not cs:
            filas = [("t", "Aún no hay carreras completas.", None), ("t", "", None),
                     ("t", "Modos especiales > Modo récord: termina los 10 niveles seguidos.", None)]
        for i, c in enumerate(cs):
            ab = i in S["abiertas"]
            filas.append(("c", ("[-] " if ab else "[+] ") + str(c.get("fecha", "")) + "    "
                          + fmt_tiempo(c.get("total_ms", 0)) + ("    (mejor)" if i == 0 else ""), i))
            if ab:
                zona = None
                niv = c.get("niveles", [])
                for nv in niv:
                    if nv.get("zona") != zona:
                        zona = nv.get("zona")
                        sub = sum(x.get("ms", 0) for x in niv if x.get("zona") == zona)
                        filas.append(("z", f"Estación {zona}    {fmt_tiempo(sub)}", None))
                    filas.append(("n", f"{nv.get('nombre', '')}    {fmt_tiempo(nv.get('ms', 0))}", None))
    else:
        try:
            import json
            with open(DUELOS_RUTA, encoding="utf-8") as f:
                d = json.load(f)
            ds = d.get("duelos", []) if isinstance(d, dict) else []
        except Exception:
            ds = []
        if not ds:
            filas = [("t", "Aún no hay duelos registrados.", None), ("t", "", None),
                     ("t", "Modos especiales > Desafío: juega un duelo hasta que se acabe el tiempo.", None)]
        else:
            vb = sum(1 for x in ds if x.get("ganador") == "bombero")
            vv = sum(1 for x in ds if x.get("ganador") == "veterinaria")
            ve = len(ds) - vb - vv
            filas.append(("t", f"Victorias:  Bombero {vb}    Veterinaria {vv}" + (f"    Empates {ve}" if ve else ""), None))
            filas.append(("t", "", None))
            for x in reversed(ds):
                g = x.get("ganador", "empate")
                filas.append(("n", f"{x.get('fecha', '')}   {x.get('minutos', '?')} min   Bombero {x.get('bombero', 0)} - "
                              f"Veterinaria {x.get('veterinaria', 0)}   "
                              + ("Empate" if g == "empate" else "Ganó " + g.capitalize()
                                 + (" (ruleta)" if x.get("ruleta") else "")), None))
    alto = 30
    vis = max(1, (caja.h - 30) // alto)
    S["max"] = max(0, len(filas) - vis)
    if S["seguir"] and modo == "record":
        pos = next((k for k, f_ in enumerate(filas) if f_[0] == "c" and f_[2] == S["sel"]), 0)
        if pos < S["scroll"]:
            S["scroll"] = pos
        elif pos >= S["scroll"] + vis:
            S["scroll"] = pos - vis + 1
    S["seguir"] = False
    S["scroll"] = max(0, min(S["scroll"], S["max"]))
    mp = pygame.mouse.get_pos()
    pantalla.set_clip(caja.inflate(-4, -4))
    y = caja.y + 16
    for k in range(S["scroll"], min(len(filas), S["scroll"] + vis)):
        tipo, txt, idx = filas[k]
        if tipo == "c":
            r = pygame.Rect(caja.x + 14, y - 2, caja.w - 28, alto - 2)
            es = (idx == S["sel"])
            col = (255, 87, 34) if r.collidepoint(mp) else ((70, 98, 76) if es else (45, 66, 52))
            pygame.draw.rect(pantalla, col, r, border_radius=6)
            pygame.draw.rect(pantalla, (255, 200, 120), r, 2 if es else 1, border_radius=6)
            pantalla.blit(f_t.render(txt, True, (255, 255, 255)), (r.x + 10, y + 1))
            filas_r.append((idx, r))
        elif tipo == "z":
            pantalla.blit(f_t.render(txt, True, (255, 220, 100)), (caja.x + 44, y + 1))
        elif tipo == "n":
            pantalla.blit(f_t.render(txt, True, (235, 235, 235)), (caja.x + (64 if modo == "record" else 20), y + 1))
        else:
            pantalla.blit(f_t.render(txt, True, (235, 235, 235) if modo == "desafio" else gris), (caja.x + 20, y + 1))
        y += alto
    pantalla.set_clip(None)

'''

# 1) Funciones nuevas, antes del Salon
cambiar('def salon(pantalla, fuente):', BLOQUE + 'def salon(pantalla, fuente):', "insertar bloque")

# 2) Estado del Salon
cambiar('    pag = 0\n    reloj = pygame.time.Clock()\n    btn_pag_izq = pygame.Rect(w // 2 - 230, 105 - 18, 36, 36)',
        '    pag = 0\n    S = {"modo": None, "sel": 0, "scroll": 0, "abiertas": set(), "seguir": False, "n": 0, "max": 0}\n'
        '    filas_r = []\n    reloj = pygame.time.Clock()\n    btn_pag_izq = pygame.Rect(w // 2 - 230, 105 - 18, 36, 36)',
        "estado")

# 3) Teclado: Esc cierra, Enter abre/cierra la carrera, Arriba/Abajo mueven
cambiar('            if e.type == pygame.KEYDOWN:\n'
        '                if e.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER):\n'
        '                    return None\n'
        '                elif e.key == pygame.K_LEFT:',
        '            if e.type == pygame.KEYDOWN:\n'
        '                _md = SALON_PAGINAS[pag][1]\n'
        '                if e.key == pygame.K_ESCAPE:\n'
        '                    return None\n'
        '                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):\n'
        '                    if _md == "record" and S["n"] > 0:\n'
        '                        salon_alternar(S); sonar("ui_aceptar")\n'
        '                    elif _md != "record":\n'
        '                        return None\n'
        '                elif e.key in (pygame.K_UP, pygame.K_DOWN) and _md in ("record", "desafio"):\n'
        '                    salon_mover(S, _md, -1 if e.key == pygame.K_UP else 1)\n'
        '                elif e.key == pygame.K_LEFT:',
        "teclado")

# 4) Rueda del raton y clic en carreras
cambiar('            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:\n                if btn_pag_izq.collidepoint(e.pos):',
        '            elif e.type == pygame.MOUSEWHEEL:\n'
        '                S["scroll"] -= e.y * 2\n'
        '            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:\n'
        '                _hit = False\n'
        '                for _i, _r in filas_r:\n'
        '                    if _r.collidepoint(e.pos):\n'
        '                        S["sel"] = _i; salon_alternar(S); sonar("ui_aceptar"); _hit = True\n'
        '                        break\n'
        '                if _hit:\n'
        '                    pass\n'
        '                elif btn_pag_izq.collidepoint(e.pos):',
        "mouse")

# 5) Las paginas nuevas no usan lineas_records
cambiar('lineas = lineas_salon() if modo == "campana" else lineas_records(modo)',
        'lineas = lineas_salon() if modo == "campana" else []', "lineas")

# 6) Dibujo de las paginas nuevas y pie de pagina
cambiar('        v = f_p.render("Flechas o clic: cambiar de modo  |  Esc: volver", True, (190, 190, 190))',
        '        filas_r.clear()\n'
        '        salon_extra(pantalla, modo, caja, S, filas_r, f_t, f_p)\n'
        '        v = f_p.render({"record": "Izq/Der: modo  |  Arriba/Abajo: elegir  |  Enter o clic: ver tiempos por nivel  |  Esc: volver",\n'
        '                        "desafio": "Izq/Der: modo  |  Arriba/Abajo o rueda: desplazar  |  Esc: volver"}.get(\n'
        '                       modo, "Flechas o clic: cambiar de modo  |  Esc: volver"), True, (190, 190, 190))',
        "pie")

open(p, "w", encoding="utf-8").write(s)
print("ok")
