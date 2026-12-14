#!/usr/bin/env python3
"""Unifica el estilo pixel art de Salon de Guardianes, Como jugar, Centro de Analisis y fin de duelo.
Agrega _ui_keycap, _ui_pestana y _ui_flecha. Uso: python3 parche_menus_visual.py
Si algun ancla no se encuentra, NO modifica nada y te dice cual fue."""
import re, shutil, sys

RUTA = "juego/guardianes.py"
src = open(RUTA, encoding="utf-8").read()
fallos, avisos = [], []


def reemplazar_funcion(nombre, nuevo):
    global src
    m = re.search(r"^def %s\(.*?(?=^(?:def |class |@|#|[A-Za-z_][A-Za-z_0-9]* *=)|\Z)" % re.escape(nombre),
                  src, re.S | re.M)
    if not m:
        fallos.append("def " + nombre)
        return
    src = src[:m.start()] + nuevo.rstrip("\n") + "\n\n\n" + src[m.end():]


def cambiar(viejo, nuevo, etiqueta):
    global src
    if src.count(viejo) != 1:
        fallos.append(etiqueta + " (aparece %d veces)" % src.count(viejo))
        return
    src = src.replace(viejo, nuevo)


def tilde(viejo, nuevo):
    global src
    if viejo in src:
        src = src.replace(viejo, nuevo)
    else:
        avisos.append("sin cambio: " + viejo)


# ---------- 1) componentes nuevos (antes de _ui_boton) ----------
COMPONENTES = r'''def _ui_keycap(pantalla, x, cy, txt, f):
    """Tecla dibujada con texto (Q, E, Clic izq., ...). Devuelve su borde derecho."""
    t = f.render(txt, False, (255, 255, 255))
    r = pygame.Rect(x + 2, cy - 13, max(26, t.get_width() + 14), 26)
    _cu_boton_px(pantalla, r, (70, 74, 90), (140, 146, 170), (44, 47, 60), (18, 18, 24))
    pantalla.blit(t, t.get_rect(center=(r.centerx, r.centery - 1)))
    return r.right + 4


def _ui_pestana(pantalla, r, texto, activa, hover, icono):
    """Pestana pixel art: activa = brasa con aro dorado y sube 2 px; hover = bosque claro."""
    rr = r.move(0, -2) if activa else r
    if activa:
        base, hi, lo, bor, ct = UI["brasa"], UI["brasa_hi"], UI["brasa_lo"], (58, 24, 8), (255, 255, 245)
        _cu_escalon(pantalla, rr.inflate(8, 8), UI["oro"], 3)
    elif hover:
        base, hi, lo, bor, ct = UI["bosque_hi"], (110, 150, 120), UI["bosque"], UI["negro"], UI["texto"]
    else:
        base, hi, lo, bor, ct = UI["bosque"], UI["bosque_hi"], UI["bosque_lo"], UI["negro"], UI["texto"]
    _cu_boton_px(pantalla, rr, base, hi, lo, bor)
    x = rr.x + 12
    try:
        pantalla.blit(_cu_icono(icono, UI["oro_hi"], 1), (x, rr.centery - 8))
        x += 24
    except Exception:
        pass
    tam = 22
    f = _fpx_menu(tam)
    while f.size(texto)[0] > rr.right - 8 - x and tam > 12:
        tam -= 1
        f = _fpx_menu(tam)
    tt, ts = f.render(texto, False, ct), f.render(texto, False, (20, 10, 4))
    tx = x + max(0, (rr.right - 8 - x - tt.get_width()) // 2)
    ty = rr.centery - tt.get_height() // 2
    pantalla.blit(ts, (tx + 1, ty + 1))
    pantalla.blit(tt, (tx, ty))


def _ui_flecha(pantalla, r, sentido, hover=False):
    """Boton cuadrado con flecha pixel. sentido: -1 izquierda, 1 derecha."""
    if hover:
        c = (UI["brasa"], UI["brasa_hi"], UI["brasa_lo"], (58, 24, 8))
    else:
        c = (UI["bosque"], UI["bosque_hi"], UI["bosque_lo"], UI["negro"])
    _cu_boton_px(pantalla, r, *c)
    cx, cy = r.center
    for k in range(4):
        hh = (4 - k) * 4
        x = cx - 6 + k * 3 if sentido > 0 else cx + 3 - k * 3
        pantalla.fill((255, 240, 200), (x, cy - hh // 2, 3, hh))


'''
if "def _ui_pestana(" in src:
    avisos.append("los componentes ya estaban: no se duplican")
