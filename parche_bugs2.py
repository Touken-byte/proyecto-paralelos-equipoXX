#!/usr/bin/env python3
"""Parche 1b: Cuaderno (logo y nombres cortados) y Salon (flecha junto a la luna)."""
import re, shutil, subprocess, sys, py_compile

RUTA = "juego/guardianes.py"
BAK = RUTA + ".bak_bugs2"
shutil.copy(RUTA, BAK)
src = open(RUTA, encoding="utf-8").read()


def en_texto(s, viejo, nuevo):
    if s.count(viejo) != 1:
        raise SystemExit(f"ABORTADO (no toque nada): ancla encontrada {s.count(viejo)} veces:\n{viejo}")
    return s.replace(viejo, nuevo)


# 1) Cuaderno: fondo limpio cuando se abre desde el menu
src = en_texto(src, "def cuaderno(pantalla, fuente):",
               "def cuaderno(pantalla, fuente, desde_menu=False):")
src = en_texto(src,
    "    fondo = pantalla.copy()\n    _vel = pygame.Surface((w, h)); _vel.fill((4, 8, 6))",
    "    fondo = fondo_marca(w, h).copy() if desde_menu else pantalla.copy()\n"
    "    _vel = pygame.Surface((w, h)); _vel.fill((4, 8, 6))")
src = en_texto(src,
    'elif op == "Cuaderno de Guardianes":\n                if cuaderno(pantalla, fuente) == "salir":',
    'elif op == "Cuaderno de Guardianes":\n                if cuaderno(pantalla, fuente, desde_menu=True) == "salir":')

# 2) Cuaderno: lista mas ancha y letra que se ajusta
src = en_texto(src,
    "min(220, max(150, w // 6)), panel.h - 2 * pad - 8)",
    "min(300, max(170, w // 4)), panel.h - 2 * pad - 8)")
src = en_texto(src, "def _cu_mez(a, b, t):",
    "def _cu_fuente(tam):\n"
    "    F = _SPRITES.setdefault(\"cu_fuentes\", {})\n"
    "    if tam not in F:\n"
    "        F[tam] = pygame.font.Font(None, tam)\n"
    "    return F[tam]\n\n\n"
    "def _cu_mez(a, b, t):")
src = en_texto(src,
    '_tn = f_s.render(nom if _abi else "??? bloqueada", True, _ct)',
    '_txt_f = nom if _abi else "??? bloqueada"\n'
    '            for _tz in (26, 24, 22, 20, 18, 16):\n'
    '                _fx = _cu_fuente(_tz)\n'
    '                if _fx.size(_txt_f)[0] <= r.w - 28 - 26:\n'
    '                    break\n'
    '            _tn = _fx.render(_txt_f, True, _ct)')

# 3) Salon: pestanas mas angostas, la flecha ya no queda pegada a la luna
src = en_texto(src,
    "tw = max(120, min(200, (w - 200) // 3))",
    "tw = max(120, min(180, (w - 200) // 3))")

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
print("Avisos NUEVOS de pyflakes:", "ninguno" if not nuevos else sorted(nuevos))
print(f"Listo. Respaldo: {BAK}")
