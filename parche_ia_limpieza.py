#!/usr/bin/env python3
"""Limpieza + IAs con todas las habilidades para juego/guardianes.py"""
import ast, re, shutil, subprocess, sys, py_compile

RUTA = "juego/guardianes.py"
BAK = RUTA + ".bak_ia"
shutil.copy(RUTA, BAK)
src = open(RUTA, encoding="utf-8").read()
log = []


def rango(s, nombre, ocurrencia=0):
    fs = [n for n in ast.walk(ast.parse(s)) if isinstance(n, ast.FunctionDef) and n.name == nombre]
    fs.sort(key=lambda n: n.lineno)
    n = fs[ocurrencia]
    return n.lineno, n.end_lineno


def usos(s, nombre):
    return len(re.findall(r"\b%s\b" % re.escape(nombre), s))


def borrar_func(s, nombre, ocurrencia=0, exigir_cero=True):
    try:
        a, b = rango(s, nombre, ocurrencia)
    except IndexError:
        log.append(f"  - {nombre}: no encontrada"); return s
    L = s.split("\n")
    del L[a - 1:b]
    while a - 1 < len(L) and a - 2 >= 0 and L[a - 1].strip() == "" and L[a - 2].strip() == "":
        del L[a - 1]
    nuevo = "\n".join(L)
    if exigir_cero and usos(nuevo, nombre) > 0:
        log.append(f"  ! {nombre}: OMITIDA (aun se menciona {usos(nuevo, nombre)} vez/veces)"); return s
    log.append(f"  ok {nombre}: borrada (lineas {a}-{b})")
    return nuevo


def borrar_const(s, nombre):
    for n in ast.parse(s).body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and n.targets[0].id == nombre:
            L = s.split("\n")
            primera = L[n.lineno - 1]
            if not primera.startswith(nombre + " =") or (n.lineno == n.end_lineno and ";" in primera.split("#")[0]):
                log.append(f"  ! {nombre}: OMITIDA (forma inesperada)"); return s
            del L[n.lineno - 1:n.end_lineno]
            nuevo = "\n".join(L)
            if usos(nuevo, nombre) > 0:
                log.append(f"  ! {nombre}: OMITIDA (aun se usa)"); return s
            log.append(f"  ok {nombre}: borrada"); return nuevo
    log.append(f"  - {nombre}: no encontrada"); return s


def borrar_if_false(s):
    L = s.split("\n")
    idx = [i for i, l in enumerate(L) if l.lstrip().startswith('if False and ahora < est.get("t_prot_fin", 0):')]
    if len(idx) != 1:
        log.append("  ! bloque 'if False': OMITIDO"); return s
    i = idx[0]
    base = len(L[i]) - len(L[i].lstrip())
    j = i + 1
    while j < len(L) and (L[j].strip() == "" or len(L[j]) - len(L[j].lstrip()) > base):
        j += 1
    while L[j - 1].strip() == "":
        j -= 1
    del L[i:j]
    log.append(f"  ok bloque 'if False' borrado ({j - i} lineas)")
    return "\n".join(L)


def reemplazar_func(s, nombre, nuevo):
    a, b = rango(s, nombre)
    L = s.split("\n")
    L[a - 1:b] = nuevo.rstrip("\n").split("\n")
    return "\n".join(L)


def editar(s, nombre, viejo, nuevo):
    a, b = rango(s, nombre)
    L = s.split("\n")
    seg = "\n".join(L[a - 1:b])
    if seg.count(viejo) != 1:
        raise SystemExit(f"ABORTADO: en {nombre} el ancla aparece {seg.count(viejo)} veces:\n{viejo}")
    L[a - 1:b] = seg.replace(viejo, nuevo).split("\n")
    return "\n".join(L)


def en_texto(s, viejo, nuevo):
    if s.count(viejo) != 1:
        raise SystemExit(f"ABORTADO: ancla encontrada {s.count(viejo)} veces:\n{viejo}")
    return s.replace(viejo, nuevo)


