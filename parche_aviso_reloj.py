#!/usr/bin/env python3
"""Aviso de conocimiento nuevo (A), IA vet con especies nuevas, reloj del modo normal."""
import re, shutil, subprocess, sys, py_compile

RUTA = "juego/guardianes.py"
BAK = RUTA + ".bak_aviso"
shutil.copy(RUTA, BAK)
src = open(RUTA, encoding="utf-8").read()


def en_texto(s, viejo, nuevo):
    if s.count(viejo) != 1:
        raise SystemExit(f"ABORTADO (no toque nada): ancla encontrada {s.count(viejo)} veces:\n{viejo}")
    return s.replace(viejo, nuevo)


def reemplazar_bloque(s, ini, fin, nuevo):
    if s.count(ini) != 1:
        raise SystemExit(f"ABORTADO (no toque nada): inicio de bloque encontrado {s.count(ini)} veces:\n{ini}")
    a = s.find(ini)
    b = s.find(fin, a)
    if b < 0:
        raise SystemExit(f"ABORTADO (no toque nada): no encuentro el final del bloque:\n{fin}")
    b = s.find("\n", b)
    return s[:a] + nuevo.rstrip("\n") + s[b:]


# 1) La habilidad Conocimiento: la ficha larga ya no sale sola; solo un aviso corto si la especie es nueva
src = en_texto(src, 'desbloquear(est, "fauna:" + a[3])',
               '_fauna_nueva = ("fauna:" + a[3]) not in CUAD["abiertas"]; desbloquear(est, "fauna:" + a[3])')
src = en_texto(src, 'est["ficha_act"] = (ficha[0], ficha[1], ahora + DUR_FICHA_MS)',
               'est["ficha_act"] = (ficha[0], ficha[1], ahora + (AVISO_CONOC_MS if _fauna_nueva else 0))')

# 2) Dibujo: cartel pequeno arriba al centro en vez del panel grande
NUEVO_AVISO = '''        fa = est.get("ficha_act")
        if fa and pygame.time.get_ticks() < fa[2]:
            t_f = fuente_p.render("Nuevo conocimiento desbloqueado: " + fa[0], True, (255, 220, 100))
            r_f = pygame.Rect(0, 0, t_f.get_width() + 24, 30)
            r_f.midtop = (vista_w // 2, 72)
            cuadro_f = pygame.Surface(r_f.size, pygame.SRCALPHA)
            cuadro_f.fill((20, 30, 24, 230))
            pantalla.blit(cuadro_f, r_f.topleft)
            pygame.draw.rect(pantalla, (255, 170, 60), r_f, 2)
            pantalla.blit(t_f, (r_f.x + 12, r_f.y + 7))'''
src = reemplazar_bloque(src, '        fa = est.get("ficha_act")\n',
                        "pantalla.blit(fuente_p.render(t_f, True, c_f), (52, 88 + 20 * k_f))", NUEVO_AVISO)

# 3) El libro N late mientras haya fichas nuevas sin leer
src = en_texto(src,
    '    if CUAD["nuevas"]:\n        pygame.draw.circle(pantalla, (255, 60, 60), (x + 26, y + 2), 8)',
    '    if CUAD["nuevas"]:\n        import math\n'
    '        _p = int(2 + 3 * abs(math.sin(pygame.time.get_ticks() / 250)))\n'
    '        pygame.draw.rect(pantalla, (255, 220, 100), (x - _p, y - _p, 26 + 2 * _p, 30 + 2 * _p), 2, border_radius=5)\n'
    '        pygame.draw.circle(pantalla, (255, 60, 60), (x + 26, y + 2), 8)')

# 4) La IA veterinaria solo usa Conocimiento con especies que aun no estan en el cuaderno
src = en_texto(src,
    'if any((a[0] - vx) ** 2 + (a[1] - vy) ** 2 <= CONOC_R ** 2 for a in est["animales"]):',
    'if any((a[0] - vx) ** 2 + (a[1] - vy) ** 2 <= CONOC_R ** 2 and ("fauna:" + a[3]) not in CUAD["abiertas"]\n'
    '               for a in est["animales"]):')

# 5) Reloj del modo normal: tiempo transcurrido y cuenta regresiva en rojo
HUD = '''AVISO_CONOC_MS = 1500   # duracion del aviso de conocimiento nuevo

def normal_hud(pantalla, est, vista_w):
    """Modo normal: tiempo transcurrido (sin contar pausas) y, si hay, la cuenta regresiva en rojo."""
    if MODO_ESP["id"] == "desafio" or carrera_on() or est.get("ver_eval"):
        return
    ahora = pygame.time.get_ticks()
    ult = est.get("_nh_ult", ahora)
    est["_nh_ult"] = ahora
    if not est["tick"]["pausa"]:
        est["t_juego_ms"] = est.get("t_juego_ms", 0) + min(ahora - ult, 200)
    f = pygame.font.Font(None, 30)
    t1 = f.render("Tiempo " + fmt_tiempo(est["t_juego_ms"]), True, (255, 230, 120))
    c = est.get("cuenta")
    t2 = None
    if c is not None and c > 0:
        t2 = f.render(f"Cuenta regresiva: {c * TICK_MS['critica'] // 1000} s", True, (255, 80, 80))
    ancho = max(t1.get_width(), t2.get_width() if t2 else 0) + 20
    r = pygame.Rect(0, 0, ancho, 56 if t2 else 32)
    r.midtop = (vista_w // 2, 6)
    marco_dorado(pantalla, r)
    pantalla.blit(t1, (r.x + 10, r.y + 6))
    if t2:
        pantalla.blit(t2, (r.x + 10, r.y + 30))

'''
src = en_texto(src, "def desafio_guardar(ganador, pb, pv, ruleta):", HUD + "def desafio_guardar(ganador, pb, pv, ruleta):")
src = en_texto(src, "        desafio_hud(pantalla, est, vista_w)\n",
               "        desafio_hud(pantalla, est, vista_w)\n        normal_hud(pantalla, est, vista_w)\n")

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
print("Avisos NUEVOS de pyflakes:", "ninguno" if not nuevos else "")
for m in sorted(nuevos):
    print("  ", m)
print(f"Listo. Respaldo: {BAK}")
