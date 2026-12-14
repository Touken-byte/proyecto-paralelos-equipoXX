#!/usr/bin/env python3
"""Parche 2: estilo unico 'Brasa y Bosque' para menus, modos, tienda, pausa y Cuaderno."""
import ast, re, shutil, subprocess, sys, py_compile

RUTA = "juego/guardianes.py"
BAK = RUTA + ".bak_estilo"
shutil.copy(RUTA, BAK)
src = open(RUTA, encoding="utf-8").read()
log = []


def en_texto(s, viejo, nuevo):
    if s.count(viejo) != 1:
        raise SystemExit(f"ABORTADO (no toque nada): ancla encontrada {s.count(viejo)} veces:\n{viejo}")
    return s.replace(viejo, nuevo)


def rango(s, nombre):
    fs = [n for n in ast.parse(s).body if isinstance(n, ast.FunctionDef) and n.name == nombre]
    if len(fs) != 1:
        raise SystemExit(f"ABORTADO (no toque nada): '{nombre}' aparece {len(fs)} veces como funcion")
    return fs[0].lineno, fs[0].end_lineno


def reemplazar_func(s, nombre, nuevo):
    a, b = rango(s, nombre)
    L = s.split("\n")
    L[a - 1:b] = nuevo.rstrip("\n").split("\n")
    return "\n".join(L)


def editar_func(s, nombre, viejo, nuevo):
    a, b = rango(s, nombre)
    L = s.split("\n")
    seg = "\n".join(L[a - 1:b])
    if seg.count(viejo) != 1:
        raise SystemExit(f"ABORTADO (no toque nada): en {nombre} el ancla aparece {seg.count(viejo)} veces:\n{viejo}")
    L[a - 1:b] = seg.replace(viejo, nuevo).split("\n")
    return "\n".join(L)


