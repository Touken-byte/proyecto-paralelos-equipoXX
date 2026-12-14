#!/usr/bin/env python3
"""1) Tienda de personalizacion: el raton selecciona (al pasar) y compra/equipa (al hacer clic).
2) Seleccion de nivel: cada estacion tiene su ambiente animado (verano: sol con rayos y viento calido;
   otono: hojas que caen; invierno: rafagas de viento frio, sin nieve; primavera: petalos y hojitas)
   y el mapa seleccionado se incendia con llamas y chispas.
Uso: python3 parche_tienda_estaciones.py   (si un ancla no coincide, NO modifica nada)"""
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


if "def _ui_rects_tienda(" in src:
    sys.exit("Este parche ya estaba aplicado.")

# ---------- Tienda con raton ----------
RECTS_TIENDA = '''def _ui_rects_tienda(w, h, pers):
    """Rectangulos de los botones de skins de cada columna (misma geometria que _ui_dibujar_tienda)."""
    top = 128
    ancho = (w - 90) // 2
    alto = max(300, h - top - 78 - 30)
    res = []
    for c, p in enumerate(pers):
        caja = pygame.Rect(30 + c * (ancho + 30), top, ancho, alto)
        n = len(SKINS[p])
        rh = max(40, min(60, (alto - 76) // n - 8))
        res.append([pygame.Rect(caja.x + 24, caja.y + 56 + i * (rh + 8), caja.w - 48 - 160, rh) for i in range(n)])
    return res


def _ui_dibujar_tienda('''
cambiar("def _ui_dibujar_tienda(", RECTS_TIENDA, "def _ui_dibujar_tienda")
cambiar('''                    sonar("ui_tienda" if msg_ok else "ui_volver")
                    d = cargar_eco()
        _ui_dibujar_tienda(pantalla, d, pers, nombres, col, sel, msg, msg_ok)
''', '''                    sonar("ui_tienda" if msg_ok else "ui_volver")
                    d = cargar_eco()
            elif e.type == pygame.MOUSEMOTION or (e.type == pygame.MOUSEBUTTONDOWN and e.button == 1):
                for c_, filas_ in enumerate(_ui_rects_tienda(*pantalla.get_size(), pers)):
                    for i_, r_ in enumerate(filas_):
                        if not r_.collidepoint(e.pos):
                            continue
                        if e.type == pygame.MOUSEMOTION and (c_, i_) != (col, sel[c_]):
                            sonar("ui_mover")
                        col, sel[c_] = c_, i_
                        if e.type == pygame.MOUSEBUTTONDOWN:
                            p, i = pers[col], sel[col]
                            if skin_comprada(p, i, d):
                                msg_ok, msg = equipar_skin(p, i)
                            else:
                                msg_ok, msg = comprar_skin(p, i)
                            sonar("ui_tienda" if msg_ok else "ui_volver")
                            d = cargar_eco()
        _ui_dibujar_tienda(pantalla, d, pers, nombres, col, sel, msg, msg_ok)
''', "bucle de la tienda")