else:
    cambiar("def _ui_boton(", COMPONENTES + "def _ui_boton(", "ancla de def _ui_boton")

# ---------- 2) Como jugar: secciones con teclas dibujadas ----------
AYUDA = r'''_AYUDA_COLS = (
    ((("BOMBERO", (
        (("Flechas",), "Moverse"),
        (("Clic izq.",), "Cortafuegos: frena el fuego"),
        (("Clic der.",), "Mochila: apaga una celda"),
        (("G",), "Manguera"),
        (("T",), "Torre"))),
      ("VETERINARIA", (
        (("W", "A", "S", "D"), "Moverse"),
        (("E",), "Recoger o soltar un animal"),
        (("X",), "Rastreo"),
        (("Q",), "Señal de auxilio"),
        (("K",), "Conocimiento silvestre"))))),
    ((("GENERAL", (
        (("P",), "Pausa"),
        (("Retroceso",), "Deshacer la última acción"),
        (("R",), "Reiniciar"),
        (("M",), "Silenciar la música"),
        (("O",), "Ajustes de audio"),
        (("N",), "Cuaderno (pausa)"))),
      ("OBJETIVO", "Apaga el incendio, conserva el mayor bosque posible y lleva los animales al refugio (zona verde)."))),
)


def _ui_ayuda(pantalla, lineas):
    """Pantalla 'Como jugar': dos columnas con secciones y teclas dibujadas."""
    w, h = pantalla.get_size()
    f, f_h = _fpx_menu(20), _fpx_menu(24)
    pw = max(360, min(980, w - 80))
    r = pygame.Rect((w - pw) // 2, 128, pw, max(200, h - 128 - 64))
    _ui_panel(pantalla, r)
    pantalla.set_clip(r.inflate(-24, -24))
    colw = (r.w - 90) // 2
    for c, secciones in enumerate(_AYUDA_COLS):
        x = r.x + 34 + c * (colw + 22)
        y = r.y + 24
        for titulo, filas in secciones:
            pantalla.blit(f_h.render(titulo, False, UI["oro"]), (x, y))
            pantalla.fill(UI["oro_lo"], (x, y + 26, colw, 3))
            y += 38
            if isinstance(filas, str):
                for parte in _ajustar(filas, f, colw):
                    pantalla.blit(f.render(parte, False, UI["texto"]), (x, y))
                    y += 24
                y += 12
                continue
            for teclas, texto in filas:
                xk = x
                for t in teclas:
                    xk = _ui_keycap(pantalla, xk, y + 12, t, f)
                lin = _ajustar(texto, f, colw - 140)
                for k, parte in enumerate(lin):
                    pantalla.blit(f.render(parte, False, UI["texto"]), (x + 140, y + 4 + k * 18))
                y += max(28, 18 * len(lin) + 10)
            y += 12
    pantalla.set_clip(None)
    fin = f.render(lineas[-1], False, UI["oro_hi"])
    pantalla.blit(fin, fin.get_rect(center=(w // 2, r.bottom + 22)))
'''
reemplazar_funcion("_ui_ayuda", AYUDA)

