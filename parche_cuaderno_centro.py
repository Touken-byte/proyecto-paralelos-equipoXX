#!/usr/bin/env python3
"""Cuaderno: sin puntitos (remaches) en margenes ni en el marco de la imagen; las pestanas ya no se agrandan,
solo se iluminan. Centro de Analisis: titulos en placa de madera, filas con el mismo estilo de boton y barra
inferior con teclas dibujadas. Requiere haber aplicado parche_menus_visual.py (usa _ui_keycap).
Uso: python3 parche_cuaderno_centro.py   (si un ancla no coincide, NO modifica nada)"""
import shutil, sys

RUTA = "juego/guardianes.py"
src = open(RUTA, encoding="utf-8").read()
fallos = []


def cambiar(viejo, nuevo, etiqueta):
    global src
    n = src.count(viejo)
    if n != 1:
        fallos.append("%s (aparece %d veces)" % (etiqueta, n))
        return
    src = src.replace(viejo, nuevo)


if "def _ui_barra_k(" in src:
    sys.exit("Este parche ya estaba aplicado.")
if "def _ui_keycap(" not in src:
    sys.exit("Falta parche_menus_visual.py (define _ui_keycap). No toco nada.")

# ---------- Cuaderno ----------
cambiar('''        for _rx, _ry in ((panel.x + 5, panel.y + 5), (panel.right - 6, panel.y + 5),
                         (panel.x + 5, panel.bottom - 6), (panel.right - 6, panel.bottom - 6)):
            _cu_remache(pantalla, _rx, _ry, acc_c)
''', "", "remaches del panel")
cambiar('''            for _rx, _ry in (_fr.inflate(14, 14).topleft, _fr.inflate(14, 14).topright,
                             _fr.inflate(14, 14).bottomleft, _fr.inflate(14, 14).bottomright):
                _cu_remache(pantalla, _rx, _ry, acc_c)
''', "", "remaches de la imagen")
cambiar("            r = pygame.Rect(x, tab_y - (6 if act else 0), _anch[i], tab_h + (8 if act else 2))\n",
        "            r = pygame.Rect(x, tab_y, _anch[i], tab_h + 2)\n", "tamano de pestanas")
cambiar("                pygame.draw.rect(pantalla, acc, (r.x + 3, panel.y - 2, r.w - 6, 14))\n", "", "empalme de la pestana")
cambiar("            _cy = r.y + (r.h - 2) // 2 + (3 if act else 0)\n", "            _cy = r.y + (r.h - 2) // 2\n", "texto de pestanas")

# ---------- Centro de Analisis ----------
BARRA = '''def _ui_barra_k(pantalla, w, h, items):
    """Barra de madera inferior con teclas de texto: [("Flechas", "Cambiar"), ("Esc", "Volver")]."""
    f = _fpx_menu(16)
    tot = sum(f.size(k)[0] + 22 + f.size(l)[0] + 26 for k, l in items)
    barra = pygame.Rect(0, h - 58, max(300, tot + 36), 44)
    barra.centerx = w // 2
    pantalla.blit(_cu_madera(barra.w, barra.h), barra)
    x = barra.x + 16
    for k, l in items:
        x = _ui_keycap(pantalla, x, barra.centery, k, f)
        t = f.render(l, False, (255, 240, 205))
        pantalla.blit(t, (x + 4, barra.centery - t.get_height() // 2))
        x += 4 + t.get_width() + 22


def centro_analisis('''
cambiar("def centro_analisis(", BARRA, "def centro_analisis")
cambiar("    f_p = pygame.font.Font(None, 22)\n    fondo = fondo_marca(w, h)\n    idx = [p[2] for p in CENTRO_PARAMS]",
        "    f_p = pygame.font.Font(None, 24)\n    fondo = fondo_marca(w, h)\n    idx = [p[2] for p in CENTRO_PARAMS]", "letra del Centro")
for txt, y in (("Resultados del Vigía", 36), ("Centro de Análisis y Predicción", 46),
               ("Últimas partidas", 40), ("Paralelismo y tecnologías", 40)):
    cambiar('            t = f_tit.render("%s", True, (255, 170, 60))\n'
            '            pantalla.blit(t, t.get_rect(center=(w // 2, %d)))\n' % (txt, y),
            '            _ui_placa(pantalla, "%s", w // 2, 40)\n' % txt, "titulo " + txt)
cambiar("                pygame.draw.rect(pantalla, (255, 87, 34) if k == sel else (50, 60, 52), r, border_radius=6)\n",
        '''                _c = ((UI["brasa"], UI["brasa_hi"], UI["brasa_lo"], (58, 24, 8)) if k == sel
                      else (UI["bosque"], UI["bosque_hi"], UI["bosque_lo"], UI["negro"]))
                _cu_boton_px(pantalla, r, *_c)
''', "filas de parametros")
cambiar("pantalla.blit(av, av.get_rect(center=(w // 2, h - 54)))", "pantalla.blit(av, av.get_rect(center=(w // 2, h - 84)))", "aviso")
for viejo, items in (
    ('"Flechas o clic: cambiar  |  Enter: calcular  |  Tab: otras páginas  |  Esc: volver"',
     '[("Flechas", "Cambiar"), ("Enter", "Calcular"), ("Tab", "Páginas"), ("Esc", "Volver")]'),
    ('"Tab: paralelismo  |  Esc o clic: volver a los parámetros"', '[("Tab", "Paralelismo"), ("Esc", "Volver")]'),
    ('"Enter o clic: comparar  |  Tab: parámetros  |  Esc: volver"',
     '[("Enter", "Comparar"), ("Tab", "Parámetros"), ("Esc", "Volver")]')):
    cambiar("            ay = f_p.render(%s, True, (190, 190, 190))\n"
            "            pantalla.blit(ay, ay.get_rect(center=(w // 2, h - 30)))\n" % viejo,
            "            _ui_barra_k(pantalla, w, h, %s)\n" % items, "barra " + viejo[:20])

if fallos:
    print("NO SE MODIFICO NADA. No encontre (o no era unico):")
    for f in fallos:
        print("  -", f)
    sys.exit(1)
shutil.copy(RUTA, RUTA + ".bak_cuaderno_centro")
open(RUTA, "w", encoding="utf-8").write(src)
print("OK. Copia de seguridad: " + RUTA + ".bak_cuaderno_centro")