# ======================================================================= PIEZAS COMUNES
NUCLEO = r'''# ======================= ESTILO UNICO "BRASA Y BOSQUE" =======================
# Todas las pantallas de menu usan esta tabla: cambia un numero y cambia en todas.
UI = dict(
    panel=(22, 36, 28),
    oro=(255, 170, 60), oro_hi=(255, 220, 120), oro_lo=(150, 90, 20),
    brasa=(225, 110, 45), brasa_hi=(255, 160, 70), brasa_lo=(150, 60, 20),
    bosque=(45, 70, 55), bosque_hi=(77, 110, 85), bosque_lo=(24, 40, 30),
    texto=(235, 235, 225), ceniza=(205, 200, 185), humo=(120, 132, 122),
    alerta=(210, 60, 50), vida=(90, 210, 110), negro=(8, 12, 10),
)
_UI_BOLSA = ("00001110000", "00010001000", "00010001000", "01111111110", "01111111110", "01111111110",
             "01111111110", "01111111110", "01111111110", "01111111110", "00000000000")
_UI_RELOJ = ("00011111000", "00110001100", "01100100110", "01100100110", "11000100011", "11000111011",
             "11000000011", "01100000110", "01100000110", "00110001100", "00011111000")
_UI_LLAMA = ("...1...", "..11...", "..111..", ".1111.1", ".11111.", "1111111", "1111111", ".11111.", "..111..")


def _ui_iniciar():
    """Registra los iconos nuevos (bolsa para Tienda, reloj para Duracion) una sola vez."""
    if _SPRITES.get("ui_ok"):
        return
    _SPRITES["ui_ok"] = True
    try:
        ICONOS_EXTRA.setdefault("bolsa", _UI_BOLSA)
        ICONOS_EXTRA.setdefault("reloj", _UI_RELOJ)
    except Exception:
        pass


def _ui_fondo(pantalla, w, h):
    """Fondo comun: el Chaco fijo con chispas flotando."""
    import math
    pantalla.blit(fondo_marca(w, h), (0, 0))
    L = _SPRITES.get("ui_chispas")
    if L is None or L[0] != (w, h):
        rg = random.Random(7)
        L = [(w, h), [[rg.uniform(0, w), rg.uniform(0, h), rg.uniform(0, 6.28), rg.uniform(0.2, 0.7)]
                      for _ in range(28)]]
        _SPRITES["ui_chispas"] = L
    t = pygame.time.get_ticks() / 1000.0
    for c in L[1]:
        c[1] -= c[3]
        if c[1] < -4:
            c[1] = h + 4
            c[0] = random.uniform(0, w)
        a = 0.5 + 0.5 * math.sin(t * 2 + c[2])
        pantalla.fill((255, int(150 + 80 * a), int(40 + 40 * a)),
                      (int(c[0] + math.sin(t * 0.8 + c[2]) * 12), int(c[1]), 3, 3))


def _ui_panel(pantalla, r, activo=True):
    """Panel verde bosque con borde dorado, linea oscura interior y remaches."""
    o, oc = (UI["oro"], UI["oro_lo"]) if activo else ((120, 105, 70), (70, 60, 40))
    _cu_escalon(pantalla, r.inflate(6, 6), oc, 4)
    _cu_escalon(pantalla, r, o, 4)
    _cu_escalon(pantalla, r.inflate(-6, -6), UI["negro"], 3)
    ip = r.inflate(-12, -12)
    pantalla.blit(_cu_fondo_panel(ip.w, ip.h), ip)
    for rx, ry in ((r.x + 5, r.y + 5), (r.right - 6, r.y + 5), (r.x + 5, r.bottom - 6), (r.right - 6, r.bottom - 6)):
        _cu_remache(pantalla, rx, ry, UI["oro_hi"] if activo else (150, 140, 110))


def _ui_placa(pantalla, texto, cx, cy):
    """Titulo en placa de madera con huellas a los lados."""
    f = _fpx_menu(30)
    t = f.render(texto, False, (255, 241, 201))
    s = f.render(texto, False, (58, 28, 6))
    r = pygame.Rect(0, 0, t.get_width() + 150, 52)
    r.center = (cx, cy)
    pantalla.blit(_cu_madera(r.w, r.h), r)
    for sx in (r.x + 30, r.right - 30):
        pantalla.blit(_cu_icono("paw", (255, 217, 160), 2), (sx - 16, r.centery - 16))
    pantalla.blit(s, s.get_rect(center=(cx + 2, cy + 2)))
    pantalla.blit(t, t.get_rect(center=(cx, cy)))
    return r


def _ui_tecla(pantalla, x, cy, tipo, f):
    if tipo in ("esc", "enter"):
        t = f.render("ESC" if tipo == "esc" else "ENTER", False, (255, 255, 255))
        r = pygame.Rect(x, cy - 14, t.get_width() + 16, 28)
        _cu_boton_px(pantalla, r, (70, 74, 90), (140, 146, 170), (44, 47, 60), (18, 18, 24))
        pantalla.blit(t, t.get_rect(center=r.center))
        return r.right
    return _cu_tecla(pantalla, x, cy, tipo, f)


def _ui_barra(pantalla, w, h, teclas):
    """Barra de madera inferior con teclas dibujadas: [("ud", "Elegir"), ("enter", "Aceptar"), ("esc", "Volver")]."""
    f = _fpx_menu(14)
    tot = 0
    for tipo, lab in teclas:
        kw = 44 if tipo in ("lr", "ud") else f.size("ESC" if tipo == "esc" else "ENTER")[0] + 16
        tot += kw + 8 + f.size(lab)[0] + 22
    barra = pygame.Rect(0, h - 58, max(300, tot + 10), 44)
    barra.centerx = w // 2
    pantalla.blit(_cu_madera(barra.w, barra.h), barra)
    x = barra.x + 16
    for tipo, lab in teclas:
        xr = _ui_tecla(pantalla, x, barra.centery, tipo, f)
        t = f.render(lab, False, (255, 240, 205))
        pantalla.blit(t, (xr + 8, barra.centery - t.get_height() // 2))
        x = xr + 8 + t.get_width() + 22


def _ui_llama(pantalla, x, cy, col):
    for yy, fila in enumerate(_UI_LLAMA):
        for xx, v in enumerate(fila):
            if v == "1":
                pantalla.fill(col, (x + xx * 2, cy - 9 + yy * 2, 2, 2))


def _ui_boton(pantalla, r, texto, sel=False, pres=False, icono=None, sub=None, sub_col=None,
              bloq=False, principal=False, llamas=None):
    """Boton pixel art comun. Seleccionado: brasa con aro dorado y sube 2 px. Presionado: se hunde 3 px."""
    _ui_iniciar()
    rr = r.copy()
    if pres:
        rr.y += 3
        rr.h -= 3
    elif sel:
        rr.y -= 2
    if bloq:
        base, hi, lo, bor, ct, cs = (60, 68, 62), (84, 94, 86), (38, 44, 40), UI["negro"], UI["humo"], UI["humo"]
    elif sel:
        base, hi, lo, bor, ct, cs = UI["brasa"], UI["brasa_hi"], UI["brasa_lo"], (58, 24, 8), (255, 255, 245), (255, 232, 205)
    elif principal:
        base, hi, lo, bor, ct, cs = (190, 90, 35), (235, 140, 60), (120, 50, 18), (58, 24, 8), (255, 250, 235), (255, 225, 190)
    else:
        base, hi, lo, bor, ct, cs = UI["bosque"], UI["bosque_hi"], UI["bosque_lo"], UI["negro"], UI["texto"], UI["ceniza"]
    if sel and not bloq:
        _cu_escalon(pantalla, rr.inflate(12, 12), UI["oro"], 4)
    _cu_boton_px(pantalla, rr, base, hi, lo, bor)
    b = 3 if rr.h >= 56 else 2
    x = rr.x + 14
    ic = None
    nom = "lock" if bloq else icono
    if nom:
        try:
            ic = _icono_px(nom, ct, (30, 14, 6), b)
        except (KeyError, IndexError, TypeError):
            ic = None
    if ic is not None:
        pantalla.blit(ic, (x, rr.centery - ic.get_height() // 2))
        x += ic.get_width() + 14
    der = rr.right - 14
    if llamas is not None:
        enc = (255, 230, 120) if sel else UI["oro"]
        apag = (110, 50, 25) if sel else (70, 90, 76)
        for k in range(3):
            _ui_llama(pantalla, der - 58 + k * 20, rr.centery, enc if k < llamas else apag)
        der -= 66
    ancho = max(40, der - x)
    if sub:
        tam = max(14, min(24, int(rr.h * 0.30)))
    else:
        tam = max(14, min(26, int(rr.h * 0.40)))
        if principal:
            tam = min(34, int(tam * 1.25))
    f = _fpx_menu(tam)
    while f.size(texto)[0] > ancho and tam > 11:
        tam -= 1
        f = _fpx_menu(tam)
    tt = f.render(texto, False, ct)
    ts = f.render(texto, False, (20, 10, 4))
    if not sub:
        tx = x + max(0, (ancho - tt.get_width()) // 2)
        ty = rr.centery - tt.get_height() // 2
        pantalla.blit(ts, (tx + 1, ty + 1))
        pantalla.blit(tt, (tx, ty))
        return
    sam = max(12, tam - 7)
    fs = _fpx_menu(sam)
    maxl = 2 if rr.h >= 76 else 1
    while maxl == 1 and fs.size(sub)[0] > ancho and sam > 11:
        sam -= 1
        fs = _fpx_menu(sam)
    lin = _ajustar(sub, fs, ancho)[:maxl]
    th, sh = tt.get_height(), fs.get_height()
    ty = rr.centery - (th + 3 + len(lin) * sh) // 2
    pantalla.blit(ts, (x + 1, ty + 1))
    pantalla.blit(tt, (x, ty))
    for k, l in enumerate(lin):
        pantalla.blit(fs.render(l, False, sub_col or cs), (x, ty + th + 3 + k * sh))


def _ui_vecino(rects, sel, dx, dy):
    """Navegacion con flechas sobre una cuadricula de botones."""
    cx, cy = rects[sel].center
    mejor, mp = None, None
    for i, r in enumerate(rects):
        if i == sel:
            continue
        ox, oy = r.centerx - cx, r.centery - cy
        if dy:
            if oy * dy <= 0:
                continue
            p = abs(oy) + 0.6 * abs(ox)
        else:
            if ox * dx <= 0:
                continue
            p = abs(ox) + 2 * abs(oy)
        if mp is None or p < mp:
            mejor, mp = i, p
    if mejor is None:
        if dy:
            return 0 if dy > 0 else len(rects) - 1
        return sel
    return mejor


def _ui_rects_principal(w, h, n):
    """Menu principal: Jugar grande, 6 fichas en 2 columnas y Salir abajo a la derecha."""
    if n != 8:
        return _rects_menu(w, h, (n,))
    y0, pie = 128, 64
    bw = max(320, min(760, w - 160))
    x = (w - bw) // 2
    gap = 14
    cw = (bw - gap) // 2
    bh = max(34, min(54, int((h - y0 - pie - 52) / 5.4)))
    jh = int(bh * 1.4)
    rects = [pygame.Rect(x, y0, bw, jh)]
    y = y0 + jh + 16
    for _fila in range(3):
        for c in range(2):
            rects.append(pygame.Rect(x + c * (cw + gap), y, cw, bh))
        y += bh + 10
    y += 6
    rects.append(pygame.Rect(x + cw + gap, y, cw, bh))
    return rects


def _ui_dibujar_principal(pantalla, rects, opciones, sel, pres):
    icos = {"Tienda": "bolsa"}
    for i in [j for j in range(len(rects)) if j != sel] + [sel]:
        op = opciones[i]
        _ui_boton(pantalla, rects[i], op, i == sel, i == pres, icos.get(op, op), principal=(i == 0))


def _ui_ayuda(pantalla, lineas):
    """Pantalla 'Como jugar': panel verde con el texto alineado a la izquierda."""
    w, h = pantalla.get_size()
    f = _fpx_menu(16)
    pw = max(360, min(980, w - 80))
    r = pygame.Rect((w - pw) // 2, 128, pw, max(200, h - 128 - 64))
    _ui_panel(pantalla, r)
    pantalla.set_clip(r.inflate(-24, -24))
    y = r.y + 26
    for l in lineas[:-1]:
        for parte in _ajustar(l, f, r.w - 70):
            pantalla.blit(f.render(parte, False, UI["texto"]), (r.x + 34, y))
            y += 22
        y += 6
    pantalla.set_clip(None)
    fin = f.render(lineas[-1], False, UI["oro_hi"])
    pantalla.blit(fin, fin.get_rect(center=(w // 2, r.bottom + 22)))


def _ui_geo_lista(w, h, n):
    top = 108
    libre = h - top - 74 - 56
    gap = 12
    ch = max(54, min(88, (libre - 36 - (n - 1) * gap) // max(1, n)))
    bw = max(320, min(720, w - 160))
    x = (w - bw) // 2
    rects = [pygame.Rect(x, top + 18 + i * (ch + gap), bw, ch) for i in range(n)]
    panel = pygame.Rect(x - 24, top, bw + 48, n * ch + (n - 1) * gap + 36)
    return panel, rects


def _ui_dibujar_lista(pantalla, titulo, items, sel):
    w, h = pantalla.get_size()
    panel, rects = _ui_geo_lista(w, h, len(items))
    _ui_fondo(pantalla, w, h)
    _ui_placa(pantalla, titulo, w // 2, 54)
    _ui_panel(pantalla, panel)
    for i in [j for j in range(len(items)) if j != sel] + [sel]:
        it = items[i]
        _ui_boton(pantalla, rects[i], it["texto"], i == sel, False, it.get("icono"), it.get("sub"), None,
                  it.get("bloq", False), False, it.get("llamas"))
    _ui_barra(pantalla, w, h, [("ud", "Elegir"), ("enter", "Aceptar"), ("esc", "Volver")])


def _ui_elegir(pantalla, titulo, items, sel0=0):
    """Lista vertical de tarjetas. Devuelve el indice elegido, None (Esc) o 'salir' (cierra la ventana)."""
    w, h = pantalla.get_size()
    _, rects = _ui_geo_lista(w, h, len(items))
    sel = max(0, min(sel0, len(items) - 1))
    reloj = pygame.time.Clock()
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
                    sel = (sel - 1) % len(items); sonar("ui_mover")
                elif e.key == pygame.K_DOWN:
                    sel = (sel + 1) % len(items); sonar("ui_mover")
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    elegido = sel
            elif e.type == pygame.MOUSEMOTION:
                for i, r in enumerate(rects):
                    if r.collidepoint(e.pos):
                        if sel != i:
                            sonar("ui_mover")
                        sel = i
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                for i, r in enumerate(rects):
                    if r.collidepoint(e.pos):
                        sel = i
                        elegido = i
        if elegido is not None:
            if items[elegido].get("bloq"):
                sonar("ui_volver")
            else:
                sonar("ui_aceptar")
                return elegido
        _ui_dibujar_lista(pantalla, titulo, items, sel)
        pygame.display.flip()
        reloj.tick(30)


def _ui_dibujar_tienda(pantalla, d, pers, nombres, col, sel, msg, msg_ok):
    w, h = pantalla.get_size()
    _ui_fondo(pantalla, w, h)
    _ui_placa(pantalla, "Tienda de personalización", w // 2, 50)
    f_m = _fpx_menu(20)
    txt = "EcoMonedas: " + str(d.get("saldo", 0))
    tm = f_m.render(txt, False, (255, 241, 201))
    mon = pygame.Rect(0, 0, tm.get_width() + 60, 34)
    mon.center = (w // 2, 100)
    pantalla.blit(_cu_madera(mon.w, mon.h), mon)
    pantalla.blit(f_m.render(txt, False, (58, 28, 6)), tm.get_rect(center=(mon.centerx + 2, mon.centery + 2)))
    pantalla.blit(tm, tm.get_rect(center=mon.center))
    top = 128
    ancho = (w - 90) // 2
    alto = max(300, h - top - 78 - 30)
    f_n = _fpx_menu(22)
    for c, p in enumerate(pers):
        caja = pygame.Rect(30 + c * (ancho + 30), top, ancho, alto)
        _ui_panel(pantalla, caja, c == col)
        pantalla.blit(f_n.render(nombres[p], False, UI["oro"]), (caja.x + 24, caja.y + 22))
        n = len(SKINS[p])
        rh = max(40, min(60, (alto - 76) // n - 8))
        eq = skin_equipada(p, d)
        saldo = d.get("saldo", 0)
        for i, (nom, precio, _) in enumerate(SKINS[p]):
            r = pygame.Rect(caja.x + 24, caja.y + 56 + i * (rh + 8), caja.w - 48 - 160, rh)
            if i == eq:
                est_txt, est_col = "Equipada", UI["vida"]
            elif skin_comprada(p, i, d):
                est_txt, est_col = "Comprada", UI["ceniza"]
            else:
                est_txt = str(precio) + " EcoMonedas"
                est_col = UI["oro_hi"]
                if saldo < precio:
                    est_txt += "  (faltan " + str(precio - saldo) + ")"
                    est_col = (255, 120, 110)
            _ui_boton(pantalla, r, nom, i == sel[c] and c == col, False, None, est_txt, est_col)
            if i == sel[c] and c != col:
                pygame.draw.rect(pantalla, UI["oro_lo"], r.inflate(8, 8), 2)
        vent = pygame.Rect(caja.right - 24 - 148, caja.y + 56, 148, caja.h - 56 - 28)
        _cu_escalon(pantalla, vent.inflate(4, 4), UI["negro"], 3)
        _cu_escalon(pantalla, vent, UI["bosque_lo"], 3)
        tv = _fpx_menu(13).render("Vista previa", False, UI["ceniza"])
        pantalla.blit(tv, tv.get_rect(midtop=(vent.centerx, vent.y + 8)))
        _, spr = sprite_personaje(p, sel[c])
        k = max(1, min((vent.w - 16) // spr.get_width(), (vent.h - 44) // spr.get_height()))
        big = pygame.transform.scale(spr, (spr.get_width() * k, spr.get_height() * k))
        pantalla.blit(big, big.get_rect(center=(vent.centerx, vent.y + 28 + (vent.h - 28) // 2)))
    if msg:
        m = _fpx_menu(18).render(msg, False, UI["vida"] if msg_ok else UI["alerta"])
        pantalla.blit(m, m.get_rect(center=(w // 2, top + alto + 14)))
    _ui_barra(pantalla, w, h, [("lr", "Personaje"), ("ud", "Elegir"), ("enter", "Comprar / equipar"), ("esc", "Volver")])


'''
src = en_texto(src, "def menu_principal(pantalla, fuente):", NUCLEO + "def menu_principal(pantalla, fuente):")
log.append("  ok piezas comunes (tabla UI, panel, placa, boton, barra de teclas)")