# ---------- 3) Salon de Guardianes ----------
reemplazar_funcion("_sg_banner", r'''def _sg_banner(pantalla, w, ahora):
    _ui_placa(pantalla, "Salón de Guardianes", w // 2, 42)
''')
reemplazar_funcion("_sg_caja", r'''def _sg_caja(sup, r, hover=False, sel=False):
    _cu_escalon(sup, r.inflate(4, 4), UI["negro"], 3)
    base = UI["brasa"] if hover else (UI["bosque_hi"] if sel else UI["bosque"])
    _cu_escalon(sup, r, base, 3)
    sup.fill(UI["brasa_hi"] if hover else UI["bosque_hi"], (r.x + 3, r.y, r.w - 6, 3))
    sup.fill(UI["brasa_lo"] if hover else UI["bosque_lo"], (r.x + 3, r.bottom - 4, r.w - 6, 4))
''')
reemplazar_funcion("_sg_pie", r'''def _sg_pie(pantalla, w, h, f_p, modo):
    teclas = [("lr", "Modo")]
    if modo == "record":
        teclas += [("ud", "Elegir"), ("enter", "Desplegar")]
    elif modo == "desafio":
        teclas += [("ud", "Desplazar")]
    teclas += [("esc", "Volver")]
    _ui_barra(pantalla, w, h, teclas)
''')
cambiar('''            sel = (i_ == pag)
            hov = r_.collidepoint(mp)
            rr = r_.move(0, -2) if sel else r_
            _cu_escalon(pantalla, rr.inflate(4, 4), (0, 0, 0), 3)
            _cu_escalon(pantalla, rr, (226, 86, 42) if sel else ((70, 98, 76) if hov else (45, 66, 52)), 3)
            pygame.draw.rect(pantalla, (255, 200, 120), rr, 2 if sel else 1)
            ic = _sg_seguro(_cu_icono, iconos[i_], (245, 176, 40), 1)
            if ic is not None:
                pantalla.blit(ic, (rr.x + 10, rr.centery - 8))
            _sg_txt(pantalla, SALON_PAGINAS[i_][0], f_tab, (255, 255, 255), (rr.centerx + 8, rr.centery), True)
''', '''            _ui_pestana(pantalla, r_, SALON_PAGINAS[i_][0], i_ == pag, r_.collidepoint(mp), iconos[i_])
''', "pestanas del Salon")
cambiar('''            sg = -1 if k_ == 0 else 1
            hov = r_.collidepoint(mp)
            pygame.draw.rect(pantalla, (226, 86, 42) if hov else (30, 40, 34), r_, border_radius=4)
            pygame.draw.rect(pantalla, (255, 200, 120), r_, 2, border_radius=4)
            cx_, cy_ = r_.center
            pygame.draw.polygon(pantalla, (255, 255, 255), [(cx_ - 4 * sg, cy_ - 8), (cx_ + 5 * sg, cy_), (cx_ - 4 * sg, cy_ + 8)])
''', '''            _ui_flecha(pantalla, r_, -1 if k_ == 0 else 1, r_.collidepoint(mp))
''', "flechas del Salon")
cambiar('''        pygame.draw.rect(pantalla, (0, 0, 0), caja.move(5, 6))
        pygame.draw.rect(pantalla, (20, 32, 25), caja)
        pygame.draw.rect(pantalla, (255, 170, 60), caja, 3)
        pygame.draw.rect(pantalla, (90, 120, 95), caja.inflate(-12, -12), 1)
        for cxr, cyr in (caja.topleft, caja.topright, caja.bottomleft, caja.bottomright):
            pygame.draw.rect(pantalla, (255, 211, 90), (cxr - 5, cyr - 5, 10, 10))
''', '''        _ui_panel(pantalla, caja)
''', "caja del Salon")
cambiar("    f_v, f_l = _fpx_menu(30), _fpx_menu(14)\n", "    f_v, f_l = _fpx_menu(34), _fpx_menu(18)\n", "fuentes de las tarjetas")
cambiar("    ch = 124\n", "    ch = 140\n", "alto de las tarjetas")

