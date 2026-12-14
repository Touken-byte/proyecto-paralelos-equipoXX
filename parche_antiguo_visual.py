#!/usr/bin/env python3
"""Moderniza lo que seguia con el estilo viejo (esquinas redondeadas, cajas planas):
seleccion de nivel (titulo en placa, flechas, tarjetas, ficha y pie), pausa (botones y pestanas),
botones y tarjetas del final de partida, barra de volumen y alerta del refugio.
Requiere los parches anteriores (_ui_pestana, _ui_flecha, _ui_barra_k, _ui_boton).
Cada bloque es independiente: si uno no coincide, se omite y te lo dice; los demas se aplican.
Uso: python3 parche_antiguo_visual.py"""
import re, shutil, sys

RUTA = "juego/guardianes.py"
src = open(RUTA, encoding="utf-8").read()
hechos, omitidos = [], []

for necesario in ("def _ui_pestana(", "def _ui_flecha(", "def _ui_barra_k(", "def _ui_boton(", "def _ui_panel(", "def _ui_placa("):
    if necesario not in src:
        sys.exit("Falta " + necesario + " (parches anteriores). No toco nada.")
if "# antiguo_visual" in src:
    sys.exit("Este parche ya estaba aplicado.")


def cambiar(viejo, nuevo, etiqueta):
    global src
    if src.count(viejo) != 1:
        omitidos.append("%s (aparece %d veces)" % (etiqueta, src.count(viejo)))
        return
    src = src.replace(viejo, nuevo)
    hechos.append(etiqueta)


def funcion(nombre, nuevo, etiqueta):
    global src
    m = re.search(r"^def %s\(.*?(?=^(?:def |class |@|#|[A-Za-z_][A-Za-z_0-9]* *=)|\Z)" % re.escape(nombre), src, re.S | re.M)
    if not m:
        omitidos.append(etiqueta + " (no hallo def " + nombre + ")")
        return
    src = src[:m.start()] + nuevo.rstrip("\n") + "\n\n\n" + src[m.end():]
    hechos.append(etiqueta)


# ---------- Seleccion de nivel ----------
cambiar('''        tit = f_tit.render(est["nombre"], True, (60, 36, 10))
        pantalla.blit(tit, tit.get_rect(center=(w // 2, 42)))
        sub = fuente.render(f"{est['meses']}  -  {zonas.index(zona) + 1} de {len(zonas)}", True, (70, 44, 14))
        pantalla.blit(sub, sub.get_rect(center=(w // 2, 72)))
''', '''        _ui_placa(pantalla, est["nombre"], w // 2, 36)  # antiguo_visual
        sub = fuente.render(f"{est['meses']}  -  {zonas.index(zona) + 1} de {len(zonas)}", True, (70, 44, 14))
        pantalla.blit(sub, sub.get_rect(center=(w // 2, 82)))
''', "titulo de estacion en placa")
cambiar('''            pygame.draw.rect(pantalla, (74, 44, 10), r_f, border_radius=4)
            pygame.draw.rect(pantalla, (255, 200, 90), r_f, 2, border_radius=4)
            cx_f, cy_f = r_f.center
            pygame.draw.lines(pantalla, (255, 200, 90), False,
                              [(cx_f - 5 * sentido, cy_f - 10), (cx_f + 5 * sentido, cy_f), (cx_f - 5 * sentido, cy_f + 10)], 4)
''', '''            _ui_flecha(pantalla, r_f, sentido, r_f.collidepoint(pygame.mouse.get_pos()))
''', "flechas de estacion")
cambiar('''            pygame.draw.rect(pantalla, (40, 52, 44), r, border_radius=8)
            pygame.draw.rect(pantalla, (255, 200, 120) if i == sel else (90, 90, 90), r, 3, border_radius=8)
''', '''            _marco = _cu_mez(UI["oro"], UI["oro_hi"], 0.5 + 0.5 * math.sin(ahora / 260.0)) if i == sel else UI["humo"]
            _cu_escalon(pantalla, r.inflate(6, 6), _marco, 4)
            _cu_escalon(pantalla, r, (30, 46, 36), 4)
''', "tarjetas de mapa")
cambiar('''        ficha = pygame.Rect(mg, py, w - 2 * mg, h - py - 44)
        pygame.draw.rect(pantalla, (32, 44, 36), ficha, border_radius=8)
        pygame.draw.rect(pantalla, (255, 170, 60), ficha, 2, border_radius=8)
''', '''        ficha = pygame.Rect(mg, py, w - 2 * mg, h - py - 70)
        _ui_panel(pantalla, ficha)
''', "ficha del nivel")
cambiar('''        v = fuente.render("Izq/Der: nivel   Arriba/Abajo o flechas: estación   Enter: jugar   Esc: volver", True, (170, 170, 170))
        pantalla.blit(v, v.get_rect(center=(w // 2, h - 22)))
''', '''        _ui_barra_k(pantalla, w, h, [("Izq/Der", "Nivel"), ("Arriba/Abajo", "Estación"), ("Enter", "Jugar"), ("Esc", "Volver")])
''', "pie de la seleccion de nivel")

