#!/usr/bin/env python3
"""1) Los botones de las secciones usan el mismo cuerpo que los del menu principal (borde en escalon, bisel de 3 px)
y el seleccionado anima: aro dorado que late y un brillo que lo recorre. Ya no 'se agranda'.
2) Letras pequenas de los menus (_fpx_menu) suben 2 px.
Uso: python3 parche_botones_letras.py   (si un ancla no coincide, NO modifica nada)"""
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


if "def _ui_cuerpo_boton(" in src:
    sys.exit("Este parche ya estaba aplicado.")

CUERPO = '''def _ui_cuerpo_boton(pantalla, r, base, hi, lo, bor):
    """Cuerpo del boton con la misma estructura del menu principal (borde en escalon, bisel de 3 px)."""
    x, y, w, h = r
    _escalon_px(pantalla, x, y, w, h, bor, 2)
    _escalon_px(pantalla, x + 3, y + 3, w - 6, h - 6, base, 1)
    pantalla.fill(hi, (x + 6, y + 3, w - 12, 3))
    pantalla.fill(hi, (x + 3, y + 6, 3, h - 12))
    pantalla.fill(lo, (x + 6, y + h - 6, w - 12, 3))
    pantalla.fill(lo, (x + w - 6, y + 6, 3, h - 12))


def _ui_boton('''
cambiar("def _ui_boton(", CUERPO, "def _ui_boton")

cambiar('''    if sel and not bloq:
        _cu_escalon(pantalla, rr.inflate(12, 12), UI["oro"], 4)
    _cu_boton_px(pantalla, rr, base, hi, lo, bor)
    b = 3 if rr.h >= 56 else 2
''', '''    _t = pygame.time.get_ticks()
    if sel and not bloq:
        _p = 0.5 + 0.5 * math.sin(_t / 260.0)
        _cu_escalon(pantalla, rr.inflate(12, 12), _cu_mez(UI["oro"], UI["oro_hi"], _p), 4)
    _ui_cuerpo_boton(pantalla, rr, base, hi, lo, bor)
    if sel and not bloq:
        _clip = pantalla.get_clip()
        pantalla.set_clip(rr.inflate(-8, -8))
        pantalla.fill(hi, ((rr.x + (_t // 12) % (rr.w + 60) - 30), rr.y + 6, 10, rr.h - 12))
        pantalla.set_clip(_clip)
    b = 3 if rr.h >= 56 else 2
''', "cuerpo y animacion de _ui_boton")

cambiar('''def _fpx_menu(tam):
    f = _PX_FUENTES.get(tam)''', '''def _fpx_menu(tam):
    if tam <= 17:
        tam += 2   # letras pequenas un poco mas grandes
    f = _PX_FUENTES.get(tam)''', "_fpx_menu")

if "import math" not in src.split("def ", 1)[0]:
    cambiar("def _ui_cuerpo_boton(", "import math\n\n\ndef _ui_cuerpo_boton(", "import math global")

if fallos:
    print("NO SE MODIFICO NADA. No encontre (o no era unico):")
    for f in fallos:
        print("  -", f)
    sys.exit(1)
shutil.copy(RUTA, RUTA + ".bak_botones")
open(RUTA, "w", encoding="utf-8").write(src)
print("OK. Copia de seguridad: " + RUTA + ".bak_botones")
