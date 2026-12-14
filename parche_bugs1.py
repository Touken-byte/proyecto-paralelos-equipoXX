#!/usr/bin/env python3
"""Parche 1: bugs visuales (tienda, pausa, como jugar, textos de habilidades)."""
import re, shutil, subprocess, sys, py_compile

RUTA = "juego/guardianes.py"
BAK = RUTA + ".bak_bugs1"
shutil.copy(RUTA, BAK)
src = open(RUTA, encoding="utf-8").read()
log = []


def en_texto(s, viejo, nuevo):
    if s.count(viejo) != 1:
        raise SystemExit(f"ABORTADO (no toque nada): ancla encontrada {s.count(viejo)} veces:\n{viejo}")
    return s.replace(viejo, nuevo)


def opcional(s, viejo, nuevo, nombre):
    if s.count(viejo) != 1:
        log.append(f"  ! {nombre}: OMITIDO (texto encontrado {s.count(viejo)} veces)")
        return s
    log.append(f"  ok {nombre}")
    return s.replace(viejo, nuevo)


# 1) Tienda: el muneco cabe en su caja
src = en_texto(src,
    "big = pygame.transform.scale(spr, (spr.get_width() * 5, spr.get_height() * 5))",
    "_k = max(1, min(100 // spr.get_width(), (caja.h - 90) // spr.get_height()))\n"
    "            big = pygame.transform.scale(spr, (spr.get_width() * _k, spr.get_height() * _k))")
src = en_texto(src,
    "pantalla.blit(big, big.get_rect(center=(caja.right - 60, caja.y + 150)))",
    "pantalla.blit(big, big.get_rect(center=(caja.right - 62, caja.y + 185)))")
src = en_texto(src,
    ".get_rect(center=(caja.right - 60, caja.y + 60)))",
    ".get_rect(center=(caja.right - 62, caja.y + 52)))")
log.append("  ok tienda: vista previa dentro de su caja")

# 2) Pausa: columna de teclas mas ancha
src = en_texto(src,
    "pantalla.blit(f_p.render(texto, True, (230, 230, 230)), (x + 110, y))",
    "pantalla.blit(f_p.render(texto, True, (230, 230, 230)), (x + 140, y))")
log.append("  ok pausa: 'Clic izquierdo' ya no choca")

# 3) Como jugar: fuera la linea de depuracion
src = en_texto(src,
    "El fuego avanza solo. P: pausa  |  Enter: adelantar el fuego (depuración).",
    "El fuego avanza solo. P: pausa.")
log.append("  ok como jugar: sin linea de depuracion")

# 4) Textos de habilidades (opcionales)
src = opcional(src, "Marca los animales aislados.",
               "Marca los animales heridos, aislados o asustados.", "texto de Senal de auxilio")
src = opcional(src, "Identifica al animal cercano y abre su ficha.",
               "Identifica al animal cercano y guarda su ficha en el Cuaderno.", "texto de Conocimiento")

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
print("Avisos NUEVOS de pyflakes:", "ninguno" if not nuevos else sorted(nuevos))
print(f"Listo. Respaldo: {BAK}")