# ---------- 4) Centro de Analisis: botones pixel y texto que no se corta ----------
cambiar('''    f_n = pygame.font.Font(None, 30)
    f_p = pygame.font.Font(None, 22)
    fondo = fondo_marca(w, h)
    idx = [p[2] for p in CENTRO_PARAMS]''', '''    f_n = pygame.font.Font(None, 26)
    f_p = pygame.font.Font(None, 22)
    fondo = fondo_marca(w, h)
    idx = [p[2] for p in CENTRO_PARAMS]''', "fuente del Centro de Analisis")
cambiar('''        pygame.draw.rect(pantalla, (255, 87, 34) if activo else (45, 66, 52), r, border_radius=6)
        pygame.draw.rect(pantalla, (255, 200, 120) if activo else (90, 120, 95), r, 2, border_radius=6)
        s = f_n.render(txt, True, BLANCO)''', '''        c = ((UI["brasa"], UI["brasa_hi"], UI["brasa_lo"], (58, 24, 8)) if activo
             else (UI["bosque"], UI["bosque_hi"], UI["bosque_lo"], UI["negro"]))
        _cu_boton_px(pantalla, r, *c)
        s = f_n.render(txt, True, BLANCO)''', "boton del Centro de Analisis")
cambiar('''        pygame.draw.rect(pantalla, (30, 40, 34), r, border_radius=4)
        pygame.draw.rect(pantalla, (255, 200, 120), r, 2, border_radius=4)
        cx, cy = r.center
        pygame.draw.polygon(pantalla, BLANCO,
                            [(cx - 4 * sentido, cy - 7), (cx + 5 * sentido, cy), (cx - 4 * sentido, cy + 7)])
''', '''        _ui_flecha(pantalla, r, sentido, r.collidepoint(pygame.mouse.get_pos()))
''', "flecha del Centro de Analisis")

# ---------- 5) Fin del duelo: botones con el estilo comun ----------
cambiar('''            pygame.draw.rect(pantalla, (0, 0, 0), r.move(0, 3), border_radius=8)
            pygame.draw.rect(pantalla, (255, 87, 34) if r.collidepoint(mp) else (45, 66, 52), r, border_radius=8)
            pygame.draw.rect(pantalla, (255, 200, 120), r, 2, border_radius=8)
            tt = f_b.render(txt, True, (255, 255, 255))
            pantalla.blit(tt, tt.get_rect(center=r.center))
''', '''            _ui_boton(pantalla, r, txt, r.collidepoint(mp))
''', "botones del fin de duelo")

# ---------- 6) Tildes que faltaban (si no estan, solo avisa) ----------
for v, n in (('"COMO SE JUEGA"', '"CÓMO SE JUEGA"'), ('("mus", "Musica")', '("mus", "Música")'),
             ("Tab o 1-4: pestanas", "Tab o 1-4: pestañas"),
             ("Herido: el fuego esta en su celda.", "Herido: el fuego está en su celda."),
             ("Aislado: el fuego esta a 3 celdas o menos.", "Aislado: el fuego está a 3 celdas o menos."),
             ("Asustado: el fuego esta a 8 celdas o menos.", "Asustado: el fuego está a 8 celdas o menos."),
             ("Tranquilo: el fuego esta lejos.", "Tranquilo: el fuego está lejos."),
             ("En evacuacion: va contigo", "En evacuación: va contigo"),
             ("A salvo: ya llego al refugio.", "A salvo: ya llegó al refugio.")):
    tilde(v, n)

if fallos:
    print("NO SE MODIFICO NADA. No encontre (o no era unico):")
    for f_ in fallos:
        print("  -", f_)
    print("Pegame esa parte del codigo y lo ajusto.")
    sys.exit(1)
shutil.copy(RUTA, RUTA + ".bak_menus")
open(RUTA, "w", encoding="utf-8").write(src)
print("OK. Copia de seguridad: " + RUTA + ".bak_menus")
for a in avisos:
    print("  aviso:", a)