# ======================================================================= MENU PRINCIPAL
src = editar_func(src, "menu_principal",
    "rects = _rects_menu(w, h, (2, 4, 2) if len(opciones) == 8 else (len(opciones),))",
    "rects = _ui_rects_principal(w, h, len(opciones))")
src = editar_func(src, "menu_principal",
    "                elif e.key == pygame.K_LEFT:\n"
    "                    cambiar_volumen(-0.1)\n"
    "                elif e.key == pygame.K_RIGHT:\n"
    "                    cambiar_volumen(0.1)\n"
    "                elif e.key == pygame.K_UP:\n"
    "                    sel = (sel - 1) % len(opciones); sonar(\"ui_mover\")\n"
    "                elif e.key == pygame.K_DOWN:\n"
    "                    sel = (sel + 1) % len(opciones); sonar(\"ui_mover\")\n",
    "                elif e.key in (pygame.K_MINUS, pygame.K_KP_MINUS):\n"
    "                    cambiar_volumen(-0.1)\n"
    "                elif e.key in (pygame.K_PLUS, pygame.K_KP_PLUS, pygame.K_EQUALS):\n"
    "                    cambiar_volumen(0.1)\n"
    "                elif e.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT):\n"
    "                    sel = _ui_vecino(rects, sel, int(e.key == pygame.K_RIGHT) - int(e.key == pygame.K_LEFT),\n"
    "                                     int(e.key == pygame.K_DOWN) - int(e.key == pygame.K_UP))\n"
    "                    sonar(\"ui_mover\")\n")
