#!/usr/bin/env python3
"""Restaura el menu principal clasico: una columna (2 + 4 + 2 botones), botones con icono,
texto centrado y la flecha dorada animada (_cursor_px). Uso: python3 parche_menu_clasico.py"""
import re, shutil, sys

RUTA = "juego/guardianes.py"
src = open(RUTA, encoding="utf-8").read()


def reemplazar_funcion(texto, nombre, nuevo):
    m = re.search(r"^def %s\(.*?(?=^(?:def |class |@|#|[A-Za-z_][A-Za-z_0-9]* *=)|\Z)" % re.escape(nombre),
                  texto, re.S | re.M)
    if not m:
        return None
    return texto[:m.start()] + nuevo.rstrip("\n") + "\n\n\n" + texto[m.end():]


for necesario in ("def _dibujar_boton_px(", "def _cursor_px(", "def _rects_menu(", "_ESTILOS_BOTON", "_PX_CACHE"):
    if necesario not in src:
        sys.exit("No encuentro " + necesario + ": no toco nada.")

RECTS = r'''def _ui_rects_principal(w, h, n):
    """Menu principal: una columna de botones agrupados (Jugar y Modos / cuatro centrales / Como jugar y Salir)."""
    if n == 8:
        return _rects_menu(w, h, (2, 4, 2))
    return _rects_menu(w, h, (n,))
'''
DIBUJO = r'''def _ui_dibujar_principal(pantalla, rects, opciones, sel, pres):
    icos = {"Tienda": "bolsa"}
    for i in [j for j in range(len(rects)) if j != sel] + [sel]:
        op = opciones[i]
        _dibujar_boton_px(pantalla, rects[i], op, i == sel, i == pres, False, i, False, icos.get(op, op))
    _cursor_px(pantalla, rects[sel], pygame.time.get_ticks())
'''
for nombre, nuevo in (("_ui_rects_principal", RECTS), ("_ui_dibujar_principal", DIBUJO)):
    r = reemplazar_funcion(src, nombre, nuevo)
    if r is None:
        sys.exit("No encuentro def " + nombre + ": no toco nada.")
    src = r

shutil.copy(RUTA, RUTA + ".bak_menu_clasico")
open(RUTA, "w", encoding="utf-8").write(src)
print("OK: menu principal restaurado. Copia de seguridad: " + RUTA + ".bak_menu_clasico")