# ---------------------------------------------------------------- LIMPIEZA
log.append("LIMPIEZA")
src = borrar_func(src, "salon", 0, exigir_cero=False)       # la vieja (la nueva queda al final)
src = borrar_func(src, "fondo_marca", 0, exigir_cero=False)  # la vieja (la del Chaco queda)
for f in ("salon_extra", "lineas_records", "ir_a", "sprite_bombero", "con_sombras", "color_boton", "rect_boton"):
    src = borrar_func(src, f)
if usos(src, "MAX_ACCIONES") == 1 and usos(src, "SEMILLA") == 1 and "; MAX_ACCIONES = 12; SEMILLA = 42" in src:
    src = src.replace("; MAX_ACCIONES = 12; SEMILLA = 42", ""); log.append("  ok MAX_ACCIONES y SEMILLA borradas")
else:
    log.append("  ! MAX_ACCIONES / SEMILLA: OMITIDAS")
for c in ("LIMITES", "ZONAS", "TANQUE_DESAFIO", "TANQUE_G_DESAFIO"):
    src = borrar_const(src, c)
src = borrar_if_false(src)
src = reemplazar_func(src, "dialogos_inicio",
    'def dialogos_inicio(est):\n    return   # el inicio lo presenta cuadro_grande (intro_nivel)\n')
log.append("  ok dialogos_inicio simplificada")

# ---------------------------------------------------------------- IAs
log.append("IAs")
src = en_texto(src, "IA_NIVELES = {", "_HAB_VET_TODAS = (pygame.K_q, pygame.K_x, pygame.K_k)   # senal, rastreo, conocimiento\nIA_NIVELES = {")
src = en_texto(src, "apoyo_vida=80, mang_min=None, hab_vet=()", "apoyo_vida=80, mang_min=3, hab_vet=_HAB_VET_TODAS")
src = en_texto(src, "apoyo_vida=60, mang_min=3, hab_vet=()", "apoyo_vida=60, mang_min=3, hab_vet=_HAB_VET_TODAS")
src = en_texto(src, "mang_min=2, hab_vet=(pygame.K_q,)", "mang_min=2, hab_vet=_HAB_VET_TODAS")

NUEVA_VET = '''def ia_hab_vet(est, ahora=None):
    """Habilidades de la veterinaria IA (todas las dificultades y modos):
    Senal: si hay algun animal herido, aislado o asustado.
    Rastreo: si va libre y no tiene ningun animal libre cerca.
    Conocimiento: si hay un animal a su alcance (con pausa de 4 s entre intentos)."""
    usa = ia_param("hab_vet")
    if not usa:
        return
    if ahora is None:
        ahora = pygame.time.get_ticks()
    vx, vy = est["vx"], est["vy"]
    if pygame.K_q in usa and estado_hab(est, "t_senal", CD_SENAL_MS) == "listo":
        if any(st in ("herido", "aislado", "asustado") for st in estados_fauna(est)):
            habilidad(est, pygame.K_q, desde_ia=True)
    if pygame.K_x in usa and est["carga"] is None and estado_hab(est, "t_rastreo", CD_RASTREO_MS) == "listo":
        libres = [a for a in est["animales"] if a[2] == "libre"]
        if libres and not any((a[0] - vx) ** 2 + (a[1] - vy) ** 2 <= (RASTREO_R // 2) ** 2 for a in libres):
            habilidad(est, pygame.K_x, desde_ia=True)
    if (pygame.K_k in usa and estado_hab(est, "t_conoc", CD_CONOC_MS) == "listo"
            and ahora - est.get("t_ia_conoc", 0) >= 4000):
        if any((a[0] - vx) ** 2 + (a[1] - vy) ** 2 <= CONOC_R ** 2 for a in est["animales"]):
            est["t_ia_conoc"] = ahora
            habilidad(est, pygame.K_k, desde_ia=True)
'''
src = reemplazar_func(src, "ia_hab_vet", NUEVA_VET)