src = editar_func(src, "menu_principal",
    "            for i, r in enumerate(rects):\n"
    "                _dibujar_boton_px(pantalla, r, opciones[i], i == sel, i == _pres[0], \"bloqueada\" in opciones[i], i, False)\n"
    "            _cursor_px(pantalla, rects[sel], pygame.time.get_ticks())\n"
    "            centrado(\"Flechas + Enter, o usa el ratón\", _fpx_menu(16), (150, 175, 160), h - 40)\n",
    "            _ui_dibujar_principal(pantalla, rects, opciones, sel, _pres[0])\n"
    "            centrado(\"Flechas + Enter, o usa el ratón\", _fpx_menu(16), UI[\"ceniza\"], h - 28)\n")
src = editar_func(src, "menu_principal",
    "            for k, linea in enumerate(ayuda_txt):\n"
    "                centrado(linea, fuente, (240, 240, 240), 160 + k * 34)\n",
    "            _ui_ayuda(pantalla, ayuda_txt)\n")
log.append("  ok menu principal y Como jugar")

# ======================================================================= MODOS, DURACION, DIFICULTAD
src = reemplazar_func(src, "seleccionar_modo", r'''def seleccionar_modo(pantalla, fuente):
    """Devuelve 'dos', 'veterinaria' o 'bombero' (rol que controla la IA), None si vuelve, 'salir' si cierra."""
    opciones = [("Dos jugadores", "dos", "Veterinaria: W A S D y E.  Bombero: flechas y ratón.", "dos"),
                ("Solitario: soy el Bombero", "veterinaria", "Flechas y ratón. La IA controla a la veterinaria.", "bombero"),
                ("Solitario: soy la Veterinaria", "bombero", "W A S D y E. La IA controla al bombero.", "vet")]
    items = [dict(texto=o[0], sub=o[2], icono=o[3]) for o in opciones]
    sel0 = 0
    while True:
        i = _ui_elegir(pantalla, "Elige el modo de juego", items, sel0)
        if i == "salir":
            return "salir"
        if i is None:
            return None
        r_ = elegir_dificultad_modo(pantalla, fuente, opciones[i][1])
        if r_ == "salir":
            return "salir"
        if r_ is not None:
            return r_
        sel0 = i
''')
src = reemplazar_func(src, "seleccionar_modo_especial", r'''def seleccionar_modo_especial(pantalla, fuente):
    """Devuelve el id del modo especial, None si vuelve, 'salir' si cierra."""
    ics = ("Jugar", "Modos especiales")
    items = [dict(texto=m[1] + ("" if m[2] else " (próximamente)"), sub=m[3], icono=ics[i % 2], bloq=not m[2])
             for i, m in enumerate(MODOS_ESP)]
    i = _ui_elegir(pantalla, "Modos especiales", items)
    if i == "salir":
        return "salir"
    if i is None:
        return None
    return MODOS_ESP[i][0]
''')
src = reemplazar_func(src, "elegir_duracion", r'''def elegir_duracion(pantalla, fuente):
    # Devuelve 3, 5 o 10 (minutos), None si vuelve, "salir" si cierra la ventana.
    opciones = (3, 5, 10)
    subs = ("Duelo rápido", "Duelo estándar", "Duelo largo")
    items = [dict(texto=str(m) + " minutos", sub=subs[k], icono="reloj") for k, m in enumerate(opciones)]
    i = _ui_elegir(pantalla, "Duración del duelo", items, 1)
    if i == "salir":
        return "salir"
    if i is None:
        return None
    return opciones[i]
''')
src = reemplazar_func(src, "seleccionar_dificultad", r'''def seleccionar_dificultad(pantalla, fuente):
    """Devuelve la clave de dificultad, None si vuelve, 'salir' si cierra."""
    claves = list(IA_NIVELES)
    items = []
    for k, c in enumerate(claves):
        ico = _ICO_DIF.get(c)
        items.append(dict(texto=IA_NIVELES[c]["nombre"], sub=IA_NIVELES[c]["desc"],
                          icono=ico if ico in ICONOS_MENU else None, llamas=k + 1))
    sel0 = claves.index(MODO.get("dif")) if MODO.get("dif") in claves else 1
    i = _ui_elegir(pantalla, "Dificultad del compañero", items, sel0)
    if i == "salir":
        return "salir"
    if i is None:
        return None
    return claves[i]
''')
log.append("  ok modo de juego, modos especiales, duracion y dificultad")

