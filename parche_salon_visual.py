p = "juego/guardianes.py"
s = open(p, encoding="utf-8").read()

BLOQUE = r'''
def _sg_seguro(fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception:
        return None

def _sg_txt(sup, txt, f, col, pos, centro=False, sombra=(0, 0, 0)):
    a = f.render(txt, False, col)
    r = a.get_rect(center=pos) if centro else a.get_rect(topleft=pos)
    if sombra:
        sup.blit(f.render(txt, False, sombra), r.move(2, 2))
    sup.blit(a, r)
    return r

def _sg_der(sup, txt, f, col, xr, y):
    a = f.render(txt, False, col)
    r = a.get_rect(topright=(xr, y))
    sup.blit(a, r)
    return r

def _sg_caja(sup, r, hover=False, sel=False):
    _cu_escalon(sup, r.inflate(4, 4), (0, 0, 0), 3)
    base = (226, 86, 42) if hover else ((70, 98, 76) if sel else (45, 66, 52))
    _cu_escalon(sup, r, base, 3)
    pygame.draw.rect(sup, (255, 200, 120), r, 2 if (sel or hover) else 1)

def _sg_medalla(sup, cx, cy, pos, r=14):
    cols = {1: (255, 211, 90), 2: (200, 208, 216), 3: (205, 127, 50)}
    c = cols.get(pos, (120, 120, 120))
    pygame.draw.circle(sup, (0, 0, 0), (cx, cy), r + 2)
    pygame.draw.circle(sup, c, (cx, cy), r)
    pygame.draw.circle(sup, tuple(max(0, v - 70) for v in c), (cx, cy), r, 2)
    t = _fpx_menu(max(11, r)).render(str(pos), False, (40, 26, 6))
    sup.blit(t, t.get_rect(center=(cx, cy)))

def _sg_vacio(sup, titulo, texto):
    w, h = sup.get_size()
    ic = _sg_seguro(_cu_icono, "paw", (245, 176, 40), 6)
    if ic is not None:
        sup.blit(ic, ic.get_rect(center=(w // 2, h // 2 - 60)))
    _sg_txt(sup, titulo, _fpx_menu(24), (255, 211, 90), (w // 2, h // 2 + 6), True)
    _sg_txt(sup, texto, _fpx_menu(15), (210, 210, 210), (w // 2, h // 2 + 44), True)

def _sg_normal(sup, ahora, mp):
    import math
    w, h = sup.get_size()
    s = cargar_salon()
    if s.get("partidas", 0) == 0:
        _sg_vacio(sup, "Aún no hay partidas", "Termina una misión y tus mejores resultados aparecerán aquí.")
        return
    datos = [("libro", "Partidas jugadas", str(s["partidas"])),
             ("escudo", "Mejor puntuación", str(s["puntos"])),
             ("paw", "Animales rescatados", str(s["salvos"])),
             ("hoja", "Bosque conservado", str(s["bosque"]) + "%"),
             ("fuego", "Menos rondas", str(s["rondas"]) if s.get("rondas") is not None else "-"),
             ("mas", "Mejor puntuación en", str(s.get("nivel_puntos") or "-"))]
    gap = 16
    cw = (w - 48 - 2 * gap) // 3
    ch = 124
    f_v, f_l = _fpx_menu(30), _fpx_menu(14)
    for k, (ic, lab, val) in enumerate(datos):
        cx0 = 24 + (k % 3) * (cw + gap)
        cy0 = 22 + (k // 3) * (ch + gap) + int(2 * math.sin(ahora / 500.0 + k))
        r = pygame.Rect(cx0, cy0, cw, ch)
        _sg_caja(sup, r, r.collidepoint(mp))
        i = _sg_seguro(_cu_icono, ic, (245, 176, 40), 2)
        if i is not None:
            sup.blit(i, i.get_rect(center=(r.centerx, r.y + 26)))
        _sg_txt(sup, lab, f_l, (200, 210, 200), (r.centerx, r.y + 58), True)
        f = f_v
        while f.size(val)[0] > r.w - 16 and f.get_height() > 14:
            f = _fpx_menu(max(12, f.get_height() // 2 + 6)) if f is f_v else _fpx_menu(14)
            break
        _sg_txt(sup, val, f, (255, 255, 255), (r.centerx, r.y + 92), True)
    yb = 22 + 2 * (ch + gap) + 8
    _sg_txt(sup, "Bosque conservado (mejor partida)", f_l, (200, 210, 200), (24, yb))
    barra = pygame.Rect(24, yb + 24, w - 48, 20)
    pygame.draw.rect(sup, (0, 0, 0), barra.inflate(4, 4))
    pygame.draw.rect(sup, (20, 32, 25), barra)
    pygame.draw.rect(sup, (127, 214, 127), (barra.x, barra.y, int(barra.w * max(0, min(100, s["bosque"])) / 100), barra.h))
    for k in range(1, 10):
        pygame.draw.line(sup, (20, 32, 25), (barra.x + barra.w * k // 10, barra.y), (barra.x + barra.w * k // 10, barra.bottom - 1))

def _sg_podio(sup, cs, ahora):
    import math
    w = sup.get_width()
    base = 150
    pulso = (math.sin(ahora / 300.0) + 1) / 2
    f_t, f_s = _fpx_menu(22), _fpx_menu(13)
    for idx, dx, alto, col in ((1, -175, 62, (120, 132, 145)), (0, 0, 88, (184, 134, 42)), (2, 175, 44, (120, 78, 40))):
        if idx >= len(cs):
            continue
        cx = w // 2 + dx
        r = pygame.Rect(cx - 75, base - alto, 150, alto)
        pygame.draw.rect(sup, (0, 0, 0), r.inflate(6, 6))
        pygame.draw.rect(sup, col, r)
        pygame.draw.rect(sup, tuple(min(255, v + 50) for v in col), (r.x, r.y, r.w, 4))
        if idx == 0:
            pygame.draw.rect(sup, (255, 200 + int(55 * pulso), 90 + int(80 * pulso)), r, 3)
        _sg_txt(sup, fmt_tiempo(cs[idx].get("total_ms", 0)), f_t, (255, 255, 255), (cx, r.y + 22), True)
        if idx == 0:
            _sg_txt(sup, "Mejor marca", f_s, (42, 26, 0), (cx, r.y + 56), True, sombra=None)
        _sg_medalla(sup, cx, r.y - 20, idx + 1, 14)
        if idx == 0:
            L = 4 + int(4 * pulso)
            for sx, sy in ((cx - 30, r.y - 34), (cx + 30, r.y - 30)):
                pygame.draw.line(sup, (255, 240, 160), (sx - L, sy), (sx + L, sy), 2)
                pygame.draw.line(sup, (255, 240, 160), (sx, sy - L), (sx, sy + L), 2)

def _sg_record(sup, S, ahora, mp, org, filas_r):
    w, h = sup.get_size()
    cs = sorted(cargar_carreras()["carreras"], key=lambda c: c.get("total_ms", 0))
    S["n"] = len(cs)
    if not cs:
        _sg_vacio(sup, "Aún no hay carreras completas", "Modos especiales > Modo récord: termina los niveles seguidos.")
        return
    _sg_podio(sup, cs, ahora)
    y0, alto = 176, 34
    items = []
    for i, c in enumerate(cs):
        ab = i in S["abiertas"]
        items.append(("c", i, c, ab))
        if ab:
            zona = None
            niv = c.get("niveles", [])
            for nv in niv:
                if nv.get("zona") != zona:
                    zona = nv.get("zona")
                    sub = sum(x.get("ms", 0) for x in niv if x.get("zona") == zona)
                    items.append(("z", "Estación " + str(zona), fmt_tiempo(sub)))
                items.append(("n", str(nv.get("nombre", "")), fmt_tiempo(nv.get("ms", 0))))
    vis = max(1, (h - y0 - 8) // alto)
    S["max"] = max(0, len(items) - vis)
    if S["seguir"]:
        pos = next((k for k, it in enumerate(items) if it[0] == "c" and it[1] == S["sel"]), 0)
        if pos < S["scroll"]:
            S["scroll"] = pos
        elif pos >= S["scroll"] + vis:
            S["scroll"] = pos - vis + 1
    S["seguir"] = False
    S["scroll"] = max(0, min(S["scroll"], S["max"]))
    f = _fpx_menu(17)
    sup.set_clip(pygame.Rect(0, y0 - 4, w, h - y0 + 4))
    y = y0
    for k in range(S["scroll"], min(len(items), S["scroll"] + vis)):
        it = items[k]
        if it[0] == "c":
            _, i, c, ab = it
            r = pygame.Rect(16, y, w - 32, alto - 4)
            _sg_caja(sup, r, r.collidepoint(mp), i == S["sel"])
            if i < 3:
                _sg_medalla(sup, r.x + 22, r.centery, i + 1, 9)
            _sg_txt(sup, str(c.get("fecha", "")), f, (255, 255, 255), (r.x + 44, r.y + 6))
            _sg_der(sup, fmt_tiempo(c.get("total_ms", 0)), f, (255, 230, 120), r.right - 44, r.y + 6)
            cx, cy = r.right - 22, r.centery
            pts = [(cx - 5, cy - 3), (cx + 5, cy - 3), (cx, cy + 4)] if ab else [(cx - 3, cy - 5), (cx - 3, cy + 5), (cx + 4, cy)]
            pygame.draw.polygon(sup, (255, 255, 255), pts)
            filas_r.append((i, r.move(org)))
        elif it[0] == "z":
            _sg_txt(sup, it[1], f, (255, 211, 90), (60, y + 6))
            _sg_der(sup, it[2], f, (255, 211, 90), w - 40, y + 6)
        else:
            _sg_txt(sup, it[1], f, (235, 235, 235), (84, y + 6), sombra=None)
            _sg_der(sup, it[2], f, (235, 235, 235), w - 40, y + 6)
        y += alto
    sup.set_clip(None)

def _sg_duelos():
    import json
    try:
        with open(DUELOS_RUTA, encoding="utf-8") as fh:
            d = json.load(fh)
        return d.get("duelos", []) if isinstance(d, dict) else []
    except Exception:
        return []

def _sg_cara(sup, pers, cx, cy, col, letra):
    pygame.draw.circle(sup, (0, 0, 0), (cx, cy), 57)
    pygame.draw.circle(sup, col, (cx, cy), 54)
    pygame.draw.circle(sup, (255, 200, 120), (cx, cy), 54, 3)
    try:
        _, spr = sprite_personaje(pers)
        k = max(1, 84 // max(1, spr.get_height()))
        big = pygame.transform.scale(spr, (spr.get_width() * k, spr.get_height() * k))
        sup.blit(big, big.get_rect(center=(cx, cy)))
    except Exception:
        _sg_txt(sup, letra, _fpx_menu(44), (255, 255, 255), (cx, cy), True)

def _sg_desafio(sup, S, ahora, mp):
    w, h = sup.get_size()
    ds = _sg_duelos()
    if not ds:
        _sg_vacio(sup, "Aún no hay duelos", "Modos especiales > Desafío: juega un duelo hasta que se acabe el tiempo.")
        return
    vb = sum(1 for x in ds if x.get("ganador") == "bombero")
    vv = sum(1 for x in ds if x.get("ganador") == "veterinaria")
    ve = len(ds) - vb - vv
    cB, cV = (226, 86, 42), (63, 154, 99)
    f_g, f_l, f = _fpx_menu(44), _fpx_menu(14), _fpx_menu(16)
    for lado, pers, col, n, nom, let in ((0, "bombero", cB, vb, "Bombero", "B"), (1, "vet", cV, vv, "Veterinaria", "V")):
        cx = 100 if lado == 0 else w - 100
        _sg_cara(sup, pers, cx, 64, col, let)
        _sg_txt(sup, str(n), f_g, (255, 255, 255), (cx, 132), True)
        _sg_txt(sup, nom, f_l, (210, 210, 210), (cx, 158), True, sombra=None)
    x0, x1 = 200, w - 200
    barra = pygame.Rect(x0, 56, max(40, x1 - x0), 28)
    tot = vb + vv
    fr = vb / tot if tot else 0.5
    pygame.draw.rect(sup, (0, 0, 0), barra.inflate(6, 6))
    pygame.draw.rect(sup, cV, barra)
    pygame.draw.rect(sup, cB, (barra.x, barra.y, int(barra.w * fr), barra.h))
    pygame.draw.line(sup, (255, 255, 255), (barra.x + int(barra.w * fr), barra.y), (barra.x + int(barra.w * fr), barra.bottom - 1), 2)
    _sg_txt(sup, "Victorias", f_l, (255, 211, 90), (barra.centerx, 36), True, sombra=None)
    if ve:
        _sg_txt(sup, "Empates: " + str(ve), f_l, (210, 210, 210), (barra.centerx, 104), True, sombra=None)
    y0, alto = 176, 34
    vis = max(1, (h - y0 - 8) // alto)
    S["max"] = max(0, len(ds) - vis)
    S["scroll"] = max(0, min(S["scroll"], S["max"]))
    sup.set_clip(pygame.Rect(0, y0 - 4, w, h - y0 + 4))
    y = y0
    for k, x in enumerate(list(reversed(ds))[S["scroll"]:S["scroll"] + vis]):
        r = pygame.Rect(16, y, w - 32, alto - 4)
        _sg_caja(sup, r, r.collidepoint(mp))
        _sg_txt(sup, str(x.get("fecha", "")) + "   " + str(x.get("minutos", "?")) + " min", f, (255, 255, 255), (r.x + 12, r.y + 6), sombra=None)
        xm = r.x + max(300, r.w // 2 - 110)
        a = _sg_txt(sup, "Bombero " + str(x.get("bombero", 0)), f, (255, 150, 100), (xm, r.y + 6), sombra=None)
        b = _sg_txt(sup, "-", f, (255, 255, 255), (a.right + 8, r.y + 6), sombra=None)
        _sg_txt(sup, "Veterinaria " + str(x.get("veterinaria", 0)), f, (130, 235, 160), (b.right + 8, r.y + 6), sombra=None)
        g = x.get("ganador", "empate")
        txt = "Empate" if g == "empate" else "Ganó " + g.capitalize()
        rr = _sg_der(sup, txt, f, (255, 230, 120) if g == "empate" else (cB if g == "bombero" else cV), r.right - 12, r.y + 6)
        if x.get("ruleta"):
            c = (rr.x - 40, r.centery)
            pygame.draw.circle(sup, cV, c, 8)
            pygame.draw.circle(sup, cB, c, 8, draw_top_left=True, draw_bottom_left=True)
            pygame.draw.circle(sup, (255, 255, 255), c, 8, 1)
            _sg_der(sup, "Ruleta", _fpx_menu(12), (255, 211, 90), c[0] - 12, r.y + 9)
        y += alto
    sup.set_clip(None)

def _sg_banner(pantalla, w, ahora):
    import math
    bw = max(260, min(520, w - 200))
    r = pygame.Rect((w - bw) // 2, 10, bw, 64)
    pantalla.blit(_cu_madera(r.w, r.h), r)
    _sg_txt(pantalla, "Salón de Guardianes", _fpx_menu(28), (255, 211, 90), r.center, True, sombra=(60, 30, 6))
    ic = _cu_icono("paw", (245, 176, 40), 3)
    for lado in (-1, 1):
        dy = int(3 * math.sin(ahora / 400.0 + (0 if lado < 0 else 1.5)))
        x = r.x - 56 if lado < 0 else r.right + 8
        pantalla.blit(ic, (x, r.y + 8 + dy))

def _sg_pie(pantalla, w, h, f_p, modo):
    bw = min(w - 60, 780)
    r = pygame.Rect((w - bw) // 2, h - 52, bw, 42)
    pantalla.blit(_cu_madera(r.w, r.h), r)
    x, cy = r.x + 16, r.centery
    its = [("lr", "Modo")]
    if modo == "record":
        its += [("ud", "Elegir"), (None, "Enter: desplegar")]
    elif modo == "desafio":
        its += [("ud", "Desplazar")]
    its += [("esc", "Volver")]
    for tipo, lab in its:
        if tipo:
            x = _cu_tecla(pantalla, x, cy, tipo, f_p)
        t = f_p.render(lab, False, (255, 240, 205))
        pantalla.blit(t, (x + 8, cy - t.get_height() // 2))
        x += 8 + t.get_width() + 22

def salon(pantalla, fuente):
    # Salon de Guardianes renovado: banner, pestañas, podio, barras de duelo y transicion entre paginas.
    import math
    w, h = pantalla.get_size()
    f_tab, f_p = _fpx_menu(15), _fpx_menu(14)
    fondo = fondo_marca(w, h)
    rg = random.Random(3)
    estr = [(rg.randrange(w), rg.randrange(max(1, h // 2)), rg.random() * 6.28) for _ in range(40)]
    iconos = ("libro", "escudo", "fuego")
    pag, dir_, t_cambio = 0, 1, -9999
    S = {"modo": None, "sel": 0, "scroll": 0, "abiertas": set(), "seguir": False, "n": 0, "max": 0}
    filas_r = []
    caja = pygame.Rect(40, 144, w - 80, max(240, h - 144 - 64))
    tw = max(120, min(200, (w - 200) // 3))
    tabs = [pygame.Rect(w // 2 - (3 * tw + 20) // 2 + i * (tw + 10), 86, tw, 38) for i in range(3)]
    flc = [pygame.Rect(tabs[0].x - 50, 86, 38, 38), pygame.Rect(tabs[2].right + 12, 86, 38, 38)]
    reloj = pygame.time.Clock()

    def ir(d):
        nonlocal pag, dir_, t_cambio
        pag = (pag + d) % 3
        dir_, t_cambio = d, pygame.time.get_ticks()
        S.update(sel=0, scroll=0, abiertas=set(), seguir=False, n=0)
        sonar("ui_mover")

    def ir_a(i):
        if i != pag:
            ir(1 if i > pag else -1)
            nonlocal_set(i)

    def nonlocal_set(i):
        nonlocal pag
        pag = i

    while True:
        modo = SALON_PAGINAS[pag][1]
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return "salir"
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    return None
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    if modo == "record" and S["n"] > 0:
                        salon_alternar(S); sonar("ui_aceptar")
                    elif modo != "record":
                        return None
                elif e.key in (pygame.K_UP, pygame.K_DOWN) and modo in ("record", "desafio"):
                    salon_mover(S, modo, -1 if e.key == pygame.K_UP else 1)
                elif e.key == pygame.K_LEFT:
                    ir(-1)
                elif e.key == pygame.K_RIGHT:
                    ir(1)
            elif e.type == pygame.MOUSEWHEEL:
                S["scroll"] -= e.y * 2
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                hit = False
                for i_, r_ in filas_r:
                    if r_.collidepoint(e.pos):
                        S["sel"] = i_; salon_alternar(S); sonar("ui_aceptar"); hit = True
                        break
                if hit:
                    continue
                if flc[0].collidepoint(e.pos):
                    ir(-1)
                elif flc[1].collidepoint(e.pos):
                    ir(1)
                else:
                    for i_, r_ in enumerate(tabs):
                        if r_.collidepoint(e.pos) and i_ != pag:
                            d_ = 1 if i_ > pag else -1
                            S.update(sel=0, scroll=0, abiertas=set(), seguir=False, n=0)
                            pag, dir_, t_cambio = i_, d_, pygame.time.get_ticks()
                            sonar("ui_mover")
        modo = SALON_PAGINAS[pag][1]
        ahora = pygame.time.get_ticks()
        mp = pygame.mouse.get_pos()
        pantalla.blit(fondo, (0, 0))
        for sx, sy, ph in estr:
            v = 120 + int(100 * (math.sin(ahora / 600.0 + ph) + 1) / 2)
            pantalla.fill((v, v, min(255, v + 30)), (sx, sy, 2, 2))
        _sg_seguro(_sg_banner, pantalla, w, ahora)
        for i_, r_ in enumerate(tabs):
            sel = (i_ == pag)
            hov = r_.collidepoint(mp)
            rr = r_.move(0, -2) if sel else r_
            _cu_escalon(pantalla, rr.inflate(4, 4), (0, 0, 0), 3)
            _cu_escalon(pantalla, rr, (226, 86, 42) if sel else ((70, 98, 76) if hov else (45, 66, 52)), 3)
            pygame.draw.rect(pantalla, (255, 200, 120), rr, 2 if sel else 1)
            ic = _sg_seguro(_cu_icono, iconos[i_], (245, 176, 40), 1)
            if ic is not None:
                pantalla.blit(ic, (rr.x + 10, rr.centery - 8))
            _sg_txt(pantalla, SALON_PAGINAS[i_][0], f_tab, (255, 255, 255), (rr.centerx + 8, rr.centery), True)
        for k_, r_ in enumerate(flc):
            sg = -1 if k_ == 0 else 1
            hov = r_.collidepoint(mp)
            pygame.draw.rect(pantalla, (226, 86, 42) if hov else (30, 40, 34), r_, border_radius=4)
            pygame.draw.rect(pantalla, (255, 200, 120), r_, 2, border_radius=4)
            cx_, cy_ = r_.center
            pygame.draw.polygon(pantalla, (255, 255, 255), [(cx_ - 4 * sg, cy_ - 8), (cx_ + 5 * sg, cy_), (cx_ - 4 * sg, cy_ + 8)])
        pygame.draw.rect(pantalla, (0, 0, 0), caja.move(5, 6))
        pygame.draw.rect(pantalla, (20, 32, 25), caja)
        pygame.draw.rect(pantalla, (255, 170, 60), caja, 3)
        pygame.draw.rect(pantalla, (90, 120, 95), caja.inflate(-12, -12), 1)
        for cxr, cyr in (caja.topleft, caja.topright, caja.bottomleft, caja.bottomright):
            pygame.draw.rect(pantalla, (255, 211, 90), (cxr - 5, cyr - 5, 10, 10))
        sup = pygame.Surface(caja.size, pygame.SRCALPHA)
        filas_r.clear()
        mp_loc = (mp[0] - caja.x, mp[1] - caja.y)
        if modo == "campana":
            _sg_normal(sup, ahora, mp_loc)
        elif modo == "record":
            _sg_record(sup, S, ahora, mp_loc, caja.topleft, filas_r)
        else:
            _sg_desafio(sup, S, ahora, mp_loc)
        p_ = min(1.0, (ahora - t_cambio) / 240.0)
        p_ = 1 - (1 - p_) ** 3
        sup.set_alpha(int(255 * p_))
        pantalla.set_clip(caja.inflate(-6, -6))
        pantalla.blit(sup, (caja.x + int((1 - p_) * 50 * dir_), caja.y))
        pantalla.set_clip(None)
        _sg_seguro(_sg_pie, pantalla, w, h, f_p, modo)
        pygame.display.flip()
        reloj.tick(30)

'''

ancla = 'if __name__ == "__main__":\n    main()'
assert s.count(ancla) == 1, "no coincide: ancla final (no se escribio nada)"
s = s.replace(ancla, BLOQUE + "\n" + ancla)
open(p, "w", encoding="utf-8").write(s)
print("ok")