EXTRA_BOMBERO = '''def ia_hab_extra_bombero(est, fuegos, ahora):
    """Torre y cortafuegos de la IA bombero (todas las dificultades y modos).
    Torre: cada vez que esta lista (marca los focos del radio de vigilancia).
    Cortafuegos: si hay fuego cerca del refugio, pone uno en una celda de vegetacion
    al alcance, pegada a un foco y entre ese foco y el refugio."""
    if estado_hab(est, "t_torre", CD_TORRE_MS) == "listo":
        habilidad(est, pygame.K_t, desde_ia=True)
    if ahora - est["t_cf"] < CD_CORTAFUEGO_MS:
        return
    n, estado = est["n"], est["estado"]
    bx, by = est["bx"], est["by"]
    rx, ry, rw, rh = est["refugio"]
    cx, cy = rx + rw / 2, ry + rh / 2

    def d_ref(x, y):
        return (x - cx) ** 2 + (y - cy) ** 2
    amenaza = sorted((f for f in fuegos if d_ref(f[0], f[1]) <= (ZONA_ALERTA + 6) ** 2),
                     key=lambda f: d_ref(f[0], f[1]))[:25]
    if not amenaza:
        return
    r = ALCANCE - 1
    mejor = None
    for y in range(max(0, by - r), min(n, by + r + 1)):
        for x in range(max(0, bx - r), min(n, bx + r + 1)):
            if estado[y * n + x] != 1 or (x - bx) ** 2 + (y - by) ** 2 > r * r:
                continue
            if rx <= x < rx + rw and ry <= y < ry + rh:
                continue
            dr = d_ref(x, y)
            for fx, fy in amenaza:
                df = (x - fx) ** 2 + (y - fy) ** 2
                if df <= 4 and dr < d_ref(fx, fy) and (mejor is None or (df, dr) < mejor[0]):
                    mejor = ((df, dr), x, y)
    if mejor is None:
        return
    est["pend"].append(("CORTAFUEGO", mejor[1], mejor[2]))
    est["t_cf"] = ahora


'''
src = en_texto(src, "def ia_bombero(est, ahora):", EXTRA_BOMBERO + "def ia_bombero(est, ahora):")
src = editar(src, "ia_bombero",
    "    ia_ordenar_focos(est, fuegos)\n    if ia_hab_bombero(est, fuegos):\n",
    "    ia_ordenar_focos(est, fuegos)\n    ia_hab_extra_bombero(est, fuegos, ahora)\n    if ia_hab_bombero(est, fuegos):\n")
src = editar(src, "ia_bombero",
    "    prev = {(bx, by): None}\n",
    "    # con la proteccion termica activa (y tiempo de sobra) el fuego deja de ser pared\n"
    "    protegido = ahora + 2000 < est.get(\"t_prot_fin\", 0)\n    prev = {(bx, by): None}\n")
src = editar(src, "ia_bombero",
    "(nx, ny) not in prev and estado[ny * n + nx] != 2:",
    "(nx, ny) not in prev and (estado[ny * n + nx] != 2 or protegido):")
src = editar(src, "ia_bombero",
    "    if meta is None or meta == (bx, by):\n        return\n",
    "    if meta is None and not protegido:\n"
    "        # camino bloqueado por llamas: activar proteccion termica para cruzarlas\n"
    "        if estado_hab(est, \"t_prot\", CD_PROT_MS) == \"listo\":\n"
    "            habilidad(est, pygame.K_h, desde_ia=True)\n"
    "        return\n"
    "    if meta is None or meta == (bx, by):\n        return\n")
log.append("  ok ia_hab_vet, ia_hab_extra_bombero, proteccion termica en ia_bombero")

# ---------------------------------------------------------------- GUARDAR Y VERIFICAR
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
print("\nAvisos NUEVOS de pyflakes:", "ninguno" if not nuevos else "")
for m in sorted(nuevos):
    print("  ", m)
print(f"\nListo. Respaldo: {BAK}\nRevisa:  git diff --stat   y   git diff juego/guardianes.py | less")