# ======================================================================= TIENDA
src = reemplazar_func(src, "tienda", r'''def tienda(pantalla, fuente):
    # Tienda de skins: devuelve None al volver, o 'salir' si se cierra la ventana.
    pers = ("bombero", "vet")
    nombres = {"bombero": "Bombero", "vet": "Veterinaria"}
    col, sel, msg, msg_ok = 0, [0, 0], "", True
    d = cargar_eco()
    reloj = pygame.time.Clock()
    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return "salir"
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    sonar("ui_volver")
                    return None
                elif e.key in (pygame.K_LEFT, pygame.K_RIGHT):
                    col = 1 - col; sonar("ui_mover")
                elif e.key == pygame.K_UP:
                    sel[col] = (sel[col] - 1) % len(SKINS[pers[col]]); sonar("ui_mover")
                elif e.key == pygame.K_DOWN:
                    sel[col] = (sel[col] + 1) % len(SKINS[pers[col]]); sonar("ui_mover")
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    p, i = pers[col], sel[col]
                    if skin_comprada(p, i, d):
                        msg_ok, msg = equipar_skin(p, i)
                    else:
                        msg_ok, msg = comprar_skin(p, i)
                    sonar("ui_tienda" if msg_ok else "ui_volver")
                    d = cargar_eco()
        _ui_dibujar_tienda(pantalla, d, pers, nombres, col, sel, msg, msg_ok)
        pygame.display.flip()
        reloj.tick(30)
''')
log.append("  ok tienda")

