#!/usr/bin/env python3
"""Cuaderno: unifica colores y marcos con el resto de menus (dorado de UI). No cambia ningun tamano ni posicion.
Excepcion: las fichas de fauna conservan el color de su animal.
Uso: python3 parche_cuaderno_unificado.py   (si un ancla no coincide, NO modifica nada)"""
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


if "def _cu_acento_uni(" in src:
    sys.exit("Este parche ya estaba aplicado.")

cambiar("def cuaderno(pantalla, fuente, desde_menu=False):", '''def _cu_acento_uni(clave, abierta, sec):
    """Color de acento unificado: dorado de UI. Solo la fauna conserva el color de su animal."""
    a = _cu_acento(clave, abierta, sec)
    if not abierta or str(clave).startswith("fauna:"):
        return a
    return UI["oro"]


def cuaderno(pantalla, fuente, desde_menu=False):''', "def cuaderno")
cambiar("        acc = _cu_acento(_cl, _ab, sec)\n", "        acc = _cu_acento_uni(_cl, _ab, sec)\n", "acento de la ficha")
cambiar("            _ai = _cu_acento(_ci, _abi, sec)\n", "            _ai = _cu_acento_uni(_ci, _abi, sec)\n", "acento de la lista")
cambiar("_cu_boton_px(pantalla, r, _CU_BTN, _CU_BTN_HI, _CU_BTN_LO, _cu_mez(col_s, (0, 0, 0), .45))",
        "_cu_boton_px(pantalla, r, _CU_BTN, _CU_BTN_HI, _CU_BTN_LO, _CU_NEG)", "borde de pestanas")
cambiar("if (act and i == 0) else col_s, 2)", 'if (act and i == 0) else UI["oro_hi"], 2)', "iconos de pestanas")

if fallos:
    print("NO SE MODIFICO NADA. No encontre (o no era unico):")
    for f in fallos:
        print("  -", f)
    sys.exit(1)
shutil.copy(RUTA, RUTA + ".bak_cuaderno_uni")
open(RUTA, "w", encoding="utf-8").write(src)
print("OK. Copia de seguridad: " + RUTA + ".bak_cuaderno_uni")
