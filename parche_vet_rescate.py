#!/usr/bin/env python3
"""Fase 5 (visual): el animal rescatado (E) va en brazos de la veterinaria; el loro, sobre la gorra."""
ruta = "juego/guardianes.py"
s = open(ruta, encoding="utf-8").read()
BLOQUE = '# ---- Rescate (E): el animal cargado va en brazos de la veterinaria (el loro, sobre la gorra). Solo visual ----\ndef _vt_animal_carga(esp, flip, modo):\n    """Sprite del animal recortado y reducido para llevarlo en brazos o sobre la cabeza (cacheado)."""\n    clave = ("carga", esp, flip, modo)\n    s = _SPRITES.get(clave)\n    if s is None:\n        base = sprite_animal(esp, "normal")\n        r = base.get_bounding_rect()\n        if r.w == 0 or r.h == 0:\n            r = base.get_rect()\n        rec = base.subsurface(r).copy()\n        maxw, maxh = (14, 14) if modo == "cabeza" else (22, 16)\n        rw, rh = rec.get_size()\n        k = min(maxw / rw, maxh / rh, 1.0)\n        rec = pygame.transform.scale(rec, (max(1, int(rw * k)), max(1, int(rh * k))))\n        if flip:\n            rec = pygame.transform.flip(rec, True, False)\n        _SPRITES[clave] = s = rec\n    return s\n\n\ndef equipo_vet_carga(pantalla, est, spx, spy, ahora):\n    """Dibuja el animal cargado sobre el sprite de la veterinaria (spx, spy = esquina de su sprite)."""\n    a = est.get("carga")\n    if a is None:\n        return\n    esp = a[3]\n    idx = None\n    for i, b in enumerate(est["animales"]):\n        if b is a:\n            idx = i\n            break\n    d = est.get("dir_an", {}).get(idx)\n    flip = bool(d and d[1] < 0)\n    modo = "cabeza" if esp == "loro" else "brazos"\n    s = _vt_animal_carga(esp, flip, modo)\n    w, h = s.get_size()\n    sube = 1 if (ahora // 300) % 2 else 0\n    x = spx + 19 - w // 2\n    if modo == "cabeza":\n        pantalla.blit(s, (x, spy + 3 - h - sube))\n    else:\n        y = spy + 41 - h // 2 - sube\n        pantalla.blit(s, (x, y))\n        _vt_mano(pantalla, x - 1, y + h - 3)\n        _vt_mano(pantalla, x + w + 1, y + h - 3)\n\n\n'
assert "equipo_vet_activar" in s, "primero aplica parche_vet_habilidades.py"
assert "equipo_vet_carga" not in s, "esta fase ya parece aplicada"

def cambiar(viejo, nuevo, veces=1):
    global s
    assert s.count(viejo) == veces, "no coincide (%d de %d): %s" % (s.count(viejo), veces, viejo.strip()[:70])
    s = s.replace(viejo, nuevo)

# 1) funciones nuevas, antes de habilidad
cambiar("def habilidad(est, tecla, desde_ia=False):", BLOQUE + "def habilidad(est, tecla, desde_ia=False):")

# 2) el animal cargado ya no se dibuja a los pies (quedaba tapado por la veterinaria)
cambiar("""            dibujar_sombra(pantalla, _cx, _cy + CELDA // 2, int(sa.get_width() * 0.8))
            pantalla.blit(sa, (_cx - sa.get_width() // 2, _cy + CELDA // 2 - sa.get_height()))
            if ea == "cargado":
""", """            if ea != "cargado":
                dibujar_sombra(pantalla, _cx, _cy + CELDA // 2, int(sa.get_width() * 0.8))
                pantalla.blit(sa, (_cx - sa.get_width() // 2, _cy + CELDA // 2 - sa.get_height()))
            if ea == "cargado":
""")

# 3) se dibuja sobre la veterinaria, justo despues de su sprite
cambiar('            elif _k == "v":\n                equipo_vet_dibujar(pantalla, est, _eq_x, _eq_y, _t)\n',
        '            elif _k == "v":\n                equipo_vet_carga(pantalla, est, _eq_x, _eq_y, _t)\n                equipo_vet_dibujar(pantalla, est, _eq_x, _eq_y, _t)\n')

open(ruta, "w", encoding="utf-8").write(s)
print("OK: rescate en brazos aplicado")