# ======================================================================= PAUSA
src = reemplazar_func(src, "_dibujar_pausa", r'''def _dibujar_pausa(pantalla, est, tab, sel, fondo, inicio):
    w, h = pantalla.get_size()
    F = _SPRITES.setdefault("pausa_f2", {})
    if not F:
        F["t"] = _fpx_menu(28); F["s"] = _fpx_menu(18); F["p"] = _fpx_menu(14)
    f_t, f_s, f_p = F["t"], F["s"], F["p"]
    pantalla.blit(fondo, (0, 0))
    velo = pygame.Surface((w, h), pygame.SRCALPHA); velo.fill((0, 0, 0, 200)); pantalla.blit(velo, (0, 0))
    marco, rt = _rects_pausa(w, h)
    _ui_panel(pantalla, marco)
    pantalla.blit(f_t.render("COMO SE JUEGA" if inicio else "PAUSA", False, UI["oro"]), (marco.x + 28, marco.y + 14))
    for i, r in enumerate(rt):
        if i == tab:
            _cu_boton_px(pantalla, r, UI["brasa"], UI["brasa_hi"], UI["brasa_lo"], (58, 24, 8))
            ct = (255, 255, 245)
        else:
            _cu_boton_px(pantalla, r, UI["bosque"], UI["bosque_hi"], UI["bosque_lo"], UI["negro"])
            ct = UI["texto"]
        t = f_p.render(str(i + 1) + "  " + PAUSA_TABS[i], False, ct)
        pantalla.blit(t, t.get_rect(center=r.center))
    x1 = marco.x + 30
    x2 = marco.x + 30 + marco.w // 2
    y0 = marco.y + 100
    mitad = marco.w // 2 - 54
    if tab == 0:
        def bloque(x, y, titulo, filas):
            pantalla.blit(f_s.render(titulo, False, UI["oro_hi"]), (x, y))
            pygame.draw.line(pantalla, UI["oro"], (x, y + 22), (x + mitad, y + 22))
            y += 32
            for tecla, texto in filas:
                pantalla.blit(f_p.render(tecla, False, UI["oro_hi"]), (x, y))
                pantalla.blit(f_p.render(texto, False, UI["texto"]), (x + 140, y))
                y += 22
            return y + 10
        y = bloque(x1, y0, PAUSA_CTRL[0][0], PAUSA_CTRL[0][1])
        bloque(x1, y, PAUSA_CTRL[1][0], PAUSA_CTRL[1][1])
        bloque(x2, y0, PAUSA_CTRL[2][0], PAUSA_CTRL[2][1])
    elif tab == 1:
        for col, (titulo, filas) in enumerate(PAUSA_HAB):
            x = x1 if col == 0 else x2
            y = y0
            pantalla.blit(f_s.render(titulo, False, UI["oro_hi"]), (x, y))
            pygame.draw.line(pantalla, UI["oro"], (x, y + 22), (x + mitad, y + 22))
            y += 32
            for pref, nombre, desc, clave in filas:
                dibujar_icono_hab(pantalla, pref, est, x, y + 2)
                rec = _recarga_pausa(est, clave)
                pantalla.blit(f_p.render(nombre + ("   " + rec if rec else ""), False, UI["oro_hi"]), (x + 20, y))
                for k, lin in enumerate(_ajustar(desc, f_p, mitad - 30)[:2]):
                    pantalla.blit(f_p.render(lin, False, UI["texto"]), (x + 20, y + 18 + 18 * k))
                y += 58
    elif tab == 2:
        pantalla.blit(f_s.render("ANIMALES DEL NIVEL", False, UI["oro_hi"]), (x1, y0))
        pygame.draw.line(pantalla, UI["oro"], (x1, y0 + 22), (x1 + mitad, y0 + 22))
        y = y0 + 32
        for i_a, (a, st) in enumerate(zip(est["animales"], estados_fauna(est))):
            if i_a in est.get("tratados", ()) and st in ("herido", "aislado", "asustado"):
                st = "atendido"
            pantalla.blit(f_p.render(a[3].capitalize() + ": " + st, False, ESP_INFO[a[3]][1]), (x1, y)); y += 22
        pantalla.blit(f_s.render("ESTADOS", False, UI["oro_hi"]), (x2, y0))
        pygame.draw.line(pantalla, UI["oro"], (x2, y0 + 22), (x2 + mitad, y0 + 22))
        y = y0 + 32
        for lin in ("Herido: el fuego esta en su celda.", "Aislado: el fuego esta a 3 celdas o menos.",
                    "Asustado: el fuego esta a 8 celdas o menos.", "Tranquilo: el fuego esta lejos.",
                    "En evacuacion: va contigo hacia el refugio.", "A salvo: ya llego al refugio.",
                    "Los animales no mueren: si no pueden huir,", "quedan pendientes de rescate."):
            pantalla.blit(f_p.render(lin, False, UI["texto"]), (x2, y)); y += 22
    else:
        canales = [("mus", "Musica"), ("amb", "Ambiente (fuego, viento, aves)"), ("efx", "Efectos")]
        ancho = 300; x0 = marco.centerx - ancho // 2
        for i, (c, nom) in enumerate(canales):
            y = y0 + 20 + i * 64
            _barra_vol(pantalla, x0, y, ancho, nom + "  " + str(int(round(AJ[c] * 100))) + "%", AJ[c], i == sel, AJ["mute"])
        if AJ["mute"]:
            pantalla.blit(f_s.render("SILENCIADO (M)", False, UI["alerta"]), (x0, y0 + 20 + 3 * 64))
    pie = "Tab o 1-4: pestanas   |   Esc, P o Enter: continuar" + ("   |   Audio: arriba/abajo canal, izq/der volumen, M silenciar" if tab == 3 else "")
    pantalla.blit(f_p.render(pie, False, UI["ceniza"]), (marco.x + 30, marco.bottom - 34))
''')
src = editar_func(src, "pantalla_pausa",
    "                pygame.draw.rect(pantalla, (255, 87, 34) if _r.collidepoint(_mp) else (45, 66, 52), _r, border_radius=6)\n"
    "                pygame.draw.rect(pantalla, (255, 200, 120), _r, 2, border_radius=6)\n"
    "                _s = pygame.font.Font(None, 22).render(_t, True, (255, 255, 255))\n"
    "                pantalla.blit(_s, _s.get_rect(center=_r.center))\n",
    "                _ui_boton(pantalla, _r, _t, _r.collidepoint(_mp))\n")
