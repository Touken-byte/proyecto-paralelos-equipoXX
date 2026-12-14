#!/usr/bin/env python3
"""Puntaje x5 en evaluar() y migracion de records.json / salon.json."""
import json, os, re, shutil, subprocess, sys, py_compile

RUTA = "juego/guardianes.py"
BAK = RUTA + ".bak_puntos"
ESCALA = 5
shutil.copy(RUTA, BAK)
src = open(RUTA, encoding="utf-8").read()


def en_texto(s, viejo, nuevo):
    if s.count(viejo) != 1:
        raise SystemExit(f"ABORTADO (no toque nada): ancla encontrada {s.count(viejo)} veces:\n{viejo}")
    return s.replace(viejo, nuevo)


src = en_texto(src, "def evaluar(est):",
               f"ESCALA_PUNTOS = {ESCALA}   # multiplica el puntaje final de la partida\n\ndef evaluar(est):")
src = en_texto(src, "puntos=puntos, ronda=est[\"ronda\"], focos=",
               "puntos=puntos * ESCALA_PUNTOS, ronda=est[\"ronda\"], focos=")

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

# ---- migracion de records guardados (una sola vez)
MARCA = "output/.puntos_x%d_migrado" % ESCALA
if os.path.exists(MARCA):
    print("Records ya migrados antes: no los toco.")
else:
    def escalar(o):
        if isinstance(o, dict):
            return {k: (v * ESCALA if k == "puntos" and isinstance(v, (int, float)) and not isinstance(v, bool)
                        else escalar(v)) for k, v in o.items()}
        if isinstance(o, list):
            return [escalar(v) for v in o]
        return o
    for ruta in ("output/records.json", "output/salon.json"):
        if not os.path.exists(ruta):
            continue
        try:
            d = json.load(open(ruta, encoding="utf-8"))
        except Exception as e:
            print(f"  ! {ruta}: no se pudo leer ({e}), lo dejo igual"); continue
        shutil.copy(ruta, ruta + ".bak_puntos")
        json.dump(escalar(d), open(ruta, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print(f"  ok {ruta} migrado (copia: {ruta}.bak_puntos)")
    open(MARCA, "w").write("ok")
print(f"Listo. Respaldo del juego: {BAK}")