# ---------- Estaciones animadas y fuego en el mapa ----------
ANIM = '''def _est_anim(pantalla, zona, w, h, est, t):
    """Ambiente animado de cada estacion (solo dibujo, sin estado)."""
    import math
    s = t / 1000.0
    if zona == 1:    # verano: sol con rayos que giran y rafagas de viento calido
        cx, cy = int(w * 0.22), 62
        for k in range(12):
            a = s * 0.6 + k * math.pi / 6
            r0 = 32 + 4 * math.sin(s * 3 + k)
            pantalla.fill(est["sol"], (int(cx + math.cos(a) * r0) - 2, int(cy + math.sin(a) * r0) - 2, 4, 4))
        for k in range(7):
            y = 20 + (k * 37) % 110
            x = ((s * (90 + 20 * k) + k * 173) % (w + 160)) - 80
            pantalla.fill((255, 236, 190), (int(x), y, 36 + 8 * (k % 3), 2))
            pantalla.fill((255, 236, 190), (int(x) + 44, y + 1, 10, 2))
    elif zona == 2:  # otono: hojas que caen
        cols = ((214, 120, 40), (190, 80, 30), (230, 170, 50), (160, 70, 30))
        for k in range(28):
            per = 6.0 + (k % 5)
            f = ((s + k * 1.7) % per) / per
            x = int((k * 97) % w + math.sin(s * 1.4 + k) * 26 + f * 60) % w
            y = int(f * (h + 20) - 10)
            a = 4 + int(2 * abs(math.sin(s * 3 + k)))
            c = cols[k % 4]
            pantalla.fill(c, (x, y, a + 2, a))
            pantalla.fill(_cu_mez(c, (0, 0, 0), .4), (x + 1, y + a, a, 1))
    elif zona == 3:  # invierno: frio y viento fuerte, sin nieve
        clave = ("est_frio", w)
        tinte = _SPRITES.get(clave)
        if tinte is None:
            tinte = pygame.Surface((w, 140), pygame.SRCALPHA)
            tinte.fill((150, 190, 235, 38))
            _SPRITES[clave] = tinte
        pantalla.blit(tinte, (0, 0))
        for k in range(10):
            y = 14 + (k * 29) % 120
            x = ((s * (220 + 30 * k) + k * 211) % (w + 200)) - 100
            pantalla.fill((225, 238, 255), (int(x), y, 50 + 10 * (k % 3), 2))
            pantalla.fill((225, 238, 255), (int(x) + 60, y + 1, 14, 2))
        for k in range(16):
            f = (s * 0.35 + k * 0.17) % 1.0
            x = int(f * (w + 40) - 20)
            y = int((k * 53) % max(1, h - 40) + 10 + math.sin(s * 4 + k) * 6)
            pantalla.fill((120, 90, 60), (x, y, 5, 3))
    else:            # primavera: petalos y hojitas
        cols = ((255, 182, 200), (255, 255, 255), (255, 225, 90), (130, 200, 100), (90, 170, 80))
        for k in range(30):
            per = 8.0 + (k % 6)
            f = ((s + k * 1.3) % per) / per
            x = int((k * 83) % w + math.sin(s * 1.1 + k * 0.7) * 22) % w
            y = int(f * (h + 20) - 10)
            c = cols[k % 5]
            if k % 5 >= 3:
                pantalla.fill(c, (x, y, 6, 4))
                pantalla.fill(_cu_mez(c, (0, 0, 0), .4), (x + 1, y + 4, 4, 1))
            else:
                pantalla.fill(c, (x, y, 4, 4))
                pantalla.fill((255, 200, 60), (x + 1, y + 1, 2, 2))


def _fuego_mapa(pantalla, rect, t):
    """Llamas y chispas sobre la miniatura del mapa seleccionado, como si se estuviera incendiando."""
    import math
    s = t / 1000.0
    clip = pantalla.get_clip()
    pantalla.set_clip(rect.clip(clip) if clip else rect)
    brillo = pygame.Surface(rect.size, pygame.SRCALPHA)
    brillo.fill((255, 70, 10, 50 + int(25 * math.sin(s * 6))))
    pantalla.blit(brillo, rect.topleft)
    n = max(6, rect.w // 12)
    for k in range(n):
        x = rect.x + 4 + k * (rect.w - 12) // max(1, n - 1)
        alto = int(rect.h * 0.16 + rect.h * 0.16 * abs(math.sin(s * 5 + k * 1.7)))
        for fila in range(0, alto, 4):
            f_ = fila / max(1, alto)
            ancho = max(2, int(12 * (1 - f_ * 0.8)))
            sway = int(math.sin(s * 8 + k + fila * 0.4) * 3 * f_)
            col = (255, 215, 70) if f_ < 0.3 else ((255, 130, 25) if f_ < 0.65 else (210, 45, 15))
            pantalla.fill(col, (x + (12 - ancho) // 2 + sway, rect.bottom - fila - 4, ancho, 4))
    for k in range(10):
        f = (s * 0.8 + k * 0.23) % 1.0
        x = rect.x + (k * 37 + 11) % rect.w + int(math.sin(s * 3 + k) * 5)
        pantalla.fill((255, 200 - int(80 * f), 60), (x, rect.bottom - int(f * rect.h * 0.9), 3, 3))
    pantalla.set_clip(clip)


def seleccionar_nivel(pantalla, fuente):'''
cambiar("def seleccionar_nivel(pantalla, fuente):", ANIM, "def seleccionar_nivel")
cambiar('        pygame.draw.polygon(pantalla, est["colina"], pts)\n',
        '        pygame.draw.polygon(pantalla, est["colina"], pts)\n'
        '        _est_anim(pantalla, zona, w, h, est, pygame.time.get_ticks())\n', "colinas")
cambiar("            pantalla.blit(miniatura_nivel(niv, lado), (r.centerx - lado // 2, r.y + 10))\n",
        "            pantalla.blit(miniatura_nivel(niv, lado), (r.centerx - lado // 2, r.y + 10))\n"
        "            if i == sel and not nivel_bloqueado(i):\n"
        "                _fuego_mapa(pantalla, pygame.Rect(r.centerx - lado // 2, r.y + 10, lado, lado), ahora)\n",
        "miniatura del mapa")

if fallos:
    print("NO SE MODIFICO NADA. No encontre (o no era unico):")
    for f in fallos:
        print("  -", f)
    sys.exit(1)
shutil.copy(RUTA, RUTA + ".bak_estaciones")
open(RUTA, "w", encoding="utf-8").write(src)
print("OK. Copia de seguridad: " + RUTA + ".bak_estaciones")