log.append("  ok pausa y 'Como se juega'")

# ======================================================================= CUADERNO: mismo verde que el resto
src = en_texto(src, "_CU_PANEL = (15, 17, 16)\n_CU_PANEL_LO = (43, 48, 45)",
               "_CU_PANEL = (22, 36, 28)\n_CU_PANEL_LO = (34, 56, 42)")
src = en_texto(src,
    "_CU_BTN, _CU_BTN_HI, _CU_BTN_LO, _CU_NEG = (39, 43, 41), (77, 84, 80), (17, 20, 19), (4, 6, 5)",
    "_CU_BTN, _CU_BTN_HI, _CU_BTN_LO, _CU_NEG = (45, 70, 55), (77, 110, 85), (24, 40, 30), (8, 12, 10)")
log.append("  ok Cuaderno: panel verde bosque en vez de negro")


# ======================================================================= ARREGLOS DEL PARCHE ANTERIOR (solo si faltan)
def intentar(nombre, fn):
    global src
    try:
        src = fn(src)
        log.append("  ok " + nombre)
    except SystemExit:
        log.append("  - " + nombre + ": ya aplicado o no aplica (omitido)")


def _cuad_menu(s):
    if "desde_menu" in s:
        raise SystemExit
    s = en_texto(s, "def cuaderno(pantalla, fuente):", "def cuaderno(pantalla, fuente, desde_menu=False):")
    s = en_texto(s, "    fondo = pantalla.copy()\n    _vel = pygame.Surface((w, h)); _vel.fill((4, 8, 6))",
                 "    fondo = fondo_marca(w, h).copy() if desde_menu else pantalla.copy()\n"
                 "    _vel = pygame.Surface((w, h)); _vel.fill((4, 8, 6))")
    return en_texto(s, 'elif op == "Cuaderno de Guardianes":\n                if cuaderno(pantalla, fuente) == "salir":',
                    'elif op == "Cuaderno de Guardianes":\n                if cuaderno(pantalla, fuente, desde_menu=True) == "salir":')