# ---------- Pausa ----------
cambiar('''    for i, r in enumerate(rt):
        if i == tab:
            _cu_boton_px(pantalla, r, UI["brasa"], UI["brasa_hi"], UI["brasa_lo"], (58, 24, 8))
            ct = (255, 255, 245)
        else:
            _cu_boton_px(pantalla, r, UI["bosque"], UI["bosque_hi"], UI["bosque_lo"], UI["negro"])
            ct = UI["texto"]
        t = f_p.render(str(i + 1) + "  " + PAUSA_TABS[i], False, ct)
        pantalla.blit(t, t.get_rect(center=r.center))
''', '''    for i, r in enumerate(rt):
        _ui_pestana(pantalla, r, str(i + 1) + "  " + PAUSA_TABS[i], i == tab, r.collidepoint(pygame.mouse.get_pos()), None)
''', "pestanas de la pausa")
cambiar('''    try:
        pantalla.blit(_cu_icono(icono, UI["oro_hi"], 1), (x, rr.centery - 8))
        x += 24
    except Exception:
        pass
''', '''    if icono:
        try:
            pantalla.blit(_cu_icono(icono, UI["oro_hi"], 1), (x, rr.centery - 8))
            x += 24
        except Exception:
            pass
''', "pestana sin icono")
cambiar('''    b_menu = pygame.Rect(w - 330, 6, 150, 28)
    b_salir = pygame.Rect(w - 170, 6, 150, 28)
''', '''    _mc = _rects_pausa(w, h)[0]
    b_menu = pygame.Rect(_mc.right - 24 - 2 * 190 - 12, _mc.y + 10, 190, 32)
    b_salir = pygame.Rect(_mc.right - 24 - 190, _mc.y + 10, 190, 32)
''', "botones Menu y Salir de la pausa")
cambiar('F["p"] = _fpx_menu(14)', 'F["p"] = _fpx_menu(16)', "letra de la pausa")

# ---------- Final de partida ----------
cambiar('''        r = pygame.Rect(caja.x + k * (bw + gap), caja.bottom + 44, bw, 38)
        pygame.draw.rect(pantalla, (0, 0, 0), r.move(0, 3), border_radius=8)
        pygame.draw.rect(pantalla, (255, 87, 34) if (r.collidepoint(mp) or a == "siguiente") else (45, 66, 52), r, border_radius=8)
        pygame.draw.rect(pantalla, (255, 200, 120), r, 2, border_radius=8)
        t = fnt.render(txt, True, (255, 255, 255))
        pantalla.blit(t, t.get_rect(center=r.center))
''', '''        r = pygame.Rect(caja.x + k * (bw + gap), caja.bottom + 38, bw, 44)
        _ui_boton(pantalla, r, txt, r.collidepoint(mp) or a == "siguiente")
''', "botones del final de partida")
cambiar('''        pygame.draw.rect(pantalla, (12, 22, 16), r, border_radius=8)
        pygame.draw.rect(pantalla, (90, 120, 95), r, 1, border_radius=8)
''', '''        _cu_escalon(pantalla, r.inflate(4, 4), UI["oro_lo"], 3)
        _cu_escalon(pantalla, r, (12, 22, 16), 3)
''', "tarjetas de datos del final")

# ---------- Volumen y alerta del refugio ----------
funcion("_barra_vol", r'''def _barra_vol(pantalla, x, y, ancho, texto, frac, activo=False, mute=False):
    # Panel pixel art con texto y barra en bloques: el mismo aspecto en el inicio, los ajustes y la pausa.
    r = pygame.Rect(x - 6, y - 4, ancho + 12, 40)
    _cu_escalon(pantalla, r.inflate(4, 4), UI["oro"] if activo else UI["oro_lo"], 3)
    _cu_escalon(pantalla, r, (14, 22, 18), 3)
    pantalla.blit(_fpx_menu(16).render(texto, False, UI["oro_hi"] if activo else UI["texto"]), (x, y - 1))
    pantalla.fill(UI["negro"], (x - 2, y + 21, ancho + 4, 12))
    pantalla.fill((38, 56, 44), (x, y + 23, ancho, 8))
    if not mute:
        n = int(ancho * max(0.0, min(1.0, frac)))
        pantalla.fill(UI["vida"], (x, y + 23, n, 8))
        pantalla.fill((160, 245, 180), (x, y + 23, n, 3))
''', "barra de volumen")
cambiar('"Musica " + str(int(round(AJ["mus"] * 100)))', '"Música " + str(int(round(AJ["mus"] * 100)))', "tilde de Musica")
cambiar('''        pygame.draw.rect(pantalla, (170, 30, 30), caja, border_radius=6)
        pygame.draw.rect(pantalla, (255, 200, 200), caja, 2, border_radius=6)
''', '''        _cu_escalon(pantalla, caja.inflate(4, 4), (60, 8, 8), 3)
        _cu_escalon(pantalla, caja, UI["alerta"], 3)
        pantalla.fill((255, 150, 130), (caja.x + 3, caja.y, caja.w - 6, 2))
''', "alerta del refugio")

print("Aplicados (%d):" % len(hechos))
for h_ in hechos:
    print("  +", h_)
if omitidos:
    print("Omitidos (no coincidia el codigo):")
    for o in omitidos:
        print("  -", o)
if not hechos:
    sys.exit("No se aplico nada.")
shutil.copy(RUTA, RUTA + ".bak_antiguo")
open(RUTA, "w", encoding="utf-8").write(src)
print("Copia de seguridad: " + RUTA + ".bak_antiguo")