def _cuad_lista(s):
    if "_cu_fuente" in s:
        raise SystemExit
    s = en_texto(s, "min(220, max(150, w // 6)), panel.h - 2 * pad - 8)",
                 "min(300, max(170, w // 4)), panel.h - 2 * pad - 8)")
    s = en_texto(s, "def _cu_mez(a, b, t):",
                 "def _cu_fuente(tam):\n    F = _SPRITES.setdefault(\"cu_fuentes\", {})\n    if tam not in F:\n"
                 "        F[tam] = pygame.font.Font(None, tam)\n    return F[tam]\n\n\ndef _cu_mez(a, b, t):")
    return en_texto(s, '_tn = f_s.render(nom if _abi else "??? bloqueada", True, _ct)',
                    '_txt_f = nom if _abi else "??? bloqueada"\n'
                    '            for _tz in (26, 24, 22, 20, 18, 16):\n'
                    '                _fx = _cu_fuente(_tz)\n'
                    '                if _fx.size(_txt_f)[0] <= r.w - 28 - 26:\n'
                    '                    break\n'
                    '            _tn = _fx.render(_txt_f, True, _ct)')


intentar("Cuaderno: fondo limpio desde el menu", _cuad_menu)
intentar("Cuaderno: lista lateral ancha", _cuad_lista)
intentar("Salon: pestanas mas angostas",
         lambda s: en_texto(s, "tw = max(120, min(200, (w - 200) // 3))", "tw = max(120, min(180, (w - 200) // 3))"))

# ======================================================================= GUARDAR Y VERIFICAR
open(RUTA, "w", encoding="utf-8").write(src)
try:
    py_compile.compile(RUTA, doraise=True)
except py_compile.PyCompileError as e:
    shutil.copy(BAK, RUTA)
    print("ERROR DE SINTAXIS, restauro el original:\n", e); sys.exit(1)


def flakes(ruta):
    r = subprocess.run([sys.executable, "-m", "pyflakes", ruta], capture_output=True, text=True)
    return {re.sub(r"^.*?:\d+:\d+:? ", "", l) for l in (r.stdout + r.stderr).splitlines() if l.strip()}


nuevos = flakes(RUTA) - flakes(BAK)
print("\n".join(log))
print("Avisos NUEVOS de pyflakes:", "ninguno" if not nuevos else "")
for m in sorted(nuevos):
    print("  ", m)
print(f"Listo. Respaldo: {BAK}\nVista previa:  python3 preview_estilo.py")
