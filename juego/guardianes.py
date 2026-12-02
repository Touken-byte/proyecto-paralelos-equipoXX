#!/usr/bin/env python3
"""Guardianes del Chaco - visor minimo (niveles de la campana regional).
El fuego lo calcula el motor C++ (fire_seq) dentro del contenedor 'master'.
Este programa solo dibuja y envia las acciones del bombero.
Uso (desde la raiz del repo): python3 juego/guardianes.py
Controles: clic izq = cortafuegos | clic der = mochila de agua | Enter = avanzar ronda
           Retroceso = deshacer ultima accion | R = reiniciar | Esc = salir"""
import os, random, re, shutil, struct, subprocess, threading
from time import perf_counter
import pygame

CELDA = 6; PASOS_RONDA = 5
ALCANCE = 6                                  # celdas desde el bombero
DIR_SONIDOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sonidos")
MAPA_JUEGO = "output/juego_mapa.bin"
PANEL_W = 220                                # panel lateral derecho
VIGIA_PROCS, VIGIA_SIMS, VIGIA_PASOS, VIGIA_HILOS = 3, 32, 100, 2
SALIDA_VIGIA = "output/vigia/juego.pgm"
ACCIONES = "output/juego_acciones.txt"
COLORES = {0: (222, 200, 150), 2: (255, 87, 34), 3: (55, 55, 55), 4: (121, 85, 72), 5: (33, 150, 243)}

def leer_mapa(ruta):
    with open(ruta, "rb") as f:
        if f.read(4) != b"FIRE":
            raise ValueError("mapa invalido: " + ruta)
        n = struct.unpack("<I", f.read(4))[0]
        return n, f.read(n * n), f.read(n * n)   # n, estado, combustible

def color(s, fuel):
    if s == 1:
        return (34, 80 + fuel * 115 // 255, 50)   # mas combustible, verde mas vivo
    return COLORES[s]

_TILES = {}

_FONT_ORIG = pygame.font.Font
FUENTE_PIXEL = "VT323.ttf"        # alternativa: "PixelifySans.ttf" con _ESC_FUENTE = 0.72
_ESC_FUENTE = 0.92
_RUTA_FUENTE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fuentes", FUENTE_PIXEL)


class _FuentePixel(_FONT_ORIG):
    """V15: la fuente por defecto pasa a ser pixel art, sin suavizado."""
    def __init__(self, nombre=None, tam=20, *a, **k):
        if nombre is None and os.path.exists(_RUTA_FUENTE):
            nombre, tam = _RUTA_FUENTE, max(10, int(round(tam * _ESC_FUENTE)))
        super().__init__(nombre, tam, *a, **k)

    def render(self, texto, antialias=True, color=(255, 255, 255), fondo=None):
        if fondo is not None:
            return super().render(texto, False, color, fondo)
        return super().render(texto, False, color)


pygame.font.Font = _FuentePixel

_DR_ORIG = pygame.draw.rect


def _rect_pixel(surf, color, rect, width=0, border_radius=0, *args, **kw):
    """V12: con border_radius dibuja esquinas escalonadas (pixel art) en vez de redondeadas."""
    if not border_radius or border_radius < 0:
        return _DR_ORIG(surf, color, rect, width)
    r = pygame.Rect(rect)
    x, y, w, h = r.x, r.y, r.w, r.h
    c = 2 if border_radius < 6 else 3
    if w < 2 * c + 2 or h < 2 * c + 2:
        return _DR_ORIG(surf, color, r, width)
    if width <= 0:
        _DR_ORIG(surf, color, (x + c, y, w - 2 * c, h))
        _DR_ORIG(surf, color, (x, y + c, w, h - 2 * c))
        if c == 3:
            _DR_ORIG(surf, color, (x + 1, y + 1, w - 2, h - 2))
        return r
    t = width
    _DR_ORIG(surf, color, (x + c, y, w - 2 * c, t))
    _DR_ORIG(surf, color, (x + c, y + h - t, w - 2 * c, t))
    _DR_ORIG(surf, color, (x, y + c, t, h - 2 * c))
    _DR_ORIG(surf, color, (x + w - t, y + c, t, h - 2 * c))
    for k in range(1, c):
        _DR_ORIG(surf, color, (x + c - k, y + k, t, t))
        _DR_ORIG(surf, color, (x + w - (c - k) - t, y + k, t, t))
        _DR_ORIG(surf, color, (x + c - k, y + h - k - t, t, t))
        _DR_ORIG(surf, color, (x + w - (c - k) - t, y + h - k - t, t, t))
    return r


pygame.draw.rect = _rect_pixel


_PAL_EST = {
    2: dict(rampa=((70, 50, 22), (146, 108, 40), (214, 164, 64)), flor=None, suelo=(212, 164, 92)),
    3: dict(rampa=((44, 56, 52), (92, 112, 100), (150, 170, 156)), flor=((232, 120, 168),), suelo=(186, 170, 150)),
    4: dict(rampa=((36, 96, 48), (84, 160, 70), (156, 214, 100)),
            flor=((250, 214, 60), (250, 214, 60), (236, 140, 180)), suelo=(196, 168, 112)),
}
_PAL_VERANO = dict(rampa=None, flor=None, suelo=(205, 160, 105))


def PAL_EST():
    """Paleta visual de la estacion del nivel actual (solo dibujo; no toca el motor)."""
    return _PAL_EST.get(nivel_actual()["zona"], _PAL_VERANO)


def _col_est(c):
    """Mapa de gradiente: reasigna un verde del juego a la rampa de la estacion (verano = sin cambios)."""
    r = PAL_EST()["rampa"]
    if r is None:
        return c
    lum = 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2]
    if lum <= 30:
        return r[0]
    if lum >= 140:
        return r[2]
    a, b, l0, l1 = (r[0], r[1], 30, 70) if lum <= 70 else (r[1], r[2], 70, 140)
    f = (lum - l0) / (l1 - l0)
    return tuple(int(a[k] + (b[k] - a[k]) * f) for k in range(3))


def obtener_tiles():
    """Tiles pixel art dibujados por codigo (se construyen una sola vez)."""
    if _TILES.get('C') == (CELDA, nivel_actual()['zona']):
        return _TILES
    _TILES.clear(); _TILES['C'] = (CELDA, nivel_actual()['zona'])
    C = CELDA

    def base(col):
        s = pygame.Surface((C, C))
        s.fill(col)
        return s

    def puntos(s, col, lista):
        for x, y in lista:
            s.set_at((x % C, y % C), col)

    veg = []
    for b in [_col_est((36, 92, 46)), _col_est((48, 128, 54)), _col_est((64, 164, 66))]:
        claro = tuple(min(255, c + 34) for c in b)
        brillo = tuple(min(255, c + 70) for c in b)
        oscuro = tuple(max(0, c - 18) for c in b)
        sombra = tuple(max(0, c - 34) for c in b)
        fila = []
        for v in range(4):
            s = base(b)
            if C < 12:
                s.fill(sombra, (0, C - 1, C, 1))
                s.fill(claro, (1 + v % 2, 1, max(2, C // 2), max(2, C // 3)))
                s.set_at((1 + v % 2, 1), brillo)
            else:
                puntos(s, sombra, [((v * 5 + 3) % C, (v * 3 + 1) % C), ((v * 7 + 9) % C, (v * 5 + 11) % C),
                                   ((v * 3 + 12) % C, (v * 7 + 5) % C)])
            puntos(s, oscuro, [(v + 1, C // 2 + 1), (C - 2 - v, C // 2), (v, C - 2)])
            if C >= 12:   # matas de pasto mas grandes a celda grande
                for k in range(C // 3):
                    gx, gy = (v * 5 + k * 7 + 3) % C, (k * 5 + v * 3 + 2) % (C - 2)
                    s.fill(claro, (gx, gy, 1, 2))
                    s.set_at((gx, gy), brillo)
            fila.append(s)
        veg.append(fila)
    _TILES["veg"] = veg

    agua, vacia, cortafuego, quemada, suelo_fuego = [], [], [], [], []
    for v in range(4):
        s = base((33, 150, 243)); y = 1 + (v % 3) * 2
        puntos(s, (120, 200, 255), [(v, y), (v + 1, y), (v + 2, y)])
        puntos(s, (22, 118, 205), [(v + 3, y + 1), (v + 4, y + 1)])
        puntos(s, (225, 245, 255), [(C - 1 - v, y + 3), (v + 2, y + 5)])
        if C >= 12:
            s.fill((120, 200, 255), (v + 4, y + 7, 5, 1))
            s.fill((22, 118, 205), (C - 8 - v, y + 10, 4, 1))
        agua.append(s)
        s = base(PAL_EST()["suelo"])
        puntos(s, (172, 130, 84), [(v, 1), (C - 1 - v, C - 2)])
        puntos(s, (150, 175, 95), [(v + 2, 3), (v + 2, 4), (C - 1 - v, 1)])
        puntos(s, (224, 184, 130), [(C - 2 - v, 2)])
        if C >= 12:
            puntos(s, (172, 130, 84), [(v + 5, C // 2), (C - 4 - v, C // 2 + 2), (v + 2, C - 4)])
            puntos(s, (150, 175, 95), [(C // 2 + v, 3), (C // 2 + v + 1, 3), (C // 2 + v, 4)])
        vacia.append(s)
        s = base((121, 85, 72))
        for yy in range(1, C, 2):
            s.fill((88, 60, 50), (0, yy, C, 1))
        puntos(s, (150, 112, 94), [(v, 0), (C - 1 - v, C - 1)])
        if C >= 12:   # tierra removida: terrones
            for k in range(3):
                tx, ty = (v * 5 + k * 6 + 2) % (C - 3), (k * 5 + v * 3 + 3) % (C - 2)
                s.fill((160, 120, 100), (tx, ty, 3, 1))
                s.set_at((tx + 1, ty + 1), (70, 48, 40))
        cortafuego.append(s)
        s = base((45, 45, 45))
        puntos(s, (140, 50, 20), [(v, 2), (C - 1 - v, 4)])
        puntos(s, (255, 120, 30), [(v, 2)])
        puntos(s, (90, 88, 86), [(C - 2 - v, 1), (v + 1, C - 1)])
        puntos(s, (28, 28, 28), [(v + 2, 3), (C - 1 - v, 5)])
        if C >= 12:   # ceniza, carbon y una brasa
            for k in range(4):
                gx, gy = (v * 3 + k * 5 + 1) % (C - 4), (k * 4 + v * 5 + 2) % (C - 3)
                s.fill((70, 68, 66), (gx, gy, 3, 2))
                s.set_at((gx + 1, gy), (105, 102, 98))
            s.fill((100, 34, 14), (2 + v, C - 5, 4, 1))
            s.set_at((3 + v, C - 5), (230, 90, 25))
        quemada.append(s)
        suelo_fuego.append(base((90, 20, 10)))
    _TILES[5], _TILES[0], _TILES[4], _TILES[3], _TILES[2] = agua, vacia, cortafuego, quemada, suelo_fuego

    formas = [
        ([(3, 0), (5, 3), (5, 6), (1, 6), (1, 3)], [(3, 2), (4, 4), (4, 6), (2, 6), (2, 4)]),
        ([(2, 0), (5, 3), (5, 6), (0, 6), (1, 3)], [(3, 2), (4, 4), (4, 6), (1, 6), (2, 3)]),
        ([(3, 1), (5, 2), (6, 6), (1, 6), (0, 3)], [(3, 3), (4, 4), (4, 6), (2, 6), (2, 4)]),
    ]
    fuego = []
    for ext, inte in formas:
        s = pygame.Surface((C, C), pygame.SRCALPHA)
        _k = (C - 1) / 5.0
        pygame.draw.polygon(s, (255, 110, 20), [(round(x * _k), round(y * _k)) for x, y in ext])
        pygame.draw.polygon(s, (255, 220, 80), [(round(x * _k), round(y * _k)) for x, y in inte])
        s.set_at((min(C - 1, round(3 * _k)), min(C - 1, round(4 * _k))), (255, 250, 200))
        fuego.append(s)
    _TILES["fuego"] = fuego
    return _TILES


SPRITE_BOMBERO = [
    "....KKKKKK....",
    "...KRRRRRRK...",
    "..KRHHRRRRRK..",
    "..KRRRYYRRRK..",
    "..KrrrrrrrrK..",
    "..KSSSSSSSSK..",
    "..KSKYSSKYSK..",
    "..KSKKSSKKSK..",
    "..KSSSSSSSSK..",
    "...KSSMMSSK...",
    "....KKKKKK....",
    "...KuUUUUuK...",
    "..KBUYYYYUBK..",
    "..KBUUUUUUBK..",
    "...KuUYYUuK...",
    "...KBBBBBBK...",
    "...KBBKKBBK...",
    "..KKKK..KKKK..",
]
PALETA_BOMBERO = {"R": (200, 30, 30), "r": (140, 21, 21), "u": (161, 140, 28),
                  "S": (240, 190, 150), "K": (30, 30, 30), "H": (255, 130, 110), "M": (200, 100, 90),
                  "U": (230, 200, 40), "Y": (255, 255, 255), "B": (40, 110, 200)}
_SPRITES = {}

def posicion_inicial(n, estado):
    """Celda libre (ni agua ni fuego) mas cercana al centro del mapa."""
    c = n // 2
    for r in range(n):
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                x, y = c + dx, c + dy
                if 0 <= x < n and 0 <= y < n and estado[y * n + x] not in (2, 5):
                    return x, y
    return c, c


SPRITE_VET = [
    "....KKKKKK....",
    "...KGGGGGGK...",
    "..KGGGGGGGGK..",
    "..KGGGGGGGGK..",
    "..KGSSSSSSGK..",
    "..KGSSSSSSGK..",
    "..KGKESSKEGK..",
    "..KGKKSSKKGK..",
    "..KGSSSSSSGK..",
    "...KGSMMSGK...",
    "....KKKKKK....",
    "...KwWWWWwK...",
    "..KSWTWWTWSK..",
    "..KSWWTTWWSK..",
    "...KwWWTWwK...",
    "...KPPPPPPK...",
    "...KPPKKPPK...",
    "..KKKK..KKKK..",
]
PALETA_VET = {"G": (30, 140, 80), "g": (21, 98, 56), "w": (168, 168, 168),
              "S": (240, 190, 150), "K": (30, 30, 30), "M": (200, 100, 90),
              "E": (255, 255, 255), "T": (90, 95, 110),
              "W": (240, 240, 240), "P": (60, 60, 120)}
SPRITE_ANIMAL = [
    ".DDDD..",
    "DTTTTD.",
    "TTTTTTK",
    "TT.TT..",
]
PALETA_ANIMAL = {"D": (110, 70, 40), "T": (170, 120, 70), "K": (20, 20, 20)}

ANIMALES_SPR = {
    "jaguar": ([
        "......B.B...",
        "..BHHBBBBBB.",
        ".BHDBBDBBKBB",
        "BBBBDBBBBBNN",
        "BLLLLLLLLLB.",
        ".BDBBDBBDBB.",
        ".B.B....B.B.",
        ".D.D....D.D.",
    ], {"B": (225, 170, 40), "D": (40, 25, 10), "L": (245, 225, 170), "K": (20, 20, 20),
        "H": (250, 205, 90), "N": (230, 120, 120)}),
    "tapir": ([
        "....BBBB....",
        "..BHHBBBBBB.",
        ".BBBWWWBBBKB",
        "BBBBWWWBBBBB",
        "BBBBBBBBBBDD",
        ".BBHBBBBBBBD",
        ".B.B....B.B.",
        ".D.D....D.D.",
    ], {"B": (110, 90, 80), "W": (235, 235, 235), "D": (60, 45, 40), "K": (20, 20, 20),
        "H": (150, 128, 115)}),
    "taitetu": ([
        "...DDDDDD...",
        "..DHDHDHDH..",
        ".BBBBWWBBBBB",
        "BBBBBWWBBBBK",
        "BBBBBBBBBBBB",
        ".BBBBBBBBBB.",
        "..B.B..B.B..",
        "..D.D..D.D..",
    ], {"B": (80, 70, 60), "W": (220, 210, 180), "D": (45, 38, 32), "K": (20, 20, 20),
        "H": (125, 112, 98)}),
    "loro": ([
        "....RRRR....",
        "...RHRRRR...",
        "...RRKRROO..",
        ".GGGRRRRO...",
        "GGGGGGGYY...",
        "GGHGGHGGY...",
        ".GGGGGGG....",
        "..YY..KK....",
    ], {"G": (60, 170, 70), "R": (220, 40, 40), "Y": (250, 210, 40),
        "O": (240, 150, 30), "K": (20, 20, 20), "H": (130, 225, 120)}),
}

_ANIMAL_MAT = {'jaguar': ['........................',
            '........................',
            '..OO............OO..OO..',
            '.ODDO..........OHHOOHHO.',
            'OHOO.....OOOOO.OBNHHNBO.',
            'OBO...OOOHHHHHOOBBBBBBO.',
            'OSO..OHHHBDDBBHHBDBBBBHO',
            '.OHOOHDDBBDBBBBBBBBBBBBO',
            '..OHHBDBBBBBBDDBBBBBLLLN',
            '...OBDBBBBBBBDBBBBBDLLLL',
            '...OSBBBDDBBDDBBBBSSLLLL',
            '....OBBBDBBBDBBBBBOOOOOO',
            '....OBBLLLLLLLLBBBHO....',
            '....OBBSSLLLLLBBSBBO....',
            '....OBBSSBBOOOBBSBBO....',
            '....OBBSSBBO.OBBSBBO....',
            '....OLLSSLLO.OLLSLLO....',
            '.....OOOOOO...OOOOO.....'],
 'tapir': ['........................',
           '........................',
           '........................',
           '..........OOOOOOO..OO...',
           '........OOSSSSSWWOOWWO..',
           '......OOHHBBBBOBBHHBBO..',
           '....OOHHBBBBBBHBBBBBBO..',
           '...OHHBBBBBBBBBBBBBBBHO.',
           '..OHBBBBBBBBBBBBBBBBBBO.',
           '..OSBBBBBBBBBBBBBBBBBBHO',
           '...OBBBBBBBBBBBBBBBBBBBH',
           '...OSBBBBBBBBBBBBBBSBBBN',
           '....OBLLLLLLLLLBSBBOSSSN',
           '....OBBSBBBSSSBBSBBOOOON',
           '....OBBSSBBOOOBBSBBO...O',
           '....OBBSSBBO.OBBSBBO....',
           '....ODDSSDDO.ODDSDDO....',
           '.....OOOOOO...OOOOO.....'],
 'taitetu': ['........................',
             '........................',
             '........................',
             '.......O.O.O............',
             '.....OODODODOO..OO.OO...',
             '....ODOO.OOOODOOHHOHHO..',
             '.....OOOOHHHHOOOBOOOO...',
             '....OOHHHBBBBHWWBHHHHO..',
             '...OHHBBBBBBBBWWBBBBBO..',
             '..OHBBBBBBBBBWWBBBBBBHOO',
             '..OSBBBBBBBBBWWBBBBBBBNN',
             '...OBBBBBBBBBWWBBBBBBBNN',
             '...OSBBBBBBBWWBBBBBSSSOO',
             '....OBBBBBBBWWBBSBBOOO..',
             '....OBBSSBBSSOBBSBBO....',
             '....OBBSSBBOOOBBSBBO....',
             '....ODDSSDDO.ODDSDDO....',
             '.....OOOOOO...OOOOO.....'],
 'loro': ['........................',
          '..............OOO.......',
          '.............OJJJO......',
          '............OJRRRJOO....',
          '...........OJRRRRRPPO...',
          '..........OHRRRRRRPPO...',
          '.........OggRRRRRRPPO...',
          '........OggggRRRQQPPO...',
          '.......OHggggGRRQOOO....',
          '.......OggggggGHSO......',
          '.......OggggggGHSO......',
          '.......OggggggHGSO......',
          '.......OSUgUgGGSSO......',
          '......OUOUUUgGSSO.......',
          '.....OYOYOUgGGSO........',
          '....OUOUYOOGPGPO........',
          '...OYOYYO.OPPPPPO.......',
          '....O.OO...OOOOO........']}
_ANIMAL_OJO = {'jaguar': (19, 5), 'tapir': (18, 6), 'taitetu': (18, 7), 'loro': (14, 3)}
_PAL_ANIMAL = {'jaguar': {'O': (50, 30, 10),
            'B': (225, 170, 40),
            'H': (250, 208, 100),
            'S': (178, 124, 24),
            'D': (60, 36, 12),
            'L': (248, 232, 185),
            'N': (225, 110, 120),
            'E': (255, 255, 255),
            'K': (20, 20, 20)},
 'tapir': {'O': (35, 27, 24),
           'B': (105, 88, 80),
           'H': (146, 126, 114),
           'S': (72, 58, 52),
           'D': (40, 32, 30),
           'L': (150, 135, 120),
           'N': (60, 45, 45),
           'W': (240, 240, 240),
           'E': (255, 255, 255),
           'K': (20, 20, 20)},
 'taitetu': {'O': (35, 30, 26),
             'B': (96, 84, 72),
             'H': (135, 120, 104),
             'S': (64, 55, 47),
             'D': (46, 39, 33),
             'L': (120, 108, 94),
             'N': (190, 120, 115),
             'W': (232, 224, 196),
             'E': (255, 255, 255),
             'K': (20, 20, 20)},
 'loro': {'O': (20, 30, 25),
          'G': (58, 168, 72),
          'H': (130, 228, 120),
          'S': (36, 112, 52),
          'g': (40, 135, 60),
          'R': (222, 44, 44),
          'J': (255, 110, 90),
          'Q': (150, 20, 28),
          'Y': (250, 214, 50),
          'U': (50, 110, 220),
          'P': (240, 150, 30),
          'E': (255, 255, 255),
          'K': (20, 20, 20)}}
ESCALA_ANIMAL = 1.5   # 2 = sprite mas grande (48x36), 1.5 = 36x27, 1 = 24x18
_OJOS = {
    "normal": {(1, 1): "E", (2, 1): "K", (1, 2): "K", (2, 2): "K"},
    "asustado": {(0, 0): "E", (1, 0): "E", (2, 0): "E", (0, 1): "E", (1, 1): "K", (2, 1): "E",
                 (0, 2): "E", (1, 2): "E", (2, 2): "E"},
    "herido": {(0, 0): "K", (2, 0): "K", (1, 1): "K", (0, 2): "K", (2, 2): "K"},
    "feliz": {(1, 1): "K", (0, 2): "K", (2, 2): "K"},
    "parpadeo": {(0, 1): "K", (1, 1): "K", (2, 1): "K"},
}
_ESTADO_CARA = {"asustado": "asustado", "aislado": "asustado", "herido": "herido", "salvo": "feliz", "a salvo": "feliz", "parpadeo": "parpadeo"}

def matriz_animal(esp, cara):
    filas = [list(r) for r in _ANIMAL_MAT[esp]]
    ex, ey = _ANIMAL_OJO[esp]
    for (dx, dy), c in _OJOS[cara].items():
        filas[ey + dy][ex + dx] = c
    return ["".join(f) for f in filas]

def sprite_animal(esp, estado="normal"):
    """Sprite 24x18 con sombreado y contorno. Se construye una sola vez por especie y estado."""
    if esp not in _PAL_ANIMAL:
        esp = "jaguar"
    cara = _ESTADO_CARA.get(estado, "normal")
    nombre = "animal2:%s:%s" % (esp, cara)
    if nombre not in _SPRITES:
        m, pal = matriz_animal(esp, cara), _PAL_ANIMAL[esp]
        h, w = len(m), len(m[0])
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        for y, fila in enumerate(m):
            for x, ch in enumerate(fila):
                if ch in pal:
                    s.set_at((x, y), pal[ch])
        if float(ESCALA_ANIMAL).is_integer():
            _SPRITES[nombre] = pygame.transform.scale(s, (w * int(ESCALA_ANIMAL), h * int(ESCALA_ANIMAL)))
        else:
            grande = pygame.transform.scale(s, (w * 3, h * 3))
            _SPRITES[nombre] = pygame.transform.smoothscale(
                grande, (round(w * ESCALA_ANIMAL), round(h * ESCALA_ANIMAL)))
    return _SPRITES[nombre]


def sprite_generico(nombre, matriz, paleta, escala=2):
    """Sprite pixel art a partir de una matriz de texto (se construye una sola vez)."""
    if nombre not in _SPRITES:
        h, w = len(matriz), len(matriz[0])
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        for y, fila in enumerate(matriz):
            for x, ch in enumerate(fila):
                if ch in paleta:
                    s.set_at((x, y), paleta[ch])
        _SPRITES[nombre] = pygame.transform.scale(s, (w * escala, h * escala))
    return _SPRITES[nombre]

ESPECIES = ["tapir", "jaguar", "taitetu", "loro"]
ESP_INFO = {"tapir": ("T", (200, 170, 120)), "jaguar": ("J", (255, 200, 60)),
            "taitetu": ("P", (230, 140, 140)), "loro": ("L", (120, 230, 120))}

def crear_animales(n, estado, refugio, k=5):
    """k animales en celdas de vegetacion lejos del refugio. Formato: [x, y, estado]."""
    rng = random.Random(7)
    rx, ry, rw, rh = refugio
    cx, cy = rx + rw // 2, ry + rh // 2
    cand = [(i % n, i // n) for i in range(n * n)
            if estado[i] == 1 and abs(i % n - cx) + abs(i // n - cy) > 20]
    pos = rng.sample(cand, min(k, len(cand)))
    return [[x, y, "libre", ESPECIES[i % len(ESPECIES)]] for i, (x, y) in enumerate(pos)]


# Tabla de niveles: una sola fuente de verdad por nivel.
# focos=None usa el valor por defecto de gen_map.py (se ajusta mas adelante).
NIVELES = [
    dict(id="yacuiba", zona=1, nombre="Bosques de Yacuiba", n=96, semilla_mapa=42, focos=None,
         semilla=42, viento_ang=0.0, viento_fuerza=0.6, animales=5,
         dialogos="facil", dificultad=1),
    dict(id="yacuiba2", zona=1, nombre="Yacuiba II: el monte seco", n=96, semilla_mapa=11, focos=None,
         semilla=11, viento_ang=90.0, viento_fuerza=0.6, animales=5,
         dialogos="facil", dificultad=1),
    dict(id="yacuiba3", zona=1, nombre="Yacuiba III: la ribera", n=96, semilla_mapa=33, focos=4,
         semilla=33, viento_ang=315.0, viento_fuerza=0.7, animales=6,
         dialogos="facil", dificultad=2),
    dict(id="aguarague", zona=2, nombre="Serranía del Aguaragüe", n=112, semilla_mapa=7, focos=None,
         semilla=7, viento_ang=45.0, viento_fuerza=0.8, animales=6,
         dialogos="medio", dificultad=2),
    dict(id="aguarague2", zona=2, nombre="Aguaragüe II: las laderas", n=112, semilla_mapa=14, focos=None,
         semilla=14, viento_ang=180.0, viento_fuerza=0.8, animales=6,
         dialogos="medio", dificultad=2),
    dict(id="aguarague3", zona=2, nombre="Aguaragüe III: la quebrada", n=112, semilla_mapa=58, focos=None,
         semilla=58, viento_ang=225.0, viento_fuerza=0.9, animales=7,
         dialogos="medio", dificultad=3),
    dict(id="tarija", zona=3, nombre="Región de Tarija", n=128, semilla_mapa=21, focos=None,
         semilla=21, viento_ang=90.0, viento_fuerza=0.9, animales=7,
         dialogos="dificil", dificultad=3),
    dict(id="tarija2", zona=3, nombre="Tarija II: el valle", n=128, semilla_mapa=35, focos=4,
         semilla=35, viento_ang=0.0, viento_fuerza=0.9, animales=7,
         dialogos="dificil", dificultad=3),
    dict(id="tarija3", zona=3, nombre="Tarija III: la cuesta", n=128, semilla_mapa=77, focos=5,
         semilla=77, viento_ang=270.0, viento_fuerza=1.0, animales=8,
         dialogos="dificil", dificultad=3),
    dict(id="gran_incendio", zona=4, nombre="El gran incendio", n=128, semilla_mapa=99, focos=None,
         semilla=99, viento_ang=135.0, viento_fuerza=1.1, animales=8,
         dialogos="silencio", dificultad=4),
]
NIVEL_SEL = {"i": 0}   # indice del nivel activo (el menu de niveles lo cambiara)

def nivel_actual():
    if MODO_ESP["id"] == "desafio":
        return NIVEL_DESAFIO
    return NIVELES[NIVEL_SEL["i"]]

def ruta_mapa(niv):
    """Un archivo de mapa por nivel: el nombre lleva tamaño y semilla (antes solo el tamaño)."""
    suf = f"_f{niv['focos']}" if niv["focos"] is not None else ""
    return f"data/maps/map_{niv['n']}_s{niv['semilla_mapa']}{suf}.bin"

def args_viento(niv):
    return f"--viento-ang {niv['viento_ang']} --viento-fuerza {niv['viento_fuerza']}"

def asegurar_motor(niv=None):
    """Compila fire_seq y genera el mapa del nivel dentro del contenedor si faltan."""
    niv = niv or nivel_actual()
    focos = f" --focos {niv['focos']}" if niv["focos"] is not None else ""
    mapa = ruta_mapa(niv)
    orden = ("cd /home/mpiuser/proyecto && mkdir -p bin data/maps output && "
             "{ [ -x bin/fire_seq ] || g++ -std=c++17 -O2 -I src/common src/sequential/fire_seq.cpp -o bin/fire_seq; } && "
             f"{{ [ -f {mapa} ] || python3 data/gen_map.py --n {niv['n']} --seed {niv['semilla_mapa']}{focos} --out {mapa}; }}")
    r = subprocess.run(["docker", "exec", "-u", "mpiuser", "master", "bash", "-c", orden],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("No se pudo preparar el motor (clúster arriba? docker compose up -d):\n" + (r.stderr or r.stdout))


def correr_ronda(paso, pendientes):
    with open(ACCIONES, "w") as f:
        for tipo, x, y in pendientes:
            f.write(f"{paso} {tipo} {x} {y}\n")
    orden = (f"cd /home/mpiuser/proyecto && ./bin/fire_seq --mapa {MAPA_JUEGO} --pasos {PASOS_RONDA} "
             f"--semilla {nivel_actual()['semilla']} {args_viento(nivel_actual())} "
             f"--paso-inicial {paso} --acciones {ACCIONES} --guardar-mapa {MAPA_JUEGO}")
    r = subprocess.run(["docker", "exec", "-u", "mpiuser", "master", "bash", "-c", orden],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:120])

MODO = {"ia": "veterinaria"}   # quien controla la IA: "veterinaria", "bombero" o None (dos jugadores)

MODO_ESP = {"id": None}         # modo especial activo: None (campaña), "record", ...
MARGEN_VISTA_X = 80    # px que se restan al ancho para el dock de Ubuntu y el borde
MARGEN_VISTA_Y = 110   # px que se restan al alto para la barra superior y la de titulo
ALTO_PANT = {"h": 768, "w": 1366}          # alto del escritorio, para calcular CELDA por nivel
_MINIATURAS = {}
_MAPAS_LISTOS = {"ok": False}
DIALOGO_TXT = {"facil": "inicio, final, ocasionales y datos educativos",
               "medio": "inicio, final y avisos importantes",
               "dificil": "solo avisos críticos y un cierre corto",
               "silencio": "casi en silencio: inicio y avisos críticos"}

def texto_viento(niv):
    dirs = ["este", "sureste", "sur", "suroeste", "oeste", "noroeste", "norte", "noreste"]
    d = dirs[int(((niv["viento_ang"] % 360) + 22.5) // 45) % 8]
    f = niv["viento_fuerza"]
    fuerza = "suave" if f < 0.7 else "moderado" if f < 1.0 else "fuerte"
    return f"viento {fuerza} hacia el {d}"

def miniatura_nivel(niv, lado):
    clave = (niv["id"], lado)
    if clave not in _MINIATURAS:
        n, estado, _ = leer_mapa(ruta_mapa(niv))
        s = pygame.Surface((n, n))
        paleta = {1: (46, 125, 50), 2: (230, 60, 30), 5: (33, 110, 190)}
        for y in range(n):
            for x in range(n):
                s.set_at((x, y), paleta.get(estado[y * n + x], (150, 125, 90)))
        m = pygame.transform.smoothscale(s, (lado, lado))
        k = lado / n
        pygame.draw.rect(m, (120, 255, 120), pygame.Rect(int(4 * k), int((n - 14) * k), int(10 * k), int(10 * k)), 2)
        _MINIATURAS[clave] = m
    return _MINIATURAS[clave]

def dibujar_estrellas(pantalla, cx, cy, llenas, total=4, r=7):
    import math
    for i in range(total):
        c = cx + i * (2 * r + 4)
        pts = []
        for k in range(10):
            a = -math.pi / 2 + k * math.pi / 5
            rr = r if k % 2 == 0 else r * 0.45
            pts.append((c + rr * math.cos(a), cy + rr * math.sin(a)))
        if i < llenas:
            pygame.draw.polygon(pantalla, (255, 200, 60), pts)
        else:
            pygame.draw.polygon(pantalla, (110, 110, 110), pts, 1)


CAMPANA_RUTA = "output/campana.json"

def cargar_campana():
    import json
    try:
        with open(CAMPANA_RUTA, encoding="utf-8") as f:
            return set(json.load(f).get("completados", []))
    except Exception:
        return set()

def marcar_nivel_completo(id_nivel):
    import json
    c = cargar_campana()
    c.add(id_nivel)
    try:
        os.makedirs(os.path.dirname(CAMPANA_RUTA) or ".", exist_ok=True)
        with open(CAMPANA_RUTA, "w", encoding="utf-8") as f:
            json.dump({"completados": sorted(c)}, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def nivel_completado(i):
    return NIVELES[i]["id"] in cargar_campana()

def nivel_bloqueado(i):
    """Una zona se abre al completar todos los niveles de la anterior (CAMPANA_ABIERTA=1 abre todo)."""
    if os.environ.get("CAMPANA_ABIERTA"):
        return False
    z = NIVELES[i]["zona"]
    if z <= 1:
        return False
    hechos = cargar_campana()
    return any(nv["id"] not in hechos for nv in NIVELES if nv["zona"] == z - 1)

def _degradado_tramado(w, h, f, banda=8):
    """Degradado vertical en bandas con transicion en damero (dithering). f(t) -> color."""
    s = pygame.Surface((w, h))
    n = (h + banda - 1) // banda
    cols = [f(min(1.0, (k * banda) / max(1, h))) for k in range(n + 1)]
    for k in range(n):
        y0 = k * banda
        s.fill(cols[k], (0, y0, w, min(banda, h - y0)))
    for k in range(n - 1):
        y0 = k * banda
        for dy, paso in ((banda - 2, 4), (banda - 1, 2)):
            y = y0 + dy
            if y < h:
                for x in range(0, w, paso):
                    s.set_at((x, y), cols[k + 1])
    return s


ESTACIONES = {
    1: dict(nombre="Verano", meses="Diciembre a febrero",
            cielo=[(246, 213, 138), (242, 195, 107), (233, 166, 74), (217, 138, 58)],
            sol=(255, 241, 184), colina=(47, 107, 58)),
    2: dict(nombre="Otoño", meses="Marzo a mayo",
            cielo=[(222, 196, 150), (204, 160, 104), (176, 118, 70), (138, 86, 52)],
            sol=(240, 214, 170), colina=(110, 92, 48)),
    3: dict(nombre="Invierno", meses="Junio a agosto",
            cielo=[(204, 218, 230), (176, 196, 214), (148, 172, 194), (118, 142, 166)],
            sol=(236, 242, 248), colina=(84, 110, 100)),
    4: dict(nombre="Primavera", meses="Septiembre a noviembre",
            cielo=[(244, 220, 232), (232, 200, 220), (206, 214, 164), (176, 204, 134)],
            sol=(255, 250, 230), colina=(84, 140, 70)),
}


def dibujar_candado(pantalla, cx, cy, esc=1.0, col=(255, 200, 90), fondo=(38, 56, 45)):
    """Candado pixel: arco cuadrado arriba y cuerpo con ojo de cerradura."""
    r, a = int(7 * esc), int(15 * esc)
    pygame.draw.lines(pantalla, col, False, [(cx - r, cy), (cx - r, cy - a), (cx + r, cy - a), (cx + r, cy)], max(2, int(3 * esc)))
    pygame.draw.rect(pantalla, col, (cx - int(13 * esc), cy, int(26 * esc), int(20 * esc)))
    pygame.draw.rect(pantalla, fondo, (cx - max(1, int(2 * esc)), cy + int(6 * esc), max(2, int(4 * esc)), int(8 * esc)))


def _est_anim(pantalla, zona, w, h, est, t):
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


def seleccionar_nivel(pantalla, fuente):
    """Devuelve el indice del nivel elegido, None si vuelve, 'salir' si cierra.
    Los niveles se agrupan por estacion (zona): solo cambia la presentacion, no el bloqueo."""
    w, h = pantalla.get_size()
    f_tit = pygame.font.Font(None, 48)
    f_nom = pygame.font.Font(None, 26)
    f_p = pygame.font.Font(None, 21)
    if not _MAPAS_LISTOS["ok"]:
        pantalla.fill((22, 34, 26))
        t = fuente.render("Preparando mapas de los niveles...", True, (230, 230, 230))
        pantalla.blit(t, t.get_rect(center=(w // 2, h // 2)))
        pygame.display.flip()
        for niv in NIVELES:
            asegurar_motor(niv)
        _MAPAS_LISTOS["ok"] = True
    mg = 16
    zonas = sorted(set(nv["zona"] for nv in NIVELES))
    flecha_izq = pygame.Rect(mg + 10, 30, 44, 44)
    flecha_der = pygame.Rect(w - mg - 54, 30, 44, 44)
    sel = NIVEL_SEL["i"]
    aviso = ""
    temblor = {}
    reloj = pygame.time.Clock()

    def cambiar_zona(paso):
        nonlocal sel
        z = zonas[(zonas.index(NIVELES[sel]["zona"]) + paso) % len(zonas)]
        sel = next(i for i, nv in enumerate(NIVELES) if nv["zona"] == z)

    while True:
        zona = NIVELES[sel]["zona"]
        idxs = [i for i, nv in enumerate(NIVELES) if nv["zona"] == zona]
        k = len(idxs)
        cw = min(300, (w - mg * (k + 1)) // k)
        x0 = (w - (k * cw + (k - 1) * mg)) // 2
        lado = min(cw - 20, 170)
        ch = lado + 86
        y0 = 140
        rects = {i: pygame.Rect(x0 + j * (cw + mg), y0, cw, ch) for j, i in enumerate(idxs)}
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return "salir"
            if e.type == pygame.KEYDOWN:
                aviso = ""
                if e.key == pygame.K_ESCAPE:
                    sonar("ui_volver")
                    return None
                elif e.key == pygame.K_LEFT:
                    sel = idxs[(idxs.index(sel) - 1) % k]; sonar("ui_mover")
                elif e.key == pygame.K_RIGHT:
                    sel = idxs[(idxs.index(sel) + 1) % k]; sonar("ui_mover")
                elif e.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_TAB):
                    sonar("ui_mover")
                    cambiar_zona(-1 if e.key == pygame.K_UP else 1)
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    if nivel_bloqueado(sel):
                        aviso = "Nivel bloqueado: completa antes la estación anterior."
                        temblor[sel] = pygame.time.get_ticks()
                        sonar("ui_volver")
                    else:
                        sonar("ui_jugar")
                        return sel
            elif e.type == pygame.MOUSEMOTION:
                for i, r in rects.items():
                    if r.collidepoint(e.pos):
                        if sel != i:
                            sonar("ui_mover")
                        sel = i
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                if flecha_izq.collidepoint(e.pos):
                    sonar("ui_mover"); cambiar_zona(-1); aviso = ""
                    continue
                if flecha_der.collidepoint(e.pos):
                    sonar("ui_mover"); cambiar_zona(1); aviso = ""
                    continue
                for i, r in rects.items():
                    if r.collidepoint(e.pos):
                        if nivel_bloqueado(i):
                            aviso = "Nivel bloqueado: completa antes la estación anterior."
                            temblor[i] = pygame.time.get_ticks(); sonar("ui_volver")
                        else:
                            sonar("ui_aceptar")
                            return i
        zona = NIVELES[sel]["zona"]
        est = ESTACIONES[zona]
        pantalla.blit(fondo_marca(w, h), (0, 0))
        for b, col in enumerate(est["cielo"]):
            pantalla.fill(col, (0, b * 28, w, 28))
        pygame.draw.circle(pantalla, est["sol"], (int(w * 0.22), 62), 22)
        base = [(0, 118), (0.13, 100), (0.29, 112), (0.49, 96), (0.69, 110), (0.85, 98), (1, 112)]
        pts = [(int(fx * w) if fx else 0, y) for fx, y in base] + [(w, 138), (0, 138)]
        pygame.draw.polygon(pantalla, est["colina"], pts)
        _est_anim(pantalla, zona, w, h, est, pygame.time.get_ticks())
        tit = f_tit.render(est["nombre"], True, (60, 36, 10))
        pantalla.blit(tit, tit.get_rect(center=(w // 2, 42)))
        sub = fuente.render(f"{est['meses']}  -  {zonas.index(zona) + 1} de {len(zonas)}", True, (70, 44, 14))
        pantalla.blit(sub, sub.get_rect(center=(w // 2, 72)))
        for r_f, sentido in ((flecha_izq, -1), (flecha_der, 1)):
            pygame.draw.rect(pantalla, (74, 44, 10), r_f, border_radius=4)
            pygame.draw.rect(pantalla, (255, 200, 90), r_f, 2, border_radius=4)
            cx_f, cy_f = r_f.center
            pygame.draw.lines(pantalla, (255, 200, 90), False,
                              [(cx_f - 5 * sentido, cy_f - 10), (cx_f + 5 * sentido, cy_f), (cx_f - 5 * sentido, cy_f + 10)], 4)
            vec = ESTACIONES[zonas[(zonas.index(zona) + sentido) % len(zonas)]]["nombre"]
            lv = f_p.render(vec, True, (60, 36, 10))
            pantalla.blit(lv, lv.get_rect(center=(r_f.centerx, r_f.bottom + 12)))
        yc = y0 + ch // 2
        for a, b in zip(idxs, idxs[1:]):
            col = (107, 107, 90) if nivel_bloqueado(b) else (224, 178, 106)
            for x in range(rects[a].right + 4, rects[b].left - 4, 14):
                pygame.draw.rect(pantalla, col, (x, yc - 2, 8, 4))
        ahora = pygame.time.get_ticks()
        for i, r in rects.items():
            niv = NIVELES[i]
            dx = 0
            if i in temblor and ahora - temblor[i] < 400:
                dx = int(7 * (1 - (ahora - temblor[i]) / 400) * math.sin((ahora - temblor[i]) / 25))
            r = r.move(dx, -2 if i == sel else 0)
            pygame.draw.rect(pantalla, (40, 52, 44), r, border_radius=8)
            pygame.draw.rect(pantalla, (255, 200, 120) if i == sel else (90, 90, 90), r, 3, border_radius=8)
            pantalla.blit(miniatura_nivel(niv, lado), (r.centerx - lado // 2, r.y + 10))
            if i == sel and not nivel_bloqueado(i):
                _fuego_mapa(pantalla, pygame.Rect(r.centerx - lado // 2, r.y + 10, lado, lado), ahora)
            nom = f_nom.render(niv["nombre"], True, (255, 255, 255))
            if nom.get_width() > cw - 8:
                nom = f_p.render(niv["nombre"], True, (255, 255, 255))
            pantalla.blit(nom, nom.get_rect(center=(r.centerx, r.y + lado + 30)))
            dibujar_estrellas(pantalla, r.centerx - 33, r.y + lado + 56, niv["dificultad"])
            if nivel_completado(i):
                cx, cy = r.right - 22, r.y + 22
                pygame.draw.circle(pantalla, (40, 150, 70), (cx, cy), 14)
                pygame.draw.lines(pantalla, (255, 255, 255), False,
                                  [(cx - 7, cy), (cx - 2, cy + 6), (cx + 8, cy - 6)], 3)
            if nivel_bloqueado(i):
                vel = pygame.Surface(r.size, pygame.SRCALPHA)
                vel.fill((10, 14, 12, 190))
                pantalla.blit(vel, r.topleft)
                dibujar_candado(pantalla, r.centerx, r.y + lado // 2 - 4, 1.2)
                c = f_nom.render("Bloqueado", True, (255, 200, 90))
                pantalla.blit(c, c.get_rect(center=(r.centerx, r.y + lado // 2 + 40)))
        niv = NIVELES[sel]
        py = y0 + ch + 14
        ficha = pygame.Rect(mg, py, w - 2 * mg, h - py - 44)
        pygame.draw.rect(pantalla, (32, 44, 36), ficha, border_radius=8)
        pygame.draw.rect(pantalla, (255, 170, 60), ficha, 2, border_radius=8)
        lineas = [
            (niv["nombre"], f_nom, (255, 170, 60)),
            (f"Mapa de {niv['n']}x{niv['n']} celdas, {texto_viento(niv)}.", fuente, (230, 230, 230)),
            (f"Objetivo: apagar el incendio, llevar los {niv['animales']} animales al refugio y conservar el bosque.", fuente, (230, 230, 230)),
            ("Comentarios de los personajes: " + DIALOGO_TXT[niv["dialogos"]] + ".", fuente, (230, 230, 230)),
            ((aviso or "Mapa ilustrativo, no a escala real."), f_p, (255, 150, 90) if aviso else (170, 170, 170)),
        ]
        yy = ficha.y + 14
        for txt, fnt, col in lineas:
            pantalla.blit(fnt.render(txt, True, col), (ficha.x + 16, yy))
            yy += 30
        v = fuente.render("Izq/Der: nivel   Arriba/Abajo o flechas: estación   Enter: jugar   Esc: volver", True, (170, 170, 170))
        pantalla.blit(v, v.get_rect(center=(w // 2, h - 22)))
        pygame.display.flip()
        reloj.tick(30)

RECORDS_RUTA = "output/records.json"
MODOS_ESP = [("record", "Modo récord", True,
              "Carrera completa: todos los niveles en orden, contra el cronómetro."),
             ("desafio", "Desafío", True,
              "Duelo por tiempo: bombero contra veterinaria en el Valle del Desafío.")]

def cargar_records():
    import json
    try:
        with open(RECORDS_RUTA, encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except Exception:
        return {}

def registrar_record(est, ev):
    """Modo récord: guarda la mejor puntuación por nivel (solo si la misión se cumple)."""
    import json
    est["record_msg"] = ""
    if MODO_ESP["id"] == "record":
        carrera_fin_nivel(est, ev)
        return
    if MODO_ESP["id"] not in ("record", "desafio") or not str(ev.get("titulo", "")).startswith("MISION CUMPLIDA"):
        return
    r = cargar_records()
    idn = nivel_actual()["id"]
    if MODO_ESP["id"] == "desafio":
        idn = MODO_ESP["id"] + ":" + idn
    ant = r.get(idn)
    p = ev.get("puntos", 0)
    if ant is None or p > ant.get("puntos", 0):
        r[idn] = dict(puntos=p, estrellas=ev.get("estrellas", 0), ronda=ev.get("ronda", 0))
        est["record_msg"] = "¡Nuevo récord!" if ant is None else f"¡Nuevo récord! Superaste tus {ant.get('puntos', 0)} puntos."
    elif p == ant.get("puntos", 0):
        est["record_msg"] = "Igualaste tu récord."
    else:
        est["record_msg"] = f"Tu récord es {ant.get('puntos', 0)}: te faltaron {ant.get('puntos', 0) - p} puntos."
    try:
        os.makedirs(os.path.dirname(RECORDS_RUTA) or ".", exist_ok=True)
        with open(RECORDS_RUTA, "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

CARRERAS_RUTA = "output/carreras.json"
CARRERA = {"activa": False, "idx": 0, "tiempos": [], "acum_ms": 0, "t_ult": None, "ia": None}

def carrera_on():
    return MODO_ESP["id"] == "record" and CARRERA["activa"]

def carrera_iniciar(ia):
    CARRERA.update(activa=True, idx=0, tiempos=[], acum_ms=0, t_ult=None, ia=ia)

def carrera_tick(est, ahora):
    # Cronometro: solo suma con la partida corriendo. Cada cuadro aporta como maximo 100 ms,
    # asi los dialogos y menus bloqueantes no inflan el tiempo.
    if not carrera_on():
        return
    t0 = CARRERA["t_ult"]
    CARRERA["t_ult"] = ahora
    if t0 is None or est["tick"]["pausa"] or est.get("ver_eval") or est.get("evaluacion") is not None:
        return
    CARRERA["acum_ms"] += min(max(0, ahora - t0), 100)

def fmt_tiempo(ms):
    ms = int(ms)
    return f"{ms // 60000:02d}:{ms // 1000 % 60:02d}.{ms % 1000 // 100}"

def cargar_carreras():
    import json
    try:
        with open(CARRERAS_RUTA, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("carreras"), list):
            return d
    except Exception:
        pass
    return {"version": 1, "carreras": []}

def carrera_fin_nivel(est, ev):
    # Se llama una vez por nivel terminado. Pierdes: se descarta el intento. Ganas: se guarda el tiempo.
    import json, time
    est["record_msg"] = ""
    cumplida = str(ev.get("titulo", "")).startswith("MISION CUMPLIDA") and not est.get("derrota")
    ms = CARRERA["acum_ms"]
    CARRERA["acum_ms"] = 0; CARRERA["t_ult"] = None
    if not cumplida:
        return
    CARRERA["tiempos"].append(ms)
    CARRERA["idx"] += 1
    if CARRERA["idx"] < len(NIVELES):
        return
    total = sum(CARRERA["tiempos"])
    d = cargar_carreras()
    mejor = min((c.get("total_ms", 0) for c in d["carreras"]), default=None)
    d["carreras"].append(dict(
        fecha=time.strftime("%Y-%m-%d %H:%M"), total_ms=total, ia=CARRERA["ia"] or "dos",
        niveles=[dict(id=nv["id"], nombre=nv["nombre"], zona=nv["zona"], ms=t)
                 for nv, t in zip(NIVELES, CARRERA["tiempos"])]))
    try:
        os.makedirs(os.path.dirname(CARRERAS_RUTA) or ".", exist_ok=True)
        with open(CARRERAS_RUTA, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    if mejor is None or total < mejor:
        est["record_msg"] = "Nuevo récord"
    CARRERA["activa"] = False

def carrera_hud(pantalla, vista_w):
    if not carrera_on():
        return
    f = pygame.font.Font(None, 30)
    t1 = f.render(f"Nivel {CARRERA['idx'] + 1}/{len(NIVELES)}   {fmt_tiempo(CARRERA['acum_ms'])}", True, (255, 230, 120))
    t2 = f.render("Total " + fmt_tiempo(sum(CARRERA["tiempos"]) + CARRERA["acum_ms"]), True, (255, 255, 255))
    r = pygame.Rect(0, 0, max(t1.get_width(), t2.get_width()) + 20, 56)
    r.midtop = (vista_w // 2, 6)
    marco_dorado(pantalla, r)
    pantalla.blit(t1, (r.x + 10, r.y + 6))
    pantalla.blit(t2, (r.x + 10, r.y + 30))

PTS_CELDA = 4            # puntos del bombero por celda en llamas apagada (provisional)
PTS_ANIMAL = 20          # puntos de la veterinaria por animal rescatado (provisional)
DESAFIO_FOCO_MS = 25000  # cada cuanto aparece un foco nuevo (tiempo de juego real)
DUELOS_RUTA = "output/duelos.json"
# Mapa propio del desafio. Reutiliza el id "yacuiba" solo para las tablas de dialogos; el mapa sale de n y semilla_mapa.
NIVEL_DESAFIO = dict(id="yacuiba", zona=1, nombre="Valle del Desafío", n=96, semilla_mapa=2026, focos=2,
                     semilla=2026, viento_ang=45.0, viento_fuerza=0.7, animales=30,
                     dialogos="medio", dificultad=2)
DESAFIO = {"min": 5, "acum_ms": 0, "t_ult": None, "celdas": 0, "sig_foco": None, "rng": random.Random()}

def desafio_reset():
    DESAFIO.update(acum_ms=0, t_ult=None, celdas=0, sig_foco=None)

def desafio_puntos(est):
    pb = DESAFIO["celdas"] * PTS_CELDA
    pv = sum(1 for a in est["animales"] if a[2] == "salvo") * PTS_ANIMAL
    return pb, pv

def desafio_contar(est, envio):
    # El bombero suma por cada orden de apagado sobre una celda que de verdad esta en llamas.
    if MODO_ESP["id"] != "desafio":
        return
    n = est["n"]
    for tipo, x, y in envio:
        if tipo == "APAGAR" and 0 <= x < n and 0 <= y < n and est["estado"][y * n + x] == 2:
            DESAFIO["celdas"] += 1

def desafio_nuevo_foco(est):
    # Enciende un parche de 3x3 lejos del refugio, escribiendolo en el archivo del mapa del motor.
    n = est["n"]
    e = est["estado"]
    rx, ry, rw, rh = est["refugio"]
    cx, cy = rx + rw // 2, ry + rh // 2
    cand = [i for i in range(n * n)
            if e[i] == 1 and 2 <= i % n < n - 2 and 2 <= i // n < n - 2
            and abs(i % n - cx) + abs(i // n - cy) > 25]
    if not cand:
        return False
    c = DESAFIO["rng"].choice(cand)
    x0, y0 = c % n, c // n
    cambios = [(y0 + dy) * n + (x0 + dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1)
               if e[(y0 + dy) * n + (x0 + dx)] == 1]
    try:
        with open(MAPA_JUEGO, "r+b") as f:
            hdr = f.read(8)
            if hdr[:4] != b"FIRE" or int.from_bytes(hdr[4:8], "little") != n:
                return False
            for i in cambios:
                f.seek(8 + i)
                f.write(bytes([2]))
    except Exception:
        return False
    nuevo = bytearray(e)
    for i in cambios:
        nuevo[i] = 2
    est["estado"] = nuevo
    est["msg"] = "¡Nuevo foco de incendio!"
    try:
        sonar("alerta_avanzada")
    except Exception:
        pass
    return True

def desafio_tick(est, ahora):
    # Reloj del duelo, focos nuevos y fin por tiempo. Devuelve True si cambio el mapa (hay que redibujar).
    if MODO_ESP["id"] != "desafio" or est.get("ver_eval"):
        return False
    D = DESAFIO
    t0 = D["t_ult"]
    D["t_ult"] = ahora
    if t0 is None or est["tick"]["pausa"]:
        return False
    D["acum_ms"] += min(max(0, ahora - t0), 100)
    if D["acum_ms"] >= D["min"] * 60000:
        est["ver_eval"] = True
        acc = desafio_pantalla_final(pygame.display.get_surface(), est)
        est["accion_fin"] = {"otra": "reintentar", "menu": "menu", "salir": "salir"}.get(acc, "menu")
        D["t_ult"] = None
        est["tick"]["t_fin"] = pygame.time.get_ticks()
        return False
    if D["sig_foco"] is None:
        D["sig_foco"] = D["acum_ms"] + DESAFIO_FOCO_MS
    sin_fuego = est["estado"].count(2) == 0
    if est["tick"]["res"] is None and (sin_fuego or D["acum_ms"] >= D["sig_foco"]):
        D["sig_foco"] = D["acum_ms"] + DESAFIO_FOCO_MS
        return desafio_nuevo_foco(est)
    return False

def desafio_hud(pantalla, est, vista_w):
    if MODO_ESP["id"] != "desafio":
        return
    rest = max(0, DESAFIO["min"] * 60000 - DESAFIO["acum_ms"])
    pb, pv = desafio_puntos(est)
    f = pygame.font.Font(None, 30)
    col = (255, 90, 90) if rest < 30000 else (255, 230, 120)
    t1 = f.render(f"Tiempo {rest // 60000:02d}:{rest // 1000 % 60:02d}", True, col)
    t2 = f.render(f"Bombero {pb}   Veterinaria {pv}", True, (255, 255, 255))
    r = pygame.Rect(0, 0, max(t1.get_width(), t2.get_width()) + 20, 56)
    r.midtop = (vista_w // 2, 6)
    marco_dorado(pantalla, r)
    pantalla.blit(t1, (r.x + 10, r.y + 6))
    pantalla.blit(t2, (r.x + 10, r.y + 30))

AVISO_CONOC_MS = 1500   # duracion del aviso de conocimiento nuevo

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

def desafio_guardar(ganador, pb, pv, ruleta):
    import json, time
    try:
        with open(DUELOS_RUTA, encoding="utf-8") as f:
            d = json.load(f)
        if not (isinstance(d, dict) and isinstance(d.get("duelos"), list)):
            d = {"version": 1, "duelos": []}
    except Exception:
        d = {"version": 1, "duelos": []}
    d["duelos"].append(dict(fecha=time.strftime("%Y-%m-%d %H:%M"), minutos=DESAFIO["min"],
                            bombero=pb, veterinaria=pv,
                            ganador={"b": "bombero", "v": "veterinaria"}.get(ganador, "empate"),
                            ruleta=bool(ruleta), ia=MODO["ia"] or "dos"))
    try:
        os.makedirs(os.path.dirname(DUELOS_RUTA) or ".", exist_ok=True)
        with open(DUELOS_RUTA, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def _ruleta_giro(pantalla, fondo):
    # Ruleta de dos mitades con las caras de los personajes. Devuelve "b", "v" o "salir".
    import math
    w, h = pantalla.get_size()
    cx, cy = w // 2, h // 2 + 30
    R = min(w, h) // 3
    ganador = random.choice(("b", "v"))
    u = random.uniform(30, 150) + (0 if ganador == "b" else 180)
    target = 360 * 5 + (270 - u) % 360
    DUR = 4500
    cols = {"b": (200, 80, 45), "v": (50, 150, 95)}
    caras = {}
    for k in ("b", "v"):
        try:
            caras[k] = pygame.transform.smoothscale(retrato(k, "normal"), (int(R * 0.7), int(R * 0.7)))
        except Exception:
            caras[k] = None
    f_l = pygame.font.Font(None, 70)
    reloj = pygame.time.Clock()
    t0 = pygame.time.get_ticks()
    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return "salir"
        t = min(1.0, (pygame.time.get_ticks() - t0) / DUR)
        theta = target * (1 - (1 - t) ** 3)
        pantalla.blit(fondo, (0, 0))
        for k, a0 in (("b", theta), ("v", theta + 180)):
            pts = [(cx, cy)] + [(cx + R * math.cos(math.radians(a0 + d)), cy + R * math.sin(math.radians(a0 + d)))
                                for d in range(0, 181, 6)]
            pygame.draw.polygon(pantalla, cols[k], pts)
            am = math.radians(a0 + 90)
            fx, fy = cx + 0.55 * R * math.cos(am), cy + 0.55 * R * math.sin(am)
            if caras[k] is not None:
                pantalla.blit(caras[k], caras[k].get_rect(center=(fx, fy)))
            else:
                l = f_l.render("B" if k == "b" else "V", True, (255, 255, 255))
                pantalla.blit(l, l.get_rect(center=(fx, fy)))
        pygame.draw.circle(pantalla, (255, 200, 120), (cx, cy), R, 4)
        pygame.draw.polygon(pantalla, (255, 255, 255), [(cx - 16, cy - R - 28), (cx + 16, cy - R - 28), (cx, cy - R + 6)])
        pygame.display.flip()
        reloj.tick(60)
        if t >= 1.0:
            pygame.time.wait(900)
            return ganador

def desafio_pantalla_final(pantalla, est):
    # Fin del duelo. Devuelve "otra", "menu" o "salir".
    pb, pv = desafio_puntos(est)
    pendiente = (pb == pv)
    ganador = None if pendiente else ("b" if pb > pv else "v")
    ruleta = False
    guardado = [False]
    nombres = {"b": "Bombero", "v": "Veterinaria"}

    def guardar():
        if not guardado[0]:
            guardado[0] = True
            desafio_guardar(ganador, pb, pv, ruleta)

    if not pendiente:
        guardar()
    w, h = pantalla.get_size()
    fondo = pantalla.copy()
    velo = pygame.Surface((w, h), pygame.SRCALPHA)
    velo.fill((4, 8, 6, 225))
    f_t, f_m, f_b = pygame.font.Font(None, 72), pygame.font.Font(None, 48), pygame.font.Font(None, 34)
    reloj = pygame.time.Clock()
    while True:
        if pendiente:
            btns = [("Ruleta (R)", "ruleta"), ("Otra partida (Enter)", "otra")]
        else:
            btns = [("Otra partida (Enter)", "otra"), ("Menú (Esc)", "menu")]
        rects = [pygame.Rect(w // 2 - 320 + i * 340, h - 130, 300, 56) for i in range(2)]
        accion = None
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                guardar()
                return "salir"
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    accion = "menu"
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    accion = "otra"
                elif e.key == pygame.K_r and pendiente:
                    accion = "ruleta"
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                for r, (_, a) in zip(rects, btns):
                    if r.collidepoint(e.pos):
                        accion = a
        if accion == "ruleta":
            g = _ruleta_giro(pantalla, fondo)
            if g == "salir":
                guardar()
                return "salir"
            ganador, ruleta, pendiente = g, True, False
            guardar()
            continue
        if accion in ("otra", "menu"):
            guardar()
            return accion
        pantalla.blit(fondo, (0, 0))
        pantalla.blit(velo, (0, 0))
        def centrado(txt, fnt, col, y):
            r_ = fnt.render(txt, True, col)
            pantalla.blit(r_, r_.get_rect(center=(w // 2, y)))
        centrado("¡Se acabó el tiempo!", f_t, (255, 170, 60), 110)
        centrado(f"Bombero  {pb}", f_m, (255, 255, 255), 220)
        centrado(f"Veterinaria  {pv}", f_m, (255, 255, 255), 275)
        if ganador:
            centrado("Ganó " + nombres[ganador] + (" (por ruleta)" if ruleta else ""), f_m, (120, 230, 140), 360)
        else:
            centrado("¡Empate!", f_m, (255, 220, 100), 360)
        mp = pygame.mouse.get_pos()
        for r, (txt, a) in zip(rects, btns):
            _ui_boton(pantalla, r, txt, r.collidepoint(mp))
        pygame.display.flip()
        reloj.tick(30)

def elegir_duracion(pantalla, fuente):
    # Devuelve 3, 5 o 10 (minutos), None si vuelve, "salir" si cierra la ventana.
    opciones = (3, 5, 10)
    subs = ("Duelo rápido", "Duelo estándar", "Duelo largo")
    items = [dict(texto=str(m) + " minutos", sub=subs[k], icono="reloj") for k, m in enumerate(opciones)]
    i = _ui_elegir(pantalla, "Duración del duelo", items, 1)
    if i == "salir":
        return "salir"
    if i is None:
        return None
    return opciones[i]

def seleccionar_modo_especial(pantalla, fuente):
    """Devuelve el id del modo especial, None si vuelve, 'salir' si cierra."""
    ics = ("Jugar", "Modos especiales")
    items = [dict(texto=m[1] + ("" if m[2] else " (próximamente)"), sub=m[3], icono=ics[i % 2], bloq=not m[2])
             for i, m in enumerate(MODOS_ESP)]
    i = _ui_elegir(pantalla, "Modos especiales", items)
    if i == "salir":
        return "salir"
    if i is None:
        return None
    return MODOS_ESP[i][0]

def seleccionar_modo(pantalla, fuente):
    """Devuelve 'dos', 'veterinaria' o 'bombero' (rol que controla la IA), None si vuelve, 'salir' si cierra."""
    opciones = [("Dos jugadores", "dos", "Veterinaria: W A S D y E.  Bombero: flechas y ratón.", "dos"),
                ("Solitario: soy el Bombero", "veterinaria", "Flechas y ratón. La IA controla a la veterinaria.", "bombero"),
                ("Solitario: soy la Veterinaria", "bombero", "W A S D y E. La IA controla al bombero.", "vet")]
    items = [dict(texto=o[0], sub=o[2], icono=o[3]) for o in opciones]
    sel0 = 0
    while True:
        i = _ui_elegir(pantalla, "Elige el modo de juego", items, sel0)
        if i == "salir":
            return "salir"
        if i is None:
            return None
        r_ = elegir_dificultad_modo(pantalla, fuente, opciones[i][1])
        if r_ == "salir":
            return "salir"
        if r_ is not None:
            return r_
        sel0 = i

MAQUETAS = {
    "Centro de Análisis": ("Centro de Análisis y Predicción", [
        "Laboratorio del Vigía: simulaciones Monte Carlo con tus propios parámetros.",
        "",
        "Podrás cambiar el número de simulaciones y el ángulo y la fuerza del viento.",
        "La humedad aparece como próximamente: el motor aún no la recibe.",
        "Compararás el mapa de riesgo sin cortafuegos y con cortafuegos.",
        "",
        "Los resultados son experimentales y educativos, no predicciones oficiales.",
        "Estado: maqueta. El Vigía ya funciona dentro de la partida (tecla V)."]),
    "Cuaderno de Guardianes": ("Cuaderno de Guardianes", [
        "Aquí se guardará lo que descubras durante las misiones.",
        "",
        "Enciclopedia de fauna: tapir, jaguar, taitetú y loro.",
        "Guía de prevención: causas de incendios y medidas preventivas.",
        "Manual de emergencias: herramientas y recomendaciones de actuación.",
        "Atlas de incendios: propagación, mapas de riesgo y simulaciones.",
        "",
        "Estado: maqueta. Si lo abres en partida, el juego se pausará."]),
    "Salón de Guardianes": ("Salón de Guardianes", [
        "Aquí se guardarán tus mejores resultados:",
        "",
        "Mejor puntuación.",
        "Mayor cantidad de animales rescatados.",
        "Mayor porcentaje de bosque conservado.",
        "Menor cantidad de rondas utilizadas.",
        "",
        "Estado: maqueta. Se actualizará al cerrar la evaluación de cada misión."]),
}

SALON_RUTA = "output/salon.json"

def cargar_salon():
    import json
    base = dict(puntos=0, nivel_puntos="", salvos=0, bosque=0, rondas=None, partidas=0)
    try:
        with open(SALON_RUTA, encoding="utf-8") as f:
            base.update(json.load(f))
    except Exception:
        pass
    return base

ECO_RUTA = "output/ecomonedas.json"
ECO_POR_ANIMAL, ECO_MISION, ECO_POR_ESTRELLA = 10, 20, 5

def cargar_eco():
    import json
    base = dict(saldo=0, comprados=[], equipado={})
    try:
        with open(ECO_RUTA, encoding="utf-8") as f:
            d = json.load(f)
            if isinstance(d, dict):
                base.update(d)
    except Exception:
        pass
    return base

def guardar_eco(d):
    import json
    try:
        os.makedirs(os.path.dirname(ECO_RUTA) or ".", exist_ok=True)
        with open(ECO_RUTA, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def monedas_partida(ev):
    cumplida = str(ev.get("titulo", "")).startswith("MISION CUMPLIDA")
    if MODO_ESP["id"] and not cumplida:
        return 0
    g = ev.get("salvos", 0) * ECO_POR_ANIMAL
    if cumplida:
        g += ECO_MISION + ev.get("estrellas", 0) * ECO_POR_ESTRELLA
    return g

# Skins: solo recoloreo de paleta (casco/gorro y uniforme/bata), sin ventajas (spec 10.4)
SKINS = {
    "bombero": [("Clásico", 0, {}),
                ("Guardaparque", 60, {"R": (90, 100, 40), "U": (190, 170, 120)}),
                ("Aguaragüe", 100, {"R": (240, 130, 30), "U": (30, 50, 110)}),
                ("Ceibo", 150, {"R": (230, 60, 140), "U": (200, 30, 30)})],
    "vet": [("Clásica", 0, {}),
            ("Cuaderno", 60, {"G": (40, 90, 190), "W": (245, 235, 200)}),
            ("Quebracho", 100, {"G": (110, 70, 40), "W": (190, 230, 180)}),
            ("Aurora", 150, {"G": (130, 70, 190), "W": (240, 240, 240)})],
}
SKIN_ACTUAL = {"bombero": 0, "vet": 0}

def skin_comprada(pers, i, d=None):
    if d is None:
        d = cargar_eco()
    return i == 0 or f"{pers}:{i}" in d.get("comprados", [])

def skin_equipada(pers, d=None):
    if d is None:
        d = cargar_eco()
    eq = d.get("equipado", {})
    i = eq.get(pers, 0) if isinstance(eq, dict) else 0
    if not isinstance(i, int) or not 0 <= i < len(SKINS[pers]) or not skin_comprada(pers, i, d):
        return 0
    return i

def refrescar_skins():
    d = cargar_eco()
    for p in SKINS:
        SKIN_ACTUAL[p] = skin_equipada(p, d)

def comprar_skin(pers, i):
    d = cargar_eco()
    nombre, precio, _ = SKINS[pers][i]
    if skin_comprada(pers, i, d):
        return False, "Ya la tienes"
    if d.get("saldo", 0) < precio:
        return False, f"Te faltan {precio - d.get('saldo', 0)} EcoMonedas"
    d["saldo"] = d.get("saldo", 0) - precio
    d.setdefault("comprados", []).append(f"{pers}:{i}")
    if not isinstance(d.get("equipado"), dict):
        d["equipado"] = {}
    d["equipado"][pers] = i
    guardar_eco(d)
    refrescar_skins()
    return True, f"Comprada: {nombre}"

def equipar_skin(pers, i):
    d = cargar_eco()
    if not skin_comprada(pers, i, d):
        return False, "Aún no la tienes"
    if not isinstance(d.get("equipado"), dict):
        d["equipado"] = {}
    d["equipado"][pers] = i
    guardar_eco(d)
    refrescar_skins()
    return True, f"Equipada: {SKINS[pers][i][0]}"

def sprite_chibi(pers, i):
    # personajes chibi (juego/sprites_chibi.py): 33x51 y 39x51 px, escala 1; las skins recolorean por grupos
    import sprites_chibi
    nombre = pers if i == 0 else f"{pers}:{i}"
    if nombre not in _SPRITES:
        _SPRITES[nombre] = sprites_chibi.construir(pers, {} if i == 0 else SKINS[pers][i][2])
    return nombre, _SPRITES[nombre]


def sprite_personaje(pers, i=None):
    # devuelve (nombre_de_cache, sprite); el nombre incluye la skin para sprite_paso
    if i is None:
        i = SKIN_ACTUAL[pers]
    return sprite_chibi(pers, i)

refrescar_skins()

def pagar_monedas(est, ev):
    d = cargar_eco()
    g = monedas_partida(ev)
    d["saldo"] = d.get("saldo", 0) + g
    guardar_eco(d)
    sonar("ui_moneda") if g else None; est["monedas_txt"] = f"   EcoMonedas: +{g} (saldo {d['saldo']})"

HISTORIAL_RUTA = "output/historial.json"
HISTORIAL_MAX = 50


def cargar_historial():
    import json
    try:
        with open(HISTORIAL_RUTA, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except Exception:
        return []


def anotar_historial(est, ev):
    """Agrega la partida terminada al historial (se conservan las ultimas HISTORIAL_MAX)."""
    import json, time
    h = cargar_historial()
    niv = nivel_actual()
    h.append(dict(fecha=time.strftime("%Y-%m-%d %H:%M"), id=niv["id"], nivel=niv["nombre"],
                  modo=MODO_ESP["id"] or "campana", puntos=ev.get("puntos", 0),
                  estrellas=ev.get("estrellas", 0), salvos=ev.get("salvos", 0), total=ev.get("total", 0),
                  bosque=ev.get("bosque", 0), ronda=ev.get("ronda", 0),
                  cumplida=str(ev.get("titulo", "")).startswith("MISION CUMPLIDA")))
    try:
        os.makedirs(os.path.dirname(HISTORIAL_RUTA) or ".", exist_ok=True)
        with open(HISTORIAL_RUTA, "w", encoding="utf-8") as f:
            json.dump(h[-HISTORIAL_MAX:], f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def registrar_salon(est):
    """Actualiza los records con la evaluacion de la partida (una vez por partida)."""
    import json
    if est.get("salon_ok"):
        return
    est["salon_ok"] = True
    ev = est.get("evaluacion") or {}
    if not ev:
        return
    desbloquear(est, "guia:causas"); desbloquear(est, "atlas:motor")
    if est.get("ia_rol"):
        desbloquear(est, "manual:ia")
    pagar_monedas(est, ev)
    anotar_historial(est, ev)
    if MODO_ESP["id"]:
        registrar_record(est, ev)   # los modos especiales no tocan el Salón ni la campaña
        return
    s = cargar_salon()
    s["partidas"] += 1
    if ev.get("puntos", 0) > s["puntos"]:
        s["puntos"] = ev["puntos"]; s["nivel_puntos"] = nivel_actual()["nombre"]
    s["salvos"] = max(s["salvos"], ev.get("salvos", 0))
    s["bosque"] = max(s["bosque"], ev.get("bosque", 0))
    if str(ev.get("titulo", "")).startswith("MISION CUMPLIDA"):
        marcar_nivel_completo(nivel_actual()["id"])
        r = ev.get("ronda", 0)
        if s["rondas"] is None or r < s["rondas"]:
            s["rondas"] = r
    try:
        with open(SALON_RUTA, "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def lineas_salon():
    s = cargar_salon()
    if s["partidas"] == 0:
        return ["Aún no hay partidas registradas.", "",
                "Termina una misión y tus mejores resultados aparecerán aquí."]
    return [f"Partidas jugadas: {s['partidas']}", "",
            f"Mejor puntuación: {s['puntos']}  ({s['nivel_puntos']})",
            f"Más animales rescatados: {s['salvos']}",
            f"Mayor porcentaje de bosque conservado: {s['bosque']}%",
            "Menos rondas en una misión cumplida: " + (str(s["rondas"]) if s["rondas"] is not None else "aún ninguna")]

# Fichas del Cuaderno. Las de fauna son PROVISIONALES: verificar con fuentes antes de la entrega.
CUADERNO = [
    ("Enciclopedia de fauna", [
        ("Tapir", ["Es uno de los mamíferos terrestres más grandes de Sudamérica (hasta 300 kg) y vive desde selvas húmedas hasta bosques secos y sabanas.",
                   "La UICN lo clasifica como Vulnerable. Lo amenazan la pérdida de hábitat, la caza y la competencia con el ganado.",
                   "En el Gran Chaco boliviano, comunidades de Kaa-Iya acordaron vedas temporales de caza de tapires.",
                   "Fuentes: WCS, Mongabay, Cuéllar y Noss (2014)."]),
        ("Jaguar", ["Es el mayor felino de América. Es solitario, territorial y de hábitos nocturnos y crepusculares.",
                   "El Parque Nacional Kaa-Iya (unos 3,5 millones de hectáreas) alberga al menos 1.000 jaguares, según estimaciones con cámaras trampa.",
                   "Vive en densidades bajas y necesita áreas extensas. Desde los años 80 se perdió un tercio de su hábitat clave en el Gran Chaco.",
                   "Fuentes: GEF, Mongabay, eju.tv."]),
        ("Taitetú", ["Es el nombre que recibe en Bolivia el pecarí de collar (Pecari tajacu). Se adapta a bosques húmedos, bosques espinosos y monte semiárido.",
                   "Camina en fila por los senderos. Su rango incluye el Gran Chaco de Paraguay, Bolivia y el norte de Argentina.",
                   "No lo confundas con el taguá (Catagonus wagneri), otro pecarí exclusivo del Chaco.",
                   "Fuentes: FAO, UICN (2011), WCS."]),
        ("Loro", ["El loro hablador (Amazona aestiva) mide hasta 35 cm y tiene la corona amarillenta y la frente celeste. Vive en Brasil, Bolivia, Paraguay y Argentina.",
                   "Anida en huecos de árboles vivos y maduros, muchos hechos por otros animales. Por eso el fuego que mata árboles viejos le quita sus nidos.",
                   "Su principal amenaza es la deforestación del bosque donde anida. También se reporta tráfico de loros en Bolivia.",
                   "Fuentes: El Hornero (2024), Berkunsky (2010) y Boletín Biológica (2017); casi todos son estudios del Chaco argentino."])]),
    ("Guía de prevención", [
        ("Causas frecuentes", ["Los chaqueos son quemas agrícolas. En Santa Cruz se usan para habilitar tierras de cultivo y ganadería, y en Beni para renovar pastos.",
                   "Si se manejan mal se vuelven incendios forestales incontrolables. En 2019 la ABT informó que el 97 % de las quemas del país eran ilegales.",
                   "Fuentes: Defensa Civil (vía eju.tv) y ABT."]),
        ("Ante un foco", ["No se enciende fuego sin permiso, y menos con viento. La Ley 1171 (2019) sanciona las quemas sin autorización.",
                   "Ante un foco, avisa de inmediato a la autoridad ambiental (ABT), a Defensa Civil o a tu municipio. Confirma los números de contacto vigentes: aquí no se escriben porque no están verificados.",
                   "Fuentes: Ley 1171 (2019) y ABT."]),
        ("Cortafuegos", ["Un cortafuegos es una franja sin vegetación combustible que frena el avance del fuego.",
                         "En el juego se construye con clic izquierdo y necesita 4 s de recuperación.",
                         "[contenido provisional: verificar con fuentes]"])]),
    ("Manual de emergencias", [
        ("Mochila de agua", ["Clic derecho apaga una celda en llamas.",
                             "La mochila tiene su propio tanque de 6 cargas, aparte del de la manguera. Se recarga junto al río."]),
        ("Cortafuegos", ["Clic izquierdo crea una barrera que frena el avance del fuego.",
                         "Recuperación: 4 s."]),
        ("Manguera de presión (G)", ["Apunta a varios focos cercanos a la vez y gasta una carga de su tanque propio (8) por foco. Se recarga junto al río.",
                                     "Recuperación: 8 s."]),
        ("Torre de vigilancia (T)", ["Marca los focos que hay alrededor del bombero.",
                                     "Recuperación: 15 s."]),
        ("Protección térmica (H)", ["Durante 6 s el bombero cruza celdas en llamas sin recibir daño.",
                                    "Recuperación: 20 s."]),
        ("Rescate (E)", ["Recoge o suelta un animal cercano.",
                         "Llévalo al refugio (zona verde) para ponerlo a salvo."]),
        ("Rastreo animal (X)", ["Marca los animales que hay cerca de la veterinaria.",
                                "Recuperación: 10 s."]),
        ("Señal de auxilio (Q)", ["Marca los animales en peligro (a 8 celdas o menos del fuego).",
                                  "Recuperación: 12 s."]),
        ("Apoyo al bombero (F)", ["Si la veterinaria está a 2 celdas o menos, le da +2 de agua y +15 de vida.",
                                  "Recuperación: 15 s."]),
        ("Compañero IA", ["En solitario, la IA controla al otro personaje. Elegirás su dificultad antes de jugar.",
                          "Asistente: prioriza apoyarte. Equilibrado: usa la manguera (bombero).",
                          "Experto: además usa la señal de auxilio y prioriza lo que amenaza el refugio."])]),
    ("Atlas de incendios", [
        ("Propagación del fuego", ["El fuego avanza más rápido en la dirección del viento.",
                                   "El motor es un autómata celular estocástico: cada celda cambia de estado según sus vecinas."]),
        ("El Vigía", ["Pulsa V para calcular el riesgo de quema con simulaciones Monte Carlo.",
                      "Muchas simulaciones del mismo incendio dan la probabilidad de que cada celda se queme."]),
        ("Niveles de emergencia", ["Inicial: menos de 15% del bosque perdido. Avanzada: menos de 35%. Crítica: 35% o más.",
                                   "En emergencia crítica empieza una cuenta regresiva."]),
        ("Modalidades del motor", ["El motor existe en versión secuencial, OpenMP, MPI e híbrida (MPI + OpenMP).",
                                   "En cada ronda el juego usa la versión secuencial; el Vigía usa la híbrida."])]),
    ("Primeros auxilios", [
        ("Quemaduras leves", ["Aleja a la persona del fuego y enfría la zona con agua corriente. No uses hielo, mantequilla ni pasta dental.",
                              "Mayo Clinic: agua fresca, no fría, unos 10 minutos; advierte que el agua fría puede empeorar la lesión.",
                              "Guía del Ministerio de Sanidad de España: agua fría corriente de 20 a 30 minutos.",
                              "Las dos fuentes no coinciden: aquí se muestran ambas y no se elige una.",
                              "No revientes las ampollas y cubre con un apósito limpio."]),
        ("Quemaduras graves", ["Si la quemadura es grande, profunda o está en cara, manos o genitales, pide ayuda médica.",
                               "No retires la ropa pegada a la piel. Cubre con un paño limpio y húmedo.",
                               "Si la persona respira mal o está inconsciente, busca atención de emergencia de inmediato."]),
        ("Humo", ["Sal a un lugar con aire limpio. Si debes cruzar humo, cubre nariz y boca con un paño húmedo.",
                  "Tos persistente, dolor de pecho o falta de aire después de respirar humo son motivo de consulta médica."]),
        ("Evacuar", ["Sigue las indicaciones de las autoridades y no regreses a buscar objetos.",
                     "Avisa a tus vecinos y aléjate en dirección contraria al viento."]),
        ("Animal herido", ["Los animales sanos huyen solos del fuego: no hay que intervenirlos.",
                           "Solo se ayuda a animales heridos, quemados o inmovilizados.",
                           "Un animal silvestre asustado puede morder o arañar. No lo manipules sin protección ni sin orientación de un veterinario o de las autoridades ambientales."]),
        ("Reportar el foco", ["Informa dónde está el foco, qué se quema, hacia dónde va el viento y si hay personas o animales en peligro."]),
        ("Tras el incendio", ["No regreses hasta que las autoridades lo permitan: puede haber brasas ocultas y árboles inestables.",
                                  "Vigila la tos y la irritación de ojos. Revisa a los animales que vuelvan."]),
        ("Fuentes", ["Mayo Clinic, Ministerio de Sanidad de España (guía 2026), OMS, CDC, SAG de Chile, Bogotá, Gobierno de Aragón, eju.tv y Mongabay.",
                     "Ninguna fuente es boliviana: confirma con la Cruz Roja Boliviana o Defensa Civil.",
                     "Esta sección es informativa y no reemplaza la atención médica."])]),
]

# Claves estables de cada ficha (mismo orden que CUADERNO). Lo desbloqueado va a output/cuaderno.json.
CUAD_CLAVES = [
    ["fauna:tapir", "fauna:jaguar", "fauna:taitetu", "fauna:loro"],
    ["guia:causas", "guia:foco", "guia:cortafuegos"],
    ["manual:mochila", "manual:cortafuego", "manual:manguera", "manual:torre", "manual:termica",
     "manual:rescate", "manual:rastreo", "manual:senal", "manual:apoyo", "manual:ia"],
    ["atlas:propagacion", "atlas:vigia", "atlas:emergencia", "atlas:motor"],
    ["primeros:leves", "primeros:graves", "primeros:humo", "primeros:evacuar",
     "primeros:animal", "primeros:reportar", "primeros:despues", "primeros:fuentes"],
]
assert [len(c) for c in CUAD_CLAVES] == [len(s[1]) for s in CUADERNO]
CUAD_PISTA = {"fauna": "Identifica a esta especie con Conocimiento silvestre (K) o rescátala.",
              "manual": "Usa esta herramienta en una partida para desbloquearla.",
              "guia": "Sigue jugando: se desbloquea con tu progreso.",
              "atlas": "Sigue jugando: se desbloquea con tu progreso.",
              "primeros": "Sigue jugando: se desbloquea con tu progreso."}
HAB_T = {pygame.K_g: "t_mang", pygame.K_t: "t_torre", pygame.K_h: "t_prot",
         pygame.K_x: "t_rastreo", pygame.K_q: "t_senal"}
HAB_FICHA = {pygame.K_g: "manguera", pygame.K_t: "torre", pygame.K_h: "termica",
             pygame.K_x: "rastreo", pygame.K_q: "senal"}
CUADERNO_RUTA = "output/cuaderno.json"
NOTIF_MS = 6000

def cargar_cuaderno():
    import json
    validas = {c for cs in CUAD_CLAVES for c in cs}
    try:
        with open(CUADERNO_RUTA, encoding="utf-8") as f:
            return set(json.load(f).get("abiertas", [])) & validas
    except Exception:
        return set()

def guardar_cuaderno():
    import json
    try:
        os.makedirs(os.path.dirname(CUADERNO_RUTA) or ".", exist_ok=True)
        with open(CUADERNO_RUTA, "w", encoding="utf-8") as f:
            json.dump({"abiertas": sorted(CUAD["abiertas"])}, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

CUAD = {"abiertas": cargar_cuaderno(), "nuevas": set()}

def desbloquear(est, clave):
    """Desbloquea una ficha una sola vez: la guarda, la marca como nueva y encola la notificacion."""
    if clave in CUAD["abiertas"]:
        return
    pos = next(((s, i) for s, cs in enumerate(CUAD_CLAVES) for i, c in enumerate(cs) if c == clave), None)
    if pos is None:
        return
    CUAD["abiertas"].add(clave)
    CUAD["nuevas"].add(clave)
    guardar_cuaderno()
    sonar("ui_notif"); est.setdefault("notif", []).append(CUADERNO[pos[0]][1][pos[1]][0])

def dibujar_icono_cuaderno(pantalla, x, y, fnt):
    pygame.draw.rect(pantalla, (90, 60, 140), (x, y, 26, 30), border_radius=3); pygame.draw.line(pantalla, (150, 120, 200), (x + 10, y + 24), (x + 22, y + 24), 1); pygame.draw.line(pantalla, (150, 120, 200), (x + 10, y + 27), (x + 22, y + 27), 1)
    pygame.draw.rect(pantalla, (230, 170, 60), (x, y, 26, 30), 2, border_radius=3)
    pygame.draw.line(pantalla, (200, 180, 240), (x + 6, y + 3), (x + 6, y + 27), 2)
    t = fnt.render("N", True, (255, 255, 255))
    pantalla.blit(t, (x + 15 - t.get_width() // 2, y + 9))
    if CUAD["nuevas"]:
        import math
        _p = int(2 + 3 * abs(math.sin(pygame.time.get_ticks() / 250)))
        pygame.draw.rect(pantalla, (255, 220, 100), (x - _p, y - _p, 26 + 2 * _p, 30 + 2 * _p), 2, border_radius=5)
        pygame.draw.circle(pantalla, (255, 60, 60), (x + 26, y + 2), 8)
        c = fnt.render(str(len(CUAD["nuevas"])), True, (255, 255, 255))
        pantalla.blit(c, (x + 26 - c.get_width() // 2, y + 2 - c.get_height() // 2))

def dibujar_notif(pantalla, est, fnt, lado):
    """Franja discreta abajo a la derecha del mapa. No pausa la partida."""
    ahora = pygame.time.get_ticks()
    act = est.get("notif_act")
    if (act is None or ahora >= act[1]) and est.get("notif"):
        act = (est["notif"].pop(0), ahora + NOTIF_MS)
        est["notif_act"] = act
    if act is None or ahora >= act[1]:
        return
    txt = fnt.render("Cuaderno: nueva ficha - " + act[0], True, (255, 255, 255))
    w = txt.get_width() + 20
    x, y = lado[0] - w - 10, lado[1] - 40
    cuadro = pygame.Surface((w, 26), pygame.SRCALPHA)
    cuadro.fill((45, 25, 70, 225))
    pantalla.blit(cuadro, (x, y))
    pygame.draw.rect(pantalla, (255, 170, 60), (x, y, w, 26), 2)
    pantalla.blit(txt, (x + 10, y + 6))

def _animal_nativo(esp, estado="normal"):
    """Sprite del animal 24x18 sin escalar (lo usan las ilustraciones del cuaderno)."""
    clave = ("animal_nat", esp, estado)
    if clave not in _SPRITES:
        cara = estado if estado in _OJOS else "normal"
        m, pal = matriz_animal(esp, cara), _PAL_ANIMAL[esp]
        s = pygame.Surface((len(m[0]), len(m)), pygame.SRCALPHA)
        for y, fila in enumerate(m):
            for x, ch in enumerate(fila):
                if ch in pal:
                    s.set_at((x, y), pal[ch])
        _SPRITES[clave] = s
    return _SPRITES[clave]


# ---- Cuaderno de Guardianes: marco visual (madera, pestanas con iconos, color de acento por ficha) ----
_CU_SEC_COL = [(245, 176, 40), (80, 160, 255), (235, 70, 70), (255, 140, 40), (90, 210, 110)]
_CU_ICONOS = ["paw", "escudo", "cruz", "fuego", "mas"]
_CU_FAUNA_COL = {"fauna:tapir": (196, 140, 98), "fauna:jaguar": (245, 176, 40),
                 "fauna:taitetu": (176, 184, 170), "fauna:loro": (96, 214, 100)}
_CU_BLOQ = (120, 132, 122)
_CU_BTN, _CU_BTN_HI, _CU_BTN_LO, _CU_NEG = (45, 70, 55), (77, 110, 85), (24, 40, 30), (8, 12, 10)
_CU_PANEL = (22, 36, 28)
_CU_PANEL_LO = (34, 56, 42)
_CU_MAD, _CU_MAD_C, _CU_MAD_O = (128, 82, 38), (172, 116, 56), (58, 34, 14)


def _cu_fuente(tam):
    F = _SPRITES.setdefault("cu_fuentes", {})
    if tam not in F:
        F[tam] = pygame.font.Font(None, tam)
    return F[tam]


def _cu_mez(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _cu_acento(clave, ab, sec):
    """Color de la ficha: el de su animal, el de su seccion, o gris si esta bloqueada."""
    if not ab:
        return _CU_BLOQ
    return _CU_FAUNA_COL.get(clave, _CU_SEC_COL[sec % len(_CU_SEC_COL)])


def _cu_texto_sobre(col):
    lum = 0.299 * col[0] + 0.587 * col[1] + 0.114 * col[2]
    return (40, 24, 8) if lum > 135 else (255, 255, 255)


def _cu_icono(nombre, col=(245, 176, 40), k=2):
    """Icono pixel art de 16x16 ampliado k veces (cacheado)."""
    clave = ("cu_ico", nombre, col, k)
    s = _SPRITES.get(clave)
    if s is None:
        import ilustraciones_cuaderno as _il
        t = pygame.Surface((16, 16), pygame.SRCALPHA)
        oscuro = _cu_mez(col, (0, 0, 0), 0.6)
        if nombre == "paw":
            for c, r in ((oscuro, 1), (col, 0)):
                pygame.draw.ellipse(t, c, (4 - r, 8 - r, 9 + 2 * r, 7 + 2 * r))
                for cx, cy in ((3, 6), (6, 3), (10, 3), (13, 6)):
                    pygame.draw.circle(t, c, (cx, cy), 2 + r)
        elif nombre == "escudo":
            pygame.draw.polygon(t, (30, 40, 60), [(1, 0), (15, 0), (15, 9), (8, 16), (1, 9)])
            pygame.draw.polygon(t, (190, 200, 215), [(2, 1), (14, 1), (14, 9), (8, 14), (2, 9)])
            pygame.draw.polygon(t, (90, 110, 150), [(4, 3), (12, 3), (12, 8), (8, 11), (4, 8)])
            pygame.draw.rect(t, (255, 215, 90), (7, 4, 2, 6)); pygame.draw.rect(t, (255, 215, 90), (5, 6, 6, 2))
        elif nombre == "cruz":
            pygame.draw.rect(t, (255, 255, 255), (0, 0, 16, 16), border_radius=3)
            pygame.draw.rect(t, (200, 30, 40), (1, 1, 14, 14), border_radius=2)
            pygame.draw.rect(t, (255, 255, 255), (6, 3, 4, 10)); pygame.draw.rect(t, (255, 255, 255), (3, 6, 10, 4))
        elif nombre == "fuego":
            _il.llama(t, 8, 15, 15)
        elif nombre == "mas":
            pygame.draw.rect(t, (20, 90, 40), (5, 0, 6, 16)); pygame.draw.rect(t, (20, 90, 40), (0, 5, 16, 6))
            pygame.draw.rect(t, (90, 210, 90), (6, 1, 4, 14)); pygame.draw.rect(t, (90, 210, 90), (1, 6, 14, 4))
            pygame.draw.rect(t, (160, 245, 150), (6, 1, 2, 12))
        elif nombre == "libro":
            pygame.draw.rect(t, (230, 225, 205), (0, 3, 7, 10)); pygame.draw.rect(t, (245, 240, 220), (8, 3, 7, 10))
            pygame.draw.rect(t, (90, 60, 30), (7, 3, 1, 10))
            for i in range(3):
                pygame.draw.line(t, (120, 110, 90), (1, 5 + i * 3), (5, 5 + i * 3))
                pygame.draw.line(t, (120, 110, 90), (9, 5 + i * 3), (13, 5 + i * 3))
        elif nombre == "volver":
            pts = [(0, 8), (8, 1), (8, 5), (15, 5), (15, 11), (8, 11), (8, 15)]
            pygame.draw.polygon(t, col, pts); pygame.draw.polygon(t, oscuro, pts, 1)
        elif nombre == "hoja":
            pts = [(2, 14), (3, 5), (9, 1), (14, 2), (13, 9), (8, 14)]
            pygame.draw.polygon(t, col, pts); pygame.draw.line(t, _cu_mez(col, (255, 255, 255), .5), (3, 13), (11, 4))
        s = pygame.transform.scale(t, (16 * k, 16 * k))
        _SPRITES[clave] = s
    return s


def _cu_madera(ancho, alto):
    """Tabla de madera con vetas (cacheada por tamano)."""
    clave = ("cu_mad", ancho, alto)
    s = _SPRITES.get(clave)
    if s is None:
        s = pygame.Surface((ancho, alto), pygame.SRCALPHA)
        _cu_escalon(s, pygame.Rect(0, 0, ancho, alto), _CU_MAD_O, 3)
        _cu_escalon(s, pygame.Rect(3, 3, ancho - 6, alto - 6), _CU_MAD, 3)
        s.fill(_CU_MAD_C, (6, 3, ancho - 12, 3))
        s.fill(_cu_mez(_CU_MAD, (0, 0, 0), .35), (6, alto - 7, ancho - 12, 4))
        rg = random.Random(ancho * 7 + alto)
        for _ in range(max(3, ancho // 18)):
            yy = rg.randint(9, max(10, alto - 5)); xx = rg.randint(6, max(7, ancho - 40))
            pygame.draw.line(s, _cu_mez(_CU_MAD, (0, 0, 0), .3), (xx, yy), (xx + rg.randint(10, 30), yy))
        _SPRITES[clave] = s
    return s


def _cu_remache(pantalla, x, y, col):
    pygame.draw.circle(pantalla, _cu_mez(col, (0, 0, 0), .6), (x, y), 6)
    pygame.draw.circle(pantalla, _cu_mez(col, (255, 255, 255), .5), (x, y), 5)
    pygame.draw.circle(pantalla, col, (x, y), 3)


def _cu_tecla(pantalla, x, cy, tipo, f):
    """Dibuja una tecla (ESC, izq/der o arriba/abajo) y devuelve su borde derecho."""
    if tipo == "esc":
        t = f.render("ESC", True, (255, 255, 255)); ancho = t.get_width() + 16
    else:
        ancho = 44
    r = pygame.Rect(x, cy - 14, ancho, 28)
    _cu_boton_px(pantalla, r, (70, 74, 90), (140, 146, 170), (44, 47, 60), (18, 18, 24))
    c0, c1 = r.center
    blanco = (255, 255, 255)
    if tipo == "esc":
        pantalla.blit(t, t.get_rect(center=r.center))
    elif tipo == "lr":
        pygame.draw.polygon(pantalla, blanco, [(c0 - 4, c1 - 6), (c0 - 4, c1 + 6), (c0 - 13, c1)])
        pygame.draw.polygon(pantalla, blanco, [(c0 + 4, c1 - 6), (c0 + 4, c1 + 6), (c0 + 13, c1)])
    else:
        pygame.draw.polygon(pantalla, blanco, [(c0, c1 - 10), (c0 - 6, c1 - 2), (c0 + 6, c1 - 2)])
        pygame.draw.polygon(pantalla, blanco, [(c0, c1 + 10), (c0 - 6, c1 + 2), (c0 + 6, c1 + 2)])
    return r.right


def _cu_escalon(s, r, col, e=3):
    """Rectangulo con las esquinas cortadas en escalon (pixel art)."""
    x, y, w, h = r
    s.fill(col, (x + e, y, w - 2 * e, h))
    s.fill(col, (x, y + e, w, h - 2 * e))


def _cu_boton_px(s, r, base, hi, lo, borde, e=3):
    """Boton pixel art: contorno, base, bisel claro arriba y oscuro abajo."""
    _cu_escalon(s, r.inflate(4, 4), borde, e + 1)
    _cu_escalon(s, r, base, e)
    s.fill(hi, (r.x + e, r.y, r.w - 2 * e, 3))
    s.fill(lo, (r.x + e, r.bottom - 4, r.w - 2 * e, 4))


def _cu_fondo_panel(ancho, alto):
    """Fondo negro del panel con textura de puntos en damero (cacheado)."""
    clave = ("cu_fpan", ancho, alto)
    s = _SPRITES.get(clave)
    if s is None:
        s = pygame.Surface((ancho, alto))
        s.fill(_CU_PANEL)
        claro = _cu_mez(_CU_PANEL, (255, 255, 255), .06)
        for y in range(0, alto, 4):
            for x in range((y // 4 % 2) * 4, ancho, 8):
                s.fill(claro, (x, y, 4, 4))
        s.fill(_cu_mez(_CU_PANEL, (0, 0, 0), .5), (0, 0, ancho, 4))
        s.fill(_CU_PANEL_LO, (0, alto - 4, ancho, 4))
        _SPRITES[clave] = s
    return s


def _cu_lineas_pest(nombre, i):
    if i == 0 and " " in nombre:
        a, b = nombre.split(" ", 1)
        return [a, b]
    return [nombre]


def _cu_acento_uni(clave, abierta, sec):
    """Color de acento unificado: dorado de UI. Solo la fauna conserva el color de su animal."""
    a = _cu_acento(clave, abierta, sec)
    if not abierta or str(clave).startswith("fauna:"):
        return a
    return UI["oro"]


def cuaderno(pantalla, fuente, desde_menu=False):
    """Cuaderno de Guardianes. Modal: izq/der cambia seccion, arriba/abajo la ficha.
    Esc, N o Retroceso cierran. En partida el llamador pone la pausa.
    Cada ficha tiene su color: el de su animal (fauna) o el de su seccion."""
    import ilustraciones_cuaderno as _il
    _il.ANIMAL_FN = _animal_nativo
    w, h = pantalla.get_size()
    fondo = fondo_marca(w, h).copy() if desde_menu else pantalla.copy()
    _vel = pygame.Surface((w, h)); _vel.fill((4, 8, 6)); _vel.set_alpha(170); fondo.blit(_vel, (0, 0))
    f_ban = pygame.font.Font(None, 46)
    f_tit = pygame.font.Font(None, 44)
    f_s = pygame.font.Font(None, 26)
    f_t = pygame.font.Font(None, 26)
    f_p = pygame.font.Font(None, 22)
    sec, ent = 0, 0
    m, ICO = 12, 32
    pest_rects, fila_rects = [], []
    # banner
    _tb = f_ban.render("CUADERNO DE GUARDIANES", True, (255, 241, 201))
    ban = pygame.Rect(0, 8, min(w - 2 * m, _tb.get_width() + 150), 46); ban.centerx = w // 2
    # pestanas: se elige el mayor tamano de letra que quepa
    f_pest, _anch = f_p, []
    for _tam in (26, 24, 22, 20, 18, 16):
        f_pest = pygame.font.Font(None, _tam)
        _anch = [max(f_pest.size(l)[0] for l in _cu_lineas_pest(nm, i)) + ICO + 28 for i, (nm, _) in enumerate(CUADERNO)]
        if sum(_anch) + 8 * (len(_anch) - 1) <= w - 2 * m:
            break
    tab_h = max(40, 2 * f_pest.get_height() + 8)
    tab_y = ban.bottom + 10
    x0 = max(m, (w - (sum(_anch) + 8 * (len(_anch) - 1))) // 2)
    panel = pygame.Rect(m, tab_y + tab_h, w - 2 * m, max(120, h - (tab_y + tab_h) - 76))
    pad = 14
    lista = pygame.Rect(panel.x + pad + 4, panel.y + pad + 4, min(300, max(170, w // 4)), panel.h - 2 * pad - 8)
    det = pygame.Rect(lista.right + 18, lista.y, panel.right - pad - 4 - (lista.right + 18), lista.h)
    cerrar_r = pygame.Rect(m + 6, h - 62, 130, 44)
    barra = pygame.Rect(0, h - 62, max(300, min(470, w - 2 * (cerrar_r.right + 16))), 44); barra.centerx = w // 2
    reloj = pygame.time.Clock()
    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.event.post(pygame.event.Event(pygame.QUIT))
                return "salir"
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE, pygame.K_n, pygame.K_BACKSPACE):
                    sonar("ui_volver")
                    return None
                elif e.key == pygame.K_RIGHT:
                    sec = (sec + 1) % len(CUADERNO); ent = 0; sonar("ui_mover")
                elif e.key == pygame.K_LEFT:
                    sec = (sec - 1) % len(CUADERNO); ent = 0; sonar("ui_mover")
                elif e.key == pygame.K_DOWN:
                    ent = (ent + 1) % len(CUADERNO[sec][1]); sonar("ui_mover")
                elif e.key == pygame.K_UP:
                    ent = (ent - 1) % len(CUADERNO[sec][1]); sonar("ui_mover")
            elif e.type == pygame.MOUSEWHEEL:
                ent = (ent - e.y) % len(CUADERNO[sec][1]); sonar("ui_mover")
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                if cerrar_r.collidepoint(e.pos):
                    sonar("ui_volver")
                    return None
                for _i, _r in enumerate(pest_rects):
                    if _r.collidepoint(e.pos) and _i != sec:
                        sec = _i; ent = 0; sonar("ui_mover")
                for _i, _r in enumerate(fila_rects):
                    if _r.collidepoint(e.pos) and _i < len(CUADERNO[sec][1]):
                        ent = _i; sonar("ui_mover")
        fichas = CUADERNO[sec][1]
        _cl = CUAD_CLAVES[sec][ent]
        _ab = _cl in CUAD["abiertas"]
        if _ab:
            CUAD["nuevas"].discard(_cl)
        acc = _cu_acento_uni(_cl, _ab, sec)
        acc_o = _cu_mez(acc, (0, 0, 0), .55)
        acc_c = _cu_mez(acc, (255, 255, 255), .45)
        pantalla.blit(fondo, (0, 0))
        # banner de madera
        pantalla.blit(_cu_madera(ban.w, ban.h), ban)
        for _cx in (ban.x + 30, ban.right - 30):
            pantalla.blit(_cu_icono("paw", (255, 217, 160), 2), (_cx - 16, ban.centery - 16))
        _tp = _tb.get_rect(center=ban.center)
        pantalla.blit(f_ban.render("CUADERNO DE GUARDIANES", True, (58, 28, 6)), _tp.move(2, 2))
        pantalla.blit(_tb, _tp)
        # marco del panel (color de la ficha)
        _cu_escalon(pantalla, panel.inflate(6, 6), acc_o, 4)
        _cu_escalon(pantalla, panel, acc, 4)
        _cu_escalon(pantalla, panel.inflate(-6, -6), _CU_NEG, 3)
        _ip = panel.inflate(-12, -12)
        pantalla.blit(_cu_fondo_panel(_ip.w, _ip.h), _ip)
        # pestanas
        pest_rects.clear()
        x = x0
        for i, (nom, _) in enumerate(CUADERNO):
            act = i == sec
            col_s = _CU_SEC_COL[i % len(_CU_SEC_COL)]
            r = pygame.Rect(x, tab_y, _anch[i], tab_h + 2)
            pest_rects.append(r)
            if act:
                _cu_boton_px(pantalla, r, acc, acc_c, _cu_mez(acc, (0, 0, 0), .35), acc_o)
                col_tx = _cu_texto_sobre(acc)
            else:
                _cu_boton_px(pantalla, r, _CU_BTN, _CU_BTN_HI, _CU_BTN_LO, _CU_NEG)
                col_tx = (225, 238, 225)
            _ic = _cu_icono(_CU_ICONOS[i % len(_CU_ICONOS)], _cu_mez(acc, (255, 255, 255), .6) if (act and i == 0) else UI["oro_hi"], 2)
            _cy = r.y + (r.h - 2) // 2
            pantalla.blit(_ic, (r.x + 10, _cy - 16))
            _ls = _cu_lineas_pest(nom, i)
            _th = len(_ls) * f_pest.get_height()
            for k, l in enumerate(_ls):
                pantalla.blit(f_pest.render(l, True, col_tx), (r.x + 10 + ICO + 8, _cy - _th // 2 + k * f_pest.get_height()))
            x += _anch[i] + 8
        # lista de fichas
        rowh = min(50, lista.h // max(1, len(fichas)))
        fila_rects.clear()
        for i, (nom, _) in enumerate(fichas):
            r = pygame.Rect(lista.x, lista.y + i * rowh, lista.w, rowh - 6)
            fila_rects.append(r)
            _ci = CUAD_CLAVES[sec][i]
            _abi = _ci in CUAD["abiertas"]
            _ai = _cu_acento_uni(_ci, _abi, sec)
            sel = i == ent
            if sel:
                _cu_boton_px(pantalla, r, _ai, _cu_mez(_ai, (255, 255, 255), .45),
                             _cu_mez(_ai, (0, 0, 0), .3), _cu_mez(_ai, (0, 0, 0), .55))
                _ct = _cu_texto_sobre(_ai)
                pygame.draw.polygon(pantalla, _ct, [(r.right - 18, r.centery - 7), (r.right - 18, r.centery + 7), (r.right - 8, r.centery)])
            else:
                _cu_boton_px(pantalla, r, _CU_BTN, _CU_BTN_HI, _CU_BTN_LO, _CU_NEG)
                pygame.draw.circle(pantalla, _ai, (r.x + 14, r.centery), 6)
                pygame.draw.circle(pantalla, _cu_mez(_ai, (0, 0, 0), .5), (r.x + 14, r.centery), 6, 2)
                _ct = (225, 238, 225) if _abi else (150, 165, 150)
            _txt_f = nom if _abi else "??? bloqueada"
            for _tz in (26, 24, 22, 20, 18, 16):
                _fx = _cu_fuente(_tz)
                if _fx.size(_txt_f)[0] <= r.w - 28 - 26:
                    break
            _tn = _fx.render(_txt_f, True, _ct)
            if sel:
                pygame.draw.circle(pantalla, _cu_mez(_ai, (0, 0, 0), .5), (r.x + 14, r.centery), 6)
                pygame.draw.circle(pantalla, _ct, (r.x + 14, r.centery), 3)
            pantalla.blit(_tn, (r.x + 28, r.centery - _tn.get_height() // 2), area=pygame.Rect(0, 0, r.w - 28 - 26, _tn.get_height()))
            if _ci in CUAD["nuevas"]:
                pygame.draw.circle(pantalla, (255, 60, 60), (r.right - 30, r.centery), 5)
        # hojitas si sobra espacio bajo la lista
        if lista.y + len(fichas) * rowh + 56 < lista.bottom:
            for _hx, _hy, _hk in ((6, 52, 3), (34, 40, 3), (66, 46, 2)):
                pantalla.blit(_cu_icono("hoja", (50, 150, 70), _hk), (lista.x + _hx, lista.bottom - _hy))
        # detalle: titulo con huella y linea de color
        yy = det.y + 2
        pantalla.blit(_cu_icono("paw", acc, 2), (det.x + 4, yy + 2))
        _tt = f_tit.render(fichas[ent][0] if _ab else "Ficha bloqueada", True, (245, 238, 220))
        pantalla.blit(f_tit.render(fichas[ent][0] if _ab else "Ficha bloqueada", True, (30, 24, 10)), (det.x + 50, yy + 6))
        pantalla.blit(_tt, (det.x + 48, yy + 4))
        yy += max(38, _tt.get_height()) + 12
        pygame.draw.line(pantalla, acc, (det.x + 4, yy), (det.right - 4, yy), 3)
        yy += 14
        _lineas = list(fichas[ent][1]) if _ab else [CUAD_PISTA.get(_cl.split(":")[0], "")]
        _fuentes = _lineas.pop() if (_ab and len(_lineas) > 1 and _lineas[-1].startswith("Fuentes:")) else None
        pie_y = det.bottom
        if _fuentes:
            _fl = _ajustar(_fuentes, f_p, det.w - 70)[:3]
            pie_y = det.bottom - len(_fl) * (f_p.get_height() + 2) - 30
            pygame.draw.line(pantalla, acc, (det.x + 4, pie_y + 10), (det.centerx - 20, pie_y + 10), 2)
            pygame.draw.line(pantalla, acc, (det.centerx + 20, pie_y + 10), (det.right - 4, pie_y + 10), 2)
            pantalla.blit(_cu_icono("paw", acc, 1), (det.centerx - 8, pie_y + 2))
            pantalla.blit(_cu_icono("libro", acc, 2), (det.x + 6, pie_y + 22))
            for k, l in enumerate(_fl):
                pantalla.blit(f_p.render(l, True, (225, 230, 215)), (det.x + 46, pie_y + 24 + k * (f_p.get_height() + 2)))
        # ilustracion (marco del color de la ficha)
        _esc = min(4, int(det.w * 0.36) // 64, max(0, pie_y - yy - 28) // 48)
        _img = _il.ilustracion(_cl, not _ab, _esc) if _esc >= 2 else None
        _fr, _ibot = None, 0
        if _img is not None:
            _fr = _img.get_rect(topright=(det.right - 16, yy + 8))
            pygame.draw.rect(pantalla, acc_o, _fr.inflate(20, 20), border_radius=4)
            pygame.draw.rect(pantalla, acc, _fr.inflate(14, 14), border_radius=3)
            pantalla.blit(_img, _fr)
            pygame.draw.rect(pantalla, acc_o, _fr.inflate(2, 2), 1)
            _ibot = _fr.bottom + 16
        # texto de la ficha (a un lado de la imagen y luego a todo el ancho)
        pantalla.set_clip(pygame.Rect(det.x, yy - 4, det.w, max(0, pie_y - yy - 2)))
        for linea in _lineas:
            _anc = det.w - 20 - ((_fr.w + 40) if (_fr is not None and yy < _ibot) else 0)
            for parte in _ajustar(linea, f_t, _anc):
                pantalla.blit(f_t.render(parte, True, (232, 236, 228)), (det.x + 8, yy)); yy += 28
            yy += 8
        pantalla.set_clip(None)
        # barra inferior: volver y teclas
        if cerrar_r.collidepoint(pygame.mouse.get_pos()):
            _cu_escalon(pantalla, cerrar_r.inflate(8, 8), acc, 4)
        pantalla.blit(_cu_madera(cerrar_r.w, cerrar_r.h), cerrar_r)
        pantalla.blit(_cu_icono("volver", (245, 176, 40), 2), (cerrar_r.x + 12, cerrar_r.centery - 16))
        _tv = f_s.render("Volver", True, (255, 245, 215))
        pantalla.blit(f_s.render("Volver", True, (60, 30, 6)), (cerrar_r.x + 54, cerrar_r.centery - _tv.get_height() // 2 + 2))
        pantalla.blit(_tv, (cerrar_r.x + 52, cerrar_r.centery - _tv.get_height() // 2))
        pantalla.blit(_cu_madera(barra.w, barra.h), barra)
        x = barra.x + 16
        for tipo, lab in (("lr", "Sección"), ("ud", "Ficha"), ("esc", "Cerrar")):
            xr = _cu_tecla(pantalla, x, barra.centery, tipo, f_p)
            _tl = f_p.render(lab, True, (255, 240, 205))
            pantalla.blit(_tl, (xr + 8, barra.centery - _tl.get_height() // 2))
            x = xr + 8 + _tl.get_width() + 22
        pygame.display.flip()
        reloj.tick(30)

def pantalla_maqueta(pantalla, titulo, lineas, etiqueta_txt="MAQUETA - EN CONSTRUCCIÓN"):
    """Pantalla de texto generica para menus en construccion.
    Devuelve None al volver, o 'salir' si se cierra la ventana."""
    w, h = pantalla.get_size()
    f_tit = pygame.font.Font(None, 46)
    f_t = pygame.font.Font(None, 28)
    f_p = pygame.font.Font(None, 22)
    fondo = fondo_marca(w, h)
    reloj = pygame.time.Clock()
    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return "salir"
            if e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                return None
        pantalla.blit(fondo, (0, 0))
        t = f_tit.render(titulo, True, (255, 170, 60))
        pantalla.blit(t, t.get_rect(center=(w // 2, 70)))
        etiqueta = f_p.render(etiqueta_txt, True, (255, 220, 100))
        pantalla.blit(etiqueta, etiqueta.get_rect(center=(w // 2, 108)))
        caja = pygame.Rect(40, 135, w - 80, h - 135 - 70)
        pygame.draw.rect(pantalla, (32, 44, 36), caja, border_radius=8)
        pygame.draw.rect(pantalla, (255, 170, 60), caja, 2, border_radius=8)
        yy = caja.y + 18
        for linea in lineas:
            if linea == "":
                yy += 14
                continue
            for parte in _ajustar(linea, f_t, caja.w - 40):
                pantalla.blit(f_t.render(parte, True, (235, 235, 235)), (caja.x + 20, yy))
                yy += 30
        v = f_p.render("Pulsa cualquier tecla para volver", True, (190, 190, 190))
        pantalla.blit(v, v.get_rect(center=(w // 2, h - 30)))
        pygame.display.flip()
        reloj.tick(30)

SALON_PAGINAS = [("Partida normal", "campana"), ("Modo récord", "record"), ("Desafío", "desafio")]

def salon_alternar(S):
    # Abre o cierra el detalle de la carrera seleccionada.
    if S["sel"] in S["abiertas"]:
        S["abiertas"].discard(S["sel"])
    else:
        S["abiertas"].add(S["sel"])

def salon_mover(S, modo, d):
    S["seguir"] = True
    if modo == "record":
        S["sel"] = max(0, min(max(0, S.get("n", 0) - 1), S["sel"] + d))
    else:
        S["scroll"] += d

def tienda(pantalla, fuente):
    # Tienda de skins: devuelve None al volver, o 'salir' si se cierra la ventana.
    pers = ("bombero", "vet")
    nombres = {"bombero": "Bombero", "vet": "Veterinaria"}
    col, sel, msg, msg_ok = 0, [0, 0], "", True
    d = cargar_eco()
    reloj = pygame.time.Clock()
    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return "salir"
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    sonar("ui_volver")
                    return None
                elif e.key in (pygame.K_LEFT, pygame.K_RIGHT):
                    col = 1 - col; sonar("ui_mover")
                elif e.key == pygame.K_UP:
                    sel[col] = (sel[col] - 1) % len(SKINS[pers[col]]); sonar("ui_mover")
                elif e.key == pygame.K_DOWN:
                    sel[col] = (sel[col] + 1) % len(SKINS[pers[col]]); sonar("ui_mover")
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    p, i = pers[col], sel[col]
                    if skin_comprada(p, i, d):
                        msg_ok, msg = equipar_skin(p, i)
                    else:
                        msg_ok, msg = comprar_skin(p, i)
                    sonar("ui_tienda" if msg_ok else "ui_volver")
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
        pygame.display.flip()
        reloj.tick(30)

CENTRO_PARAMS = [
    ("Ángulo del viento", [0, 45, 90, 135, 180, 225, 270, 315], 0, lambda v: f"{v} grados"),
    ("Fuerza del viento", [0.0, 0.3, 0.6, 0.9, 1.2], 2, lambda v: f"{v:.1f}"),
    ("Humedad ambiental", [0.0, 0.2, 0.4, 0.6, 0.8, 1.0], 0,
     lambda v: f"{v:.1f}" + (" (neutra)" if v == 0 else "")),
    ("Simulaciones", [8, 16, 32, 64], 1, lambda v: str(v)),
    ("Tamaño del mapa", [96, 112, 128], 0, lambda v: f"{v} x {v}"),
    ("Fila de la barrera", [25, 50, 75], 1, lambda v: f"{v} % del alto"),
]
CENTRO_PASOS, CENTRO_SEMILLA = 50, 42

def centro_asegurar_vigia():
    """Recompila bin/vigia_hibrido en el contenedor si falta o es mas viejo que el motor."""
    b = "bin/vigia_hibrido"
    fuentes = ["src/common/fire_common.h", "src/common/fire_core.h", "src/parallel/vigia_hibrido.cpp"]
    if os.path.exists(b) and os.path.getmtime(b) >= max(os.path.getmtime(s) for s in fuentes):
        return
    r = subprocess.run(["docker", "exec", "-u", "mpiuser", "master", "bash", "-c",
        "cd /home/mpiuser/proyecto && mpicxx -std=c++17 -O2 -fopenmp -I src/common "
        "-o bin/vigia_hibrido src/parallel/vigia_hibrido.cpp < /dev/null"],
        capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        raise RuntimeError("no compila vigia_hibrido")

def centro_vigia(par, salida, acciones, procs=None, hilos=None):
    """Una corrida del Vigia (MPI+OpenMP). Devuelve porcentajes, conteos, checksum y los pixeles del mapa de riesgo."""
    n = par["n"]
    procs = procs or VIGIA_PROCS
    hilos = hilos or VIGIA_HILOS
    cmd = (f"cd /home/mpiuser/proyecto && mpirun -np {procs} --hostfile infrastructure/hostfile "
           f"--map-by node ./bin/vigia_hibrido --mapa data/maps/map_{n}.bin --sims {par['sims']} "
           f"--viento-ang {par['ang']} --viento-fuerza {par['fuerza']} --humedad {par['hum']} "
           f"--pasos {CENTRO_PASOS} --semilla {CENTRO_SEMILLA} --hilos {hilos} --salida {salida}")
    if acciones:
        cmd += f" --acciones {acciones}"
    cmd += " < /dev/null"
    r = subprocess.run(["docker", "exec", "-u", "mpiuser", "master", "bash", "-c", cmd],
                       capture_output=True, text=True, timeout=150)
    if r.returncode != 0:
        utiles = [l.strip() for l in (r.stderr + "\n" + r.stdout).splitlines()
                  if l.strip() and not set(l.strip()) <= {"-"}]
        raise RuntimeError("vigia fallo: " + (utiles[0] if utiles else "?"))
    m_alto = re.search(r"riesgo > 50%\s*:\s*(\d+) \(([\d.]+)%\)", r.stdout)
    m_afec = re.search(r"afectadas\s*:\s*(\d+) \(([\d.]+)%\)", r.stdout)
    m_med = re.search(r"quema\s*:\s*([\d.]+)", r.stdout)
    m_t = re.search(r" t=([0-9.]+)", r.stdout)
    m_cs = re.search(r"checksum=([0-9a-f]+)", r.stdout)
    if not (m_alto and m_afec and m_med and m_t):
        raise RuntimeError("no pude leer la salida del Vigia")
    datos = open(salida, "rb").read()
    if not datos.startswith(b"P5") or len(datos) < n * n:
        raise RuntimeError("PGM del Vigia inesperado")
    return {"alto": float(m_alto.group(2)), "alto_n": int(m_alto.group(1)),
            "afect": float(m_afec.group(2)), "afect_n": int(m_afec.group(1)),
            "media": float(m_med.group(1)), "t": float(m_t.group(1)),
            "cs": m_cs.group(1) if m_cs else "?", "pix": datos[-(n * n):]}


def centro_comparar(par):
    """Mismo calculo (sin barrera) con 1 proceso x 1 hilo y con la configuracion del juego."""
    centro_asegurar_vigia()
    centro_asegurar_mapa(par["n"])
    os.makedirs("output/vigia", exist_ok=True)
    sec = centro_vigia(par, "output/vigia/centro_cmp_1x1.pgm", None, 1, 1)
    prl = centro_vigia(par, "output/vigia/centro_cmp_par.pgm", None, VIGIA_PROCS, VIGIA_HILOS)
    sp = sec["t"] / prl["t"] if prl["t"] > 0 else 0.0
    return dict(sec=sec, prl=prl, speedup=sp, efic=sp / (VIGIA_PROCS * VIGIA_HILOS),
                igual=(sec["cs"] == prl["cs"] and sec["pix"] == prl["pix"]), par=par)


def centro_asegurar_mapa(n):
    """Genera data/maps/map_<n>.bin dentro del contenedor si falta (misma receta que los scripts: semilla 42)."""
    mapa = f"data/maps/map_{n}.bin"
    orden = (f"cd /home/mpiuser/proyecto && mkdir -p data/maps && "
             f"{{ [ -f {mapa} ] || python3 data/gen_map.py --n {n} --seed 42 --out {mapa}; }}")
    r = subprocess.run(["docker", "exec", "-u", "mpiuser", "master", "bash", "-c", orden],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError("no pude generar el mapa de " + str(n))


def centro_calcular(par):
    """Vigia sin y con cortafuegos (misma semilla). Devuelve (sin, con, fila_barrera)."""
    centro_asegurar_vigia()
    n = par["n"]
    centro_asegurar_mapa(n)
    os.makedirs("output/vigia", exist_ok=True)
    fila = n * par["fila"] // 100
    with open("output/vigia/centro_barrera.txt", "w") as f:
        for k in range(n):
            f.write(f"0 CORTAFUEGO {k} {fila}\n")
    sin = centro_vigia(par, "output/vigia/centro_sin.pgm", None)
    con = centro_vigia(par, "output/vigia/centro_con.pgm", "output/vigia/centro_barrera.txt")
    return sin, con, fila

def centro_superficie(pix, n, esc):
    sup = pygame.Surface((n, n))
    sup.fill((25, 40, 30))
    for i in range(n * n):
        v = pix[i]
        if v:
            sup.set_at((i % n, i // n), color_riesgo(v))
    return pygame.transform.scale(sup, (n * esc, n * esc))

def _grafica_barras(pantalla, rect, titulo, series, tope, fnt, fnt_p):
    """Barras agrupadas. series = [(color o funcion(i)->color, [valores])]; el eje X numera las partidas."""
    pygame.draw.rect(pantalla, (32, 44, 36), rect, border_radius=8)
    pygame.draw.rect(pantalla, (255, 170, 60), rect, 2, border_radius=8)
    pantalla.blit(fnt.render(titulo, True, (255, 220, 100)), (rect.x + 12, rect.y + 8))
    gx, gy = rect.x + 44, rect.y + 40
    gw, gh = rect.w - 44 - 14, rect.h - 40 - 28
    for frac in (0, 0.5, 1.0):
        y = gy + gh - int(gh * frac)
        pygame.draw.line(pantalla, (70, 86, 74), (gx, y), (gx + gw, y), 1)
        lb = fnt_p.render(str(int(round(tope * frac))), True, (190, 190, 190))
        pantalla.blit(lb, (gx - lb.get_width() - 6, y - lb.get_height() // 2))
    n = len(series[0][1])
    if n == 0:
        return
    slot = gw / n
    k = len(series)
    bw = max(2, int((slot - 6) / k))
    for i in range(n):
        xb = gx + int(i * slot + (slot - bw * k) / 2)
        for j, (col, vals) in enumerate(series):
            alto = int(gh * min(1.0, vals[i] / tope)) if tope else 0
            c = col(i) if callable(col) else col
            pygame.draw.rect(pantalla, c, (xb + j * bw, gy + gh - alto, bw - 1, alto))
        num = fnt_p.render(str(i + 1), True, (190, 190, 190))
        pantalla.blit(num, (gx + int(i * slot + slot / 2) - num.get_width() // 2, gy + gh + 6))


def _ui_barra_k(pantalla, w, h, items):
    """Barra de madera inferior con teclas de texto: [("Flechas", "Cambiar"), ("Esc", "Volver")]."""
    f = _fpx_menu(16)
    tot = sum(f.size(k)[0] + 22 + f.size(l)[0] + 26 for k, l in items)
    barra = pygame.Rect(0, h - 58, max(300, tot + 36), 44)
    barra.centerx = w // 2
    pantalla.blit(_cu_madera(barra.w, barra.h), barra)
    x = barra.x + 16
    for k, l in items:
        x = _ui_keycap(pantalla, x, barra.centery, k, f)
        t = f.render(l, False, (255, 240, 205))
        pantalla.blit(t, (x + 4, barra.centery - t.get_height() // 2))
        x += 4 + t.get_width() + 22


def centro_analisis(pantalla, fuente):
    # Centro de Analisis y Prediccion: devuelve None al volver, o 'salir' si se cierra la ventana.
    # Paginas: 0 parametros y calculo del Vigia, 1 ultimas partidas, 2 paralelismo y tecnologias.
    w, h = pantalla.get_size()
    f_tit = pygame.font.Font(None, 46)
    f_n = pygame.font.Font(None, 26)
    f_p = pygame.font.Font(None, 24)
    fondo = fondo_marca(w, h)
    idx = [p[2] for p in CENTRO_PARAMS]
    sel, msg, res, pag, cmp_res = 0, "", None, 0, None
    reloj = pygame.time.Clock()
    ancho = min(560, w - 60)
    x0 = (w - ancho) // 2
    VAL_W = 170
    filas = [pygame.Rect(x0, 104 + k * 44, ancho, 38) for k in range(len(CENTRO_PARAMS))]
    btn_izq = [pygame.Rect(r.right - 40 - 8 - VAL_W - 8 - 28, r.y + 5, 28, 28) for r in filas]
    btn_der = [pygame.Rect(r.right - 40, r.y + 5, 28, 28) for r in filas]
    yb = 104 + len(CENTRO_PARAMS) * 44 + 56
    bw, gp = 190, 10
    xb = max(8, (w - (3 * bw + 2 * gp)) // 2)
    btn_calc = pygame.Rect(xb, yb, bw, 36)
    btn_hist = pygame.Rect(xb + bw + gp, yb, bw, 36)
    btn_paral = pygame.Rect(xb + 2 * (bw + gp), yb, bw, 36)
    btn_volver = pygame.Rect(w // 2 - 100, h - 104, 200, 36)
    ancho2 = min(w - 60, 900)
    xl = (w - ancho2) // 2
    y_cmp = 76 + 30 + 4 * 22 + 14
    btn_cmp = pygame.Rect(xl + ancho2 - 200, y_cmp - 4, 200, 32)
    BLANCO, GRIS = (255, 255, 255), (230, 230, 230)

    def col_dif(v):
        return (120, 230, 120) if v < 0 else (255, 200, 100) if v > 0 else GRIS

    def parametros():
        v = [CENTRO_PARAMS[k][1][idx[k]] for k in range(len(CENTRO_PARAMS))]
        return {"ang": v[0], "fuerza": v[1], "hum": v[2], "sims": v[3], "n": v[4], "fila": v[5]}

    def boton(r, txt, activo=False):
        c = ((UI["brasa"], UI["brasa_hi"], UI["brasa_lo"], (58, 24, 8)) if activo
             else (UI["bosque"], UI["bosque_hi"], UI["bosque_lo"], UI["negro"]))
        _cu_boton_px(pantalla, r, *c)
        s = f_n.render(txt, True, BLANCO)
        pantalla.blit(s, s.get_rect(center=r.center))

    def flecha(r, sentido):
        _ui_flecha(pantalla, r, sentido, r.collidepoint(pygame.mouse.get_pos()))

    def dibujar_tabla(x, y, ancho_t, cabecera, filas_t, fracs):
        RH = 24
        xs = [x]
        for fr in fracs:
            xs.append(xs[-1] + int(ancho_t * fr))
        pygame.draw.rect(pantalla, (64, 54, 38), (x, y, ancho_t, RH))
        for c, txt in enumerate(cabecera):
            s = f_p.render(txt, True, (255, 220, 100))
            if c == 0:
                pantalla.blit(s, (xs[0] + 8, y + 4))
            else:
                pantalla.blit(s, s.get_rect(center=((xs[c] + xs[c + 1]) // 2, y + RH // 2)))
        for r_i, celdas in enumerate(filas_t):
            yy = y + RH * (r_i + 1)
            pygame.draw.rect(pantalla, (36, 48, 40) if r_i % 2 == 0 else (30, 40, 34), (x, yy, ancho_t, RH))
            for c, (txt, col) in enumerate(celdas):
                s = f_p.render(txt, True, col)
                if c == 0:
                    pantalla.blit(s, (xs[0] + 8, yy + 4))
                else:
                    pantalla.blit(s, s.get_rect(center=((xs[c] + xs[c + 1]) // 2, yy + RH // 2)))
        pygame.draw.rect(pantalla, (255, 170, 60), (x, y, ancho_t, RH * (len(filas_t) + 1)), 1)

    def calcular():
        nonlocal res, msg
        sonar("ui_aceptar")
        par = parametros()
        pantalla.blit(fondo, (0, 0))
        c = f_tit.render("El Vigía está calculando...", True, (255, 220, 100))
        pantalla.blit(c, c.get_rect(center=(w // 2, h // 2)))
        pygame.display.flip()
        try:
            sin, con, fila = centro_calcular(par)
            n = par["n"]
            esc = max(1, min((w - 90) // 2 // n, (h - 360) // n))
            res = {"sin": sin, "con": con, "fila": fila, "n": n, "esc": esc, "par": par,
                   "s_sin": centro_superficie(sin["pix"], n, esc),
                   "s_con": centro_superficie(con["pix"], n, esc)}
            msg = ""
        except Exception as ex:
            msg = "Error: " + str(ex)

    def comparar():
        nonlocal cmp_res, msg
        sonar("ui_aceptar")
        par = parametros()
        pantalla.blit(fondo, (0, 0))
        c = f_tit.render(f"Midiendo 1 x 1 y {VIGIA_PROCS} x {VIGIA_HILOS}...", True, (255, 220, 100))
        pantalla.blit(c, c.get_rect(center=(w // 2, h // 2)))
        pygame.display.flip()
        try:
            cmp_res = centro_comparar(par)
            msg = ""
        except Exception as ex:
            cmp_res = None
            msg = "Error: " + str(ex)

    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return "salir"
            if res is not None:
                if ((e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE))
                        or (e.type == pygame.MOUSEBUTTONDOWN and e.button == 1)):
                    res = None
                    sonar("ui_volver")
                continue
            if pag in (1, 2):
                if e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_ESCAPE:
                        pag = 0; sonar("ui_volver")
                    elif e.key == pygame.K_TAB:
                        pag = 2 if pag == 1 else 0; sonar("ui_mover")
                    elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and pag == 2:
                        comparar()
                elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                    if btn_volver.collidepoint(e.pos):
                        pag = 0; sonar("ui_volver")
                    elif pag == 2 and btn_cmp.collidepoint(e.pos):
                        comparar()
                continue
            if e.type == pygame.MOUSEMOTION:
                for k, r in enumerate(filas):
                    if r.collidepoint(e.pos):
                        sel = k
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                for k, r in enumerate(filas):
                    if btn_izq[k].collidepoint(e.pos) or btn_der[k].collidepoint(e.pos):
                        sel = k
                        d = 1 if btn_der[k].collidepoint(e.pos) else -1
                        idx[k] = (idx[k] + d) % len(CENTRO_PARAMS[k][1])
                        msg = ""
                        sonar("ui_mover")
                    elif r.collidepoint(e.pos):
                        sel = k
                if btn_calc.collidepoint(e.pos):
                    calcular()
                elif btn_hist.collidepoint(e.pos):
                    pag = 1; msg = ""; sonar("ui_aceptar")
                elif btn_paral.collidepoint(e.pos):
                    pag = 2; msg = ""; sonar("ui_aceptar")
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    sonar("ui_volver")
                    return None
                elif e.key == pygame.K_UP:
                    sel = (sel - 1) % len(CENTRO_PARAMS); sonar("ui_mover")
                elif e.key == pygame.K_DOWN:
                    sel = (sel + 1) % len(CENTRO_PARAMS); sonar("ui_mover")
                elif e.key in (pygame.K_LEFT, pygame.K_RIGHT):
                    d = 1 if e.key == pygame.K_RIGHT else -1
                    idx[sel] = (idx[sel] + d) % len(CENTRO_PARAMS[sel][1])
                    msg = ""
                elif e.key == pygame.K_TAB:
                    pag = 1; msg = ""; sonar("ui_aceptar")
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    calcular()
        pantalla.blit(fondo, (0, 0))
        if res is not None:
            n, esc = res["n"], res["esc"]
            lado = n * esc
            xs = (w - (2 * lado + 30)) // 2
            _ui_placa(pantalla, "Resultados del Vigía", w // 2, 40)
            for k, (clave, nom) in enumerate((("sin", "Sin cortafuegos"), ("con", "Con cortafuegos"))):
                x = xs + k * (lado + 30)
                lb = f_n.render(nom, True, BLANCO)
                pantalla.blit(lb, lb.get_rect(center=(x + lado // 2, 78)))
                pantalla.blit(res["s_" + clave], (x, 96))
                if clave == "con":
                    yl = 96 + res["fila"] * esc
                    pygame.draw.line(pantalla, BLANCO, (x, yl), (x + lado, yl), 2)
            sin, con = res["sin"], res["con"]
            d_alto = con["alto"] - sin["alto"]
            d_an = con["alto_n"] - sin["alto_n"]
            d_af = con["afect_n"] - sin["afect_n"]
            d_me = con["media"] - sin["media"]
            filas_t = [
                [("Riesgo alto (>50 %)", GRIS), (f"{sin['alto']:.1f} %", BLANCO), (f"{con['alto']:.1f} %", BLANCO),
                 (f"{d_alto:+.1f} pts", col_dif(d_alto))],
                [("Celdas con riesgo alto", GRIS), (str(sin["alto_n"]), BLANCO), (str(con["alto_n"]), BLANCO),
                 (f"{d_an:+d}", col_dif(d_an))],
                [("Celdas afectadas", GRIS), (f"{sin['afect_n']} ({sin['afect']:.1f} %)", BLANCO),
                 (f"{con['afect_n']} ({con['afect']:.1f} %)", BLANCO), (f"{d_af:+d}", col_dif(d_af))],
                [("Quema media", GRIS), (f"{sin['media']:.3f}", BLANCO), (f"{con['media']:.3f}", BLANCO),
                 (f"{d_me:+.3f}", col_dif(d_me))],
                [("Tiempo del motor", GRIS), (f"{sin['t']:.2f} s", BLANCO), (f"{con['t']:.2f} s", BLANCO), ("", GRIS)],
            ]
            y_t = 96 + lado + 12
            tw = min(w - 60, 760)
            dibujar_tabla((w - tw) // 2, y_t, tw, ("Métrica", "Sin barrera", "Con barrera", "Diferencia"),
                          filas_t, (0.34, 0.22, 0.22, 0.22))
            y_s = y_t + 24 * 6 + 20
            tx = f_n.render(f"Con la barrera, el riesgo alto cambia {d_alto:+.1f} puntos porcentuales",
                            True, (120, 230, 120) if d_alto < 0 else (255, 200, 100))
            pantalla.blit(tx, tx.get_rect(center=(w // 2, y_s)))
            p = res["par"]
            info = (f"Viento {p['ang']} grados, fuerza {p['fuerza']:.1f}  |  humedad {p['hum']:.1f}  |  "
                    f"{p['sims']} sims, {CENTRO_PASOS} pasos  |  mapa {p['n']} x {p['n']}")
            ti = f_p.render(info, True, (190, 190, 190))
            pantalla.blit(ti, ti.get_rect(center=(w // 2, y_s + 24)))
            lg = f_p.render("Azul = riesgo bajo, rojo = riesgo alto. Experimental y educativo, no es una predicción oficial.",
                            True, (255, 220, 100))
            pantalla.blit(lg, lg.get_rect(center=(w // 2, h - 54)))
            ay = f_p.render("Enter, Esc o clic: volver a los parámetros", True, (190, 190, 190))
            pantalla.blit(ay, ay.get_rect(center=(w // 2, h - 30)))
        elif pag == 0:
            _ui_placa(pantalla, "Centro de Análisis y Predicción", w // 2, 40)
            sub = f_p.render("Laboratorio del Vigía: Monte Carlo sin y con cortafuegos", True, (200, 200, 200))
            pantalla.blit(sub, sub.get_rect(center=(w // 2, 78)))
            for k, (nom, vals, _, fmt) in enumerate(CENTRO_PARAMS):
                r = filas[k]
                _c = ((UI["brasa"], UI["brasa_hi"], UI["brasa_lo"], (58, 24, 8)) if k == sel
                      else (UI["bosque"], UI["bosque_hi"], UI["bosque_lo"], UI["negro"]))
                _cu_boton_px(pantalla, r, *_c)
                pantalla.blit(f_n.render(nom, True, BLANCO), (r.x + 12, r.y + 8))
                flecha(btn_izq[k], -1)
                flecha(btn_der[k], 1)
                tv = f_n.render(fmt(vals[idx[k]]), True, BLANCO)
                pantalla.blit(tv, tv.get_rect(center=((btn_izq[k].right + btn_der[k].left) // 2, r.centery)))
            nota = f_p.render("La cantidad de vegetación depende del mapa elegido.", True, (190, 190, 190))
            pantalla.blit(nota, nota.get_rect(center=(w // 2, 104 + len(CENTRO_PARAMS) * 44 + 14)))
            if msg:
                m = f_n.render(msg, True, (255, 90, 90))
                pantalla.blit(m, m.get_rect(center=(w // 2, 104 + len(CENTRO_PARAMS) * 44 + 42)))
            boton(btn_calc, "Calcular", True)
            boton(btn_hist, "Últimas partidas")
            boton(btn_paral, "Paralelismo")
            av = f_p.render("Resultados experimentales y educativos, no son predicciones oficiales.", True, (255, 220, 100))
            pantalla.blit(av, av.get_rect(center=(w // 2, h - 84)))
            _ui_barra_k(pantalla, w, h, [("Flechas", "Cambiar"), ("Enter", "Calcular"), ("Tab", "Páginas"), ("Esc", "Volver")])
        elif pag == 1:
            hist = cargar_historial()[-10:]
            _ui_placa(pantalla, "Últimas partidas", w // 2, 40)
            if not hist:
                m = f_n.render("Aún no hay partidas registradas. Juega una y vuelve aquí.", True, GRIS)
                pantalla.blit(m, m.get_rect(center=(w // 2, h // 2 - 30)))
            else:
                cumpl = sum(1 for p in hist if p.get("cumplida"))
                prom = sum(p.get("puntos", 0) for p in hist) // len(hist)
                mejor = max(p.get("puntos", 0) for p in hist)
                sub = f_p.render(f"{len(hist)} partidas  |  misiones cumplidas: {cumpl}  |  promedio: {prom} pts  |  mejor: {mejor} pts",
                                 True, (200, 200, 200))
                pantalla.blit(sub, sub.get_rect(center=(w // 2, 72)))
                mg = 16
                cw = (w - 3 * mg) // 2
                ch = max(160, h - 270)
                r1 = pygame.Rect(mg, 92, cw, ch)
                r2 = pygame.Rect(2 * mg + cw, 92, cw, ch)
                tope = max(100, ((max(p.get("puntos", 0) for p in hist) + 99) // 100) * 100)
                _grafica_barras(pantalla, r1, "Puntuación por partida",
                                [(lambda i: (90, 200, 110) if hist[i].get("cumplida") else (240, 140, 60),
                                  [p.get("puntos", 0) for p in hist])], tope, f_n, f_p)
                _grafica_barras(pantalla, r2, "Animales y bosque (%)",
                                [((90, 160, 240), [100 * p.get("salvos", 0) // max(1, p.get("total", 0)) for p in hist]),
                                 ((90, 200, 110), [p.get("bosque", 0) for p in hist])], 100, f_n, f_p)
                l1 = f_p.render("Verde: misión cumplida  |  Naranja: misión fallida", True, (190, 190, 190))
                pantalla.blit(l1, l1.get_rect(center=(r1.centerx, r1.bottom + 14)))
                l2 = f_p.render("Azul: animales a salvo  |  Verde: bosque conservado", True, (190, 190, 190))
                pantalla.blit(l2, l2.get_rect(center=(r2.centerx, r2.bottom + 14)))
                u = hist[-1]
                modo = NOMBRES_MODO.get(u.get("modo"), "Partida normal")
                lu = f_p.render(f"Última: {u.get('nivel', '?')} ({modo}) - {u.get('puntos', 0)} pts, "
                                f"{u.get('estrellas', 0)} estrellas, ronda {u.get('ronda', 0)}", True, (255, 220, 100))
                pantalla.blit(lu, lu.get_rect(center=(w // 2, r1.bottom + 40)))
            boton(btn_volver, "Parámetros")
            _ui_barra_k(pantalla, w, h, [("Tab", "Paralelismo"), ("Esc", "Volver")])
        else:
            _ui_placa(pantalla, "Paralelismo y tecnologías", w // 2, 40)
            y = 76
            pantalla.blit(f_n.render("Cómo se calcula", True, (255, 220, 100)), (xl, y))
            y += 30
            pp = parametros()
            for ln in (f"MPI reparte las simulaciones entre {VIGIA_PROCS} procesos, uno por nodo del clúster.",
                       f"OpenMP las reparte entre {VIGIA_HILOS} hilos dentro de cada proceso.",
                       "Cada simulación tiene su propia semilla: el resultado no depende de procesos ni hilos.",
                       f"Ahora: mapa {pp['n']} x {pp['n']}, {pp['sims']} simulaciones, {CENTRO_PASOS} pasos, semilla {CENTRO_SEMILLA}."):
                pantalla.blit(f_p.render(ln, True, GRIS), (xl + 8, y))
                y += 22
            pantalla.blit(f_n.render(f"Comparar 1 x 1 contra {VIGIA_PROCS} x {VIGIA_HILOS}", True, (255, 220, 100)), (xl, y_cmp))
            boton(btn_cmp, "Comparar", True)
            y = y_cmp + 38
            if cmp_res is None:
                pantalla.blit(f_p.render("Pulsa Comparar para medirlo en este equipo (tarda unos segundos).", True, GRIS), (xl + 8, y))
                pantalla.blit(f_p.render("Consejo: con mapa 128 x 128 y 64 simulaciones la diferencia se nota más.", True, (190, 190, 190)), (xl + 8, y + 22))
                if msg:
                    pantalla.blit(f_p.render(msg, True, (255, 90, 90)), (xl + 8, y + 44))
            else:
                sec, prl = cmp_res["sec"], cmp_res["prl"]
                dibujar_tabla(xl, y, ancho2, ("Configuración", "Tiempo", "Aceleración", "Eficiencia"),
                              [[("1 proceso x 1 hilo", GRIS), (f"{sec['t']:.2f} s", BLANCO), ("1.00x", BLANCO), ("1.00", BLANCO)],
                               [(f"{VIGIA_PROCS} procesos x {VIGIA_HILOS} hilos", GRIS), (f"{prl['t']:.2f} s", BLANCO),
                                (f"{cmp_res['speedup']:.2f}x", BLANCO), (f"{cmp_res['efic']:.2f}", BLANCO)]],
                              (0.40, 0.20, 0.20, 0.20))
                y += 24 * 3 + 10
                if cmp_res["igual"]:
                    ok = f_p.render(f"Resultado idéntico: SÍ (checksum {sec['cs']})", True, (120, 230, 120))
                else:
                    ok = f_p.render("Resultado idéntico: NO, los mapas difieren", True, (255, 90, 90))
                pantalla.blit(ok, (xl + 8, y))
                cp = cmp_res["par"]
                pantalla.blit(f_p.render(f"Medido con mapa {cp['n']} x {cp['n']} y {cp['sims']} simulaciones.", True, (190, 190, 190)), (xl + 8, y + 22))
                pantalla.blit(f_p.render("Los tiempos dependen de este equipo y de los CPUs de cada nodo Docker; no son los datos oficiales del informe.",
                                         True, (255, 220, 100)), (xl + 8, y + 44))
                if msg:
                    pantalla.blit(f_p.render(msg, True, (255, 90, 90)), (xl + 8, y + 66))
            y = 410
            pantalla.blit(f_n.render("Tecnologías", True, (255, 220, 100)), (xl, y))
            y += 30
            for ln in ("C++17: motor del autómata celular y el Vigía",
                       "MPI (Open MPI): reparto de simulaciones entre procesos",
                       "OpenMP: reparto entre los hilos de cada proceso",
                       "Docker Compose: clúster de 3 nodos (master, worker1, worker2)",
                       "Python y pygame: el juego y esta interfaz"):
                pantalla.blit(f_p.render(ln, True, GRIS), (xl + 8, y))
                y += 22
            boton(btn_volver, "Parámetros")
            _ui_barra_k(pantalla, w, h, [("Enter", "Comparar"), ("Tab", "Parámetros"), ("Esc", "Volver")])
        pygame.display.flip()
        reloj.tick(30)


def dibujar_fondo_panel(pantalla, x, ancho, alto):
    """Fondo del panel lateral: degradado verde oscuro y borde de acento naranja (cacheado)."""
    cache = _SPRITES.setdefault("fondo_panel", {})
    s = cache.get((ancho, alto))
    if s is None:
        s = _degradado_tramado(ancho, alto, lambda t: (int(28 - 8 * t), int(40 - 12 * t), int(36 - 10 * t)))
        pygame.draw.rect(s, (255, 140, 40), (0, 0, 3, alto))
        pygame.draw.rect(s, (255, 205, 130), (0, 0, 1, alto))
        pygame.draw.rect(s, (150, 70, 20), (2, 0, 1, alto)); _salpicar(s, ancho, alto)
        cache[(ancho, alto)] = s
    pantalla.blit(s, (x, 0))


def _salpicar(s, ancho, alto):
    # motas oscuras y claras fijas para dar textura al panel
    rng = random.Random(7)
    for _ in range(ancho * alto // 70):
        px_, py_ = rng.randrange(4, ancho), rng.randrange(alto)
        c = s.get_at((px_, py_))
        d = -7 if rng.random() < 0.7 else 5
        s.set_at((px_, py_), (max(0, min(255, c[0] + d)), max(0, min(255, c[1] + d)), max(0, min(255, c[2] + d))))


_CG_F = {}

def cuenta_grande(pantalla, est, vista_w):
    # Cuenta regresiva grande sobre el mapa (solo en emergencia critica). No toca la logica del juego.
    import math
    c = est.get("cuenta")
    if c is None or est.get("nivel") != "critica" or est.get("evaluacion") is not None:
        return
    seg = max(0, c) * TICK_MS["critica"] // 1000
    ahora = pygame.time.get_ticks()
    urgente = c <= 5
    periodo = 300 if c <= 3 else 600 if urgente else 1000
    fase = (ahora % periodo) / periodo
    latido = 1.0 + 0.15 * math.sin(fase * math.pi)
    for tam in (20, 80):
        if tam not in _CG_F:
            _CG_F[tam] = _fuente_fin(tam)
    col = (255, 80, 80)
    if c <= 3 and fase < 0.5:
        col = (255, 240, 240)
    caja = pygame.Rect(0, 0, 190, 118)
    caja.midtop = (vista_w // 2, 60)
    pygame.draw.rect(pantalla, (70, 10, 10), caja, border_radius=12)
    pygame.draw.rect(pantalla, col, caja, 3, border_radius=12)
    rot = _CG_F[20].render("TIEMPO RESTANTE", True, (255, 200, 200))
    pantalla.blit(rot, rot.get_rect(center=(caja.centerx, caja.y + 18)))
    num = _CG_F[80].render(str(seg) + " s", True, col)
    num = pygame.transform.smoothscale(num, (max(1, int(num.get_width() * latido)), max(1, int(num.get_height() * latido))))
    pantalla.blit(num, num.get_rect(center=(caja.centerx, caja.y + 72)))
    if urgente and fase < 0.5:
        pygame.draw.rect(pantalla, (255, 40, 40), (0, 0, vista_w, pantalla.get_height()), 6)

def banner_emergencia(pantalla, est, fnt, x0, py):
    # caja con triangulo de alerta, nivel, cuenta regresiva e Ignis reducido
    niv = est["nivel"]
    col = {"inicial": (120, 255, 160), "avanzada": (255, 200, 80), "critica": (255, 80, 80)}[niv]
    fondo = {"inicial": (22, 66, 38), "avanzada": (84, 56, 10), "critica": (96, 18, 18)}[niv]
    r = pygame.Rect(x0 + 6, py - 4, PANEL_W - 18, 46)
    pygame.draw.rect(pantalla, fondo, r, border_radius=8)
    pygame.draw.rect(pantalla, col, r, 2, border_radius=8)
    tx, cy = r.x + 8, r.centery
    pygame.draw.polygon(pantalla, col, [(tx + 11, cy - 10), (tx, cy + 8), (tx + 22, cy + 8)])
    pygame.draw.line(pantalla, fondo, (tx + 11, cy - 4), (tx + 11, cy + 1), 2)
    pygame.draw.rect(pantalla, fondo, (tx + 10, cy + 3, 2, 2))
    pantalla.blit(fnt.render("EMERGENCIA", True, (255, 255, 255)), (r.x + 34, r.y + 7))
    t2 = niv.upper()
    if est["cuenta"] is not None:
        t2 += "  " + str(max(0, est["cuenta"]) * TICK_MS["critica"] // 1000) + " s"
    pantalla.blit(fnt.render(t2, True, col), (r.x + 34, r.y + 25))
    s = pygame.Surface((80, 90), pygame.SRCALPHA)
    dibujar_ignis(s, 40, 82, niv, pygame.time.get_ticks())
    pantalla.blit(pygame.transform.scale(s, (40, 45)), (r.right - 44, r.bottom - 48))


def marco_dorado(pantalla, rect, alpha=200):
    # caja oscura translucida con borde dorado y filete interior
    if alpha > 0:
        s = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(s, (14, 20, 16, alpha), s.get_rect(), border_radius=6)
        pantalla.blit(s, rect.topleft)
    pygame.draw.rect(pantalla, (230, 170, 60), rect, 2, border_radius=6)
    pygame.draw.rect(pantalla, (120, 80, 20), rect.inflate(-4, -4), 1, border_radius=4)


def marcador_alerta(pantalla, fnt, cx, base_y, t):
    # burbuja oscura con signo de exclamacion amarillo que sube y baja
    sube = 2 if (t // 250) % 2 else 0
    r = pygame.Rect(0, 0, 14, 18)
    r.midbottom = (cx, base_y - sube)
    pygame.draw.rect(pantalla, (40, 28, 10), r, border_radius=4)
    pygame.draw.rect(pantalla, (230, 170, 60), r, 1, border_radius=4)
    s = fnt.render("!", True, (255, 230, 60))
    pantalla.blit(s, s.get_rect(center=r.center))


def decorar_mapa(sup, est, cubiertas):
    # vallas y cartel alrededor del refugio, sobre celdas libres
    n, estado = est["n"], est["estado"]
    rx, ry, rw, rh = est["refugio"]

    def libre(cx, cy):
        return 0 <= cx < n and 0 <= cy < n and estado[cy * n + cx] in (0, 1, 3) and (cy * n + cx) not in cubiertas

    def poste(cx, cy):
        x0, y0 = cx * CELDA, cy * CELDA
        g = max(2, CELDA // 5)
        xp = x0 + CELDA // 2 - g // 2
        sup.fill((96, 66, 38), (xp, y0, g, CELDA))
        sup.fill((170, 125, 75), (xp, y0, 1, 1 if CELDA < 12 else CELDA))
        sup.fill((150, 108, 62), (x0, y0 + max(2, CELDA // 4), CELDA, max(1, CELDA // 8)))

    def tramo(cx, cy):
        x0, y0 = cx * CELDA, cy * CELDA
        alt = max(2, CELDA // 8)
        ys = (CELDA // 2 - 1,) if CELDA < 12 else (CELDA // 3 - 1, CELDA * 2 // 3 - 1)
        for yy in ys:
            sup.fill((150, 108, 62), (x0, y0 + yy, CELDA, alt))
            sup.fill((96, 66, 38), (x0, y0 + yy + alt, CELDA, 1))
        sup.fill((96, 66, 38), (x0, y0 + 1, 1, CELDA - 2))

    ent = ry + rh // 2
    for k in range(ry, ry + rh):
        if k not in (ent - 1, ent) and libre(rx - 1, k):
            poste(rx - 1, k)
        if k % 5 != 0 and libre(rx + rw, k):
            poste(rx + rw, k)
    for k in range(rx, rx + rw):
        if k % 4 != 3 and libre(k, ry + rh):
            tramo(k, ry + rh)
    if libre(rx - 2, ent - 1):
        x0, y0 = (rx - 2) * CELDA, (ent - 1) * CELDA
        ph = max(4, CELDA * 2 // 5)
        gp = max(1, CELDA // 8)
        sup.fill((96, 66, 38), (x0 + CELDA // 2 - gp // 2, y0 + ph, gp, CELDA - ph))
        sup.fill((40, 28, 16), (x0, y0 + 1, CELDA, ph))
        sup.fill((190, 150, 90), (x0 + 1, y0 + 2, CELDA - 2, ph - 2))


_ARBOLES = {}
_BORDES = {}


def franja_irregular(sup, x0, y0, lado, cols, sem, d0=0):
    # franja de pixeles con borde irregular sobre un lado de la celda (lado: 0 arriba, 1 abajo, 2 izquierda, 3 derecha)
    C = CELDA
    prob = (4, 2, 1)   # fila 0 siempre; fila 1 la mitad de los pixeles; fila 2 un cuarto
    for idx, col in enumerate(cols):
        d = d0 + idx
        for k in range(C):
            if idx > 0:
                hh = (k * 374761393 + d * 668265263 + sem * 1103515245 + 12345) & 0xFFFFFFFF
                hh = ((hh ^ (hh >> 13)) * 1274126177) & 0xFFFFFFFF
                if ((hh ^ (hh >> 16)) & 3) >= prob[idx]:
                    continue
            if lado == 0:
                p = (x0 + k, y0 + d)
            elif lado == 1:
                p = (x0 + k, y0 + C - 1 - d)
            elif lado == 2:
                p = (x0 + d, y0 + k)
            else:
                p = (x0 + C - 1 - d, y0 + k)
            sup.set_at(p, col)


def borde_sup(tipo, cols, lado, var, d0=0):
    # franja ya dibujada (cacheada por celda, tipo, lado y variante)
    clave = (CELDA, tipo, lado, var)
    s = _BORDES.get(clave)
    if s is None:
        s = pygame.Surface((CELDA, CELDA), pygame.SRCALPHA)
        franja_irregular(s, 0, 0, lado, cols, var * 5 + lado, d0)
        _BORDES[clave] = s
    return s


def suavizar_bordes(sup, estado, n):
    # a celda grande: bordes irregulares entre pasto, tierra, quemada y orilla del rio
    if CELDA < 12:
        return
    C = CELDA
    pasto = ((46, 118, 52), (60, 146, 62), (84, 170, 76))
    ceniza = ((40, 34, 30), (62, 52, 42), (84, 66, 48))
    espuma = ((214, 242, 255), (150, 214, 252))
    mojado_p = ((26, 72, 44), (34, 90, 50))
    mojado_t = ((150, 118, 80), (176, 142, 98))
    for i in range(n):
        for j in range(n):
            s = estado[i * n + j]
            if s == 2:
                continue
            x0, y0 = j * C, i * C
            for lado, (di, dj) in enumerate(((-1, 0), (1, 0), (0, -1), (0, 1))):
                ii, jj = i + di, j + dj
                if not (0 <= ii < n and 0 <= jj < n):
                    continue
                t = estado[ii * n + jj]
                if t == s:
                    continue
                var = (((i * 73856093) ^ (j * 19349663) ^ (lado * 83492791)) >> 6) & 3
                if s in (0, 4) and t == 1:
                    sup.blit(borde_sup("pasto", pasto, lado, var), (x0, y0))
                elif s == 1 and t == 3:
                    sup.blit(borde_sup("ceniza", ceniza, lado, var), (x0, y0))
                elif s == 5:
                    sup.blit(borde_sup("espuma", espuma, lado, var, 1), (x0, y0))
                elif s == 1 and t == 5:
                    sup.blit(borde_sup("mojado_p", mojado_p, lado, var, 1), (x0, y0))
                elif s in (0, 3, 4) and t == 5:
                    sup.blit(borde_sup("mojado_t", mojado_t, lado, var, 1), (x0, y0))


def _flores_copa(spr, cx, cy, e, v, w):
    cols = PAL_EST()["flor"]
    if not cols:
        return
    for k in range(10):
        px = cx + e(((k * 13 + v * 7 + w * 5) % 27) - 13)
        py = cy + e(((k * 17 + v * 11 + w * 3) % 23) - 13)
        pygame.draw.circle(spr, cols[k % len(cols)], (px, py), max(1, e(2)))


def _dibujar_copa(spr, v, w):
    # copa redonda de 6 lobulos; el tronco se pinta antes y queda debajo de la copa
    C3 = CELDA * 3
    e = lambda a: int(round(a * C3 / 48.0))
    cx, cy = C3 // 2, e(21)
    pygame.draw.ellipse(spr, (14, 40, 22), (e(4), e(40), e(40), e(7)))
    spr.fill((84, 56, 32), (cx - e(3), e(33), e(6), e(12)))
    spr.fill((58, 38, 22), (cx + e(1), e(33), e(2), e(12)))
    spr.fill((120, 84, 50), (cx - e(3), e(33), max(1, e(1)), e(12)))
    mid = _col_est((30 + 4 * v, 92 + 8 * v, 44 + 3 * v))
    luz = _col_est((44 + 5 * v, 118 + 8 * v, 54 + 3 * v))
    sombra = _col_est((20, 68 + 4 * v, 34))
    sg = -1 if w else 1
    for dx, dy, r in ((0, -9, 10), (-10, -3, 10), (10, -3, 10), (-10, 6, 9), (10, 6, 9), (0, 4, 12)):
        px, py, rr = cx + sg * e(dx), cy + e(dy), e(r)
        pygame.draw.circle(spr, _col_est((16, 48, 28)), (px, py), rr + 1)
        pygame.draw.circle(spr, mid, (px, py), rr)
        pygame.draw.circle(spr, sombra, (px, py), rr, 2, draw_bottom_right=True)
        pygame.draw.circle(spr, luz, (px - e(2), py - e(3)), max(2, rr - e(4)))
        pygame.draw.circle(spr, _col_est((92, 172, 80)), (px - e(3), py - e(4)), max(1, rr // 3))
    _flores_copa(spr, cx, cy, e, v, w)


def _dibujar_pino(spr, v, w):
    # pino conico de 3 pisos
    C3 = CELDA * 3
    e = lambda a: int(round(a * C3 / 48.0))
    cx = C3 // 2
    pygame.draw.ellipse(spr, (14, 40, 22), (e(6), e(41), e(36), e(6)))
    spr.fill((84, 56, 32), (cx - e(2), e(38), e(4), e(8)))
    spr.fill((58, 38, 22), (cx + e(1), e(38), max(1, e(1)), e(8)))
    oscuro = _col_est((10, 42, 32))
    mid = _col_est((22 + 3 * v, 84 + 5 * v, 60 + 3 * v))
    luz = _col_est((34 + 4 * v, 112 + 6 * v, 78 + 3 * v))
    umbra = _col_est((16, 62 + 3 * v, 46))
    for ap, base, hw in ((19, 42, 19), (10, 31, 15), (2, 20, 10)):   # de abajo hacia arriba
        a, b, m = e(ap), e(base), e(hw)
        pygame.draw.polygon(spr, oscuro, [(cx, a - 1), (cx + m + 1, b + 1), (cx - m - 1, b + 1)])
        pygame.draw.polygon(spr, mid, [(cx, a), (cx + m, b), (cx - m, b)])
        pygame.draw.polygon(spr, umbra if w else luz, [(cx, a), (cx, b), (cx - m, b)])
        pygame.draw.polygon(spr, luz if w else umbra, [(cx, a), (cx + m, b), (cx, b)])
        pygame.draw.line(spr, _col_est((80, 158, 108)), (cx - 1, a + 2), (cx - m + e(3), b - 2))


def arbol3(sup, x0, y0, v):
    # celda < 12: dibujo anterior; si no, copa redonda o pino (sprites cacheados, elegidos por posicion)
    if CELDA < 12:
        return arbol3_viejo(sup, x0, y0, v)
    gi, gj = y0 // CELDA // 3, x0 // CELDA // 3
    h = (gi * 5 + gj * 7 + gi * gj) % 10
    tipo = "pino" if h < 4 else "copa"
    clave = (CELDA, tipo, v, h % 2, nivel_actual()['zona'])
    spr = _ARBOLES.get(clave)
    if spr is None:
        spr = pygame.Surface((CELDA * 3, CELDA * 3), pygame.SRCALPHA)
        (_dibujar_pino if tipo == "pino" else _dibujar_copa)(spr, v, h % 2)
        _ARBOLES[clave] = spr
    sup.blit(spr, (x0, y0))


def arbol3_viejo(sup, x0, y0, v):
    # (celda < 12) arbol de 3x3 celdas: sombra, tronco y copa en 3 tonos con brillo
    C3 = CELDA * 3
    cx = x0 + C3 // 2
    r = C3 // 2 - 2
    cy = y0 + C3 // 2 - 2
    pygame.draw.ellipse(sup, (14, 40, 22), (x0 + 1, y0 + C3 - 5, C3 - 2, 5))
    sup.fill((90, 60, 35), (cx - 1, y0 + C3 - 6, 3, 5))
    sup.fill((60, 40, 24), (cx + 1, y0 + C3 - 6, 1, 5))
    pygame.draw.circle(sup, _col_est((18, 54, 30)), (cx, cy), r + 1)
    pygame.draw.circle(sup, _col_est((26 + 4 * v, 84 + 8 * v, 40 + 4 * v)), (cx, cy), r)
    pygame.draw.circle(sup, _col_est((36 + 5 * v, 112 + 10 * v, 52)), (cx - 1, cy - 1), max(2, r * 2 // 3))
    pygame.draw.circle(sup, _col_est((70 + 6 * v, 156 + 8 * v, 72)), (cx - 2, cy - 3), max(1, r // 3))
    sup.set_at((cx - 3, cy - 4), (150, 215, 120))
    sup.set_at((cx + 2, cy + 2), (16, 48, 26))
    sup.set_at((cx - 2, cy + 3), (16, 48, 26))
    if CELDA >= 12:   # racimos de hojas y tronco visible a celda grande
        for k in range(9):
            ox = ((k * 37 + v * 11) % (2 * r - 8)) - r + 4
            oy = ((k * 53 + v * 7) % (2 * r - 10)) - r + 2
            if ox * ox + oy * oy < (r - 4) ** 2:
                col_k = (70 + 6 * v, 156 + 8 * v, 72) if k % 2 else (16, 48, 26)
                pygame.draw.circle(sup, col_k, (cx + ox, cy + oy), max(2, r // 6))
        sup.fill((90, 60, 35), (cx - 2, y0 + C3 - 9, 4, 9))
        sup.fill((60, 40, 24), (cx + 1, y0 + C3 - 9, 1, 9))
        sup.fill((120, 84, 50), (cx - 2, y0 + C3 - 9, 1, 9))


def sonar(nombre):
    """Reproduce un sonido de interfaz por el canal de efectos (no falla si no hay audio)."""
    try:
        s = AJ["snd"].get(nombre)
        if s:
            s.play()
    except Exception:
        pass


LLAMA_LOGO = ["......R.....",
               ".....RR.....",
               ".....ROR....",
               "....RROOR...",
               "...RROOOR.R.",
               "..RROOYOORR.",
               "..ROOYYYOOR.",
               ".RROOYYYOOR.",
               ".ROOYYYYYOOR",
               ".ROOYYYYYOOR",
               "..ROOYYYOOR.",
               "...RROOORR.."]

def llamas_logo(pantalla, f_tit, w, y):
    """Dos llamas pixel a los lados del titulo, con vaiven suave."""
    import math
    pal = {"R": (200, 40, 20), "O": (255, 130, 30), "Y": (255, 230, 90)}
    s = sprite_generico("llama_logo", LLAMA_LOGO, pal, 3)
    mitad = f_tit.size("GUARDIANES DEL CHACO")[0] // 2
    dy = int(2 * math.sin(pygame.time.get_ticks() / 250))
    for lado in (-1, 1):
        cx = w // 2 + lado * (mitad + 34)
        pantalla.blit(s, (cx - s.get_width() // 2, y - s.get_height() // 2 + dy))

def cortina(pantalla, dur=300):
    """Cortina pixelada: bloques de 16x16 que se oscurecen en orden aleatorio (dur ms)."""
    w, h = pantalla.get_size()
    cols, filas = (w + 15) // 16, (h + 15) // 16
    celdas = [(i % cols, i // cols) for i in range(cols * filas)]
    random.Random(5).shuffle(celdas)
    t0 = pygame.time.get_ticks()
    reloj = pygame.time.Clock()
    hecho = 0
    while True:
        f = min(1.0, (pygame.time.get_ticks() - t0) / dur)
        hasta = int(len(celdas) * f)
        for cx, cy in celdas[hecho:hasta]:
            pantalla.fill((10, 14, 12), (cx * 16, cy * 16, 16, 16))
        hecho = hasta
        pygame.display.flip()
        pygame.event.pump()
        if f >= 1.0:
            break
        reloj.tick(60)

import math, random
_CHACO_CACHE = {}
_CHACO_ARBOLES = {}
_CHACO_FIJOS = {}
_ARBOL_DIM = {"redondo": (30, 40), "paraguas": (40, 30), "cactus": (16, 34), "borracho": (24, 42)}

def _chaco_color_cielo(t):
    # 0 = arriba, 1 = horizonte: azul verdoso oscuro -> rojo brasa -> naranja
    pal = [(8, 16, 22), (14, 30, 30), (36, 36, 32), (98, 40, 20), (168, 66, 20), (214, 108, 30)]
    x = t * (len(pal) - 1)
    i = min(len(pal) - 2, int(x))
    a, b, f = pal[i], pal[i + 1], x - i
    return tuple(int(a[j] + (b[j] - a[j]) * f) for j in range(3))

def _chaco_cielo(w, h, P):
    # Cielo con dithering ordenado (a baja resolucion, luego se escala) y una luna.
    W, H = w // P + 1, h // P + 1
    lr = pygame.Surface((W, H))
    N = 14
    niv = [_chaco_color_cielo(k / (N - 1)) for k in range(N)]
    bayer = ((0, 2), (3, 1))
    for y in range(H):
        pos = min(1.0, y / (0.80 * H)) * (N - 1)
        lo = min(N - 2, int(pos))
        fr = pos - lo
        for x in range(W):
            lr.set_at((x, y), niv[lo + 1] if fr > (bayer[y & 1][x & 1] + 0.5) / 4.0 else niv[lo])
    mx, my = int(W * 0.80), int(H * 0.17)
    pygame.draw.circle(lr, (226, 178, 126), (mx, my), 7)
    for dx, dy in ((-2, -2), (2, 1), (-1, 3), (3, -3)):
        pygame.draw.circle(lr, (200, 150, 104), (mx + dx, my + dy), 1)
    return pygame.transform.scale(lr, (W * P, H * P))

def _chaco_sierra(w, h, P, base, amp, col, semilla):
    # Silueta de serrania (suma de senos) a baja resolucion. Devuelve (superficie, alturas por columna en px).
    rnd = random.Random(semilla)
    W, H = w // P + 1, h // P + 1
    lr = pygame.Surface((W, H), pygame.SRCALPHA)
    ph = [rnd.uniform(0, 6.28) for _ in range(3)]
    tops = []
    for x in range(W):
        s = 0.5 * math.sin(0.021 * x + ph[0]) + 0.3 * math.sin(0.057 * x + ph[1]) + 0.2 * math.sin(0.13 * x + ph[2])
        top = int(base * H - amp * H * (0.5 + 0.5 * s))
        lr.fill(col, (x, top, 1, H - top))
        tops.append(top * P)
    return pygame.transform.scale(lr, (W * P, H * P)), tops

def _chaco_arbol(tipo, k, col, rim, frame, sem):
    # Arbol pixel art: se dibuja a baja resolucion y se escala k veces. frame (-2..2) = balanceo.
    clave = (tipo, k, col, rim, frame, sem)
    s = _CHACO_ARBOLES.get(clave)
    if s is not None:
        return s
    W, H = _ARBOL_DIM[tipo]
    lr = pygame.Surface((W, H), pygame.SRCALPHA)
    rnd = random.Random(sem * 7 + len(tipo))
    cx, base = W // 2, H - 1

    def tronco(alto, ancho, doblar):
        for y in range(alto):
            u = y / float(max(1, alto))
            dx = int(round(frame * doblar * u * u))
            lr.fill(col, (cx - ancho // 2 + dx, base - y, ancho, 1))
        return int(round(frame * doblar))

    def bola(x, y, r):
        pygame.draw.circle(lr, rim, (x, y - 1), r)
        pygame.draw.circle(lr, col, (x, y), r)

    if tipo == "redondo":
        dx = tronco(17, 3, 1.0)
        c0 = (cx + dx, base - 25)
        bola(c0[0], c0[1], 9)
        for _ in range(6):
            bola(c0[0] + rnd.randint(-8, 8), c0[1] + rnd.randint(-7, 4), rnd.randint(5, 8))
    elif tipo == "paraguas":
        dx = tronco(14, 2, 1.0)
        top = base - 14
        for ex, ey, ew, eh in ((-18, -4, 36, 9), (-11, -9, 24, 8), (-19, -1, 14, 6), (6, -2, 14, 6)):
            pygame.draw.ellipse(lr, rim, (cx + dx + ex, top + ey - 1, ew, eh))
            pygame.draw.ellipse(lr, col, (cx + dx + ex, top + ey, ew, eh))
    elif tipo == "cactus":
        lr.fill(col, (cx - 1, base - 28, 3, 29))
        lr.fill(col, (cx - 6, base - 15, 6, 2))
        lr.fill(col, (cx - 6, base - 21, 2, 8))
        lr.fill(col, (cx + 1, base - 19, 6, 2))
        lr.fill(col, (cx + 5, base - 25, 2, 8))
        for px, py in ((cx - 1, base - 28), (cx - 6, base - 21), (cx + 5, base - 25)):
            lr.fill(rim, (px, py - 1, 2 if px != cx - 1 else 3, 1))
    else:   # borracho (palo borracho): tronco en forma de botella y copa rala
        alto = 20
        for y in range(alto):
            u = y / float(alto)
            ancho = int(4 + 5 * math.sin(math.pi * min(1.0, u * 1.15)))
            dx = int(round(frame * 0.8 * u * u))
            lr.fill(col, (cx - ancho // 2 + dx, base - y, ancho, 1))
        dx = int(round(frame * 0.8))
        for ox, oy, r in ((-6, -26, 4), (0, -30, 5), (6, -26, 4), (-3, -23, 3), (4, -22, 3)):
            bola(cx + dx + ox, base + oy + 4, r)
    s = pygame.transform.scale(lr, (W * k, H * k))
    _CHACO_ARBOLES[clave] = s
    return s

def _chaco_datos(w, h):
    P = 4
    rnd = random.Random(2026)
    cielo = _chaco_cielo(w, h, P)
    s1, tops1 = _chaco_sierra(w, h, P, 0.70, 0.10, (74, 40, 30), 5)
    s2, tops2 = _chaco_sierra(w, h, P, 0.77, 0.08, (48, 32, 28), 9)
    sierra = pygame.Surface((w, h), pygame.SRCALPHA)
    sierra.blit(s1, (0, 0))
    sierra.blit(s2, (0, 0))
    glow = pygame.Surface((w, h), pygame.SRCALPHA)
    y0, y1 = int(h * 0.42), int(h * 0.82)
    for y in range(y0, h):
        u = min(1.0, (y - y0) / float(y1 - y0))
        glow.fill((255, 110, 20, int(130 * u * u)), (0, y, w, 1))
    capas = []   # (velocidad, [(tipo, k, col, rim, sem, x, base, fase)])

    def capa(vel, k, col, rim, base, paso, tipos, x_ini=-20):
        lst, x = [], x_ini
        while x < w + 40:
            lst.append((rnd.choice(tipos), k, col, rim, rnd.randint(0, 3), x, int(base), rnd.uniform(0, 6.28)))
            x += paso + rnd.randint(-paso // 3, paso // 3)
        capas.append((vel, lst))
    capa(0.55, 2, (34, 24, 22), (92, 50, 30), h * 0.80, 58, ["redondo", "paraguas", "redondo", "cactus", "borracho"])
    capa(0.75, 3, (18, 25, 21), (70, 44, 28), h * 0.90, 104, ["redondo", "paraguas", "borracho", "cactus", "redondo"], 30)
    cerca = []
    for fx, tipo in ((0.05, "paraguas"), (0.19, "redondo"), (0.82, "redondo"), (0.95, "paraguas")):
        cerca.append((tipo, 6, (7, 15, 11), (60, 36, 20), rnd.randint(0, 3), int(w * fx), h + 8, rnd.uniform(0, 6.28)))
    capas.append((0.9, cerca))
    estrellas = [(rnd.randint(0, w - 3), rnd.randint(0, int(h * 0.38)), rnd.uniform(0, 6.28)) for _ in range(46)]
    llamas = [(rnd.randrange(8, len(tops1) - 8), rnd.uniform(0, 6.28)) for _ in range(12)]
    pasto = [(rnd.randint(0, w), rnd.uniform(0, 6.28), rnd.randint(7, 16)) for _ in range(150)]
    return dict(P=P, cielo=cielo, sierra=sierra, glow=glow, tops=tops1, capas=capas, estrellas=estrellas,
                llamas=llamas, pasto=pasto)

def _dibujar_fondo_chaco(pantalla, ms):
    # Fondo animado: cielo, luna, serrania en llamas y tres capas de arboles que se mecen con el viento.
    w, h = pantalla.get_size()
    d = _CHACO_CACHE.get((w, h))
    if d is None:
        d = _CHACO_CACHE[(w, h)] = _chaco_datos(w, h)
    t = ms / 1000.0
    P = d["P"]
    pantalla.blit(d["cielo"], (0, 0))
    for x, y, ph in d["estrellas"]:
        v = int(70 + 160 * max(0.0, math.sin(t * 1.6 + ph)))
        pantalla.fill((v, v, int(v * 0.85)), (x, y, 2, 2))
    d["glow"].set_alpha(int(215 + 40 * math.sin(t * 2.3)))
    pantalla.blit(d["glow"], (0, 0))
    pantalla.blit(d["sierra"], (0, 0))
    for xi, ph in d["llamas"]:
        base = d["tops"][xi]
        for i in range(5):
            alto = (2 if i in (0, 4) else (4 if i in (1, 3) else 6)) + int(3 * (0.5 + 0.5 * math.sin(t * 9 + ph + i * 2.1)))
            pantalla.fill((255, 120, 20), (xi * P + i * P, base - alto * P, P, alto * P))
            if alto > 4:
                pantalla.fill((255, 214, 70), (xi * P + i * P, base - (alto - 2) * P, P, 2 * P))
    racha = 0.65 + 0.35 * math.sin(t * 0.35)
    for vel, lst in d["capas"]:
        for tipo, k, col, rim, sem, x, base, ph in lst:
            fr = int(round(2 * math.sin(ph + t * vel * 2.0) * racha)) if tipo != "cactus" else 0
            s = _chaco_arbol(tipo, k, col, rim, fr, sem)
            pantalla.blit(s, (x - s.get_width() // 2, base - s.get_height()))
    sue = int(h * 0.955)
    pantalla.fill((6, 12, 9), (0, sue, w, h - sue))
    for x, ph, alto in d["pasto"]:
        dx = int(round(2 * math.sin(t * 1.4 + ph) * racha))
        pantalla.fill((6, 12, 9), (x, sue - alto // 2, 3, alto // 2 + 1))
        pantalla.fill((10, 20, 14), (x + dx * 2, sue - alto, 3, alto // 2 + 1))

ICONOS_EXTRA = {
    "dos": ["0011000110", "0111101111", "0111101111", "0011000110", "0000000000", "0111101111", "1111111111", "1111111111", "1111111111", "0000000000"],
    "bombero": ["0000000000", "0000110000", "0001111000", "0011111100", "0111111110", "0111001110", "0111001110", "1111111111", "1111111111", "0000000000"],
    "vet": ["0000000000", "0001111000", "0001111000", "0001111000", "0111111110", "0111111110", "0001111000", "0001111000", "0001111000", "0000000000"],
    "volver": ["0000000000", "0000100000", "0001100000", "0011111110", "0111111110", "0111111110", "0011111110", "0001100000", "0000100000", "0000000000"],
}
ICONOS_MENU = {
    "Jugar": ["0000000000", "0110000000", "0111100000", "0111111000", "0111111110", "0111111110", "0111111000", "0111100000", "0110000000", "0000000000"],
    "Modos especiales": ["0000100000", "0000110000", "0001110000", "0001111000", "0011111100", "0111111110", "0111011110", "0111011110", "0011111100", "0001111000"],
    "Centro de Análisis": ["0000000000", "0000000011", "0000000011", "0000110011", "0000110011", "1100110011", "1100110011", "1100110011", "1111111111", "0000000000"],
    "Cuaderno de Guardianes": ["0111111110", "1011111101", "1011001101", "1011111101", "1011001101", "1011111101", "1011001101", "1011111101", "0111111110", "0000000000"],
    "Salón de Guardianes": ["1111111111", "1011111101", "1011111101", "0011111100", "0001111000", "0000110000", "0000110000", "0001111000", "0011111100", "0000000000"],
    "Tienda": ["0001111000", "0010000100", "0010000100", "0111111110", "0111111110", "0111111110", "0111111110", "0111111110", "0111111110", "0000000000"],
    "Cómo jugar": ["0011111100", "0111001110", "0110000110", "0000001110", "0000011100", "0000111000", "0000110000", "0000000000", "0000110000", "0000110000"],
    "Salir": ["0111110000", "0110000000", "0110010000", "0110011000", "0111111100", "0111111110", "0110011100", "0110011000", "0110010000", "0111110000"],
    "lock": ["0011111100", "0110000110", "0110000110", "1111111111", "1111001111", "1111001111", "1111111111", "1111111111", "1111111111", "0000000000"],
}
TECLAS_MENU = ["1", "2", "3", "4", "5", "6", "7", "Esc"]
# estilo de cada estado: base, bisel claro, bisel oscuro, texto, icono, sombra del icono
_ESTILOS_BOTON = {
    "normal": ((44, 70, 54), (95, 143, 108), (22, 36, 27), (255, 255, 255), (255, 200, 120), (58, 34, 8)),
    "sel": ((224, 112, 44), (255, 200, 120), (138, 58, 16), (255, 255, 255), (255, 255, 255), (90, 34, 8)),
    "pre": ((44, 70, 54), (22, 36, 27), (95, 143, 108), (255, 255, 255), (255, 200, 120), (58, 34, 8)),
    "blo": ((38, 48, 42), (58, 70, 62), (24, 31, 27), (108, 122, 112), (108, 122, 112), (18, 23, 26)),
}
_PX_CACHE = {}
_PX_FUENTES = {}

def _fpx_menu(tam):
    if tam <= 17:
        tam += 2   # letras pequenas un poco mas grandes
    f = _PX_FUENTES.get(tam)
    if f is None:
        try:
            f = pygame.font.Font(_RUTA_FUENTE, tam)
        except Exception:
            f = pygame.font.Font(None, tam)
        _PX_FUENTES[tam] = f
    return f

def _escalon_px(s, x, y, w, h, col, pasos=1, e=3):
    # Rectangulo con las esquinas cortadas en escalon (pixel art).
    for k in range(pasos + 1):
        a, v = (pasos - k) * e, k * e
        s.fill(col, (x + a, y + v, w - 2 * a, h - 2 * v))

def _icono_px(nombre, col, sombra, b):
    clave = ("ic", nombre, col, sombra, b)
    s = _PX_CACHE.get(clave)
    if s is None:
        m = ICONOS_MENU[nombre] if nombre in ICONOS_MENU else ICONOS_EXTRA[nombre]
        s = pygame.Surface((11 * b, 11 * b), pygame.SRCALPHA)
        for y, fila in enumerate(m):
            for x, v in enumerate(fila):
                if v == "1":
                    s.fill(sombra, ((x + 1) * b, (y + 1) * b, b, b))
        for y, fila in enumerate(m):
            for x, v in enumerate(fila):
                if v == "1":
                    s.fill(col, (x * b, y * b, b, b))
        _PX_CACHE[clave] = s
    return s

def _dibujar_boton_px(pantalla, r, texto, sel, pres, bloq, idx, con_tecla=True, icono=None):
    # Boton pixel art: borde negro, bisel, icono, texto y tecla. Seleccionado sube 2 px; presionado se hunde 3 px.
    est = "blo" if bloq else ("pre" if pres else ("sel" if sel else "normal"))
    x, y, w, h = r.x, r.y, r.w, r.h
    if est == "pre":
        y += 3
        h -= 3
    elif est == "sel":
        y -= 2
    clave = ("bt", w, h, texto, est, idx, con_tecla, icono)
    s = _PX_CACHE.get(clave)
    if s is None:
        base, hi, lo, ct, ci, si = _ESTILOS_BOTON[est]
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        _escalon_px(s, 0, 0, w, h, (0, 0, 0), 2)
        _escalon_px(s, 3, 3, w - 6, h - 6, base, 1)
        s.fill(hi, (6, 3, w - 12, 3))
        s.fill(hi, (3, 6, 3, h - 12))
        s.fill(lo, (6, h - 6, w - 12, 3))
        s.fill(lo, (w - 6, 6, 3, h - 12))
        b = max(2, min(3, (h - 14) // 11))
        _nic = "lock" if est == "blo" else (icono if icono else (texto if texto in ICONOS_MENU else "lock"))
        ic = _icono_px(_nic, ci, si, b)
        s.blit(ic, (14, (h - ic.get_height()) // 2))
        tam = max(12, min(28, int(h * 0.48)))
        izq = 14 + ic.get_width() + 12
        der = w - 14
        if con_tecla:
            tk = TECLAS_MENU[idx] if idx < len(TECLAS_MENU) else ""
            kt = _fpx_menu(max(11, tam - 4)).render(tk, False, ci)
            kw, kh = kt.get_size()
            kx = w - 14 - kw - 10
            s.fill((110, 46, 12) if est == "sel" else (20, 32, 25), (kx, (h - kh) // 2 - 3, kw + 10, kh + 6))
            s.blit(kt, (kx + 5, (h - kh) // 2))
            der = kx - 8
        f = _fpx_menu(tam)
        while f.size(texto)[0] > der - izq and tam > 11:
            tam -= 1
            f = _fpx_menu(tam)
        tt = f.render(texto, False, ct)
        ts = f.render(texto, False, si)
        tx = izq if con_tecla else max(izq, (w - tt.get_width()) // 2)
        ty = (h - tt.get_height()) // 2
        s.blit(ts, (tx + 1, ty + 1))
        s.blit(tt, (tx, ty))
        _PX_CACHE[clave] = s
    pantalla.blit(s, (x, y))

def _cursor_px(pantalla, r, ms):
    # Flecha pixel a la izquierda del boton seleccionado; se mueve 3 px al ritmo de un parpadeo.
    u = 3
    x = r.x - 26 + (u if (ms // 350) % 2 else 0)
    y = r.centery - 3 * u - 2
    for col, off in (((58, 34, 8), u), ((255, 210, 58), 0)):
        for a, b, c, d in ((0, 0, 2, 6), (2, 1, 2, 4), (4, 2, 2, 2)):
            pantalla.fill(col, (x + off + a * u, y + off + b * u, c * u, d * u))

def _rects_menu(w, h, grupos, y0=132, pie=52, sep=8, gg=18):
    # Botones del menu: mismo ancho y alto, agrupados, con un hueco mayor entre grupos.
    n = sum(grupos)
    libre = h - y0 - pie - (len(grupos) - 1) * gg - (n - len(grupos)) * sep
    bh = max(24, min(56, libre // n))
    bw = max(240, min(560, w - 160))
    x = (w - bw) // 2
    out = []
    y = y0
    for k in grupos:
        for _ in range(k):
            out.append(pygame.Rect(x, y, bw, bh))
            y += bh + sep
        y += gg - sep
    return out

# ======================= ESTILO UNICO "BRASA Y BOSQUE" =======================
# Todas las pantallas de menu usan esta tabla: cambia un numero y cambia en todas.
UI = dict(
    panel=(22, 36, 28),
    oro=(255, 170, 60), oro_hi=(255, 220, 120), oro_lo=(150, 90, 20),
    brasa=(225, 110, 45), brasa_hi=(255, 160, 70), brasa_lo=(150, 60, 20),
    bosque=(45, 70, 55), bosque_hi=(77, 110, 85), bosque_lo=(24, 40, 30),
    texto=(235, 235, 225), ceniza=(205, 200, 185), humo=(120, 132, 122),
    alerta=(210, 60, 50), vida=(90, 210, 110), negro=(8, 12, 10),
)
_UI_BOLSA = ("00001110000", "00010001000", "00010001000", "01111111110", "01111111110", "01111111110",
             "01111111110", "01111111110", "01111111110", "01111111110", "00000000000")
_UI_RELOJ = ("00011111000", "00110001100", "01100100110", "01100100110", "11000100011", "11000111011",
             "11000000011", "01100000110", "01100000110", "00110001100", "00011111000")
_UI_LLAMA = ("...1...", "..11...", "..111..", ".1111.1", ".11111.", "1111111", "1111111", ".11111.", "..111..")


def _ui_iniciar():
    """Registra los iconos nuevos (bolsa para Tienda, reloj para Duracion) una sola vez."""
    if _SPRITES.get("ui_ok"):
        return
    _SPRITES["ui_ok"] = True
    try:
        ICONOS_EXTRA.setdefault("bolsa", _UI_BOLSA)
        ICONOS_EXTRA.setdefault("reloj", _UI_RELOJ)
    except Exception:
        pass


def _ui_fondo(pantalla, w, h):
    """Fondo comun: el Chaco fijo con chispas flotando."""
    import math
    pantalla.blit(fondo_marca(w, h), (0, 0))
    L = _SPRITES.get("ui_chispas")
    if L is None or L[0] != (w, h):
        rg = random.Random(7)
        L = [(w, h), [[rg.uniform(0, w), rg.uniform(0, h), rg.uniform(0, 6.28), rg.uniform(0.2, 0.7)]
                      for _ in range(28)]]
        _SPRITES["ui_chispas"] = L
    t = pygame.time.get_ticks() / 1000.0
    for c in L[1]:
        c[1] -= c[3]
        if c[1] < -4:
            c[1] = h + 4
            c[0] = random.uniform(0, w)
        a = 0.5 + 0.5 * math.sin(t * 2 + c[2])
        pantalla.fill((255, int(150 + 80 * a), int(40 + 40 * a)),
                      (int(c[0] + math.sin(t * 0.8 + c[2]) * 12), int(c[1]), 3, 3))


def _ui_panel(pantalla, r, activo=True):
    """Panel verde bosque con borde dorado, linea oscura interior y remaches."""
    o, oc = (UI["oro"], UI["oro_lo"]) if activo else ((120, 105, 70), (70, 60, 40))
    _cu_escalon(pantalla, r.inflate(6, 6), oc, 4)
    _cu_escalon(pantalla, r, o, 4)
    _cu_escalon(pantalla, r.inflate(-6, -6), UI["negro"], 3)
    ip = r.inflate(-12, -12)
    pantalla.blit(_cu_fondo_panel(ip.w, ip.h), ip)
    for rx, ry in ((r.x + 5, r.y + 5), (r.right - 6, r.y + 5), (r.x + 5, r.bottom - 6), (r.right - 6, r.bottom - 6)):
        _cu_remache(pantalla, rx, ry, UI["oro_hi"] if activo else (150, 140, 110))


def _ui_placa(pantalla, texto, cx, cy):
    """Titulo en placa de madera con huellas a los lados."""
    f = _fpx_menu(30)
    t = f.render(texto, False, (255, 241, 201))
    s = f.render(texto, False, (58, 28, 6))
    r = pygame.Rect(0, 0, t.get_width() + 150, 52)
    r.center = (cx, cy)
    pantalla.blit(_cu_madera(r.w, r.h), r)
    for sx in (r.x + 30, r.right - 30):
        pantalla.blit(_cu_icono("paw", (255, 217, 160), 2), (sx - 16, r.centery - 16))
    pantalla.blit(s, s.get_rect(center=(cx + 2, cy + 2)))
    pantalla.blit(t, t.get_rect(center=(cx, cy)))
    return r


def _ui_tecla(pantalla, x, cy, tipo, f):
    if tipo in ("esc", "enter"):
        t = f.render("ESC" if tipo == "esc" else "ENTER", False, (255, 255, 255))
        r = pygame.Rect(x, cy - 14, t.get_width() + 16, 28)
        _cu_boton_px(pantalla, r, (70, 74, 90), (140, 146, 170), (44, 47, 60), (18, 18, 24))
        pantalla.blit(t, t.get_rect(center=r.center))
        return r.right
    return _cu_tecla(pantalla, x, cy, tipo, f)


def _ui_barra(pantalla, w, h, teclas):
    """Barra de madera inferior con teclas dibujadas: [("ud", "Elegir"), ("enter", "Aceptar"), ("esc", "Volver")]."""
    f = _fpx_menu(14)
    tot = 0
    for tipo, lab in teclas:
        kw = 44 if tipo in ("lr", "ud") else f.size("ESC" if tipo == "esc" else "ENTER")[0] + 16
        tot += kw + 8 + f.size(lab)[0] + 22
    barra = pygame.Rect(0, h - 58, max(300, tot + 10), 44)
    barra.centerx = w // 2
    pantalla.blit(_cu_madera(barra.w, barra.h), barra)
    x = barra.x + 16
    for tipo, lab in teclas:
        xr = _ui_tecla(pantalla, x, barra.centery, tipo, f)
        t = f.render(lab, False, (255, 240, 205))
        pantalla.blit(t, (xr + 8, barra.centery - t.get_height() // 2))
        x = xr + 8 + t.get_width() + 22


def _ui_llama(pantalla, x, cy, col):
    for yy, fila in enumerate(_UI_LLAMA):
        for xx, v in enumerate(fila):
            if v == "1":
                pantalla.fill(col, (x + xx * 2, cy - 9 + yy * 2, 2, 2))


def _ui_keycap(pantalla, x, cy, txt, f):
    """Tecla dibujada con texto (Q, E, Clic izq., ...). Devuelve su borde derecho."""
    t = f.render(txt, False, (255, 255, 255))
    r = pygame.Rect(x + 2, cy - 13, max(26, t.get_width() + 14), 26)
    _cu_boton_px(pantalla, r, (70, 74, 90), (140, 146, 170), (44, 47, 60), (18, 18, 24))
    pantalla.blit(t, t.get_rect(center=(r.centerx, r.centery - 1)))
    return r.right + 4


def _ui_pestana(pantalla, r, texto, activa, hover, icono):
    """Pestana pixel art: activa = brasa con aro dorado y sube 2 px; hover = bosque claro."""
    rr = r.move(0, -2) if activa else r
    if activa:
        base, hi, lo, bor, ct = UI["brasa"], UI["brasa_hi"], UI["brasa_lo"], (58, 24, 8), (255, 255, 245)
        _cu_escalon(pantalla, rr.inflate(8, 8), UI["oro"], 3)
    elif hover:
        base, hi, lo, bor, ct = UI["bosque_hi"], (110, 150, 120), UI["bosque"], UI["negro"], UI["texto"]
    else:
        base, hi, lo, bor, ct = UI["bosque"], UI["bosque_hi"], UI["bosque_lo"], UI["negro"], UI["texto"]
    _cu_boton_px(pantalla, rr, base, hi, lo, bor)
    x = rr.x + 12
    try:
        pantalla.blit(_cu_icono(icono, UI["oro_hi"], 1), (x, rr.centery - 8))
        x += 24
    except Exception:
        pass
    tam = 22
    f = _fpx_menu(tam)
    while f.size(texto)[0] > rr.right - 8 - x and tam > 12:
        tam -= 1
        f = _fpx_menu(tam)
    tt, ts = f.render(texto, False, ct), f.render(texto, False, (20, 10, 4))
    tx = x + max(0, (rr.right - 8 - x - tt.get_width()) // 2)
    ty = rr.centery - tt.get_height() // 2
    pantalla.blit(ts, (tx + 1, ty + 1))
    pantalla.blit(tt, (tx, ty))


def _ui_flecha(pantalla, r, sentido, hover=False):
    """Boton cuadrado con flecha pixel. sentido: -1 izquierda, 1 derecha."""
    if hover:
        c = (UI["brasa"], UI["brasa_hi"], UI["brasa_lo"], (58, 24, 8))
    else:
        c = (UI["bosque"], UI["bosque_hi"], UI["bosque_lo"], UI["negro"])
    _cu_boton_px(pantalla, r, *c)
    cx, cy = r.center
    for k in range(4):
        hh = (4 - k) * 4
        x = cx - 6 + k * 3 if sentido > 0 else cx + 3 - k * 3
        pantalla.fill((255, 240, 200), (x, cy - hh // 2, 3, hh))


import math


def _ui_cuerpo_boton(pantalla, r, base, hi, lo, bor):
    """Cuerpo del boton con la misma estructura del menu principal (borde en escalon, bisel de 3 px)."""
    x, y, w, h = r
    _escalon_px(pantalla, x, y, w, h, bor, 2)
    _escalon_px(pantalla, x + 3, y + 3, w - 6, h - 6, base, 1)
    pantalla.fill(hi, (x + 6, y + 3, w - 12, 3))
    pantalla.fill(hi, (x + 3, y + 6, 3, h - 12))
    pantalla.fill(lo, (x + 6, y + h - 6, w - 12, 3))
    pantalla.fill(lo, (x + w - 6, y + 6, 3, h - 12))


def _ui_boton(pantalla, r, texto, sel=False, pres=False, icono=None, sub=None, sub_col=None,
              bloq=False, principal=False, llamas=None):
    """Boton pixel art comun. Seleccionado: brasa con aro dorado y sube 2 px. Presionado: se hunde 3 px."""
    _ui_iniciar()
    rr = r.copy()
    if pres:
        rr.y += 3
        rr.h -= 3
    elif sel:
        rr.y -= 2
    if bloq:
        base, hi, lo, bor, ct, cs = (60, 68, 62), (84, 94, 86), (38, 44, 40), UI["negro"], UI["humo"], UI["humo"]
    elif sel:
        base, hi, lo, bor, ct, cs = UI["brasa"], UI["brasa_hi"], UI["brasa_lo"], (58, 24, 8), (255, 255, 245), (255, 232, 205)
    elif principal:
        base, hi, lo, bor, ct, cs = (190, 90, 35), (235, 140, 60), (120, 50, 18), (58, 24, 8), (255, 250, 235), (255, 225, 190)
    else:
        base, hi, lo, bor, ct, cs = UI["bosque"], UI["bosque_hi"], UI["bosque_lo"], UI["negro"], UI["texto"], UI["ceniza"]
    _t = pygame.time.get_ticks()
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
    x = rr.x + 14
    ic = None
    nom = "lock" if bloq else icono
    if nom:
        try:
            ic = _icono_px(nom, ct, (30, 14, 6), b)
        except (KeyError, IndexError, TypeError):
            ic = None
    if ic is not None:
        pantalla.blit(ic, (x, rr.centery - ic.get_height() // 2))
        x += ic.get_width() + 14
    der = rr.right - 14
    if llamas is not None:
        enc = (255, 230, 120) if sel else UI["oro"]
        apag = (110, 50, 25) if sel else (70, 90, 76)
        for k in range(3):
            _ui_llama(pantalla, der - 58 + k * 20, rr.centery, enc if k < llamas else apag)
        der -= 66
    ancho = max(40, der - x)
    if sub:
        tam = max(14, min(24, int(rr.h * 0.30)))
    else:
        tam = max(14, min(26, int(rr.h * 0.40)))
        if principal:
            tam = min(34, int(tam * 1.25))
    f = _fpx_menu(tam)
    while f.size(texto)[0] > ancho and tam > 11:
        tam -= 1
        f = _fpx_menu(tam)
    tt = f.render(texto, False, ct)
    ts = f.render(texto, False, (20, 10, 4))
    if not sub:
        tx = x + max(0, (ancho - tt.get_width()) // 2)
        ty = rr.centery - tt.get_height() // 2
        pantalla.blit(ts, (tx + 1, ty + 1))
        pantalla.blit(tt, (tx, ty))
        return
    sam = max(12, tam - 7)
    fs = _fpx_menu(sam)
    maxl = 2 if rr.h >= 76 else 1
    while maxl == 1 and fs.size(sub)[0] > ancho and sam > 11:
        sam -= 1
        fs = _fpx_menu(sam)
    lin = _ajustar(sub, fs, ancho)[:maxl]
    th, sh = tt.get_height(), fs.get_height()
    ty = rr.centery - (th + 3 + len(lin) * sh) // 2
    pantalla.blit(ts, (x + 1, ty + 1))
    pantalla.blit(tt, (x, ty))
    for k, l in enumerate(lin):
        pantalla.blit(fs.render(l, False, sub_col or cs), (x, ty + th + 3 + k * sh))


def _ui_vecino(rects, sel, dx, dy):
    """Navegacion con flechas sobre una cuadricula de botones."""
    cx, cy = rects[sel].center
    mejor, mp = None, None
    for i, r in enumerate(rects):
        if i == sel:
            continue
        ox, oy = r.centerx - cx, r.centery - cy
        if dy:
            if oy * dy <= 0:
                continue
            p = abs(oy) + 0.6 * abs(ox)
        else:
            if ox * dx <= 0:
                continue
            p = abs(ox) + 2 * abs(oy)
        if mp is None or p < mp:
            mejor, mp = i, p
    if mejor is None:
        if dy:
            return 0 if dy > 0 else len(rects) - 1
        return sel
    return mejor


def _ui_rects_principal(w, h, n):
    """Menu principal: una columna de botones agrupados (Jugar y Modos / cuatro centrales / Como jugar y Salir)."""
    if n == 8:
        return _rects_menu(w, h, (2, 4, 2))
    return _rects_menu(w, h, (n,))


def _ui_dibujar_principal(pantalla, rects, opciones, sel, pres):
    _ui_iniciar()
    icos = {"Tienda": "bolsa"}
    for i in [j for j in range(len(rects)) if j != sel] + [sel]:
        op = opciones[i]
        _dibujar_boton_px(pantalla, rects[i], op, i == sel, i == pres, False, i, False, icos.get(op, op))
    _cursor_px(pantalla, rects[sel], pygame.time.get_ticks())


_AYUDA_COLS = (
    ((("BOMBERO", (
        (("Flechas",), "Moverse"),
        (("Clic izq.",), "Cortafuegos: frena el fuego"),
        (("Clic der.",), "Mochila: apaga una celda"),
        (("G",), "Manguera"),
        (("T",), "Torre"))),
      ("VETERINARIA", (
        (("W", "A", "S", "D"), "Moverse"),
        (("E",), "Recoger o soltar un animal"),
        (("X",), "Rastreo"),
        (("Q",), "Señal de auxilio"),
        (("K",), "Conocimiento silvestre"))))),
    ((("GENERAL", (
        (("P",), "Pausa"),
        (("Retroceso",), "Deshacer la última acción"),
        (("R",), "Reiniciar"),
        (("M",), "Silenciar la música"),
        (("O",), "Ajustes de audio"),
        (("N",), "Cuaderno (pausa)"))),
      ("OBJETIVO", "Apaga el incendio, conserva el mayor bosque posible y lleva los animales al refugio (zona verde)."))),
)


def _ui_ayuda(pantalla, lineas):
    """Pantalla 'Como jugar': dos columnas con secciones y teclas dibujadas."""
    w, h = pantalla.get_size()
    f, f_h = _fpx_menu(20), _fpx_menu(24)
    pw = max(360, min(980, w - 80))
    r = pygame.Rect((w - pw) // 2, 128, pw, max(200, h - 128 - 64))
    _ui_panel(pantalla, r)
    pantalla.set_clip(r.inflate(-24, -24))
    colw = (r.w - 90) // 2
    for c, secciones in enumerate(_AYUDA_COLS):
        x = r.x + 34 + c * (colw + 22)
        y = r.y + 24
        for titulo, filas in secciones:
            pantalla.blit(f_h.render(titulo, False, UI["oro"]), (x, y))
            pantalla.fill(UI["oro_lo"], (x, y + 26, colw, 3))
            y += 38
            if isinstance(filas, str):
                for parte in _ajustar(filas, f, colw):
                    pantalla.blit(f.render(parte, False, UI["texto"]), (x, y))
                    y += 24
                y += 12
                continue
            for teclas, texto in filas:
                xk = x
                for t in teclas:
                    xk = _ui_keycap(pantalla, xk, y + 12, t, f)
                lin = _ajustar(texto, f, colw - 140)
                for k, parte in enumerate(lin):
                    pantalla.blit(f.render(parte, False, UI["texto"]), (x + 140, y + 4 + k * 18))
                y += max(28, 18 * len(lin) + 10)
            y += 12
    pantalla.set_clip(None)
    fin = f.render(lineas[-1], False, UI["oro_hi"])
    pantalla.blit(fin, fin.get_rect(center=(w // 2, r.bottom + 22)))


def _ui_geo_lista(w, h, n):
    top = 108
    libre = h - top - 74 - 56
    gap = 12
    ch = max(54, min(88, (libre - 36 - (n - 1) * gap) // max(1, n)))
    bw = max(320, min(720, w - 160))
    x = (w - bw) // 2
    rects = [pygame.Rect(x, top + 18 + i * (ch + gap), bw, ch) for i in range(n)]
    panel = pygame.Rect(x - 24, top, bw + 48, n * ch + (n - 1) * gap + 36)
    return panel, rects


def _ui_dibujar_lista(pantalla, titulo, items, sel):
    w, h = pantalla.get_size()
    panel, rects = _ui_geo_lista(w, h, len(items))
    _ui_fondo(pantalla, w, h)
    _ui_placa(pantalla, titulo, w // 2, 54)
    _ui_panel(pantalla, panel)
    for i in [j for j in range(len(items)) if j != sel] + [sel]:
        it = items[i]
        _ui_boton(pantalla, rects[i], it["texto"], i == sel, False, it.get("icono"), it.get("sub"), None,
                  it.get("bloq", False), False, it.get("llamas"))
    _ui_barra(pantalla, w, h, [("ud", "Elegir"), ("enter", "Aceptar"), ("esc", "Volver")])


def _ui_elegir(pantalla, titulo, items, sel0=0):
    """Lista vertical de tarjetas. Devuelve el indice elegido, None (Esc) o 'salir' (cierra la ventana)."""
    w, h = pantalla.get_size()
    _, rects = _ui_geo_lista(w, h, len(items))
    sel = max(0, min(sel0, len(items) - 1))
    reloj = pygame.time.Clock()
    while True:
        elegido = None
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return "salir"
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    sonar("ui_volver")
                    return None
                elif e.key == pygame.K_UP:
                    sel = (sel - 1) % len(items); sonar("ui_mover")
                elif e.key == pygame.K_DOWN:
                    sel = (sel + 1) % len(items); sonar("ui_mover")
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    elegido = sel
            elif e.type == pygame.MOUSEMOTION:
                for i, r in enumerate(rects):
                    if r.collidepoint(e.pos):
                        if sel != i:
                            sonar("ui_mover")
                        sel = i
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                for i, r in enumerate(rects):
                    if r.collidepoint(e.pos):
                        sel = i
                        elegido = i
        if elegido is not None:
            if items[elegido].get("bloq"):
                sonar("ui_volver")
            else:
                sonar("ui_aceptar")
                return elegido
        _ui_dibujar_lista(pantalla, titulo, items, sel)
        pygame.display.flip()
        reloj.tick(30)


def _ui_rects_tienda(w, h, pers):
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


def _ui_dibujar_tienda(pantalla, d, pers, nombres, col, sel, msg, msg_ok):
    w, h = pantalla.get_size()
    _ui_fondo(pantalla, w, h)
    _ui_placa(pantalla, "Tienda de personalización", w // 2, 50)
    f_m = _fpx_menu(20)
    txt = "EcoMonedas: " + str(d.get("saldo", 0))
    tm = f_m.render(txt, False, (255, 241, 201))
    mon = pygame.Rect(0, 0, tm.get_width() + 60, 34)
    mon.center = (w // 2, 100)
    pantalla.blit(_cu_madera(mon.w, mon.h), mon)
    pantalla.blit(f_m.render(txt, False, (58, 28, 6)), tm.get_rect(center=(mon.centerx + 2, mon.centery + 2)))
    pantalla.blit(tm, tm.get_rect(center=mon.center))
    top = 128
    ancho = (w - 90) // 2
    alto = max(300, h - top - 78 - 30)
    f_n = _fpx_menu(22)
    for c, p in enumerate(pers):
        caja = pygame.Rect(30 + c * (ancho + 30), top, ancho, alto)
        _ui_panel(pantalla, caja, c == col)
        pantalla.blit(f_n.render(nombres[p], False, UI["oro"]), (caja.x + 24, caja.y + 22))
        n = len(SKINS[p])
        rh = max(40, min(60, (alto - 76) // n - 8))
        eq = skin_equipada(p, d)
        saldo = d.get("saldo", 0)
        for i, (nom, precio, _) in enumerate(SKINS[p]):
            r = pygame.Rect(caja.x + 24, caja.y + 56 + i * (rh + 8), caja.w - 48 - 160, rh)
            if i == eq:
                est_txt, est_col = "Equipada", UI["vida"]
            elif skin_comprada(p, i, d):
                est_txt, est_col = "Comprada", UI["ceniza"]
            else:
                est_txt = str(precio) + " EcoMonedas"
                est_col = UI["oro_hi"]
                if saldo < precio:
                    est_txt += "  (faltan " + str(precio - saldo) + ")"
                    est_col = (255, 120, 110)
            _ui_boton(pantalla, r, nom, i == sel[c] and c == col, False, None, est_txt, est_col)
            if i == sel[c] and c != col:
                pygame.draw.rect(pantalla, UI["oro_lo"], r.inflate(8, 8), 2)
        vent = pygame.Rect(caja.right - 24 - 148, caja.y + 56, 148, caja.h - 56 - 28)
        _cu_escalon(pantalla, vent.inflate(4, 4), UI["negro"], 3)
        _cu_escalon(pantalla, vent, UI["bosque_lo"], 3)
        tv = _fpx_menu(13).render("Vista previa", False, UI["ceniza"])
        pantalla.blit(tv, tv.get_rect(midtop=(vent.centerx, vent.y + 8)))
        _, spr = sprite_personaje(p, sel[c])
        k = max(1, min((vent.w - 16) // spr.get_width(), (vent.h - 44) // spr.get_height()))
        big = pygame.transform.scale(spr, (spr.get_width() * k, spr.get_height() * k))
        pantalla.blit(big, big.get_rect(center=(vent.centerx, vent.y + 28 + (vent.h - 28) // 2)))
    if msg:
        m = _fpx_menu(18).render(msg, False, UI["vida"] if msg_ok else UI["alerta"])
        pantalla.blit(m, m.get_rect(center=(w // 2, top + alto + 14)))
    _ui_barra(pantalla, w, h, [("lr", "Personaje"), ("ud", "Elegir"), ("enter", "Comprar / equipar"), ("esc", "Volver")])


def menu_principal(pantalla, fuente):
    # Pantalla de titulo. Devuelve True para jugar, False para salir.
    f_tit = _fpx_menu(52)
    f_sub = _fpx_menu(24)
    f_op = _fpx_menu(24)
    opciones = ["Jugar", "Modos especiales", "Centro de Análisis", "Cuaderno de Guardianes",
                "Salón de Guardianes", "Tienda", "Cómo jugar", "Salir"]
    ayuda_txt = [
        "Eres el bombero forestal de los Bosques de Yacuiba.",
        "Clic izquierdo: cortafuegos (frena el avance del fuego).",
        "Clic derecho: mochila de agua (apaga una celda en llamas).",
        "El fuego avanza solo. P: pausa.",
        "Retroceso: deshacer la última acción  |  R: reiniciar.",
        "Bombero: flechas.  Veterinaria: W A S D.  El modo se elige al pulsar Jugar.",
        "Veterinaria: E recoge o suelta un animal. Llévalos al refugio (zona verde).",
        "Meta: apagar el incendio y conservar el mayor bosque posible.",
        "M: silenciar la música.  |  O: ajustes de audio  |  N: Cuaderno (pausa).",
        "Bombero: G manguera, T torre.  Veterinaria: X rastreo, Q señal de auxilio, K conocimiento silvestre.",
        "Menú: Modos especiales, Tienda (skins con EcoMonedas) y dificultad de la IA en solitario.",
        "Pulsa cualquier tecla para volver.",
    ]
    w, h = pantalla.get_size()
    fondo = pygame.Surface((w, h))
    for y in range(h):
        t = y / h
        pygame.draw.line(fondo, (int(15 + 90 * t), int(40 - 10 * t), int(25 - 10 * t)), (0, y), (w, y))
    rects = _ui_rects_principal(w, h, len(opciones))
    reloj = pygame.time.Clock()
    sel = 0
    ayuda = False
    _pres = [None, 0]
    luci = [[random.uniform(0, w), random.uniform(0, h), random.uniform(0, 6.28), random.uniform(0.2, 0.8)]
            for _ in range(40)]

    def centrado(texto, fnt, col, y):
        s = fnt.render(texto, True, col)
        pantalla.blit(s, s.get_rect(center=(w // 2, y)))

    while True:
        accion = None
        if _pres[0] is not None and pygame.time.get_ticks() - _pres[1] >= 100:
            accion = _pres[0]; _pres[0] = None
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return False
            if ayuda:
                if e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                    ayuda = False
                continue
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    return False
                elif e.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                    cambiar_volumen(-0.1)
                elif e.key in (pygame.K_PLUS, pygame.K_KP_PLUS, pygame.K_EQUALS):
                    cambiar_volumen(0.1)
                elif e.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT):
                    sel = _ui_vecino(rects, sel, int(e.key == pygame.K_RIGHT) - int(e.key == pygame.K_LEFT),
                                     int(e.key == pygame.K_DOWN) - int(e.key == pygame.K_UP))
                    sonar("ui_mover")
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    accion = sel
            elif e.type == pygame.MOUSEMOTION:
                for i, r in enumerate(rects):
                    if r.collidepoint(e.pos):
                        if sel != i:
                            sonar("ui_mover")
                        sel = i
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                for i, r in enumerate(rects):
                    if r.collidepoint(e.pos):
                        sel = i
                        _pres[0] = i; _pres[1] = pygame.time.get_ticks()
        if accion is not None:
            sonar({"Jugar": "ui_jugar", "Tienda": "ui_tienda",
                   "Salir": "ui_salir"}.get(opciones[accion], "ui_aceptar"))
        if accion is not None and opciones[accion] == "Jugar":
            m = seleccionar_modo(pantalla, fuente)
            if m == "salir":
                return False
            if m is not None:
                k = seleccionar_nivel(pantalla, fuente)
                if k == "salir":
                    return False
                if k is not None:
                    NIVEL_SEL["i"] = k
                    MODO["ia"] = None if m == "dos" else m
                    MODO_ESP["id"] = None
                    return True
        if accion is not None:
            op = opciones[accion]
            if op == "Cómo jugar":
                ayuda = True
            elif op == "Salir":
                return False
            elif op == "Modos especiales":
                me = seleccionar_modo_especial(pantalla, fuente)
                if me == "salir":
                    return False
                if me is not None:
                    m = seleccionar_modo(pantalla, fuente)
                    if m == "salir":
                        return False
                    if m is not None:
                        k = 0 if me in ("record", "desafio") else seleccionar_nivel(pantalla, fuente)
                        if k == "salir":
                            return False
                        if k is not None:
                            NIVEL_SEL["i"] = k
                            MODO["ia"] = None if m == "dos" else m
                            MODO_ESP["id"] = me
                            if me == "record":
                                carrera_iniciar(MODO["ia"])
                            ok_ = True
                            if me == "desafio":
                                _dur = elegir_duracion(pantalla, fuente)
                                if _dur == "salir":
                                    return False
                                if _dur is None:
                                    ok_ = False; MODO_ESP["id"] = None
                                else:
                                    DESAFIO["min"] = _dur
                            if ok_:
                                return True
            elif op == "Salón de Guardianes":
                if salon(pantalla, fuente) == "salir":
                    return False
            elif op == "Cuaderno de Guardianes":
                if cuaderno(pantalla, fuente, desde_menu=True) == "salir":
                    return False
            elif op == "Tienda":
                if tienda(pantalla, fuente) == "salir":
                    return False
            elif op == "Centro de Análisis":
                if centro_analisis(pantalla, fuente) == "salir":
                    return False
            elif op in MAQUETAS:
                titulo_m, lineas_m = MAQUETAS[op]
                if pantalla_maqueta(pantalla, titulo_m, lineas_m) == "salir":
                    return False

        _dibujar_fondo_chaco(pantalla, pygame.time.get_ticks())
        import math
        _tm = pygame.time.get_ticks() / 1000.0
        for _l in luci:
            _l[1] -= _l[3]
            if _l[1] < -5:
                _l[1] = h + 5
                _l[0] = random.uniform(0, w)
            _a = 0.5 + 0.5 * math.sin(_tm * 2 + _l[2])
            pygame.draw.circle(pantalla, (255, int(150 + 80 * _a), int(40 + 40 * _a)),
                               (int(_l[0] + math.sin(_tm * 0.8 + _l[2]) * 14), int(_l[1])), 2)
        centrado("GUARDIANES DEL CHACO", f_tit, (90, 30, 10), 63)
        centrado("GUARDIANES DEL CHACO", f_tit, (255, 170, 60), 60); llamas_logo(pantalla, f_tit, w, 60)
        centrado("Gran Chaco boliviano - Tarija", f_sub, (230, 230, 230), 105)
        if ayuda:
            _ui_ayuda(pantalla, ayuda_txt)
        else:
            _ui_dibujar_principal(pantalla, rects, opciones, sel, _pres[0])
            centrado("Flechas + Enter, o usa el ratón", _fpx_menu(16), UI["ceniza"], h - 28)
        dibujar_barra_volumen(pantalla, 20, h - 46)
        pygame.display.flip()
        reloj.tick(30)


def color_riesgo(v):
    """0..255 -> azul (bajo) a amarillo a rojo (alto)."""
    t = v / 255.0
    if t < 0.5:
        u = t / 0.5
        return (int(60 + 195 * u), int(90 + 165 * u), int(220 - 220 * u))
    u = (t - 0.5) / 0.5
    return (255, int(255 - 255 * u), 0)

def calcular_vigia(n):
    """Lanza el Vigia (MPI+OpenMP) sobre output/juego_mapa.bin y devuelve
    (superficie con alpha del mapa de riesgo, lineas de informacion)."""
    if not os.path.exists("bin/vigia_hibrido"):
        r = subprocess.run(["docker", "exec", "-u", "mpiuser", "master", "bash", "-c",
            "cd /home/mpiuser/proyecto && mpicxx -std=c++17 -O2 -fopenmp -I src/common "
            "-o bin/vigia_hibrido src/parallel/vigia_hibrido.cpp < /dev/null"],
            capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            raise RuntimeError("no compila vigia_hibrido")
    cmd = (f"cd /home/mpiuser/proyecto && mpirun -np {VIGIA_PROCS} --hostfile infrastructure/hostfile "
           f"--map-by node ./bin/vigia_hibrido --mapa {MAPA_JUEGO} --sims {VIGIA_SIMS} {args_viento(nivel_actual())} "
           f"--pasos {VIGIA_PASOS} --hilos {VIGIA_HILOS} --salida {SALIDA_VIGIA} < /dev/null")
    t0 = perf_counter()
    r = subprocess.run(["docker", "exec", "-u", "mpiuser", "master", "bash", "-c", cmd],
                       capture_output=True, text=True, timeout=90)
    total = perf_counter() - t0
    if r.returncode != 0:
        raise RuntimeError("vigia fallo: " + (r.stderr.strip().splitlines() or ["?"])[-1])
    t_motor = None
    for linea in r.stdout.splitlines():
        if linea.startswith("RESULT"):
            m = re.search(r" t=([0-9.]+)", linea)
            if m:
                t_motor = float(m.group(1))
    if t_motor is None:
        raise RuntimeError("el Vigia no imprimio RESULT")
    datos = open(SALIDA_VIGIA, "rb").read()
    cab = datos[:40].split()
    w, h = int(cab[1]), int(cab[2])
    if cab[0] != b"P5" or w != n or h != n or len(datos) < n * n:
        raise RuntimeError("PGM del Vigia inesperado")
    pix = datos[-(n * n):]
    chica = pygame.Surface((n, n), pygame.SRCALPHA)
    for i in range(n * n):
        v = pix[i]
        if v:
            chica.set_at((i % n, i // n), (*color_riesgo(v), 150))
    sup = pygame.transform.scale(chica, (n * CELDA, n * CELDA))
    info = [f"{VIGIA_SIMS} sims, {VIGIA_PASOS} pasos",
            f"{VIGIA_PROCS} procs x {VIGIA_HILOS} hilos",
            f"Motor: {t_motor:.2f} s",
            f"Total: {total:.2f} s"]
    return sup, info


VIDA_MAX = 100
DANO_LLAMAS = 5          # por golpe, cada 600 ms sobre una celda en llamas
CURA_REFUGIO = 2         # por golpe, dentro del refugio
META_SALVOS, META_BOSQUE = 3, 40
CUENTA_RONDAS = 15                           # ticks de la cuenta regresiva (~30 s en critico)
TICK_MS = {"inicial": 3000, "avanzada": 2500, "critica": 2000}   # ritmo del fuego en tiempo real

TANQUE_BASE = 6              # cargas de agua del bombero
LIMITE_DESAFIO = 40          # Desafío: rondas máximas para cumplir la misión

def tanque_max():
    return TANQUE_BASE

TANQUE_G_BASE = 8            # cargas de la manguera (tanque propio, aparte de la mochila)

def tanque_g_max():
    return TANQUE_G_BASE
CD_CORTAFUEGO_MS = 4000     # recuperacion entre cortafuegos
RECARGA_MS = 1000           # 1 carga por segundo junto al rio
RIO_DIST = 2                # celdas de distancia al agua para recargar

CD_APOYO_MS = 15000        # recuperacion del apoyo de la veterinaria

def estado_apoyo(est):
    resto = CD_APOYO_MS - (pygame.time.get_ticks() - est["t_apoyo"])
    return "listo" if resto <= 0 else f"{resto / 1000:.0f}s"

def apoyo(est, ahora, avisar=True):
    """La veterinaria, a 2 celdas o menos del bombero, le da +2 de agua y +15 de vida."""
    if ahora - est["t_apoyo"] < CD_APOYO_MS:
        if avisar:
            est["msg"] = "Apoyo en recuperación"
        return False
    if (est["vx"] - est["bx"]) ** 2 + (est["vy"] - est["by"]) ** 2 > 4:
        if avisar:
            est["msg"] = "Acércate al bombero para apoyarlo"
        return False
    if est["agua_g"] / max(1, tanque_g_max()) < est["agua"] / max(1, tanque_max()):
        est["agua_g"] = min(tanque_g_max(), est["agua_g"] + 2)
    else:
        est["agua"] = min(tanque_max(), est["agua"] + 2)
    est["vida"]["b"] = min(VIDA_MAX, est["vida"]["b"] + 15)
    est["t_apoyo"] = ahora
    desbloquear(est, "manual:apoyo")
    equipo_vet_activar(est, "apoyo", [(est["bx"], est["by"])]); est["msg"] = "Apoyo: +2 agua y +15 vida al bombero"; decir(est, "v", "Toma agua. De nada, por cierto.", "importante")
    return True

def estado_cortafuego(est):
    resto = CD_CORTAFUEGO_MS - (pygame.time.get_ticks() - est["t_cf"])
    return "listo" if resto <= 0 else f"{resto / 1000:.1f}s"

DLG_DURACION_MS = 3500      # tiempo que dura un globo en pantalla
DLG_ESPERA_MS = 8000        # espera minima entre globos
DLG_REPITE_CRIT_MS = 20000  # un aviso critico no se repite antes de esto
DLG_COLA_MAX = 3
# Tipos de comentario que permite cada modo de dialogos del nivel
DLG_POLITICA = {"facil": {"critico", "importante", "educativo", "ocasional"},
                "medio": {"critico", "importante"},
                "dificil": {"critico"},
                "silencio": {"critico"}}

for _k, _v in {"facil": {"inicio", "final"}, "medio": {"inicio", "final"},
               "dificil": {"final"}, "silencio": {"inicio"}}.items():
    DLG_POLITICA[_k] |= _v

# Texto de inicio por nivel: (bombero, veterinaria o None). Se editan aqui.
INICIO_TXT = {
    "yacuiba": ("¡Buenos días, Yacuiba! Hoy el fuego se va a arrepentir de haber madrugado.",
                "Concéntrate. Hay animales que dependen de que no te pongas a bromear."),
    "aguarague": ("Serranía y viento en contra. Me gustan los retos.",
                  "Ojo con las laderas: el fuego sube más rápido de lo que crees."),
    "tarija": ("Mucho mapa y muchos focos. Esto ya no es entrenamiento.",
               "Prioricemos el refugio y repartámonos el terreno."),
    "gran_incendio": ("Todos a lo suyo. Hoy no hay bromas.", None),
    "yacuiba2": ("Otro día en Yacuiba y el monte sigue seco. Menos charla, más mochila.",
                 "Revisa el viento antes de cortar nada. Yo me ocupo de los animales."),
    "yacuiba3": ("Un río cerca y aun así el fuego avanza. Qué descortés.",
                 "Más focos que la última vez. Ve por los más cercanos al refugio."),
    "aguarague2": ("Laderas otra vez. El fuego sube y yo también.",
                   "El viento cambió de lado. No te confíes con los cortafuegos."),
    "aguarague3": ("Una quebrada, viento fuerte y poco margen. Me encanta.",
                   "Tenemos más animales que tiempo. Prioriza."),
    "tarija2": ("Valle abierto y focos por todos lados. Hoy se trabaja en serio.",
                "Repartámonos el mapa. Yo voy por los animales del fondo."),
    "tarija3": ("Cinco focos y viento fuerte. Sin bromas, de verdad.",
                "Refugio primero. Después lo demás."),
    "corazon": ("Nueve focos a la vez. Este es el corazón del incendio.",
                "Refugio primero. Después, los focos más grandes."),
}

def dialogos_inicio(est):
    return   # el inicio lo presenta cuadro_grande (intro_nivel)

def nuevo_dialogo():
    return dict(cola=[], actual=None, t_ini=0, t_ultimo=-99999, crit={})

def decir(est, quien, texto, tipo="ocasional", clave=None):
    """Encola un comentario. quien: 'b' (bombero) o 'v' (veterinaria).
    tipo: 'critico', 'importante', 'educativo' u 'ocasional'. Devuelve True si se encolo."""
    d = est["dlg"]
    if tipo not in DLG_POLITICA[nivel_actual()["dialogos"]]:
        return False
    ahora = pygame.time.get_ticks()
    clave = clave or texto
    if tipo == "critico":
        if ahora - d["crit"].get(clave, -99999) < DLG_REPITE_CRIT_MS:
            return False
        d["crit"][clave] = ahora
    else:
        if tipo in ("ocasional", "educativo") and (d["actual"] or d["cola"]):
            return False
        if len(d["cola"]) >= DLG_COLA_MAX:
            return False
    if any(c["texto"] == texto for c in d["cola"]):
        return False
    item = dict(quien=quien, texto=texto, tipo=tipo)
    if tipo == "critico":
        d["cola"].insert(0, item)
    else:
        d["cola"].append(item)
    return True

def _ajustar(texto, fnt, ancho):
    lineas, act = [], ""
    for p in texto.split():
        prueba = (act + " " + p).strip()
        if fnt.size(prueba)[0] <= ancho or not act:
            act = prueba
        else:
            lineas.append(act)
            act = p
    if act:
        lineas.append(act)
    return lineas

def dibujar_globo(pantalla, est, fnt, cam=(0, 0), vista=None):
    """Avanza la cola y dibuja el globo actual cerca del personaje que habla."""
    d = est["dlg"]
    ahora = pygame.time.get_ticks()
    if d["actual"] and ahora - d["t_ini"] >= DLG_DURACION_MS:
        d["actual"] = None
        d["t_ultimo"] = ahora
    if d["actual"] is None and d["cola"]:
        cab = d["cola"][0]
        if cab["tipo"] == "critico" or ahora - d["t_ultimo"] >= DLG_ESPERA_MS:
            d["actual"] = d["cola"].pop(0)
            d["t_ini"] = ahora
    a = d["actual"]
    if not a:
        return
    es_b = a["quien"] == "b"
    nombre = "Bombero" if es_b else "Veterinaria"
    col_n = (255, 170, 60) if es_b else (120, 220, 255)
    lineas = _ajustar(a["texto"], fnt, 230)
    sn = fnt.render(nombre, True, col_n)
    lh = fnt.get_linesize()
    ancho = max([sn.get_width()] + [fnt.size(l)[0] for l in lineas]) + 20
    alto = 12 + lh * (len(lineas) + 1)
    cx, cy = (est["bx"], est["by"]) if es_b else (est["vx"], est["vy"])
    px_, py_ = camara_a_pantalla(cx * CELDA + CELDA // 2, cy * CELDA, cam)
    limx, limy = vista if vista else (est["n"] * CELDA, est["n"] * CELDA)
    x = max(4, min(limx - ancho - 4, px_ - ancho // 2))
    y = py_ - alto - 14
    abajo = y < 4
    if abajo:
        y = py_ + CELDA + 14
    y = max(4, min(y, limy - alto - 4))
    rect = pygame.Rect(x, y, ancho, alto)
    pygame.draw.rect(pantalla, (45, 25, 70), rect, border_radius=6)
    pygame.draw.rect(pantalla, (200, 180, 240), rect, 2, border_radius=6)
    pygame.draw.rect(pantalla, (120, 95, 170), rect.inflate(-8, -8), 1, border_radius=4)
    tx = max(x + 10, min(x + ancho - 10, px_))
    if abajo:
        pts = [(tx - 6, y), (tx + 6, y), (tx, y - 10)]
    else:
        pts = [(tx - 6, y + alto), (tx + 6, y + alto), (tx, y + alto + 10)]
    pygame.draw.polygon(pantalla, (45, 25, 70), pts)
    pygame.draw.lines(pantalla, (200, 180, 240), False, pts, 2)
    pantalla.blit(sn, (x + 10, y + 6))
    for k, l in enumerate(lineas):
        pantalla.blit(fnt.render(l, True, (240, 240, 240)), (x + 10, y + 6 + lh * (k + 1)))

RET_BASE = {
    "b": ["................",
          "....RRRRRRRR....",
          "...RRRRRRRRRR...",
          "..RRRRRUURRRRR..",
          "..UUUUUUUUUUUU..",
          "...SSSSSSSSSS...",
          "...SSSSSSSSSS...",
          "...SSSSSSSSSS...",
          "...SSSSSSSSSS...",
          "...SSSSSSSSSS...",
          "...SSSSSSSSSS...",
          "...SSSSSSSSSS...",
          "....SSSSSSSS....",
          "..RRRRSSSSRRRR..",
          ".RRRRRRRRRRRRRR.",
          ".RRUURRRRRRUURR."],
    "v": ["................",
          "....HHHHHHHH....",
          "...HHHHHHHHHH...",
          "..HHHHHHHHHHHH..",
          "..HHGGGGGGGGHH..",
          "..HSSSSSSSSSSH..",
          "..HSSSSSSSSSSH..",
          "..HSSSSSSSSSSH..",
          "..HSSSSSSSSSSH..",
          "..HSSSSSSSSSSH..",
          "..HSSSSSSSSSSH..",
          "...HSSSSSSSSH...",
          "....SSSSSSSS....",
          "...GGWWSSWWGG...",
          ".GGGWWWWWWWWGGG.",
          ".GGGWWWWWWWWGGG."],
}
# Rasgos de cada expresion: (fila, columna) que se pintan de oscuro sobre la cara base
RET_EXPR = {
    "normal": [(6, 4), (6, 5), (6, 10), (6, 11), (8, 5), (9, 5), (8, 10), (9, 10),
               (11, 6), (11, 7), (11, 8), (11, 9)],
    "alegre": [(8, 4), (8, 5), (8, 6), (8, 9), (8, 10), (8, 11), (9, 4), (9, 6), (9, 9), (9, 11),
               (11, 5), (11, 10), (12, 6), (12, 7), (12, 8), (12, 9)],
    "preocupada": [(7, 4), (6, 5), (6, 6), (7, 11), (6, 10), (6, 9), (8, 5), (9, 5), (8, 10), (9, 10),
                   (11, 6), (11, 7), (11, 8), (11, 9), (12, 5), (12, 10)],
}

def retrato_pixel16(quien, expr="normal"):
    """Retrato pixel 16x16 (x6 = 96 px) con la paleta y la skin equipada del personaje."""
    pers = "bombero" if quien == "b" else "vet"
    i = SKIN_ACTUAL.get(pers, 0)
    if expr not in RET_EXPR:
        expr = "normal"
    pal = dict(PALETA_BOMBERO if quien == "b" else PALETA_VET)
    pal["H"] = (90, 55, 35)
    try:
        pal.update(SKINS[pers][i][2])
    except Exception:
        pass
    filas = [list(f) for f in RET_BASE["b" if quien == "b" else "v"]]
    for fila, col in RET_EXPR[expr]:
        filas[fila][col] = "K"
    return sprite_generico(f"ret:{pers}:{i}:{expr}", ["".join(f) for f in filas], pal, 6)

_RET_CACHE = {}
# Cabeza de cada chibi (filas 0-33, escala 1): columnas de ojos, cejas y boca para dibujar las expresiones.
_RET_CABEZA = {
    "bombero": {"alto": 34, "ojos": (10, 21), "cejas": ((9, 12), (19, 22)), "boca": (13, 18), "piel": (14, 28)},
    "vet": {"alto": 34, "ojos": (11, 22), "cejas": ((10, 13), (20, 23)), "boca": (15, 18), "piel": (15, 28)},
}
_RET_ESC = 3

def _ret_chibi(pers, i, expr):
    # Cabeza del chibi (con su skin) ampliada x3 y con la expresion dibujada encima.
    import sprites_chibi
    d = _RET_CABEZA[pers]
    cuerpo = sprites_chibi.construir(pers, {} if i == 0 else SKINS[pers][i][2])
    cab = cuerpo.subsurface((0, 0, cuerpo.get_width(), d["alto"])).copy()
    piel = tuple(cab.get_at(d["piel"]))[:3]
    osc, rojo, ceja = (60, 28, 24), (150, 40, 50), (70, 35, 25)
    c0, c1 = d["boca"]
    if expr == "alegre":
        for ox in d["ojos"]:
            for dx in (0, 1):
                cab.set_at((ox + dx, 28), osc)
                cab.set_at((ox + dx, 29), piel)
        for x in range(c0, c1 + 1):
            for y in (30, 31):
                cab.set_at((x, y), piel)
        cab.set_at((c0, 30), osc); cab.set_at((c1, 30), osc)
        for x in range(c0 + 1, c1):
            cab.set_at((x, 31), rojo)
    elif expr == "preocupada":
        (a1, b1), (a2, b2) = d["cejas"]
        for x in range(a1, b1 + 1):
            cab.set_at((x, 23 if x >= b1 - 1 else 24), ceja)
        for x in range(a2, b2 + 1):
            cab.set_at((x, 23 if x <= a2 + 1 else 24), ceja)
        for x in range(c0, c1 + 1):
            for y in (30, 31):
                cab.set_at((x, y), piel)
        for x in range(c0 + 1, c1):
            cab.set_at((x, 30), osc)
        cab.set_at((c0, 31), osc); cab.set_at((c1, 31), osc)
    return pygame.transform.scale(cab, (cab.get_width() * _RET_ESC, cab.get_height() * _RET_ESC))

def retrato(quien, expr="normal"):
    # Retrato del dialogo: la cabeza del chibi actual. Si algo falla, vuelve al retrato pixel viejo.
    pers = "bombero" if quien == "b" else "vet"
    i = SKIN_ACTUAL.get(pers, 0)
    if expr not in RET_EXPR:
        expr = "normal"
    clave = (pers, i, expr)
    img = _RET_CACHE.get(clave)
    if img is None:
        try:
            img = _ret_chibi(pers, i, expr)
        except Exception:
            img = retrato_pixel16(quien, expr)
        _RET_CACHE[clave] = img
    return img

_FONDO_RET = {}
def fondo_retrato(es_b, w, h):
    # Fondo del retrato: degradado con el color del personaje, brillo suave y borde fino.
    clave = (es_b, w, h)
    s = _FONDO_RET.get(clave)
    if s is not None:
        return s
    base = (255, 170, 60) if es_b else (120, 220, 255)
    top = (34, 20, 58)
    bot = tuple(int(base[k] * 0.30 + top[k] * 0.55) for k in range(3))
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(h):
        t = y / max(1, h - 1)
        c = tuple(int(top[k] + (bot[k] - top[k]) * t) for k in range(3))
        pygame.draw.line(s, c + (255,), (0, y), (w, y))
    brillo = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.circle(brillo, base + (55,), (w // 2, h // 2 + 6), int(min(w, h) * 0.46))
    s.blit(brillo, (0, 0))
    pygame.draw.rect(s, tuple(int(c * 0.6) for c in base) + (255,), (4, 4, w - 8, h - 8), 1, border_radius=4)
    mascara = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(mascara, (255, 255, 255, 255), (0, 0, w, h), border_radius=6)
    s.blit(mascara, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    _FONDO_RET[clave] = s
    return s

def expr_final(est):
    """Expresion de los retratos en el dialogo final segun el resultado."""
    if est.get("derrota"):
        return "preocupada"
    return "alegre" if (est.get("evaluacion") or {}).get("estrellas", 0) >= 2 else "normal"

def cuadro_grande(pantalla, paginas, fuente, expr="normal", fondo=None):
    """Cuadro de dialogo grande. paginas: lista de (quien, texto); quien: 'b', 'v' o None.
    Enter, espacio o clic avanzan. Bloquea mientras esta abierto (la partida queda en pausa)."""
    w, h = pantalla.get_size()
    if fondo is None:
        fondo = pantalla.copy()
    f_n = pygame.font.Font(None, 30)
    f_t = pygame.font.Font(None, 28)
    f_p = pygame.font.Font(None, 22)
    reloj = pygame.time.Clock()
    i = 0
    while i < len(paginas):
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.event.post(pygame.event.Event(pygame.QUIT))
                return
            if e.type == pygame.KEYDOWN and e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                sonar("ui_mover"); i += 1
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                sonar("ui_mover"); i += 1
        if i >= len(paginas):
            break
        quien, texto = paginas[i]
        pantalla.blit(fondo, (0, 0))
        caja = pygame.Rect(30, h - 220, w - 60, 175)
        pygame.draw.rect(pantalla, (0, 0, 0), caja.move(4, 5), border_radius=8)
        pygame.draw.rect(pantalla, (22, 36, 28), caja, border_radius=8)
        pygame.draw.rect(pantalla, (255, 170, 60), caja, 3, border_radius=8)
        pygame.draw.rect(pantalla, (90, 120, 95), caja.inflate(-14, -14), 1, border_radius=6)
        pygame.draw.line(pantalla, (255, 215, 150), (caja.x + 5, caja.y + 3), (caja.right - 6, caja.y + 3))
        pygame.draw.line(pantalla, (255, 215, 150), (caja.x + 3, caja.y + 5), (caja.x + 3, caja.bottom - 6))
        pygame.draw.line(pantalla, (120, 70, 20), (caja.x + 5, caja.bottom - 4), (caja.right - 6, caja.bottom - 4))
        pygame.draw.line(pantalla, (120, 70, 20), (caja.right - 4, caja.y + 5), (caja.right - 4, caja.bottom - 6))
        tx = caja.x + 24
        if quien:
            es_b = quien == "b"
            ret = pygame.Rect(caja.x + 24, caja.y + 22, 124, 112)
            pantalla.blit(fondo_retrato(es_b, ret.w, ret.h), ret)
            pygame.draw.rect(pantalla, (255, 170, 60) if es_b else (120, 220, 255), ret, 3, border_radius=6)
            ini = pygame.font.Font(None, 80).render("B" if es_b else "V", True,
                                                    (255, 170, 60) if es_b else (120, 220, 255))
            _im = retrato(quien, expr.get(quien, "normal") if isinstance(expr, dict) else expr)
            pantalla.blit(_im, _im.get_rect(midbottom=(ret.centerx, ret.bottom - 4)))
            pygame.draw.rect(pantalla, (255, 170, 60) if es_b else (120, 220, 255), ret, 3, border_radius=6)
            nom = f_n.render("Bombero" if es_b else "Veterinaria", True,
                             (255, 170, 60) if es_b else (120, 220, 255))
            pantalla.blit(nom, (ret.right + 20, caja.y + 18))
            tx = ret.right + 20
            ty = caja.y + 50
        else:
            ty = caja.y + 26
        for k, l in enumerate(_ajustar(texto, f_t, caja.right - tx - 24)):
            pantalla.blit(f_t.render(l, True, (240, 240, 240)), (tx, ty + 28 * k))
        pie = f_p.render(f"Enter: continuar  ({i + 1}/{len(paginas)})", True, (200, 190, 150))
        pantalla.blit(pie, (caja.right - pie.get_width() - 22, caja.bottom - 30))
        pygame.display.flip()
        reloj.tick(30)

def animales_nivel(niv):
    return niv["animales"]

def intro_nivel(pantalla, fuente, est):
    niv = nivel_actual()
    b, v = INICIO_TXT[niv["id"]]
    pag = [(None, f"{niv['nombre']}. Apaga el incendio, lleva los {animales_nivel(niv)} animales al refugio" + " y conserva el bosque."),
           ("b", b)]
    if v:
        pag.append(("v", v))
    cuadro_grande(pantalla, pag, fuente, expr={"b": "alegre", "v": "normal"}, fondo=fondo_intro(pantalla, est))
    est["tick"]["t_fin"] = pygame.time.get_ticks()

def paginas_final(est):
    ev = est.get("evaluacion") or {}
    if est.get("derrota"):
        p = [("v", "Tenemos que replegarnos. Lo intentaremos otra vez."),
             ("b", "Aprendimos algo. A la próxima apagamos más rápido.")]
    else:
        e, s, t = ev.get("estrellas", 0), ev.get("salvos", 0), ev.get("total", 0)
        b = ev.get("bosque", 0)
        if e >= 2:
            p = [("b", "¡Lo logramos! Ese fuego se fue con la cola entre las patas."),
                 ("v", f"{s} de {t} animales a salvo y {b}% del bosque. Nada mal.")]
        else:
            p = [("b", "Pudo ser mejor, pero seguimos en pie."),
                 ("v", f"{s} de {t} animales a salvo y {b}% del bosque. Hay que mejorar.")]
    if nivel_actual()["dialogos"] in ("dificil", "silencio"):
        p = p[:1]
    return p

def eventos_periodicos(est, pantalla, fuente):
    """Cuadro de final de mision y avisos de cooperacion. Se llama una vez por cuadro."""
    if est.pop("final_pend", False):
        registrar_salon(est)
        pausa_prev = est["tick"]["pausa"]
        est["tick"]["pausa"] = True
        cuadro_grande(pantalla, paginas_final(est), fuente, expr=expr_final(est))
        est["tick"]["pausa"] = pausa_prev
        return
    ahora = pygame.time.get_ticks()
    if ahora - est.get("t_ev", 0) < 1500:
        return
    est["t_ev"] = ahora
    if ahora - est.get("t_aislado", -99999) > 30000 and "aislado" in estados_fauna(est):
        if decir(est, "v", "Hay un animal aislado. Hay que llegar antes de que cierre el fuego.", "importante", "aislado"):
            est["t_aislado"] = ahora

def _aviso_vida(est, k):
    if est["vida"][k] >= 35 or est.get("derrota"):
        return
    if k == "b":
        decir(est, "v", "Estás hecho una brasa. Sal de ahí.", "critico", "vida_b")
    else:
        decir(est, "b", "Veterinaria, sal de ahí. Hay fuego cerca.", "critico", "vida_v")

MANGUERA_R = 4; MANGUERA_MAX = 4     # radio y focos maximos por uso (1 carga de agua por foco)
TORRE_R = 20                          # radio de vigilancia de la torre
RASTREO_R = 14                        # radio del rastreo animal
BOTIQUIN_R = 3                        # distancia para atender a un animal
ZONA_ALERTA = 10                      # celdas de fuego al refugio que disparan la alerta
CD_MANGUERA_MS = 8000; CD_TORRE_MS = 15000; CD_BOTIQUIN_MS = 8000
CD_RASTREO_MS = 10000; CD_SENAL_MS = 12000
CD_PROT_MS = 20000; DUR_PROT_MS = 6000   # proteccion termica: recuperacion y duracion
CD_CONOC_MS = 8000; CONOC_R = 4; DUR_FICHA_MS = 7000   # conocimiento silvestre: recuperacion, radio y tiempo de la ficha

AGUA_GOTAS = [(-1, -1), (1, -1), (0, -1.4), (-0.6, -0.4), (0.6, -0.4)]

def fx_nuevo(est, tipo, x, y, dur, col, extra=None):
    """Efecto visual temporal. x, y en celdas. Formato: [tipo, x, y, t0, dur, col, extra]."""
    est.setdefault("fx", []).append([tipo, x, y, pygame.time.get_ticks(), dur, col, extra])


def dibujar_fx(pantalla, est):
    import math
    ahora = pygame.time.get_ticks()
    est["fx"] = [f for f in est.get("fx", []) if ahora - f[3] < f[4]]
    for tipo, x, y, t0, dur, col, extra in est["fx"]:
        f = (ahora - t0) / dur
        cx, cy = int(x * CELDA + CELDA // 2), int(y * CELDA + CELDA // 2)
        if tipo == "onda":
            r = int(extra * CELDA * f)
            if r > 1:
                pygame.draw.circle(pantalla, col, (cx, cy), r, 2)
                if r > 8:
                    pygame.draw.circle(pantalla, col, (cx, cy), r - 5, 1)
        elif tipo == "agua":
            pygame.draw.circle(pantalla, col, (cx, cy), int(CELDA * (0.5 + f * 1.5)), 1)
            for dx, dy in extra:
                px = cx + int(dx * f * 10)
                py = cy + int(dy * f * 10 + 14 * f * f)
                pygame.draw.rect(pantalla, col, (px - 1, py - 1, 3, 3))
                pantalla.set_at((px - 1, py - 1), tuple(min(255, c + 80) for c in col))
            # vapor gris que sube al apagarse la celda
            if f > 0.35:
                g = (f - 0.35) / 0.65
                for k in range(4):
                    vx_ = cx + (k - 1.5) * 5 + int(math.sin(g * 4 + k) * 3)
                    vy_ = cy - 4 - int(26 * g) - k * 3
                    rad = 3 + int(5 * g) + k % 2
                    puff = pygame.Surface((rad * 2 + 2, rad * 2 + 2), pygame.SRCALPHA)
                    pygame.draw.circle(puff, (225, 230, 235, int(110 * (1 - g))), (rad + 1, rad + 1), rad)
                    pantalla.blit(puff, (int(vx_) - rad - 1, vy_ - rad - 1))
        elif tipo == "chorro":
            bx, by = extra
            sx, sy = int(bx * CELDA + CELDA // 2), int(by * CELDA + CELDA // 2)
            ddx, ddy = cx - sx, cy - sy
            dist = math.hypot(ddx, ddy) or 1.0
            ux, uy = ddx / dist, ddy / dist
            nx, ny = sx + int(ux * 9), sy + int(uy * 9)          # boquilla
            arco = min(18.0, dist * 0.18)
            vuelo = min(1.0, f / 0.35)
            if f < 0.9:
                # manguera: tubo amarillo con borde oscuro y boquilla metalica
                ax, ay = sx - int(ux * 8), sy - int(uy * 8) + 3
                pygame.draw.line(pantalla, (60, 45, 20), (ax, ay), (nx, ny), 4)
                pygame.draw.line(pantalla, (225, 175, 40), (ax, ay), (nx, ny), 2)
                pygame.draw.rect(pantalla, (60, 60, 70), (nx - 3, ny - 3, 7, 7))
                pygame.draw.rect(pantalla, (185, 190, 200), (nx - 2, ny - 2, 5, 5))
            if f < 0.85:
                # chorro: gotas en arco que fluyen de la boquilla al foco
                for k in range(16):
                    u = (f * 2.6 + k / 16.0) % 1.0
                    if u > vuelo:
                        continue
                    px = nx + (cx - nx) * u
                    py = ny + (cy - ny) * u - math.sin(u * math.pi) * arco
                    r = 2 if k % 4 else 1
                    c2 = (205, 240, 255) if k % 3 == 0 else col
                    pygame.draw.rect(pantalla, c2, (int(px) - r, int(py) - r, 2 * r + 1, 2 * r + 1))
            if f > 0.3:
                # salpicadura radial en el impacto
                g = (f - 0.3) / 0.7
                for k in range(10):
                    a = k * math.pi / 5 + 0.3
                    d = 3 + 12 * g
                    px = cx + int(math.cos(a) * d)
                    py = cy + int(math.sin(a) * d * 0.6) - int(10 * g * (1 - g))
                    pygame.draw.rect(pantalla, (200, 238, 255), (px, py, 2, 2))
                pygame.draw.circle(pantalla, col, (cx, cy), 3 + int(7 * g), 1)
        elif tipo == "destello":
            pygame.draw.circle(pantalla, col, (cx, cy), int(6 + 14 * f), 2)
            pygame.draw.circle(pantalla, col, (cx, cy), int(3 + 8 * f), 1)
            _d = int(4 + 12 * f)
            for _dx, _dy in ((_d, 0), (-_d, 0), (0, _d), (0, -_d)):
                pygame.draw.rect(pantalla, (255, 255, 230), (cx + _dx - 1, cy + _dy - 1, 3, 3))
        elif tipo == "estrellas":
            for k in range(6):
                ang = k * math.pi / 3 + f * 3
                d = 4 + 18 * f
                px = cx + int(math.cos(ang) * d)
                py = cy - int(math.sin(ang) * d) - int(10 * f)
                pygame.draw.rect(pantalla, col, (px - 2, py, 5, 1))
                pygame.draw.rect(pantalla, col, (px, py - 2, 1, 5))
                pantalla.set_at((px, py), (255, 255, 235))
        elif tipo == "tierra":
            for dx, dy in extra:
                px = cx + int(dx * f * 9)
                py = cy + int(dy * f * 9 + 10 * f * f)
                pygame.draw.rect(pantalla, col, (px, py, 2, 2))
        elif tipo == "corazones":
            for k in range(3):
                g = max(0.0, min(1.0, f * 1.3 - k * 0.15))
                if 0 < g < 1:
                    dibujar_corazon(pantalla, cx + (k - 1) * 9, cy - 6 - int(28 * g) - k * 3, col)
        elif tipo == "lupa":
            _qy = cy - 14 - int(16 * f)
            _q = ("#####", "#...#", "....#", "..##.", "..#..", ".....", "..#..")
            for _fi, _fila in enumerate(_q):
                for _ci, _ch in enumerate(_fila):
                    if _ch == "#":
                        pygame.draw.rect(pantalla, (40, 30, 10), (cx - 7 + _ci * 3 - 1, _qy + _fi * 3 - 1, 5, 5))
            for _fi, _fila in enumerate(_q):
                for _ci, _ch in enumerate(_fila):
                    if _ch == "#":
                        pygame.draw.rect(pantalla, col, (cx - 7 + _ci * 3, _qy + _fi * 3, 3, 3))
        elif tipo == "cura":
            py = cy - 8 - int(18 * f)
            pygame.draw.rect(pantalla, (20, 40, 25), (cx - 2, py - 5, 5, 11))
            pygame.draw.rect(pantalla, (20, 40, 25), (cx - 5, py - 2, 11, 5))
            pygame.draw.rect(pantalla, col, (cx - 1, py - 4, 3, 9))
            pygame.draw.rect(pantalla, col, (cx - 4, py - 1, 9, 3))
            pygame.draw.rect(pantalla, (230, 255, 235), (cx - 1, py - 4, 1, 3))
            pygame.draw.circle(pantalla, col, (cx, py), 8 + int(4 * f), 1)


def dibujar_corazon(pantalla, x, y, col, esc=1):
    """Corazon pixel art de 5x5 (esc = tamano del pixel). x, y = centro."""
    filas = (".#.#.", "#####", "#####", ".###.", "..#..")
    x0, y0 = x - 5 * esc // 2, y - 5 * esc // 2
    luz = tuple(min(255, c + 90) for c in col)
    for fi, fila in enumerate(filas):
        for ci, ch in enumerate(fila):
            if ch == "#":
                c = luz if (fi == 1 and ci == 1) else col
                pantalla.fill(c, (x0 + ci * esc, y0 + fi * esc, esc, esc))


def estado_hab(est, clave, cd):
    resto = cd - (pygame.time.get_ticks() - est.get(clave, -99999))
    return "listo" if resto <= 0 else f"{resto / 1000:.1f}s"

def _marcar(est, celdas, color, dur):
    fin = pygame.time.get_ticks() + dur
    est.setdefault("marcas", []).extend((x, y, color, fin) for x, y in celdas)

# ---- Equipo del bombero: mochila (clic der.), manguera (G), pulaski (cortafuegos), torre (T), traje termico (H). Solo visual ----
import math as _math
EQ_TORRE_ESTILO = "torre"        # "torre" (mini torre vigia) o "radio"
_EQ_OX, _EQ_OY, _EQ_W, _EQ_H = 24, 12, 81, 75      # lienzo mochila/manguera (origen = esquina del sprite)
_EX_OX, _EX_OY, _EX_W, _EX_H = 40, 20, 113, 95     # lienzo ancho: pulaski, torre, radio
_EQ_POSE = {"E": (1.0, 0.0), "NE": (0.8, -0.6), "SE": (0.8, 0.6)}
_EQ_DUR = {"G": 950, "mochila": 650, "cf": 600, "torre": 1500}
_EQ_CACHE = {}
_EQ = {"id": None, "eq": None, "pv": set(), "g": set(), "pc": set()}
_EQ_OUT, _EQ_HY, _EQ_HO, _EQ_HD, _EQ_HB = (14, 10, 20), (255, 206, 50), (232, 150, 24), (150, 22, 26), (255, 236, 130)
_EQ_NG, _EQ_NL, _EQ_NS = (84, 82, 96), (186, 196, 236), (46, 44, 56)
_EQ_PIEL, _EQ_PIEL2 = (252, 210, 176), (255, 228, 198)
_EQ_AZ, _EQ_AZK, _EQ_AZP, _EQ_VENT = (30, 112, 236), (130, 195, 255), (20, 76, 196), (24, 34, 60)
_EQ_CORREA, _EQ_CORREA2 = (46, 66, 120), (90, 120, 190)
_EQ_WH, _EQ_WL, _EQ_WM, _EQ_WD, _EQ_CY = (235, 238, 252), (130, 195, 255), (62, 152, 255), (20, 76, 196), (130, 235, 255)
_EQ_MAD, _EQ_MAD2 = (176, 124, 84), (110, 72, 44)
_EQ_TIERRA = ((150, 105, 80), (110, 76, 56), (190, 140, 100))
_EQ_ORG, _EQ_ORO = (255, 140, 0), (255, 220, 80)
_EQ_LLAMA = ["...o..", "..oo..", ".ooyo.", ".oyyo.", "ooyyoo", "oyyyyo", "oyyyyo", ".oooo."]


def _eq_pincel(s, ox, oy):
    def blk(x, y, w, h, col):
        s.fill(col, (int(round(x)) + ox, int(round(y)) + oy, w, h))

    def pts(p0, p1):
        n = int(max(abs(p1[0] - p0[0]), abs(p1[1] - p0[1]))) + 1
        return [(p0[0] + (p1[0] - p0[0]) * i / max(1, n - 1), p0[1] + (p1[1] - p0[1]) * i / max(1, n - 1)) for i in range(n)]
    return blk, pts


def _eq_capas(tipo, pose, nivel, izq):
    """Capas (atras, frente) de la mochila o la manguera; se dibujan una vez y se cachean."""
    clave = (tipo, pose, nivel, izq)
    if clave in _EQ_CACHE:
        return _EQ_CACHE[clave]
    atras = pygame.Surface((_EQ_W, _EQ_H), pygame.SRCALPHA)
    frente = pygame.Surface((_EQ_W, _EQ_H), pygame.SRCALPHA)

    def blk(s, x, y, w, h, col):
        s.fill(col, (int(round(x)) + _EQ_OX, int(round(y)) + _EQ_OY, w, h))

    def pts(p0, p1):
        n = int(max(abs(p1[0] - p0[0]), abs(p1[1] - p0[1]))) + 1
        return [(p0[0] + (p1[0] - p0[0]) * i / max(1, n - 1), p0[1] + (p1[1] - p0[1]) * i / max(1, n - 1)) for i in range(n)]

    def poly(path):
        o = []
        for a, b in zip(path, path[1:]):
            o += pts(a, b)
        return o

    def tubo(path, w):
        P = poly(path)
        for x, y in P:
            blk(frente, x - w // 2 - 1, y - w // 2 - 1, w + 2, w + 2, _EQ_OUT)
        for x, y in P:
            blk(frente, x - w // 2, y - w // 2, w, w, _EQ_HY)
        for x, y in P:
            blk(frente, x, y - w // 2, 1, 1, _EQ_HB)
        for i, (x, y) in enumerate(P):
            if i % 6 == 3:
                blk(frente, x - 1, y - 1, 3, 3, _EQ_HO)

    def lanza(p0, p1, g):
        for x, y in pts(p0, p1):
            blk(frente, x - g // 2 - 1, y - g // 2 - 1, g + 2, g + 2, _EQ_OUT)
        for x, y in pts(p0, p1):
            blk(frente, x - g // 2, y - g // 2, g, g, _EQ_NG)
        for x, y in pts((p0[0], p0[1] - 1), (p1[0], p1[1] - 1)):
            blk(frente, x, y, 1, 1, _EQ_NL)

    def manos(gx, gy):
        hx, hy = 8, 42
        blk(frente, gx - 3, gy - 3, 6, 6, _EQ_OUT); blk(frente, gx - 2, gy - 2, 4, 4, _EQ_PIEL); blk(frente, gx - 2, gy - 2, 1, 1, _EQ_PIEL2)
        blk(frente, hx - 3, hy - 3, 6, 6, _EQ_OUT); blk(frente, hx - 2, hy - 2, 4, 4, _EQ_PIEL); blk(frente, hx - 2, hy - 2, 1, 1, _EQ_PIEL2)

    v = _EQ_POSE[pose]; gx, gy = 25, 41
    if tipo == "mochila":
        x0, x1, y0, y1 = 1, 31, 33, 47
        blk(atras, x0 + 2, y0, x1 - x0 - 3, y1 - y0 + 1, _EQ_OUT); blk(atras, x0, y0 + 2, x1 - x0 + 1, y1 - y0 - 3, _EQ_OUT)
        blk(atras, x0 + 3, y0 + 1, x1 - x0 - 5, y1 - y0 - 1, _EQ_AZ); blk(atras, x0 + 1, y0 + 3, x1 - x0 - 1, y1 - y0 - 5, _EQ_AZ)
        blk(atras, x0 + 3, y0 + 1, x1 - x0 - 5, 2, _EQ_AZK); blk(atras, x0 + 3, y1 - 2, x1 - x0 - 5, 2, _EQ_AZP)
        blk(atras, x0 + 1, y0 + 4, 2, 5, _EQ_AZK)
        blk(atras, 27, 36, 5, 10, _EQ_OUT); blk(atras, 28, 37, 3, 8, _EQ_VENT)       # ventanilla de nivel
        if nivel > 0:
            blk(atras, 28, 45 - nivel, 3, nivel, _EQ_WL); blk(atras, 28, 45 - nivel, 1, 1, _EQ_WH)
        for xx in (10, 22):                                                           # correas
            blk(frente, xx - 1, 33, 4, 11, _EQ_OUT); blk(frente, xx, 33, 2, 10, _EQ_CORREA); blk(frente, xx, 33, 1, 1, _EQ_CORREA2)
            blk(frente, xx - 1, 41, 4, 3, _EQ_OUT); blk(frente, xx, 42, 2, 1, _EQ_HY)
        tubo([(31, 36), (33, 41), (30, 45), (28, 43), (gx, gy)], 2)
        tx, ty = gx + v[0] * 13, gy + v[1] * 13
        lanza((gx, gy), (tx, ty), 2)
        ex, ey = tx + v[0] * 2, ty + v[1] * 2
        blk(frente, ex - 1, ey - 1, 3, 3, _EQ_OUT); blk(frente, ex, ey, 1, 1, (255, 120, 60))
        manos(gx, gy)
    else:
        cx, cy = 4, 43                                                                # carrete en la cadera
        for r_, c_ in ((6, _EQ_OUT), (5, _EQ_HD), (4, _EQ_HY), (3, _EQ_HO), (2, _EQ_HY), (1, _EQ_OUT)):
            for j in range(-r_, r_ + 1):
                for i in range(-r_, r_ + 1):
                    if i * i + j * j <= r_ * r_ + 1:
                        blk(frente, cx + i, cy + j, 1, 1, c_)
        blk(frente, cx - 2, cy - 3, 1, 1, _EQ_HB); blk(frente, cx - 3, cy - 2, 1, 1, _EQ_HB)
        tubo([(8, 44), (14, 46), (21, 45), (gx, gy)], 3)
        tx, ty = gx + v[0] * 9, gy + v[1] * 9
        lanza((gx, gy), (tx, ty), 3)
        ex, ey = tx + v[0] * 2, ty + v[1] * 2
        blk(frente, ex - 2, ey - 3, 5, 7, _EQ_OUT); blk(frente, ex - 1, ey - 2, 3, 5, _EQ_HY); blk(frente, ex - 1, ey - 2, 1, 1, _EQ_HB)
        manos(gx, gy)
    if izq:
        atras = pygame.transform.flip(atras, True, False); frente = pygame.transform.flip(frente, True, False)
    _EQ_CACHE[clave] = (atras, frente)
    return _EQ_CACHE[clave]


def _eq_extra_capa(clave):
    """Capas del lienzo ancho: ('pulaski', pose, izq), ('torre',) o ('radio',). Devuelve (atras, frente)."""
    if clave in _EQ_CACHE:
        return _EQ_CACHE[clave]
    atras = pygame.Surface((_EX_W, _EX_H), pygame.SRCALPHA)
    frente = pygame.Surface((_EX_W, _EX_H), pygame.SRCALPHA)
    blk_a, _ = _eq_pincel(atras, _EX_OX, _EX_OY)
    blk, pts = _eq_pincel(frente, _EX_OX, _EX_OY)

    def mano(x, y):
        blk(x - 3, y - 3, 6, 6, _EQ_OUT); blk(x - 2, y - 2, 4, 4, _EQ_PIEL); blk(x - 2, y - 2, 1, 1, _EQ_PIEL2)
    if clave[0] == "pulaski":
        pose = clave[1]; gx, gy = 25, 41
        p1, hx, hy = ((36, 13), 36, 12) if pose == "alto" else ((35, 52), 36, 54)
        P = pts((gx, gy), p1)
        for x, y in P:
            blk(x - 2, y - 2, 5, 5, _EQ_OUT)
        for x, y in P:
            blk(x - 1, y - 1, 3, 3, _EQ_MAD)
        for x, y in P:
            blk(x + 1, y, 1, 1, _EQ_MAD2)
        blk(hx - 5, hy - 3, 11, 6, _EQ_OUT); blk(hx - 4, hy - 2, 9, 4, _EQ_NG); blk(hx - 4, hy - 2, 9, 1, _EQ_NL); blk(hx + 3, hy - 2, 2, 4, _EQ_NS)
        mano(gx, gy); mano(8, 42)
    elif clave[0] == "torre":
        tx = -27
        for lx in (tx, tx + 16):
            blk_a(lx, 16, 2, 36, _EQ_OUT); blk_a(lx, 16, 1, 36, _EQ_MAD)
        for yy in (30, 42):
            blk_a(tx, yy, 18, 2, _EQ_OUT); blk_a(tx + 1, yy, 16, 1, _EQ_MAD)
        for k in range(10):
            blk_a(tx + 2 + k, 30 + k, 1, 1, _EQ_MAD2); blk_a(tx + 16 - k, 30 + k, 1, 1, _EQ_MAD2)
        blk_a(tx - 3, 8, 24, 9, _EQ_OUT); blk_a(tx - 2, 9, 22, 7, _EQ_MAD); blk_a(tx + 1, 11, 16, 3, (120, 200, 255)); blk_a(tx + 1, 11, 16, 1, (235, 245, 255))
        blk_a(tx - 5, 3, 28, 6, _EQ_OUT); blk_a(tx - 4, 4, 26, 4, (200, 40, 40)); blk_a(tx - 4, 4, 26, 1, (240, 96, 76))
        blk_a(tx + 8, -8, 1, 12, _EQ_OUT); blk_a(tx + 9, -8, 6, 4, _EQ_ORG); blk_a(tx + 9, -8, 6, 1, _EQ_ORO)
    elif clave[0] == "radio":
        x, y = 27, 33
        blk(x + 1, y - 9, 1, 9, _EQ_OUT); blk(x + 1, y - 9, 1, 1, (255, 120, 60))
        blk(x - 2, y - 1, 7, 11, _EQ_OUT); blk(x - 1, y, 5, 9, _EQ_NS); blk(x, y + 1, 3, 2, (90, 230, 120))
        blk(x, y + 5, 3, 1, _EQ_NG); blk(x, y + 7, 3, 1, _EQ_NG)
        mano(25, 41)
    if clave[0] == "pulaski" and clave[2]:
        atras = pygame.transform.flip(atras, True, False); frente = pygame.transform.flip(frente, True, False)
    _EQ_CACHE[clave] = (atras, frente)
    return _EQ_CACHE[clave]


def equipo_activar(est, tipo, obj):
    """Muestra el equipo ('G', 'mochila', 'cf' o 'torre') con las celdas obj como objetivo."""
    if not obj:
        return
    _equipo_est(est)
    _EQ["eq"] = {"tipo": tipo, "t0": pygame.time.get_ticks(), "dur": _EQ_DUR.get(tipo, 650), "obj": list(obj), "f": 0.0}
    _EQ["pv"].update(obj)
    if tipo == "G":
        _EQ["g"].update(obj)


def _equipo_est(est):
    if _EQ["id"] != id(est):
        _EQ["id"] = id(est); _EQ["eq"] = None; _EQ["pv"] = set(); _EQ["g"] = set(); _EQ["pc"] = set()


def equipo_preparar(est, ahora):
    """Detecta acciones nuevas (APAGAR o CORTAFUEGO, del jugador o la IA) y devuelve el equipo activo o None."""
    _equipo_est(est)
    act = {(x, y) for t, x, y in est["pend"] if t == "APAGAR"}
    nuevos = act - _EQ["pv"]
    _EQ["pv"] = set(act)
    _EQ["g"] &= act
    actc = {(x, y) for t, x, y in est["pend"] if t == "CORTAFUEGO"}
    nuevoc = actc - _EQ["pc"]
    _EQ["pc"] = set(actc)
    libre = not est.get("ver_eval") and not est.get("derrota")
    bx, by = est["bx"], est["by"]
    if nuevos and libre:
        c = min(nuevos, key=lambda p: (p[0] - bx) ** 2 + (p[1] - by) ** 2)
        _EQ["eq"] = {"tipo": "mochila", "t0": ahora, "dur": _EQ_DUR["mochila"], "obj": [c], "f": 0.0}
    if nuevoc and libre:
        c = min(nuevoc, key=lambda p: (p[0] - bx) ** 2 + (p[1] - by) ** 2)
        _EQ["eq"] = {"tipo": "cf", "t0": ahora, "dur": _EQ_DUR["cf"], "obj": [c], "f": 0.0}
    eq = _EQ["eq"]
    if not eq:
        return None
    f = (ahora - eq["t0"]) / eq["dur"]
    if f >= 1:
        _EQ["eq"] = None
        return None
    eq["f"] = f
    return eq


def _eq_pose(eq, spx, spy):
    tx = sum(x * CELDA + CELDA // 2 for x, y in eq["obj"]) / len(eq["obj"])
    ty = sum(y * CELDA + CELDA // 2 for x, y in eq["obj"]) / len(eq["obj"])
    dx, dy = tx - (spx + 16), ty - (spy + 41)
    izq = dx < 0
    a = _math.atan2(dy, abs(dx) or 0.001)
    return izq, ("NE" if a < -0.4 else ("SE" if a > 0.4 else "E"))


def _eq_punta(tipo, pose, izq, spx, spy):
    v = _EQ_POSE[pose]; L = 17 if tipo == "mochila" else 14
    lx, ly = 25 + v[0] * L, 41 + v[1] * L
    if izq:
        lx = 32 - lx
    return spx + lx, spy + ly


def _eq_alfa(f):
    return 255 if 0.12 <= f <= 0.8 else int(255 * (f / 0.12 if f < 0.12 else (1 - f) / 0.2))


def _eq_extra(pantalla, eq, est, spx, spy, ahora, capa):
    """Pulaski (cortafuegos) y torre de vigilancia / radio (T)."""
    tipo, f = eq["tipo"], eq["f"]
    a = max(0, min(255, _eq_alfa(f)))
    if tipo == "cf":
        izq = (eq["obj"][0][0] * CELDA + CELDA // 2) < spx + 16
        pose = "alto" if f < 0.4 else "golpe"
        if capa == "frente":
            s = _eq_extra_capa(("pulaski", pose, izq))[1]
            s.set_alpha(a); pantalla.blit(s, (spx - _EX_OX, spy - _EX_OY))
        elif capa == "agua" and f >= 0.4:                                            # tierra que salta
            g = (f - 0.4) / 0.6
            x0 = spx + (-4 if izq else 36); y0 = spy + 52
            for i, (vx, vy) in enumerate(((-0.9, -1.6), (0.1, -2.2), (0.9, -1.5), (1.6, -2.6), (1.9, -0.9), (-1.7, -2.0), (2.4, -1.8), (1.2, -3.1))):
                sg = -1 if izq else 1
                pygame.draw.rect(pantalla, _EQ_TIERRA[i % 3], (int(x0 + sg * vx * g * 10), int(y0 + vy * g * 10 + 14 * g * g), 2, 2))
        return
    # torre
    estilo = EQ_TORRE_ESTILO
    if capa == "atras" and estilo == "torre":
        s = _eq_extra_capa(("torre",))[0]
        s.set_alpha(a); pantalla.blit(s, (spx - _EX_OX, spy - _EX_OY))
    elif capa == "frente" and estilo == "radio":
        s = _eq_extra_capa(("radio",))[1]
        s.set_alpha(a); pantalla.blit(s, (spx - _EX_OX, spy - _EX_OY))
    elif capa == "agua" and 0.1 <= f <= 0.85:
        if estilo == "radio":
            cx, cy = spx + 28, spy + 24
            r = 4 + ((ahora // 110) % 3) * 3
            pygame.draw.arc(pantalla, _EQ_ORG, (cx - r, cy - r, 2 * r, 2 * r), 0.3, 2.8, 1)
        else:
            cx, cy = spx - 18, spy + 12                                               # rayos desde la cabina
            for k, ang in enumerate((-0.35, 0.0, 0.35)):
                for i in range(6):
                    d = 10 + ((i * 11 + ahora * 0.04 + k * 7) % 66)
                    pygame.draw.rect(pantalla, _EQ_ORO if i % 2 else _EQ_ORG,
                                     (int(cx + _math.cos(ang) * d), int(cy + _math.sin(ang) * d), 2, 2))


def equipo_dibujar(pantalla, eq, est, spx, spy, ahora, capa):
    """capa: 'atras' (antes del sprite), 'frente' o 'agua' (despues del sprite)."""
    tipo, f = eq["tipo"], eq["f"]
    if tipo in ("cf", "torre"):
        _eq_extra(pantalla, eq, est, spx, spy, ahora, capa)
        return
    izq, pose = _eq_pose(eq, spx, spy)
    if capa != "agua":
        nivel = max(0, min(8, int(round(8 * est["agua"] / max(1, tanque_max())))))
        atras, frente = _eq_capas(tipo, pose, nivel, izq)
        s = atras if capa == "atras" else frente
        s.set_alpha(max(0, min(255, _eq_alfa(f))))
        pantalla.blit(s, (spx - _EQ_OX, spy - _EQ_OY))
        return
    if f > 0.86:
        return
    p0 = _eq_punta(tipo, pose, izq, spx, spy)
    vuelo = min(1.0, f / 0.28)
    fino = tipo == "mochila"
    for (x, y) in eq["obj"]:
        p1 = (x * CELDA + CELDA // 2, y * CELDA + CELDA // 2)
        d = _math.hypot(p1[0] - p0[0], p1[1] - p0[1]) or 1.0
        if fino:                                                                      # punteria: linea punteada y mira
            for i in range(1, int(d // 4)):
                u = i * 4 / d
                pantalla.set_at((int(p0[0] + (p1[0] - p0[0]) * u), int(p0[1] + (p1[1] - p0[1]) * u)), (255, 255, 255))
            pygame.draw.circle(pantalla, (255, 255, 255), (int(p1[0]), int(p1[1])), 7, 1)
            for k in (-2, -1, 1, 2):
                pantalla.set_at((int(p1[0]) + k, int(p1[1])), (255, 255, 255)); pantalla.set_at((int(p1[0]), int(p1[1]) + k), (255, 255, 255))
            pantalla.set_at((int(p1[0]), int(p1[1])), (255, 80, 80))
        else:                                                                         # corchetes cian sobre cada foco
            for sx in (-1, 1):
                for sy in (-1, 1):
                    bx_, by_ = int(p1[0]) + sx * 7, int(p1[1]) + sy * 8
                    for k in range(3):
                        pantalla.set_at((bx_ - sx * k, by_), _EQ_CY); pantalla.set_at((bx_, by_ - sy * k), _EQ_CY)
        arco = min(4.0, d * 0.08) if fino else min(12.0, d * 0.22)
        n = 14 if fino else 18
        for i in range(n):
            u = (i / n + ahora * (0.004 if fino else 0.0035)) % 1.0
            if u > vuelo:
                continue
            qx = p0[0] + (p1[0] - p0[0]) * u
            qy = p0[1] + (p1[1] - p0[1]) * u - _math.sin(u * _math.pi) * arco
            s = 2 if (fino or i % 3) else 3
            pygame.draw.rect(pantalla, _EQ_WD, (int(qx) + 1, int(qy) + 1, s, s))
            pygame.draw.rect(pantalla, _EQ_WH if i % 4 == 0 else (_EQ_WL if i % 2 else _EQ_WM), (int(qx), int(qy), s, s))
        if f > 0.25:
            g = min(1.0, (f - 0.25) / 0.5)
            for k in range(8):
                ang = k * _math.pi / 4 + ahora * 0.004
                r = 3 + 8 * g * (0.6 + 0.4 * (k % 2))
                pygame.draw.rect(pantalla, _EQ_WH if k % 2 else _EQ_WL, (int(p1[0] + _math.cos(ang) * r), int(p1[1] + _math.sin(ang) * r * 0.6), 2, 2))


def equipo_traje_termico(est, ahora):
    """Sprite del bombero con traje plateado (destello blanco en los primeros 250 ms). Devuelve (nombre, sprite)."""
    flash = ahora - est.get("t_prot", -99999) < 250
    clave = "termico_f" if flash else "termico"
    if clave not in _SPRITES:
        import sprites_chibi
        skin = {"R": (250, 240, 225), "U": (255, 255, 235)} if flash else {"R": (130, 142, 162), "U": (255, 196, 80)}
        _SPRITES[clave] = sprites_chibi.construir("bombero", skin)
    return "bombero:" + clave, _SPRITES[clave]


def equipo_termico_dibujar(pantalla, est, spx, spy, ahora):
    """Aura dorada y llamas que pasan por delante de las botas mientras dura la proteccion termica."""
    if ahora >= est.get("t_prot_fin", 0):
        return
    cx, cy = spx + 16, spy + 30
    p = int(2 * _math.sin(ahora / 150))
    pygame.draw.ellipse(pantalla, _EQ_ORO, (cx - 31 - p - 3, cy - 38 - p - 3, 2 * (31 + p + 3), 2 * (38 + p + 3)), 1)
    pygame.draw.ellipse(pantalla, (255, 130, 20), (cx - 31 - p, cy - 38 - p, 2 * (31 + p), 2 * (38 + p)), 2)
    for k in range(4):                                                                # destellos
        an = ahora / 400 + k * _math.pi / 2
        qx, qy = int(cx + _math.cos(an) * 40), int(cy + _math.sin(an) * 46)
        pygame.draw.rect(pantalla, (255, 255, 235), (qx - 2, qy, 5, 1)); pygame.draw.rect(pantalla, (255, 255, 235), (qx, qy - 2, 1, 5))
    n = est["n"]
    if est["estado"][est["by"] * n + est["bx"]] == 2:                                 # cruza llamas
        for i, (dx, e) in enumerate(((-12, 2), (8, 2), (30, 2), (46, 2), (-24, 1))):
            alt = 1 if (ahora // 120 + i) % 2 else 0
            bx0, by0 = spx + dx - 3 * e, spy + 54 - 8 * e - alt
            for j, fila in enumerate(_EQ_LLAMA):
                for ii, ch in enumerate(fila):
                    if ch != ".":
                        pygame.draw.rect(pantalla, (255, 222, 80) if ch == "y" else (236, 104, 24), (bx0 + ii * e, by0 + j * e, e, e))
        for k, (dx, dy) in enumerate(((-4, 36), (38, 30), (44, 42), (-8, 26))):
            if (ahora // 90 + k) % 3:
                pygame.draw.rect(pantalla, (255, 230, 120), (spx + dx, spy + dy - (ahora // 60 + k * 5) % 8, 2, 2))


# ---- Equipo de la veterinaria: rastreo (X), senal (Q), cuaderno (K) y apoyo (F). Solo visual ----
_EV = {"id": None, "ev": None}
_EV_DUR = {"x": 1000, "q": 1300, "k": 1300, "apoyo": 1500}


def equipo_vet_activar(est, tipo, obj):
    """Anima la habilidad de la veterinaria. obj: celdas (x, y) de animales o del bombero."""
    _EV["id"] = id(est)
    _EV["ev"] = {"tipo": tipo, "t0": pygame.time.get_ticks(), "dur": _EV_DUR[tipo], "obj": list(obj)}


def _vt_r(p, x, y, w, h, c):
    pygame.draw.rect(p, c, (int(x), int(y), w, h))


def _vt_mano(p, x, y):
    _vt_r(p, x - 3, y - 3, 6, 6, _EQ_OUT); _vt_r(p, x - 2, y - 2, 4, 4, _EQ_PIEL); _vt_r(p, x - 2, y - 2, 1, 1, _EQ_PIEL2)


def _vt_estrella(p, x, y, c=(255, 230, 60)):
    _vt_r(p, x - 2, y, 5, 1, c); _vt_r(p, x, y - 2, 1, 5, c); _vt_r(p, x, y, 1, 1, (255, 255, 235))


def _vt_corazon(p, x, y, c=(255, 90, 120)):
    for dx, dy in ((0, 0), (1, 0), (3, 0), (4, 0), (0, 1), (1, 1), (2, 1), (3, 1), (4, 1), (1, 2), (2, 2), (3, 2), (2, 3)):
        _vt_r(p, x + dx, y + dy, 1, 1, c)


def _vt_exclamar(p, x, y):
    _vt_r(p, x - 2, y - 1, 5, 9, _EQ_OUT); _vt_r(p, x - 1, y, 3, 5, _EQ_ORO); _vt_r(p, x - 1, y + 6, 3, 2, _EQ_ORO)


def _vt_rombo(p, cx, cy):
    for k in range(5):
        for s in (-1, 1):
            _vt_r(p, cx + s * (4 - k), cy - k, 1, 1, _EQ_CY); _vt_r(p, cx + s * (4 - k), cy + k, 1, 1, _EQ_CY)
    _vt_r(p, cx, cy, 1, 1, (255, 255, 255))


def _vt_huella(p, x, y):
    _vt_r(p, x, y + 2, 3, 2, _EQ_CY); _vt_r(p, x - 1, y + 1, 1, 1, _EQ_CY); _vt_r(p, x + 1, y, 1, 1, _EQ_CY); _vt_r(p, x + 3, y + 1, 1, 1, _EQ_CY)


_VT_FONT = {"+": ("...", ".#.", "###", ".#.", "..."), "1": (".#.", "##.", ".#.", ".#.", "###"),
            "2": ("##.", "..#", ".#.", "#..", "###"), "5": ("###", "#..", "##.", "..#", "##.")}


def _vt_texto(p, x, y, txt, c):
    for paso in (0, 1):
        cx = x
        for ch in txt:
            for j, fila in enumerate(_VT_FONT[ch]):
                for i, v in enumerate(fila):
                    if v == "#":
                        if paso == 0:
                            _vt_r(p, cx + i * 2 - 1, y + j * 2 - 1, 4, 4, _EQ_OUT)
                        else:
                            _vt_r(p, cx + i * 2, y + j * 2, 2, 2, c)
            cx += 8


def _vt_bengala(p, spx, spy, f):
    for k in range(14):
        t = k / 13; _vt_r(p, spx + 6 - 8 * t - 1, spy + 44 - 16 * t - 1, 3, 3, _EQ_OUT)
    for k in range(14):
        t = k / 13; _vt_r(p, spx + 6 - 8 * t, spy + 44 - 16 * t, 2, 2, (220, 40, 40) if k % 4 else (255, 255, 255))
    _vt_mano(p, spx + 6, spy + 44)
    _vt_r(p, spx - 4, spy + 26, 5, 5, (255, 240, 120)); _vt_r(p, spx - 3, spy + 25, 3, 7, (255, 200, 60))
    if 0.15 < f < 0.9:
        r = 8 + int(2 * _math.sin(f * 30))
        pygame.draw.circle(p, _EQ_ORO, (spx - 2, spy + 28), r, 1); pygame.draw.circle(p, _EQ_ORG, (spx - 2, spy + 28), r + 4, 1)


def _vt_libro(p, spx, spy, f):
    x, y = spx - 6, spy + 40
    if f < 0.25:
        _vt_r(p, x - 1, y - 1, 15, 12, _EQ_OUT); _vt_r(p, x, y, 13, 10, (60, 150, 90))
        _vt_r(p, x + 5, y + 2, 3, 7, (240, 250, 240)); _vt_r(p, x + 3, y + 4, 7, 3, (240, 250, 240))
    else:
        _vt_r(p, x - 3, y - 1, 21, 12, _EQ_OUT); _vt_r(p, x - 2, y, 9, 10, (250, 250, 240)); _vt_r(p, x + 8, y, 9, 10, (250, 250, 240))
        _vt_r(p, x + 7, y, 1, 10, (150, 150, 140))
        for k in range(3):
            _vt_r(p, x - 1, y + 2 + k * 3, 6, 1, (120, 140, 160)); _vt_r(p, x + 9, y + 2 + k * 3, 6, 1, (120, 140, 160))
        _vt_estrella(p, x + 20, y - 4, (255, 235, 120))
    _vt_mano(p, x + 4, y + 9)


def equipo_vet_dibujar(pantalla, est, spx, spy, ahora):
    """Se llama despues de dibujar el sprite de la veterinaria (spx, spy = esquina del sprite)."""
    ev = _EV["ev"]
    if not ev or _EV["id"] != id(est):
        return
    f = (ahora - ev["t0"]) / ev["dur"]
    if f >= 1:
        _EV["ev"] = None
        return
    t = ev["tipo"]
    fx_, fy_ = spx + 19, spy + 49
    if t in ("x", "q"):
        col, col2 = (_EQ_CY, _EQ_CY) if t == "x" else (_EQ_ORO, _EQ_ORG)
        if f < 0.9:
            rx = 16 + int(40 * f)
            pygame.draw.ellipse(pantalla, col, (fx_ - rx, fy_ - int(rx * 0.4), 2 * rx, int(rx * 0.8)), 2)
            rx2 = int(30 * f)
            if rx2 > 3:
                pygame.draw.ellipse(pantalla, col2, (fx_ - rx2, fy_ - int(rx2 * 0.4), 2 * rx2, int(rx2 * 0.8)), 1)
        if t == "q":
            _vt_bengala(pantalla, spx, spy, f)
        for k, (x, y) in enumerate(ev["obj"][:6]):
            ax, ay = x * CELDA + CELDA // 2, y * CELDA + CELDA
            if t == "x":
                d = _math.hypot(ax - fx_, ay - fy_) or 1.0
                ux, uy = (ax - fx_) / d, (ay - fy_) / d
                n = min(6, int((d - 20) // 9))
                for i in range(n):
                    if (i + 1) / (n + 1) <= f * 1.5:
                        s = 3 if i % 2 else -3
                        _vt_huella(pantalla, fx_ + ux * (20 + i * 9) - uy * s, fy_ + uy * (20 + i * 9) + ux * s)
                if f > 0.3:
                    _vt_rombo(pantalla, ax, ay - 34 - int(2 * _math.sin(ahora / 120)))
            elif f > 0.35:
                _vt_exclamar(pantalla, ax, ay - 36 - int(2 * _math.sin(ahora / 120)))
    elif t == "k":
        _vt_libro(pantalla, spx, spy, f)
    elif t == "apoyo":
        bx_, by_ = est["bx"], est["by"]
        bspx, bspy = bx_ * CELDA + CELDA // 2 - 16, by_ * CELDA + CELDA - 51
        bcx, bcy = bspx + 16, bspy + 30
        hx = 8 if bcx < spx + 19 else 31
        sx, sy = spx + hx, spy + 34
        _vt_r(pantalla, sx - 4, sy, 7, 12, _EQ_OUT); _vt_r(pantalla, sx - 3, sy + 2, 5, 9, (60, 150, 255))
        _vt_r(pantalla, sx - 3, sy + 2, 2, 9, (130, 195, 255)); _vt_r(pantalla, sx - 3, sy, 5, 3, (240, 240, 250))
        _vt_mano(pantalla, sx, spy + 45)
        if 0.1 <= f <= 0.9:
            ex, ey = bcx, bcy + 8
            for i in range(12):
                u = (i / 12 + f * 1.3) % 1.0
                qx = sx + (ex - sx) * u; qy = sy + (ey - sy) * u - _math.sin(u * _math.pi) * 14
                _vt_r(pantalla, qx + 1, qy + 1, 3, 3, _EQ_WD); _vt_r(pantalla, qx, qy, 3, 3, _EQ_WL if i % 2 else _EQ_WM)
            for u0 in (0.15, 0.4, 0.65, 0.9):
                u = (u0 + f) % 1.0
                qx = sx + 2 + (ex - sx - 4) * u; qy = spy + 20 + (ey - 14 - spy - 20) * u - _math.sin(u * _math.pi) * 20
                _vt_r(pantalla, qx - 1, qy - 3, 3, 7, _EQ_OUT); _vt_r(pantalla, qx - 3, qy - 1, 7, 3, _EQ_OUT)
                _vt_r(pantalla, qx, qy - 2, 1, 5, (60, 220, 110)); _vt_r(pantalla, qx - 2, qy, 5, 1, (60, 220, 110))
        if f > 0.3:
            pygame.draw.ellipse(pantalla, (80, 255, 140), (bcx - 24, bcy - 32, 48, 64), 2)
        if f > 0.4:
            subir = int(10 * (f - 0.4) / 0.6)
            _vt_corazon(pantalla, bspx + 6, bspy - 6 - subir); _vt_corazon(pantalla, bspx + 22, bspy - 14 - subir)
            _vt_texto(pantalla, bspx - 8, bspy - 36 - subir, "+15", (120, 255, 160))
            _vt_texto(pantalla, bspx + 30, bspy - 26 - subir, "+2", (130, 195, 255))


# ---- Rescate (E): el animal cargado va en brazos de la veterinaria (el loro, sobre la gorra). Solo visual ----
def _vt_animal_carga(esp, flip, modo):
    """Sprite del animal recortado y reducido para llevarlo en brazos o sobre la cabeza (cacheado)."""
    clave = ("carga", esp, flip, modo)
    s = _SPRITES.get(clave)
    if s is None:
        base = sprite_animal(esp, "normal")
        r = base.get_bounding_rect()
        if r.w == 0 or r.h == 0:
            r = base.get_rect()
        rec = base.subsurface(r).copy()
        maxw, maxh = (14, 14) if modo == "cabeza" else (22, 16)
        rw, rh = rec.get_size()
        k = min(maxw / rw, maxh / rh, 1.0)
        rec = pygame.transform.scale(rec, (max(1, int(rw * k)), max(1, int(rh * k))))
        if flip:
            rec = pygame.transform.flip(rec, True, False)
        _SPRITES[clave] = s = rec
    return s


def equipo_vet_carga(pantalla, est, spx, spy, ahora):
    """Dibuja el animal cargado sobre el sprite de la veterinaria (spx, spy = esquina de su sprite)."""
    a = est.get("carga")
    if a is None:
        return
    esp = a[3]
    idx = None
    for i, b in enumerate(est["animales"]):
        if b is a:
            idx = i
            break
    d = est.get("dir_an", {}).get(idx)
    flip = bool(d and d[1] < 0)
    modo = "cabeza" if esp == "loro" else "brazos"
    s = _vt_animal_carga(esp, flip, modo)
    w, h = s.get_size()
    sube = 1 if (ahora // 300) % 2 else 0
    x = spx + 19 - w // 2
    if modo == "cabeza":
        pantalla.blit(s, (x, spy + 3 - h - sube))
    else:
        y = spy + 41 - h // 2 - sube
        pantalla.blit(s, (x, y))
        _vt_mano(pantalla, x - 1, y + h - 3)
        _vt_mano(pantalla, x + w + 1, y + h - 3)


def habilidad(est, tecla, desde_ia=False):
    """G manguera, T torre (bombero); X rastreo, Q senal de auxilio (veterinaria)."""
    if est.get("ver_eval") or est.get("derrota"):
        return
    ahora = pygame.time.get_ticks()
    n, estado = est["n"], est["estado"]
    ia = est.get("ia_rol")
    es_b = tecla in (pygame.K_g, pygame.K_t, pygame.K_h)
    if not desde_ia and ((es_b and ia == "bombero") or (not es_b and ia == "veterinaria")):
        est["msg"] = "Esa habilidad la controla la IA"
        return
    bx, by, vx, vy = est["bx"], est["by"], est["vx"], est["vy"]
    if tecla == pygame.K_g:
        if estado_hab(est, "t_mang", CD_MANGUERA_MS) != "listo":
            est["msg"] = "Manguera en recuperación"; return
        if est["agua_g"] <= 0:
            est["msg"] = "Manguera sin agua: recárgala junto al río"; return
        ya = {(x, y) for t, x, y in est["pend"] if t == "APAGAR"}
        cand = [(x, y) for y in range(max(0, by - MANGUERA_R), min(n, by + MANGUERA_R + 1))
                for x in range(max(0, bx - MANGUERA_R), min(n, bx + MANGUERA_R + 1))
                if estado[y * n + x] == 2 and (x - bx) ** 2 + (y - by) ** 2 <= MANGUERA_R ** 2
                and (x, y) not in ya]
        cand.sort(key=lambda c: (c[0] - bx) ** 2 + (c[1] - by) ** 2)
        cand = cand[:min(MANGUERA_MAX, est["agua_g"])]
        if not cand:
            est["msg"] = "Manguera: no hay focos al alcance"; return
        for x, y in cand:
            est["pend"].append(("APAGAR", x, y)); est["agua_g"] -= 1
        est["t_mang"] = ahora
        sonar("hab_manguera")
        est["msg"] = f"Manguera: {len(cand)} focos apuntados"
        for x, y in cand:
            fx_nuevo(est, "agua", x, y, 600, (120, 200, 255), AGUA_GOTAS)
        equipo_activar(est, "G", cand)
    elif tecla == pygame.K_t:
        if estado_hab(est, "t_torre", CD_TORRE_MS) != "listo":
            est["msg"] = "Torre en recuperación"; return
        fuegos = [(i % n, i // n) for i, v in enumerate(estado) if v == 2
                  and (i % n - bx) ** 2 + (i // n - by) ** 2 <= TORRE_R ** 2]
        est["t_torre"] = ahora
        _marcar(est, fuegos, (255, 140, 0), 5000)
        fx_nuevo(est, "onda", bx, by, 900, (255, 140, 0), TORRE_R)
        sonar("hab_torre")
        equipo_activar(est, "torre", [(bx, by)])
        est["msg"] = f"Torre de vigilancia: {len(fuegos)} focos en un radio de {TORRE_R} celdas"
    elif tecla == pygame.K_x:
        if estado_hab(est, "t_rastreo", CD_RASTREO_MS) != "listo":
            est["msg"] = "Rastreo en recuperación"; return
        pos = [(a[0], a[1]) for a in est["animales"] if a[2] != "salvo"
               and (a[0] - vx) ** 2 + (a[1] - vy) ** 2 <= RASTREO_R ** 2]
        est["t_rastreo"] = ahora
        _marcar(est, pos, (80, 220, 255), 6000)
        fx_nuevo(est, "onda", vx, vy, 900, (80, 220, 255), RASTREO_R)
        sonar("hab_rastreo")
        equipo_vet_activar(est, "x", pos)
        est["msg"] = f"Rastreo: {len(pos)} animales cerca"
    elif tecla == pygame.K_q:
        if estado_hab(est, "t_senal", CD_SENAL_MS) != "listo":
            est["msg"] = "Señal de auxilio en recuperación"; return
        sts = estados_fauna(est)
        pos = [(a[0], a[1]) for a, st in zip(est["animales"], sts) if st in ("herido", "aislado", "asustado")]
        est["t_senal"] = ahora
        _marcar(est, pos, (255, 230, 60), 6000)
        fx_nuevo(est, "onda", vx, vy, 1200, (255, 230, 60), 14)
        sonar("hab_senal")
        equipo_vet_activar(est, "q", pos)
        est["msg"] = (f"Señal de auxilio: {len(pos)} animales en peligro marcados" if len(pos) != 1 else "Señal de auxilio: 1 animal en peligro marcado") if pos else "Señal de auxilio: ningún animal en peligro"
    elif tecla == pygame.K_h:
        if estado_hab(est, "t_prot", CD_PROT_MS) != "listo":
            est["msg"] = "Protección térmica en recuperación"; return
        est["t_prot"] = ahora
        est["t_prot_fin"] = ahora + DUR_PROT_MS
        est["msg"] = "Protección térmica activa: cruza las llamas sin daño"
        decir(est, "b", "Traje térmico listo. Ahora sí puedo meterme al fuego.", "importante", "prot")
        desbloquear(est, "primeros:leves"); desbloquear(est, "primeros:graves")
        _s = AJ["snd"].get("proteccion")
        if _s:
            _s.play()
    elif tecla == pygame.K_k:
        if estado_hab(est, "t_conoc", CD_CONOC_MS) != "listo":
            est["msg"] = "Conocimiento silvestre en recuperación"; return
        cerca = [a for a in est["animales"] if (a[0] - vx) ** 2 + (a[1] - vy) ** 2 <= CONOC_R ** 2]
        if not cerca:
            est["msg"] = "Conocimiento silvestre: no hay animales cerca"; return
        a = min(cerca, key=lambda a: (a[0] - vx) ** 2 + (a[1] - vy) ** 2)
        import unicodedata
        def clave(s):
            return unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()
        ficha = next(((nom, lin) for nom, lin in CUADERNO[0][1] if clave(nom) == a[3]), None)
        if ficha is None:
            est["msg"] = "Conocimiento silvestre: sin ficha para esa especie"; return
        est["t_conoc"] = ahora
        est.setdefault("conocidas", set()).add(a[3])
        _fauna_nueva = ("fauna:" + a[3]) not in CUAD["abiertas"]; desbloquear(est, "fauna:" + a[3])
        equipo_vet_activar(est, "k", [(a[0], a[1])]); fx_nuevo(est, "lupa", a[0], a[1], 1200, (255, 235, 120)); est["ficha_act"] = (ficha[0], ficha[1], ahora + (AVISO_CONOC_MS if _fauna_nueva else 0))
        est["msg"] = "Conocimiento silvestre: " + ficha[0] + " identificado"
        _s = AJ["snd"].get("conocimiento")
        if _s:
            _s.play()

_ICONOS_HAB = {
    "mochila": ((80, 170, 255), [
        ".....AA.....", "....AAAA....", "....AAAA....", "...AAAAAA...",
        "..AAAAAAAA..", "..AAWAAAAA..", "..AAWAAAAA..", "..AAAAAAAA..",
        "..AAAAAAAA..", "...AAAAAA...", "....aaaa....", "............"]),
    "cortafuego": ((170, 110, 60), [
        "............", "AAAAA.AAAAAA", "AAAAA.AAAAAA", "............",
        "AA.AAAAA.AAA", "AA.AAAAA.AAA", "............", "AAAAA.AAAAAA",
        "AAAAA.AAAAAA", "............", "AA.AAAAA.AAA", "AA.AAAAA.AAA"]),
    "manguera": ((190, 190, 200), [
        "............", "............", "A...........", "AAAA....W..W",
        "AAAAAAA.W.W.", "AAAAAAA..W..", "AAAAAAA.W.W.", "AAAA....W..W",
        "A...........", "A...........", "AA..........", "AAA........."]),
    "proteccion": ((255, 170, 60), [
        "............", ".AAAAAAAAAA.", ".AAWWAAAAAA.", ".AAWAAAAAAA.",
        ".AAAAAAAAAA.", ".AAAAAAAAAA.", "..AAAAAAAA..", "..AAAAAAAA..",
        "...AAAAAA...", "....AAAA....", ".....AA.....", "............"]),
    "torre": ((210, 170, 100), [
        "....AAAA....", "....AWWA....", "....AAAA....", ".....AA.....",
        "....AAAA....", "....A..A....", "...AA..AA...", "...A....A...",
        "..AAAAAAAA..", "..A......A..", ".AAAAAAAAAA.", "............"]),
    "botiquin": ((220, 50, 50), [
        "....AAAA....", "....A..A....", "AAAAAAAAAAAA", "AAAAAWWAAAAA",
        "AAAAAWWAAAAA", "AAAWWWWWWAAA", "AAAWWWWWWAAA", "AAAAAWWAAAAA",
        "AAAAAWWAAAAA", "AAAAAAAAAAAA", "aaaaaaaaaaaa", "............"]),
    "rastreo": ((160, 220, 120), [
        "............", "..AA....AA..", ".AAAA..AAAA.", ".AAAA..AAAA.",
        "..AA....AA..", "............", "....AAAA....", "...AAAAAA...",
        "..AAAAAAAA..", "..AAAAAAAA..", "...AA..AA...", "............"]),
    "senal": ((255, 220, 60), [
        "....AAAA....", "....AAAA....", "....AAAA....", "....AAAA....",
        "....AAAA....", "....AAAA....", ".....AA.....", "............",
        ".....AA.....", "....AAAA....", ".....AA.....", "............"]),
    "conocimiento": ((120, 200, 255), [
        "............", "............", "....AAAA....", "..AAAAAAAA..",
        ".AWWWKKWWWA.", "AWWWKKKKWWWA", "AWWWKKKKWWWA", ".AWWWKKWWWA.",
        "..AAAAAAAA..", "....AAAA....", "............", "............"]),
    "apoyo": ((240, 100, 140), [
        "............", "..AAA..AAA..", ".AAAAAAAAAA.", ".AAWAAAAAAA.",
        ".AAAAAAAAAA.", ".AAAAAAAAAA.", "..AAAAAAAA..", "...AAAAAA...",
        "....AAAA....", ".....AA.....", "............", "............"]),
    "rescate": ((120, 230, 120), [
        "............", ".....AA.....", "....AAAA....", "...AAAAAA...",
        "..AAAAAAAA..", ".AAAAAAAAAA.", "...AAAAAA...", "...AAKKAA...",
        "...AAKKAA...", "...AAKKAA...", "............", "............"]),
}
# (prefijo del nombre en el panel, icono, clave de recarga en est, duracion de la recarga)
_HAB_ICONO = (("Mochila", "mochila", None, 0), ("Cortafuegos", "cortafuego", "t_cf", CD_CORTAFUEGO_MS),
              ("Manguera", "manguera", "t_mang", CD_MANGUERA_MS), ("Proteccion", "proteccion", "t_prot", CD_PROT_MS),
              ("Torre", "torre", "t_torre", CD_TORRE_MS), ("Rescate", "rescate", None, 0),
              ("Apoyo", "apoyo", "t_apoyo", CD_APOYO_MS),
              ("Rastreo", "rastreo", "t_rastreo", CD_RASTREO_MS), ("Senal", "senal", "t_senal", CD_SENAL_MS),
              ("Conocimiento", "conocimiento", "t_conoc", CD_CONOC_MS))

def dibujar_icono_hab(pantalla, nombre, est, x, y):
    """Icono pixel 12x12 de la habilidad; el velo de recarga se recoge de arriba hacia abajo."""
    for pref, clave, tk, cd in _HAB_ICONO:
        if nombre.startswith(pref):
            break
    else:
        return
    col, mat = _ICONOS_HAB[clave]
    pal = {"A": col, "a": tuple(int(c * 0.6) for c in col), "W": (245, 245, 245), "K": (30, 30, 30)}
    pantalla.blit(sprite_generico("hab:" + clave, mat, pal, 1), (x, y + 1))
    if tk and cd:
        frac = 1.0 - (pygame.time.get_ticks() - est.get(tk, -99999)) / cd
        if frac > 0:
            alto = max(1, int(12 * min(1.0, frac)))
            velo = pygame.Surface((12, alto), pygame.SRCALPHA)
            velo.fill((10, 10, 20, 170))
            pantalla.blit(velo, (x, y + 13 - alto))

def dibujar_habilidades(pantalla, est, fnt, parte="todo", vista=None):
    """Anillos de las habilidades y alerta de zona prioritaria (refugio)."""
    import math
    ahora = pygame.time.get_ticks()
    if parte in ("todo", "mundo"):
        dibujar_fx(pantalla, est)
        est["marcas"] = [m for m in est.get("marcas", []) if m[3] > ahora]
        r = CELDA + 2 + int(2 * abs(math.sin(ahora / 200)))
        for x, y, col, _ in est["marcas"]:
            pygame.draw.circle(pantalla, col, (x * CELDA + CELDA // 2, y * CELDA + CELDA // 2), r, 2)
    if parte == "mundo":
        return
    if ahora - est.get("t_dref", -99999) > 500:
        est["t_dref"] = ahora
        n = est["n"]
        rx, ry, rw, rh = est["refugio"]
        mejor = 999
        for i, v in enumerate(est["estado"]):
            if v == 2:
                fx, fy = i % n, i // n
                d = max(max(rx - fx, 0, fx - (rx + rw - 1)), max(ry - fy, 0, fy - (ry + rh - 1)))
                if d < mejor:
                    mejor = d
        est["d_ref"] = mejor
        alerta = mejor <= ZONA_ALERTA
        if alerta and not est.get("alerta_ref"):
            decir(est, "v", "El fuego se acerca al refugio.", "importante", "refugio")
        est["alerta_ref"] = alerta
    if est.get("alerta_ref") and not est.get("ver_eval") and (ahora // 400) % 2 == 0:
        s = fnt.render(f"ALERTA: fuego a {est['d_ref']} celdas del refugio", True, (255, 255, 255))
        caja = s.get_rect(center=((vista[0] if vista else est["n"] * CELDA) // 2, 18)).inflate(16, 8)
        pygame.draw.rect(pantalla, (170, 30, 30), caja, border_radius=6)
        pygame.draw.rect(pantalla, (255, 200, 200), caja, 2, border_radius=6)
        pantalla.blit(s, s.get_rect(center=caja.center))

def _hilo_tick(paso, pend, res):
    """Corre un tick del motor en segundo plano (no congela la ventana)."""
    try:
        correr_ronda(paso, pend)
        res["mapa"] = leer_mapa(MAPA_JUEGO)
    except Exception as ex:
        res["err"] = str(ex)
    res["listo"] = True

# Estrellas: 0 si falla, 1 si cumple, 2 con frac >= ESTR2, 3 con frac >= ESTR3 y ronda <= ESTR_RONDAS
ESTR2, ESTR3, ESTR_RONDAS = 0.55, 0.75, 30
BONO_RONDAS_TOPE, BONO_RONDA_PTS = 40, 3

ESCALA_PUNTOS = 5   # multiplica el puntaje final de la partida

def evaluar(est):
    salvos = sum(1 for a in est["animales"] if a[2] == "salvo")
    total = len(est["animales"])
    bosque = est["estado"].count(1) * 100 // est["veg0"]
    sup = False
    cumplida = (salvos >= META_SALVOS and (bosque >= META_BOSQUE or sup)
                and (MODO_ESP["id"] != "desafio" or est["ronda"] <= LIMITE_DESAFIO))
    frac = salvos / max(1, total) if sup else 0.5 * salvos / max(1, total) + 0.5 * bosque / 100
    if not cumplida:
        estrellas = 0
    elif frac >= ESTR3 and (sup or est["ronda"] <= ESTR_RONDAS):
        estrellas = 3
    elif frac >= ESTR2:
        estrellas = 2
    else:
        estrellas = 1
    puntos = (salvos * 100 + bosque * 5 + estrellas * 50
              + max(0, BONO_RONDAS_TOPE - est["ronda"]) * BONO_RONDA_PTS)
    if MODO_ESP["id"] == "supervivencia":
        puntos = salvos * 100 + max(0, 40 - est["ronda"]) * 5
    return dict(salvos=salvos, total=total, bosque=bosque, estrellas=estrellas,
                puntos=puntos * ESCALA_PUNTOS, ronda=est["ronda"], focos=est["estado"].count(2),
                titulo=("MISION CUMPLIDA" if cumplida
                        else "MISION FALLIDA: meta no alcanzada"))

COMPARTIR_DIR = "output/compartir"
NOMBRES_MODO = {"record": "Modo récord", "desafio": "Desafío"}

def render_imagen_resultados(est, ev):
    # Dibuja la imagen fija de 640x400 con los resultados de la misión. Devuelve la Surface.
    W, H = 640, 400
    s = _degradado_tramado(W, H, lambda t: (int(15 + 60 * t), int(40 - 10 * t), int(25 + 20 * t)))
    pygame.draw.rect(s, (255, 170, 60), (8, 8, W - 16, H - 16), 3, border_radius=10)
    f_tit, f_g, f_m, f_p = (pygame.font.Font(None, n) for n in (44, 34, 28, 22))

    def centrado(txt, fnt, col, y):
        r = fnt.render(txt, True, col)
        s.blit(r, r.get_rect(center=(W // 2, y)))

    niv = nivel_actual()
    modo = NOMBRES_MODO.get(MODO_ESP["id"])
    centrado("GUARDIANES DEL CHACO", f_tit, (255, 170, 60), 42)
    centrado(niv["nombre"] + (f"  -  {modo}" if modo else ""), f_m, (235, 235, 235), 82)
    centrado(str(ev.get("titulo", "")), f_m, (255, 220, 100), 114)
    r = 22
    dibujar_estrellas(s, W // 2 - (2 * r + 4), 160, ev.get("estrellas", 0), total=3, r=r)
    centrado(f"Puntuación: {ev.get('puntos', 0)}", f_g, (255, 255, 255), 215)
    centrado(f"Animales rescatados: {ev.get('salvos', 0)}/{ev.get('total', 0)}", f_m, (235, 235, 235), 255)
    centrado(f"Bosque conservado: {ev.get('bosque', 0)}%", f_m, (235, 235, 235), 285)
    centrado(f"Rondas usadas: {ev.get('ronda', 0)}", f_m, (235, 235, 235), 315)
    for x, pers in ((70, "bombero"), (W - 70, "vet")):
        _, spr = sprite_personaje(pers)
        big = pygame.transform.scale(spr, (spr.get_width() * 4, spr.get_height() * 4))
        s.blit(big, big.get_rect(center=(x, 255)))
    centrado("Simulación de incendios forestales - Chaco boliviano y Tarija", f_p, (190, 190, 190), 372)
    return s

def _carpeta_compartir():
    # Carpeta de destino de la imagen: Descargas o Downloads del usuario; si no existen, output/compartir.
    for nom in ("Descargas", "Downloads"):
        d = os.path.join(os.path.expanduser("~"), nom)
        if os.path.isdir(d):
            return d
    return COMPARTIR_DIR

def _ruta_corta(r):
    # Ruta para mostrar en pantalla: con ~ si esta dentro del home, relativa en otro caso.
    ap = os.path.abspath(r)
    home = os.path.expanduser("~")
    if ap.startswith(home + os.sep):
        return "~" + ap[len(home):]
    return os.path.relpath(ap)

def imagen_resultados(est, ev, s=None):
    # Guarda el PNG de resultados (lo dibuja si no se le da la superficie). Devuelve la ruta.
    import time
    if s is None:
        s = render_imagen_resultados(est, ev)
    niv = nivel_actual()
    carpeta = _carpeta_compartir()
    os.makedirs(carpeta, exist_ok=True)
    nombre = niv["id"] + ("_" + MODO_ESP["id"] if MODO_ESP["id"] else "") + "_" + time.strftime("%Y%m%d-%H%M%S") + ".png"
    ruta = os.path.join(carpeta, nombre)
    pygame.image.save(s, ruta)
    return ruta

def fondo_intro(pantalla, est):
    # Fondo de la intro: el mapa elegido, borroso y oscurecido (si falla, la pantalla tal cual).
    w, h = pantalla.get_size()
    sup = est.get("sup")
    if sup is None:
        return pantalla.copy()
    try:
        sw, sh = sup.get_size()
        esc = max(w / sw, h / sh)
        zoom = pygame.transform.smoothscale(sup, (int(sw * esc) + 1, int(sh * esc) + 1))
        zx, zy = (zoom.get_width() - w) // 2, (zoom.get_height() - h) // 2
        vista = zoom.subsurface((zx, zy, w, h)).copy()
        pq = pygame.transform.smoothscale(vista, (max(1, w // 14), max(1, h // 14)))
        borrosa = pygame.transform.smoothscale(pq, (w, h))
        velo = pygame.Surface((w, h), pygame.SRCALPHA)
        velo.fill((8, 14, 10, 120))
        borrosa.blit(velo, (0, 0))
        return borrosa
    except Exception:
        return pantalla.copy()

def _siguiente_libre(i):
    # El nivel siguiente no esta bloqueado, contando el actual como completado.
    if os.environ.get("CAMPANA_ABIERTA"):
        return True
    z = NIVELES[i + 1]["zona"]
    if z <= 1:
        return True
    hechos = cargar_campana() | {NIVELES[i]["id"]}
    return all(nv["id"] in hechos for nv in NIVELES if nv["zona"] == z - 1)

def puede_siguiente(est):
    if carrera_on():
        _ev = est.get("evaluacion") or {}
        return (not est.get("derrota") and str(_ev.get("titulo", "")).startswith("MISION CUMPLIDA")
                and CARRERA["idx"] < len(NIVELES))
    # Se pasa de nivel con 2 estrellas o mas (y sin derrota). El corazon del incendio no tiene siguiente.
    ev = est.get("evaluacion") or {}
    return (not est.get("derrota") and ev.get("estrellas", 0) >= 2
            and NIVEL_SEL["i"] + 1 < len(NIVELES)
            and _siguiente_libre(NIVEL_SEL["i"]))

def dibujar_botones_fin(pantalla, est, fnt, caja):
    # Botones del panel final. Devuelve [(rect, accion)] para los clics.
    acc = [("Reintentar (R)", "reintentar"), ("Menú (Esc)", "menu")]
    if puede_siguiente(est):
        acc.insert(0, ("Siguiente (Enter)", "siguiente"))
    gap = 16
    bw = (caja.w - gap * (len(acc) - 1)) // len(acc)
    mp = pygame.mouse.get_pos()
    res = []
    for k, (txt, a) in enumerate(acc):
        r = pygame.Rect(caja.x + k * (bw + gap), caja.bottom + 44, bw, 38)
        pygame.draw.rect(pantalla, (0, 0, 0), r.move(0, 3), border_radius=8)
        pygame.draw.rect(pantalla, (255, 87, 34) if (r.collidepoint(mp) or a == "siguiente") else (45, 66, 52), r, border_radius=8)
        pygame.draw.rect(pantalla, (255, 200, 120), r, 2, border_radius=8)
        t = fnt.render(txt, True, (255, 255, 255))
        pantalla.blit(t, t.get_rect(center=r.center))
        res.append((r, a))
    return res

def detener_ambiente(ms=300):
    """Apaga el fuego ambiente al salir de la partida (el bucle del juego ya no corre para hacerlo)."""
    try:
        s = AJ.get("snd", {}).get("fuego")
        if s:
            s.fadeout(ms)
    except Exception:
        pass
    AJ["fuego_on"] = False


def menu_pausa(pantalla):
    # Menu con salida (Esc en partida). Devuelve None (continuar), "menu" o "salir".
    w, h = pantalla.get_size()
    fondo = pantalla.copy()
    f_t = pygame.font.Font(None, 48)
    f_o = pygame.font.Font(None, 34)
    f_p = pygame.font.Font(None, 22)
    ops = [("Continuar", None), ("Volver al menú principal", "menu"), ("Salir del juego", "salir")]
    rects = [pygame.Rect(w // 2 - 190, h // 2 - 60 + i * 66, 380, 50) for i in range(len(ops))]
    sel = 0
    reloj = pygame.time.Clock()
    while True:
        elegido = False
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return "salir"
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE, pygame.K_p):
                    sonar("ui_volver")
                    return None
                elif e.key == pygame.K_UP:
                    sel = (sel - 1) % len(ops); sonar("ui_mover")
                elif e.key == pygame.K_DOWN:
                    sel = (sel + 1) % len(ops); sonar("ui_mover")
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    elegido = True
            elif e.type == pygame.MOUSEMOTION:
                for i, r in enumerate(rects):
                    if r.collidepoint(e.pos):
                        sel = i
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                for i, r in enumerate(rects):
                    if r.collidepoint(e.pos):
                        sel = i; elegido = True
        if elegido:
            sonar("ui_aceptar")
            return ops[sel][1]
        pantalla.blit(fondo, (0, 0))
        velo = pygame.Surface((w, h), pygame.SRCALPHA)
        velo.fill((0, 0, 0, 170))
        pantalla.blit(velo, (0, 0))
        t = f_t.render("PAUSA", True, (255, 170, 60))
        pantalla.blit(t, t.get_rect(center=(w // 2, h // 2 - 110)))
        for i, (txt, _) in enumerate(ops):
            r = rects[i]
            pygame.draw.rect(pantalla, (0, 0, 0), r.move(0, 3), border_radius=8)
            pygame.draw.rect(pantalla, (255, 87, 34) if i == sel else (45, 66, 52), r, border_radius=8)
            pygame.draw.rect(pantalla, (255, 200, 120) if i == sel else (90, 120, 95), r, 2, border_radius=8)
            s = f_o.render(txt, True, (255, 255, 255))
            pantalla.blit(s, s.get_rect(center=r.center))
        v = f_p.render("Arriba/Abajo: elegir   Enter: aceptar   Esc: continuar", True, (200, 190, 150))
        pantalla.blit(v, v.get_rect(center=(w // 2, h // 2 + 160)))
        pygame.display.flip()
        reloj.tick(30)

_FIN_FUENTES = {}
def _fuente_fin(tam):
    f = _FIN_FUENTES.get(tam)
    if f is None:
        f = _FIN_FUENTES[tam] = pygame.font.Font(None, tam)
    return f

def estrella_pts(cx, cy, R, r=None):
    import math
    r = R * 0.45 if r is None else r
    return [(cx + (R if i % 2 == 0 else r) * math.cos(math.radians(-90 + i * 36)),
             cy + (R if i % 2 == 0 else r) * math.sin(math.radians(-90 + i * 36))) for i in range(10)]

def dibujar_estrella(pantalla, cx, cy, R, llena):
    # Estrella de 5 puntas. Llena: dorada con facetas, borde y brillo. Vacia: solo contorno sobre fondo oscuro.
    if llena:
        pygame.draw.polygon(pantalla, (110, 62, 8), estrella_pts(cx, cy + 4, R))
        pts = estrella_pts(cx, cy, R)
        pygame.draw.polygon(pantalla, (255, 205, 60), pts)
        for k in range(0, 10, 2):
            pygame.draw.polygon(pantalla, (255, 226, 110), [(cx, cy), pts[k], pts[(k - 1) % 10]])
            pygame.draw.polygon(pantalla, (238, 160, 24), [(cx, cy), pts[k], pts[k + 1]])
        pygame.draw.polygon(pantalla, (150, 88, 8), pts, max(2, R // 14))
        bx, by, s = int(cx - R * 0.28), int(cy - R * 0.22), max(3, R // 6)
        pygame.draw.circle(pantalla, (255, 255, 235), (bx, by), s)
        pygame.draw.circle(pantalla, (255, 255, 255), (bx, by), max(1, s // 2))
    else:
        pts = estrella_pts(cx, cy, R)
        pygame.draw.polygon(pantalla, (26, 38, 30), pts)
        pygame.draw.polygon(pantalla, (60, 76, 64), estrella_pts(cx, cy, R * 0.62), 1)
        pygame.draw.polygon(pantalla, (120, 134, 122), pts, max(2, R // 14))

def dibujar_panel_final(pantalla, est, fuente, fuente_p, dt=None):
    # Panel de fin de mision a pantalla completa: titulo, estrellas, puntuacion, datos y botones.
    import math
    ev = est["evaluacion"]
    w, h = pantalla.get_size()
    ahora = pygame.time.get_ticks()
    t0 = est.get("t_panel")
    if t0 is None or t0[0] != id(ev):
        t0 = est["t_panel"] = (id(ev), ahora)
    if dt is None:
        dt = ahora - t0[1]
    derrota = bool(est.get("derrota"))
    estrellas = ev.get("estrellas", 0)
    cumplida = (not derrota) and estrellas >= 1
    col = (120, 230, 140) if cumplida else (255, 110, 100)
    velo = pygame.Surface((w, h), pygame.SRCALPHA)
    velo.fill((4, 8, 6, 215))
    pantalla.blit(velo, (0, 0))
    mg = 28
    pn = pygame.Rect(mg, mg, w - 2 * mg, h - 2 * mg)
    pygame.draw.rect(pantalla, (0, 0, 0), pn.move(5, 6), border_radius=12)
    pygame.draw.rect(pantalla, (20, 32, 25), pn, border_radius=12)
    pygame.draw.rect(pantalla, (255, 170, 60), pn, 3, border_radius=12)
    pygame.draw.rect(pantalla, (90, 120, 95), pn.inflate(-16, -16), 1, border_radius=8)
    cx = pn.centerx

    def centrado(txt, fnt, c, y, sombra=None):
        if sombra:
            s0 = fnt.render(txt, True, sombra)
            pantalla.blit(s0, s0.get_rect(center=(cx + 2, y + 3)))
        s1 = fnt.render(txt, True, c)
        pantalla.blit(s1, s1.get_rect(center=(cx, y)))

    try:
        _ex = expr_final(est)
        _rb, _rv = retrato("b", _ex), retrato("v", _ex)
        pantalla.blit(_rb, (pn.x + 36, pn.y + 26))
        pantalla.blit(_rv, (pn.right - 36 - _rv.get_width(), pn.y + 26))
    except Exception:
        pass
    centrado("MISIÓN CUMPLIDA" if cumplida else "MISIÓN FALLIDA", _fuente_fin(64 if w >= 1000 else 52), col, pn.y + 50, (0, 0, 0))
    modo = NOMBRES_MODO.get(MODO_ESP["id"])
    centrado(nivel_actual()["nombre"] + (("  -  " + modo) if modo else ""), _fuente_fin(30), (235, 235, 235), pn.y + 94)
    sup = False
    meta = f"{META_SALVOS} animales" + ("" if sup else f" y {META_BOSQUE}% de bosque")
    centrado(("Meta cumplida: " if cumplida else ("La partida terminó antes de lograr la meta: " if derrota else "Meta no alcanzada: ")) + meta,
             _fuente_fin(24), (200, 190, 150), pn.y + 124)

    R = 48
    sy = pn.y + 214
    sp = int(R * 2.7)
    est["fin_estrellas"] = []
    _fs = est.get("fin_snd")
    if _fs is None or _fs[0] != id(ev):
        _fs = est["fin_snd"] = (id(ev), set())
    for i in range(3):
        x = cx + (i - 1) * sp
        llena = i < estrellas
        k = max(0.0, min(1.0, (dt - 350 - i * 400) / 300.0))
        te = dt - 350 - i * 400
        if llena and te >= 0 and i not in _fs[1]:
            _fs[1].add(i)
            try:
                sonar("ui_moneda")
            except Exception:
                pass
        if llena and k > 0:
            Rk = int(R * (0.55 + 0.45 * k) + R * 0.15 * math.sin(k * math.pi))
            dibujar_estrella(pantalla, x, sy, Rk, True)
        else:
            dibujar_estrella(pantalla, x, sy, R, False)
        if llena and 0 <= te < 650:
            f = te / 650.0
            pygame.draw.circle(pantalla, (255, int(235 - 60 * f), int(140 - 100 * f)), (x, sy), int(R * (0.8 + 1.2 * f)), 2)
            for j in range(8):
                ang = j * math.pi / 4 + 0.3
                rr = R * (0.9 + 1.4 * f)
                ss = max(1, int(5 * (1 - f)))
                pantalla.fill((255, 240, 150), (int(x + math.cos(ang) * rr) - ss // 2, int(sy + math.sin(ang) * rr) - ss // 2, ss, ss))
        est["fin_estrellas"].append((x, sy, R))
    centrado(f"{estrellas} de 3 estrellas" if estrellas else "Sin estrellas", _fuente_fin(26), (230, 230, 230), sy + R + 22)
    centrado(f"{ev.get('puntos', 0)} puntos", _fuente_fin(54), (255, 235, 150), pn.y + 330, (60, 40, 0))
    mon = (est.get("monedas_txt") or "").strip(" ()")
    if mon:
        centrado(mon, _fuente_fin(24), (255, 215, 90), pn.y + 366)

    datos = [("Animales rescatados", f"{ev.get('salvos', 0)}/{ev.get('total', 0)}"),
             ("Bosque conservado", f"{ev.get('bosque', 0)}%"),
             ("Rondas usadas", str(ev.get("ronda", 0))),
             ("Focos activos", str(ev.get("focos", 0)))]
    gap = 14
    cw = (pn.w - 72 - gap * 3) // 4
    for k, (lab, val) in enumerate(datos):
        r = pygame.Rect(pn.x + 36 + k * (cw + gap), pn.y + 392, cw, 84)
        pygame.draw.rect(pantalla, (12, 22, 16), r, border_radius=8)
        pygame.draw.rect(pantalla, (90, 120, 95), r, 1, border_radius=8)
        a = _fuente_fin(22).render(lab, True, (190, 200, 190))
        pantalla.blit(a, a.get_rect(center=(r.centerx, r.y + 20)))
        b = _fuente_fin(46).render(val, True, (255, 255, 255))
        pantalla.blit(b, b.get_rect(center=(r.centerx, r.y + 54)))
    if MODO_ESP["id"] in ("record", "desafio") and est.get("record_msg"):
        centrado(est["record_msg"], _fuente_fin(24), (255, 220, 100), pn.y + 496)

    y_b = pn.bottom - 74
    est["fin_btns"] = dibujar_botones_fin(pantalla, est, _fuente_fin(28), pygame.Rect(pn.x + 60, y_b - 44, pn.w - 120, 0))
    im = est.get("img_msg")
    if im and im[0] == id(ev):
        _f_av = _fuente_fin(22)
        _ancho_av = pn.w - 40
        _col_av = (120, 230, 120)
        if _f_av.size(im[1])[0] <= _ancho_av:
            centrado(im[1], _f_av, _col_av, pn.bottom - 18)
        else:
            centrado("Imagen guardada:", _f_av, _col_av, pn.bottom - 36)
            _rt_av = im[1].split(": ", 1)[-1]
            _tam_av = 22
            _f_rt = _f_av
            while _f_rt.size(_rt_av)[0] > _ancho_av and _tam_av > 12:
                _tam_av -= 1
                _f_rt = _fuente_fin(_tam_av)
            centrado(_rt_av, _f_rt, _col_av, pn.bottom - 16)
    else:
        centrado("I = ver imagen y guardarla", _fuente_fin(22), (200, 190, 150), pn.bottom - 18)

def _estrellas_vivo_pos(x0):
    return [(x0 + 26 + k * 30, 20) for k in range(3)]

def dibujar_estrellas_vivo(pantalla, est, x0):
    # Tres estrellas junto al HUD: se encienden al alcanzar cada puntaje (misma formula que evaluar).
    import math
    ahora = pygame.time.get_ticks()
    st = est.get("estr_vivo")
    if st is None or (st.get("clave") and est["ronda"] < st["clave"][0]):
        st = est["estr_vivo"] = {"n": 0, "t": [None, None, None], "clave": None}
    salvos = sum(1 for a in est["animales"] if a[2] == "salvo")
    clave = (est["ronda"], salvos)
    if st["clave"] != clave:
        st["clave"] = clave
        try:
            n = max(0, min(3, int(evaluar(est)["estrellas"])))
        except Exception:
            n = st["n"]
        if n > st["n"]:
            for k in range(st["n"], n):
                st["t"][k] = ahora
            sonar("ui_moneda")
        elif n < st["n"]:
            for k in range(n, st["n"]):
                st["t"][k] = None
        st["n"] = n
    try:
        marco_dorado(pantalla, pygame.Rect(x0 + 6, 0, 102, 40))
    except Exception:
        pass
    R = 11
    for k, (cx, cy) in enumerate(_estrellas_vivo_pos(x0)):
        t0 = st["t"][k]
        if t0 is None:
            dibujar_estrella(pantalla, cx, cy, R, False)
            continue
        dt = ahora - t0
        kk = max(0.0, min(1.0, dt / 450.0))
        Rk = int(R * (0.6 + 0.4 * kk) + R * 0.4 * math.sin(kk * math.pi))
        dibujar_estrella(pantalla, cx, cy, Rk, True)
        if dt < 650:
            f = dt / 650.0
            pygame.draw.circle(pantalla, (255, int(235 - 60 * f), int(140 - 100 * f)), (cx, cy), int(R * (0.8 + 2.2 * f)), 2)
            for j in range(8):
                ang = j * math.pi / 4 + 0.3
                rr = R * (0.9 + 2.4 * f)
                s = max(1, int(4 * (1 - f)))
                pantalla.fill((255, 240, 150), (int(cx + math.cos(ang) * rr) - s // 2, int(cy + math.sin(ang) * rr) - s // 2, s, s))

def vista_imagen_resultados(pantalla, est, ev):
    # Muestra la imagen antes de guardarla. G, Enter o el boton Guardar la guardan; Esc, I o Cerrar salen.
    # Devuelve la ruta si se guardo, None si no, "salir" si se cierra la ventana.
    s = render_imagen_resultados(est, ev)
    w, h = pantalla.get_size()
    fondo = pantalla.copy()
    f_b = pygame.font.Font(None, 30)
    f_p = pygame.font.Font(None, 24)
    esc = min(1.0, (w - 80) / s.get_width(), (h - 170) / s.get_height())
    vista = s if esc >= 1.0 else pygame.transform.smoothscale(s, (int(s.get_width() * esc), int(s.get_height() * esc)))
    marco = vista.get_rect(center=(w // 2, (h - 90) // 2 + 10))
    b_g = pygame.Rect(0, 0, 230, 40); b_g.midtop = (w // 2 - 130, marco.bottom + 24)
    b_c = pygame.Rect(0, 0, 230, 40); b_c.midtop = (w // 2 + 130, marco.bottom + 24)
    ruta, msg = None, ""
    reloj = pygame.time.Clock()
    while True:
        guardar = False
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.event.post(pygame.event.Event(pygame.QUIT))
                return "salir"
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_g, pygame.K_RETURN, pygame.K_KP_ENTER):
                    guardar = True
                elif e.key in (pygame.K_ESCAPE, pygame.K_i, pygame.K_BACKSPACE):
                    sonar("ui_volver")
                    return ruta
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                if b_g.collidepoint(e.pos):
                    guardar = True
                elif b_c.collidepoint(e.pos):
                    sonar("ui_volver")
                    return ruta
        if guardar and ruta is None:
            try:
                ruta = imagen_resultados(est, ev, s)
                msg = "Guardada: " + os.path.basename(ruta)
                sonar("ui_aceptar")
            except Exception as ex:
                msg = "No se pudo guardar: " + str(ex)
        pantalla.blit(fondo, (0, 0))
        velo = pygame.Surface((w, h), pygame.SRCALPHA)
        velo.fill((0, 0, 0, 190))
        pantalla.blit(velo, (0, 0))
        pygame.draw.rect(pantalla, (0, 0, 0), marco.inflate(16, 16).move(4, 5), border_radius=10)
        pantalla.blit(vista, marco)
        pygame.draw.rect(pantalla, (255, 170, 60), marco.inflate(10, 10), 3, border_radius=8)
        for r, txt, activo in ((b_g, "Guardada" if ruta else "Guardar (G)", ruta is None), (b_c, "Cerrar (Esc)", True)):
            pygame.draw.rect(pantalla, (0, 0, 0), r.move(0, 3), border_radius=8)
            pygame.draw.rect(pantalla, (255, 87, 34) if activo else (60, 90, 70), r, border_radius=8)
            pygame.draw.rect(pantalla, (255, 200, 120), r, 2, border_radius=8)
            t = f_b.render(txt, True, (255, 255, 255))
            pantalla.blit(t, t.get_rect(center=r.center))
        if msg:
            t = f_p.render(msg, True, (120, 230, 120) if ruta else (255, 120, 120))
            pantalla.blit(t, t.get_rect(center=(w // 2, b_g.bottom + 22)))
        pygame.display.flip()
        reloj.tick(30)

# IA del compañero: tres niveles (spec 9.3). Valores ajustables.
IA_PESO_REFUGIO = 1.0      # Experto: peso de la cercania al refugio al elegir foco
_HAB_VET_TODAS = (pygame.K_q, pygame.K_x, pygame.K_k)   # senal, rastreo, conocimiento
IA_NIVELES = {
    "asistente": dict(nombre="Asistente", apoyo_agua=4, apoyo_vida=80, mang_min=3, hab_vet=_HAB_VET_TODAS,
                      desc="Te apoya a ti: ataca los focos cercanos a ti y te cuida más seguido."),
    "equilibrado": dict(nombre="Equilibrado", apoyo_agua=2, apoyo_vida=60, mang_min=3, hab_vet=_HAB_VET_TODAS,
                        desc="Combina ayuda y decisiones propias. Usa la manguera."),
    "experto": dict(nombre="Experto", apoyo_agua=2, apoyo_vida=60, mang_min=2, hab_vet=_HAB_VET_TODAS,
                    desc="Prioriza lo que amenaza el refugio y a los animales en peligro."),
}
MODO.setdefault("dif", "equilibrado")

def ia_param(k):
    return IA_NIVELES.get(MODO.get("dif"), IA_NIVELES["equilibrado"])[k]

def ia_ordenar_focos(est, fuegos):
    bx, by = est["bx"], est["by"]
    dif = MODO.get("dif")
    if dif == "asistente":
        px, py = est["vx"], est["vy"]
        fuegos.sort(key=lambda f: (f[0] - px) ** 2 + (f[1] - py) ** 2)
    elif dif == "experto":
        rx, ry, rw, rh = est["refugio"]
        cx, cy = rx + rw / 2, ry + rh / 2
        fuegos.sort(key=lambda f: (f[0] - bx) ** 2 + (f[1] - by) ** 2
                    + IA_PESO_REFUGIO * ((f[0] - cx) ** 2 + (f[1] - cy) ** 2))
    else:
        fuegos.sort(key=lambda f: (f[0] - bx) ** 2 + (f[1] - by) ** 2)

def ia_hab_bombero(est, fuegos):
    """Manguera de la IA: solo si esta lista y hay suficientes focos a su alcance."""
    minimo = ia_param("mang_min")
    if minimo is None or estado_hab(est, "t_mang", CD_MANGUERA_MS) != "listo" or est["agua_g"] < minimo:
        return False
    bx, by = est["bx"], est["by"]
    cerca = [f for f in fuegos if (f[0] - bx) ** 2 + (f[1] - by) ** 2 <= MANGUERA_R ** 2]
    if len(cerca) < minimo:
        return False
    t0 = est.get("t_mang")
    habilidad(est, pygame.K_g, desde_ia=True)
    return est.get("t_mang") != t0

def ia_hab_vet(est, ahora=None):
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
        if any((a[0] - vx) ** 2 + (a[1] - vy) ** 2 <= CONOC_R ** 2 and ("fauna:" + a[3]) not in CUAD["abiertas"]
               for a in est["animales"]):
            est["t_ia_conoc"] = ahora
            habilidad(est, pygame.K_k, desde_ia=True)

def ia_prioridad_animales(est, libres):
    """Experto: atiende primero a los animales en peligro (si hay); el resto, todos los libres."""
    if MODO.get("dif") != "experto":
        return libres
    sts = estados_fauna(est)
    riesgo = [a for a, st in zip(est["animales"], sts)
              if a[2] == "libre" and st in ("herido", "aislado", "asustado")]
    return riesgo or libres

_ICO_DIF = {"asistente": "vet", "equilibrado": "dos", "experto": "bombero"}

def seleccionar_dificultad(pantalla, fuente):
    """Devuelve la clave de dificultad, None si vuelve, 'salir' si cierra."""
    claves = list(IA_NIVELES)
    items = []
    for k, c in enumerate(claves):
        ico = _ICO_DIF.get(c)
        items.append(dict(texto=IA_NIVELES[c]["nombre"], sub=IA_NIVELES[c]["desc"],
                          icono=ico if ico in ICONOS_MENU else None, llamas=k + 1))
    sel0 = claves.index(MODO.get("dif")) if MODO.get("dif") in claves else 1
    i = _ui_elegir(pantalla, "Dificultad del compañero", items, sel0)
    if i == "salir":
        return "salir"
    if i is None:
        return None
    return claves[i]

def elegir_dificultad_modo(pantalla, fuente, m):
    """Tras elegir el modo: en solitario pide la dificultad. Devuelve m, None (volver) o 'salir'."""
    if m == "dos":
        return "dos"
    d = seleccionar_dificultad(pantalla, fuente)
    if d == "salir":
        return "salir"
    if d is None:
        return None
    MODO["dif"] = d
    return m

def ia_veterinaria(est, ahora):
    """IA basica de la veterinaria: camino mas corto (BFS) al animal libre mas cercano,
    lo recoge y lo lleva al refugio. Esquiva agua y celdas en llamas."""
    from collections import deque
    if est["ver_eval"] or est["tick"]["pausa"] or ahora - est.get("t_movv", 0) < 160:
        return
    est["t_movv"] = ahora
    if min(est["agua"], est["agua_g"]) <= ia_param("apoyo_agua") or est["vida"]["b"] < ia_param("apoyo_vida"):
        apoyo(est, ahora, avisar=False)
    ia_hab_vet(est)
    n, estado = est["n"], est["estado"]
    vx, vy = est["vx"], est["vy"]
    if est["carga"] is None:
        libres = [a for a in est["animales"] if a[2] == "libre"]
        for a in libres:
            if (a[0] - vx) ** 2 + (a[1] - vy) ** 2 <= 4:
                a[2] = "cargado"; est["carga"] = a
                est["msg"] = "La IA recogio un animal"
                return
        libres = ia_prioridad_animales(est, libres)
        metas = {(a[0] + dx, a[1] + dy) for a in libres for dy in (-1, 0, 1) for dx in (-1, 0, 1)}
    else:
        rx, ry, rw, rh = est["refugio"]
        metas = {(x, y) for x in range(rx, rx + rw) for y in range(ry, ry + rh)}
    if (MODO.get("dif") == "asistente" and est["carga"] is None
            and ahora - est["t_apoyo"] >= CD_APOYO_MS
            and (min(est["agua"], est["agua_g"]) <= ia_param("apoyo_agua") or est["vida"]["b"] < ia_param("apoyo_vida"))):
        metas = {(est["bx"] + dx, est["by"] + dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1)}
    if not metas:
        return
    prev = {(vx, vy): None}
    cola = deque([(vx, vy)])
    meta = None
    while cola:
        c = cola.popleft()
        if c in metas:
            meta = c
            break
        x, y = c
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < n and 0 <= ny < n and (nx, ny) not in prev and estado[ny * n + nx] != 2:
                prev[(nx, ny)] = c
                cola.append((nx, ny))
    if meta is None or meta == (vx, vy):
        return
    while prev[meta] != (vx, vy):
        meta = prev[meta]
    est["vx"], est["vy"] = meta
    if estado[meta[1] * n + meta[0]] == 5:
        est["t_movv"] = ahora + 110    # vadear el rio es mas lento

def ia_hab_extra_bombero(est, fuegos, ahora):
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


def ia_bombero(est, ahora):
    """IA basica del bombero: va al foco mas cercano, se pone al alcance y lo apaga."""
    from collections import deque
    if est["ver_eval"] or est["tick"]["pausa"] or ahora - est.get("t_mov", 0) < 220:
        return
    est["t_mov"] = ahora
    n, estado = est["n"], est["estado"]
    bx, by = est["bx"], est["by"]
    pend_apagar = {(x, y) for t, x, y in est["pend"] if t == "APAGAR"}
    fuegos = [(i % n, i // n) for i, v in enumerate(estado) if v == 2 and (i % n, i // n) not in pend_apagar]
    if not fuegos:
        return
    ia_ordenar_focos(est, fuegos)
    ia_hab_extra_bombero(est, fuegos, ahora)
    if ia_hab_bombero(est, fuegos):
        return
    if est["agua"] <= 0:
        est["ia_rec"] = True
    elif est["agua"] >= tanque_max():
        est["ia_rec"] = False
    en_rio = est.get("ia_rec", False)
    if not en_rio:
        gastado = False
        for fx, fy in fuegos:
            if est["agua"] <= 0:
                break
            if (fx - bx) ** 2 + (fy - by) ** 2 <= (ALCANCE - 1) ** 2:
                est["pend"].append(("APAGAR", fx, fy)); est["agua"] -= 1; gastado = True
        if gastado:
            return
    tx, ty = fuegos[0]

    def llego(c):
        if en_rio:
            return any(0 <= c[0] + dx < n and 0 <= c[1] + dy < n and estado[(c[1] + dy) * n + c[0] + dx] == 5
                       for dy in range(-RIO_DIST, RIO_DIST + 1) for dx in range(-RIO_DIST, RIO_DIST + 1))
        return (c[0] - tx) ** 2 + (c[1] - ty) ** 2 <= (ALCANCE - 2) ** 2
    # con la proteccion termica activa (y tiempo de sobra) el fuego deja de ser pared
    protegido = ahora + 2000 < est.get("t_prot_fin", 0)
    prev = {(bx, by): None}
    cola = deque([(bx, by)])
    meta = None
    while cola:
        c = cola.popleft()
        if llego(c):
            meta = c
            break
        x, y = c
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < n and 0 <= ny < n and (nx, ny) not in prev and (estado[ny * n + nx] != 2 or protegido):
                prev[(nx, ny)] = c
                cola.append((nx, ny))
    if meta is None and not protegido:
        # camino bloqueado por llamas: activar proteccion termica para cruzarlas
        if estado_hab(est, "t_prot", CD_PROT_MS) == "listo":
            habilidad(est, pygame.K_h, desde_ia=True)
        return
    if meta is None or meta == (bx, by):
        return
    while prev[meta] != (bx, by):
        meta = prev[meta]
    est["bx"], est["by"] = meta
    if estado[meta[1] * n + meta[0]] == 5:
        est["t_mov"] = ahora + 110

def estados_fauna(est):
    """Estado de cada animal segun su situacion y la distancia al fuego (no toca a[2])."""
    n = est["n"]
    fuegos = [(i % n, i // n) for i, v in enumerate(est["estado"]) if v == 2]
    res = []
    for ax, ay, ea, esp in est["animales"]:
        if ea == "salvo":
            res.append("a salvo")
        elif ea == "cargado":
            res.append("en evacuacion")
        else:
            d = min((abs(fx - ax) + abs(fy - ay) for fx, fy in fuegos), default=999)
            if d == 0:
                res.append("herido")
            elif d <= 3:
                res.append("aislado")
            elif d <= 8:
                res.append("asustado")
            elif esp == "loro":
                res.append("escondido")
            else:
                res.append("tranquilo")
    return res

# Reaccion por especie: radio de alarma, pasos de huida por tick y distancia
# a la que se paraliza de miedo (0 = nunca). Nadie muere: si no puede huir, queda pendiente.
FAUNA_REACCION = {
    "tapir":   dict(radio=6,  pasos=2, para=0),
    "jaguar":  dict(radio=8,  pasos=3, para=0),
    "taitetu": dict(radio=7,  pasos=2, para=0),
    "loro":    dict(radio=10, pasos=4, para=0),
}

def _huida_bfs(estado, n, x0, y0, d0, dist, prof=12):
    # Salida de emergencia cuando la huida normal queda atrapada (borde, esquina, llamas alrededor).
    # Busca la celda mas lejana del fuego a <= prof pasos y devuelve el primer paso hacia ella.
    from collections import deque
    for pasar in ((False, True) if d0 <= 3 else (False,)):
        previo = {(x0, y0): None}
        cola = deque([((x0, y0), 0)])
        mejor = None
        while cola:
            (x, y), p = cola.popleft()
            if p > 0:
                dn = dist(x, y)
                if dn > d0 and (mejor is None or dn > mejor[0]):
                    mejor = (dn, x, y)
            if p >= prof:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if (nx, ny) in previo or not (0 <= nx < n and 0 <= ny < n):
                    continue
                v = estado[ny * n + nx]
                if v == 5 or (v == 2 and not pasar):
                    continue
                previo[(nx, ny)] = (x, y)
                cola.append(((nx, ny), p + 1))
        if mejor is not None:
            c = (mejor[1], mejor[2])
            while previo[c] != (x0, y0):
                c = previo[c]
            dc = dist(c[0], c[1])
            if pasar or dc >= d0:
                return (dc, c[0], c[1])
    return None

def mover_fauna(est):
    n, estado = est["n"], est["estado"]
    pend = est.setdefault("pendientes", set())
    fuegos = [(i % n, i // n) for i, v in enumerate(estado) if v == 2]
    if not fuegos:
        pend.clear()
        return
    def dist(x, y):
        return min(abs(fx - x) + abs(fy - y) for fx, fy in fuegos)
    for i, a in enumerate(est["animales"]):
        if a[2] != "libre":
            pend.discard(i)
            continue
        r = FAUNA_REACCION[a[3]]
        d = dist(a[0], a[1])
        if d > r["radio"]:
            pend.discard(i)
            continue
        movido = 0
        if not (0 < d <= r["para"]):
            for _ in range(r["pasos"]):
                mejor = None
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = a[0] + dx, a[1] + dy
                    if 0 <= nx < n and 0 <= ny < n and estado[ny * n + nx] not in (2, 5):
                        dn = dist(nx, ny)
                        if dn > d and (mejor is None or dn > mejor[0]):
                            mejor = (dn, nx, ny)
                if mejor is None:
                    mejor = _huida_bfs(estado, n, a[0], a[1], d, dist)
                if mejor is None:
                    break
                d, a[0], a[1] = mejor
                movido += 1
                if d > r["radio"]:
                    break
        if d <= 3 and movido == 0:
            if i not in pend:
                pend.add(i)
                est["msg"] = "¡" + a[3].capitalize() + " pendiente de rescate!"
                decir(est, "v", "El " + a[3] + " no puede salir solo. Hay que sacarlo antes de que llegue el fuego.", "importante", "pend" + str(i))
        else:
            pend.discard(i)

_TINTE = {"lado": 0, "clave": None, "sup": None}

def tinte_emergencia(pantalla, est):
    """Velo de color sobre el mapa: naranja suave en avanzada, rojo pulsante en critica."""
    import math
    nivel = est.get("nivel")
    if est.get("ver_eval") or nivel not in ("avanzada", "critica"):
        return
    if nivel == "avanzada":
        col, alfa = (255, 140, 30), 25
    else:
        col = (230, 30, 20)
        alfa = int(round((37 + 18 * math.sin(pygame.time.get_ticks() / 190)) / 5) * 5)
    lado = est["n"] * CELDA
    clave = (col, alfa, lado)
    if _TINTE["clave"] != clave:
        if _TINTE["lado"] != lado or _TINTE["sup"] is None:
            _TINTE["sup"] = pygame.Surface((lado, lado), pygame.SRCALPHA)
            _TINTE["lado"] = lado
        _TINTE["sup"].fill((col[0], col[1], col[2], alfa))
        _TINTE["clave"] = clave
    pantalla.blit(_TINTE["sup"], (0, 0))

CAM_ST = {"x": 0.0, "y": 0.0, "listo": False, "sup": None}

CELDA_BASE = 16

def tam_vista(n):
    # Vista en pixeles: lo que cabe en el escritorio (menos panel y barra de titulo), sin pasar del mundo.
    # Con VISTA=<celdas> se fuerza una vista cuadrada (solo para pruebas).
    mundo = n * CELDA
    try:
        k = int(os.environ.get("VISTA", "0"))
    except ValueError:
        k = 0
    if k >= 20:
        return min(mundo, k * CELDA), min(mundo, k * CELDA)
    return (min(mundo, max(200, ALTO_PANT["w"] - PANEL_W - MARGEN_VISTA_X)),
            min(mundo, max(200, ALTO_PANT["h"] - MARGEN_VISTA_Y)))

def superficie_mundo(n):
    # Superficie donde se dibuja todo el mundo; la ventana solo muestra un recorte.
    lado = n * CELDA
    s = CAM_ST["sup"]
    if s is None or s.get_size() != (lado, lado):
        s = pygame.Surface((lado, lado))
        CAM_ST["sup"] = s
    return s

def camara_actualizar(est, n, vw, vh):
    # Camara compartida: sigue el punto medio de los dos personajes, suavizada y sin salir del mundo.
    mundo_px = n * CELDA
    # zoom: se aleja por pasos cuando los dos personajes ya no caben (con histeresis para que no parpadee)
    dx = abs(est["bx"] - est["vx"]) * CELDA + ZOOM_MARGEN_X
    dy = abs(est["by"] - est["vy"]) * CELDA + ZOOM_MARGEN_Y

    def cabe(k, f):
        z = ZOOM_NIVELES[k]
        return ((mundo_px <= vw / z or dx <= vw / z * f) and
                (mundo_px <= vh / z or dy <= vh / z * f))

    k = CAM_ST.get("nivel", 0)
    while k < len(ZOOM_NIVELES) - 1 and not cabe(k, ZOOM_CABE_SALIR):
        k += 1
    if k > 0 and cabe(k - 1, ZOOM_CABE_ENTRAR):
        k -= 1
    CAM_ST["nivel"] = k
    z_obj = ZOOM_NIVELES[k]
    if not CAM_ST["listo"] or "z" not in CAM_ST:
        z = z_obj
    else:
        z = CAM_ST["z"] + (z_obj - CAM_ST["z"]) * 0.18
        if abs(z_obj - z) < 0.004:
            z = z_obj
    CAM_ST["z"] = z
    sw = min(mundo_px, int(round(vw / z)))
    sh = min(mundo_px, int(round(vh / z)))
    dw = vw if sw < mundo_px else min(vw, int(round(mundo_px * z)))
    dh = vh if sh < mundo_px else min(vh, int(round(mundo_px * z)))
    CAM_ST["sw"], CAM_ST["sh"], CAM_ST["dw"], CAM_ST["dh"] = sw, sh, dw, dh
    CAM_ST["ox"], CAM_ST["oy"] = (vw - dw) // 2, (vh - dh) // 2
    max_x, max_y = max(0, mundo_px - sw), max(0, mundo_px - sh)
    mx = (est["bx"] + est["vx"]) / 2 * CELDA + CELDA / 2
    my = (est["by"] + est["vy"]) / 2 * CELDA + CELDA / 2
    if pygame.time.get_ticks() < CAM_ST.get("libre_hasta", 0):   # mirando otra zona desde el minimapa
        mx, my = CAM_ST["libre"]
    obj_x = max(0.0, min(float(max_x), mx - sw / 2))
    obj_y = max(0.0, min(float(max_y), my - sh / 2))
    if not CAM_ST["listo"]:
        CAM_ST["x"], CAM_ST["y"], CAM_ST["listo"] = obj_x, obj_y, True
    else:
        CAM_ST["x"] += (obj_x - CAM_ST["x"]) * 0.2
        CAM_ST["y"] += (obj_y - CAM_ST["y"]) * 0.2
    CAM_ST["x"] = max(0.0, min(float(max_x), CAM_ST["x"]))
    CAM_ST["y"] = max(0.0, min(float(max_y), CAM_ST["y"]))
    return int(CAM_ST["x"]), int(CAM_ST["y"])

ZOOM_NIVELES = (1.0, 0.75, 0.5)   # zoom de la camara: 100%, 75% y 50%
ZOOM_MARGEN_X = 120; ZOOM_MARGEN_Y = 140   # px que deben sobrar alrededor de los dos personajes
ZOOM_CABE_SALIR = 0.9; ZOOM_CABE_ENTRAR = 0.75   # histeresis: se aleja pasando 90%, se acerca bajo 75%
COLOR_BANDAS_VISTA = (10, 14, 12)   # fondo donde la vista es mas ancha o alta que el mapa
FLECHA_MARGEN = 30                  # distancia al borde de la vista de la flecha del companero


def camara_blit(destino, mundo, vw, vh, cx, cy):
    # Dibuja en la ventana lo que ve la camara (con zoom); lo que queda fuera del mapa es fondo oscuro.
    sw, sh = CAM_ST.get("sw", vw), CAM_ST.get("sh", vh)
    dw, dh = CAM_ST.get("dw", vw), CAM_ST.get("dh", vh)
    ox, oy = CAM_ST.get("ox", 0), CAM_ST.get("oy", 0)
    W, H = mundo.get_size()
    cx, cy = max(0, min(cx, W - sw)), max(0, min(cy, H - sh))
    if (sw, sh) == (dw, dh):
        destino.blit(mundo, (ox, oy), pygame.Rect(cx, cy, sw, sh))
        return
    if dw < vw or dh < vh:
        destino.fill(COLOR_BANDAS_VISTA, (0, 0, vw, vh))
    parte = mundo.subsurface(pygame.Rect(cx, cy, sw, sh))
    destino.blit(pygame.transform.scale(parte, (dw, dh)), (ox, oy))


def camara_a_pantalla(wx, wy, cam):
    # pixel de mundo -> pixel de la ventana (con zoom)
    z = CAM_ST.get("z", 1.0)
    return (int(round((wx - cam[0]) * z)) + CAM_ST.get("ox", 0),
            int(round((wy - cam[1]) * z)) + CAM_ST.get("oy", 0))


def camara_a_mundo(mx, my):
    # pixel de la ventana -> pixel de mundo (con zoom)
    z = CAM_ST.get("z", 1.0)
    return ((mx - CAM_ST.get("ox", 0)) / z + int(CAM_ST["x"]),
            (my - CAM_ST.get("oy", 0)) / z + int(CAM_ST["y"]))


def camara_en_mundo(mx, my):
    # True si el pixel de la ventana cae sobre el mapa (no sobre las bandas oscuras)
    ox, oy = CAM_ST.get("ox", 0), CAM_ST.get("oy", 0)
    return (ox <= mx < ox + CAM_ST.get("dw", 10 ** 6)) and (oy <= my < oy + CAM_ST.get("dh", 10 ** 6))


def dibujar_flechas_companero(pantalla, est, fnt, vw, vh, cam):
    # Flecha en el borde de la vista, con el color del personaje, cuando ese personaje queda fuera de cuadro.
    import math
    hechas = []
    for k, col, ini in (("b", (255, 140, 40), "B"), ("v", (90, 220, 130), "V")):
        sx, sy = camara_a_pantalla(est[k + "x"] * CELDA + CELDA // 2, est[k + "y"] * CELDA + CELDA // 2 - 12, cam)
        if 10 <= sx <= vw - 10 and 10 <= sy <= vh - 10:
            continue
        dxv, dyv = sx - vw / 2, sy - vh / 2
        t = min((vw / 2 - FLECHA_MARGEN) / abs(dxv) if dxv else 1e9,
                (vh / 2 - FLECHA_MARGEN) / abs(dyv) if dyv else 1e9)
        px, py = vw / 2 + dxv * t, vh / 2 + dyv * t
        if px < 396 and py < 82:
            py = 82            # no tapar el cuadro de datos de arriba
        if px < 636 and py > vh - 62:
            py = vh - 62       # ni la barra de estado de abajo
        a = math.atan2(dyv, dxv)
        ux, uy = math.cos(a), math.sin(a)
        nx, ny = -uy, ux
        for ext, col_f in ((3, (0, 0, 0)), (0, col)):
            tip = (px + ux * (25 + ext), py + uy * (25 + ext))
            b1 = (px + ux * (11 - ext) + nx * (9 + ext), py + uy * (11 - ext) + ny * (9 + ext))
            b2 = (px + ux * (11 - ext) - nx * (9 + ext), py + uy * (11 - ext) - ny * (9 + ext))
            pygame.draw.polygon(pantalla, col_f, [tip, b1, b2])
        pygame.draw.circle(pantalla, (0, 0, 0), (int(px), int(py)), 15)
        pygame.draw.circle(pantalla, col, (int(px), int(py)), 13)
        t_i = fnt.render(ini, True, (20, 20, 20))
        pantalla.blit(t_i, (int(px) - t_i.get_width() // 2, int(py) - t_i.get_height() // 2))
        hechas.append(ini)
    return hechas


MINI = {"sup": None, "fuego": None, "S": 0, "img": None}

def minimapa_base(est, n, S):
    # Terreno reducido + fuego + refugio. Solo se rehace cuando cambia el mapa o el tamano.
    if MINI["sup"] is est["sup"] and MINI["fuego"] is est["fuego"] and MINI["S"] == S:
        return MINI["img"]
    try:
        img = pygame.transform.smoothscale(est["sup"], (S, S))
    except ValueError:
        img = pygame.transform.scale(est["sup"], (S, S))
    k = S / n
    lado = max(2, int(k) + 1)
    for x, y in est["fuego"]:
        img.fill((255, 120, 30), (int(x * k), int(y * k), lado, lado))
    rx, ry, rw, rh = est["refugio"]
    pygame.draw.rect(img, (120, 255, 160), (int(rx * k), int(ry * k), max(2, int(rw * k)), max(2, int(rh * k))), 1)
    MINI.update(sup=est["sup"], fuego=est["fuego"], S=S, img=img)
    return img

def dibujar_minimapa(pantalla, est, n, px, py, vista_w, vista_h, cam, fnt):
    # Minimapa del mundo entero en el panel: animales, personajes y rectangulo de la camara.
    S = min(PANEL_W - 24, vista_h - (py + 22) - 10)
    if S < 64:
        CAM_ST["mini"] = None
        return
    pantalla.blit(fnt.render("MAPA", True, (90, 40, 10)), (px + 1, py + 1))
    pantalla.blit(fnt.render("MAPA", True, (255, 200, 90)), (px, py))
    pygame.draw.line(pantalla, (230, 170, 60), (px, py + 17), (px + PANEL_W - 24, py + 17), 2)
    r = pygame.Rect(px, py + 22, S, S)
    CAM_ST["mini"] = r
    pantalla.blit(minimapa_base(est, n, S), r.topleft)
    k = S / n
    for a in est["animales"]:
        col = (120, 255, 160) if a[2] == "salvo" else (255, 230, 60)
        pantalla.fill(col, (r.x + int(a[0] * k), r.y + int(a[1] * k), 2, 2))
    _ah = pygame.time.get_ticks()
    if (_ah // 250) % 2 == 0:
        for mx_, my_, mcol, mfin in est.get("marcas", []):
            if mfin > _ah:
                xx, yy = r.x + int(mx_ * k), r.y + int(my_ * k)
                pantalla.fill((0, 0, 0), (xx - 3, yy - 3, 8, 8))
                pantalla.fill(mcol, (xx - 2, yy - 2, 6, 6))
    for qx, qy, col in ((est["bx"], est["by"], (255, 140, 40)), (est["vx"], est["vy"], (90, 200, 255))):
        x, y = r.x + int(qx * k), r.y + int(qy * k)
        pantalla.fill((0, 0, 0), (x - 2, y - 2, 6, 6))
        pantalla.fill(col, (x - 1, y - 1, 4, 4))
    f = S / (n * CELDA)
    pygame.draw.rect(pantalla, (255, 255, 255),
                     (r.x + int(cam[0] * f), r.y + int(cam[1] * f), max(3, int(CAM_ST.get("sw", vista_w) * f)), max(3, int(CAM_ST.get("sh", vista_h) * f))), 1)
    pygame.draw.rect(pantalla, (230, 170, 60), r.inflate(2, 2), 1)

def mini_clic(mx, my, n):
    # Clic en el minimapa: la camara mira ese punto 4 s y luego vuelve a seguir a los personajes.
    r = CAM_ST["mini"]
    CAM_ST["libre"] = ((mx - r.x) / r.w * n * CELDA, (my - r.y) / r.h * n * CELDA)
    CAM_ST["libre_hasta"] = pygame.time.get_ticks() + 4000

def pajaros_ambiente(est):
    """Pajaros de fondo: suenan con el bosque sano y se apagan al llegar a 15% de perdida."""
    s = AJ["snd"].get("amb_pajaros")
    if not s:
        return
    try:
        perdida = 100 - est["estado"].count(1) * 100 // est["veg0"]
        f = 0.0 if est["ver_eval"] else max(0.0, 1.0 - perdida / 15.0)
        f = round(f * 20) / 20
        if f != AJ.get("paj_f"):
            AJ["paj_f"] = f
            aplicar_volumen()
        ahora = pygame.time.get_ticks()
        if f > 0 and s.get_num_channels() == 0:
            if "t_paj" not in est:
                est["t_paj"] = ahora
            elif ahora - est["t_paj"] > 4000:
                s.play(fade_ms=800)
                est.pop("t_paj")
        else:
            est.pop("t_paj", None)
    except Exception:
        pass

def chillar_fauna(est):
    """Un chillido por especie al pasar a asustado/aislado/herido; uno por tick y con pausa."""
    ya = est.setdefault("chillaron", set())
    sts = estados_fauna(est)
    peso = {"herido": 3, "aislado": 2, "asustado": 1}
    nuevos = []
    for i, (a, st) in enumerate(zip(est["animales"], sts)):
        if a[2] == "libre" and st in peso:
            if i not in ya:
                ya.add(i)
                nuevos.append((peso[st], i))
        else:
            ya.discard(i)
    if nuevos:
        ahora = pygame.time.get_ticks()
        if ahora - est.get("t_chillido", -99999) > 1500:
            est["t_chillido"] = ahora
            nuevos.sort(reverse=True)
            sonar("chillido_" + est["animales"][nuevos[0][1]][3])

def actualizar_emergencia(est):
    veg = est["estado"].count(1)
    quem = est["estado"].count(2)
    perdida = 100 - veg * 100 // est["veg0"]
    _prev = est.get("nivel")
    est["nivel"] = "inicial" if perdida < 15 else "avanzada" if perdida < 35 else "critica"
    if est["nivel"] != _prev and "dlg" in est:
        if est["nivel"] == "avanzada":
            sonar("alerta_avanzada")
            decir(est, "b", "Se está extendiendo. Hay que priorizar los focos.", "importante", "avanzada")
        elif est["nivel"] == "critica":
            sonar("alerta_critica")
            decir(est, "b", "Ok, ahora sí se puso serio. Todos a lo suyo.", "critico", "critica")
    if est["nivel"] == "critica" and MODO_ESP["id"] not in ("record", "desafio"):
        if est["cuenta"] is None:
            est["cuenta"] = CUENTA_RONDAS
        else:
            est["cuenta"] -= 1
            if 0 < est["cuenta"] <= 3:
                sonar("alerta_tic")
    if MODO_ESP["id"] != "desafio" and (quem == 0 or (est["cuenta"] is not None and est["cuenta"] <= 0 and est["evaluacion"] is None)):
        _primera = est["evaluacion"] is None
        est["evaluacion"] = evaluar(est); est["final_pend"] = True
        est["ver_eval"] = True
        if _primera:
            try:
                _tit = str(est["evaluacion"].get("titulo", ""))
                _snd = AJ["snd"].get("derrota" if _tit.startswith("MISION FALLIDA") else "recompensa")
                if _snd:
                    _snd.play()
            except Exception:
                pass

AJUSTES_RUTA = os.path.join("output", "ajustes.json")
AJ = {"mus": 0.5, "amb": 0.5, "efx": 0.5, "mute": False, "t": -10000, "snd": {}, "f": None}
CAT_SND = {"musica": "mus", "fuego": "amb", "amb_viento": "amb", "amb_pajaros": "amb"}   # canal de cada sonido; el resto es "efx"
BASE_VOL = {"musica": 0.35, "amb_viento": 0.3, "amb_pajaros": 0.5}   # volumen base de cada sonido; los efectos usan 1.0


def aplicar_volumen():
    for k, s in AJ["snd"].items():
        try:
            s.set_volume(0.0 if AJ["mute"] else AJ[CAT_SND.get(k, "efx")] * BASE_VOL.get(k, 1.0) * (AJ.get("paj_f", 1.0) if k == "amb_pajaros" else 1.0))
        except Exception:
            pass


def cargar_ajustes():
    import json as _j
    try:
        with open(AJUSTES_RUTA, encoding="utf-8") as f:
            d = _j.load(f)
        base = float(d.get("vol", 0.5))   # compatible con ajustes antiguos
        for c in ("mus", "amb", "efx"):
            AJ[c] = max(0.0, min(1.0, float(d.get(c, base))))
        AJ["mute"] = bool(d.get("mute", False))
    except Exception:
        pass


def guardar_ajustes():
    import json as _j
    try:
        os.makedirs("output", exist_ok=True)
        with open(AJUSTES_RUTA, "w", encoding="utf-8") as f:
            _j.dump({"mus": AJ["mus"], "amb": AJ["amb"], "efx": AJ["efx"], "mute": AJ["mute"]}, f)
    except Exception:
        pass


def cambiar_volumen(delta, canal="mus"):
    AJ[canal] = round(max(0.0, min(1.0, AJ[canal] + delta)), 2)
    AJ["mute"] = False
    AJ["t"] = pygame.time.get_ticks()
    aplicar_volumen()
    guardar_ajustes()


def _barra_vol(pantalla, x, y, ancho, texto, frac, activo=False, mute=False):
    # Panel oscuro con texto y barra verde: el mismo aspecto en el inicio, los ajustes y la pausa.
    if AJ["f"] is None:
        AJ["f"] = pygame.font.Font(None, 20)
    pygame.draw.rect(pantalla, (20, 24, 28), (x - 6, y - 4, ancho + 12, 40), border_radius=6)
    if activo:
        pygame.draw.rect(pantalla, (255, 170, 60), (x - 6, y - 4, ancho + 12, 40), 2, border_radius=6)
    pantalla.blit(AJ["f"].render(texto, True, (255, 200, 80) if activo else (235, 235, 235)), (x, y))
    pygame.draw.rect(pantalla, (70, 70, 70), (x, y + 20, ancho, 8), border_radius=4)
    if not mute:
        pygame.draw.rect(pantalla, (120, 255, 160), (x, y + 20, int(ancho * frac), 8), border_radius=4)

def dibujar_barra_volumen(pantalla, x, y, ancho=150):
    txt = "Silenciado" if AJ["mute"] else "Musica " + str(int(round(AJ["mus"] * 100))) + "%"
    _barra_vol(pantalla, x, y, ancho, txt, AJ["mus"], False, AJ["mute"])


PAUSA_TABS = ["Controles", "Habilidades", "Fauna", "Audio"]
PAUSA_CTRL = [
    ("BOMBERO", [("Flechas", "moverse"), ("Clic izquierdo", "cortafuegos"), ("Clic derecho", "mochila de agua"),
                 ("G", "manguera de presion"), ("T", "torre de vigilancia"), ("H", "proteccion termica")]),
    ("VETERINARIA", [("W A S D", "moverse"), ("E", "recoger o soltar un animal"),
                     ("X", "rastreo animal"), ("Q", "senal de auxilio"), ("K", "conocimiento silvestre"),
                     ("F", "apoyo al bombero")]),
    ("GENERAL", [("V", "mapa de riesgo (El Vigia)"), ("P", "pausa y ayuda"), ("O", "ajustes de audio"),
                 ("M", "silenciar"), ("N", "Cuaderno de Guardianes"), ("Retroceso", "deshacer"),
                 ("R", "reiniciar"), ("I", "imagen de resultados (al final)")]),
]
# (prefijo del icono, nombre visible, descripcion, clave de recarga, duracion)
PAUSA_HAB = [
    ("BOMBERO", [("Mochila", "Mochila de agua", "Clic derecho apaga una celda en llamas. Se recarga junto al rio.", "agua"),
                 ("Cortafuegos", "Cortafuegos", "Clic izquierdo crea una barrera que frena el fuego.", "cf"),
                 ("Manguera", "Manguera de presion (G)", "Apaga varios focos cercanos; gasta una carga por foco.", "t_mang"),
                 ("Proteccion", "Proteccion termica (H)", "Durante 6 s cruzas celdas en llamas sin dano.", "t_prot"),
                 ("Torre", "Torre de vigilancia (T)", "Marca los focos que hay alrededor del bombero.", "t_torre")]),
    ("VETERINARIA", [("Rescate", "Rescate (E)", "Recoge o suelta un animal cercano. Llevalo al refugio.", None),
                     ("Apoyo", "Apoyo al bombero (F)", "A 2 celdas o menos le da +2 de agua y +15 de vida.", "apoyo"),
                     ("Rastreo", "Rastreo animal (X)", "Marca los animales que hay cerca.", "t_rastreo"),
                     ("Senal", "Senal de auxilio (Q)", "Marca los animales heridos, aislados o asustados.", "t_senal"),
                     ("Conocimiento", "Conocimiento silvestre (K)", "Identifica al animal cercano y guarda su ficha en el Cuaderno.", "t_conoc")]),
]

def _rects_pausa(w, h):
    marco = pygame.Rect(30, 30, w - 60, h - 60)
    tw = (marco.w - 48) // 4
    return marco, [pygame.Rect(marco.x + 24 + i * tw, marco.y + 52, tw - 6, 30) for i in range(4)]

def _recarga_pausa(est, clave):
    if clave is None:
        return ""
    if clave == "agua":
        return f"{est['agua']}/{tanque_max()}"
    if clave == "cf":
        return estado_cortafuego(est)
    if clave == "apoyo":
        return estado_apoyo(est)
    cd = {"t_mang": CD_MANGUERA_MS, "t_prot": CD_PROT_MS, "t_torre": CD_TORRE_MS,
          "t_rastreo": CD_RASTREO_MS, "t_senal": CD_SENAL_MS, "t_conoc": CD_CONOC_MS}[clave]
    return estado_hab(est, clave, cd)

def _dibujar_pausa(pantalla, est, tab, sel, fondo, inicio):
    w, h = pantalla.get_size()
    F = _SPRITES.setdefault("pausa_f2", {})
    if not F:
        F["t"] = _fpx_menu(28); F["s"] = _fpx_menu(18); F["p"] = _fpx_menu(14)
    f_t, f_s, f_p = F["t"], F["s"], F["p"]
    pantalla.blit(fondo, (0, 0))
    velo = pygame.Surface((w, h), pygame.SRCALPHA); velo.fill((0, 0, 0, 200)); pantalla.blit(velo, (0, 0))
    marco, rt = _rects_pausa(w, h)
    _ui_panel(pantalla, marco)
    pantalla.blit(f_t.render("CÓMO SE JUEGA" if inicio else "PAUSA", False, UI["oro"]), (marco.x + 28, marco.y + 14))
    for i, r in enumerate(rt):
        if i == tab:
            _cu_boton_px(pantalla, r, UI["brasa"], UI["brasa_hi"], UI["brasa_lo"], (58, 24, 8))
            ct = (255, 255, 245)
        else:
            _cu_boton_px(pantalla, r, UI["bosque"], UI["bosque_hi"], UI["bosque_lo"], UI["negro"])
            ct = UI["texto"]
        t = f_p.render(str(i + 1) + "  " + PAUSA_TABS[i], False, ct)
        pantalla.blit(t, t.get_rect(center=r.center))
    x1 = marco.x + 30
    x2 = marco.x + 30 + marco.w // 2
    y0 = marco.y + 100
    mitad = marco.w // 2 - 54
    if tab == 0:
        def bloque(x, y, titulo, filas):
            pantalla.blit(f_s.render(titulo, False, UI["oro_hi"]), (x, y))
            pygame.draw.line(pantalla, UI["oro"], (x, y + 22), (x + mitad, y + 22))
            y += 32
            for tecla, texto in filas:
                pantalla.blit(f_p.render(tecla, False, UI["oro_hi"]), (x, y))
                pantalla.blit(f_p.render(texto, False, UI["texto"]), (x + 140, y))
                y += 22
            return y + 10
        y = bloque(x1, y0, PAUSA_CTRL[0][0], PAUSA_CTRL[0][1])
        bloque(x1, y, PAUSA_CTRL[1][0], PAUSA_CTRL[1][1])
        bloque(x2, y0, PAUSA_CTRL[2][0], PAUSA_CTRL[2][1])
    elif tab == 1:
        for col, (titulo, filas) in enumerate(PAUSA_HAB):
            x = x1 if col == 0 else x2
            y = y0
            pantalla.blit(f_s.render(titulo, False, UI["oro_hi"]), (x, y))
            pygame.draw.line(pantalla, UI["oro"], (x, y + 22), (x + mitad, y + 22))
            y += 32
            for pref, nombre, desc, clave in filas:
                dibujar_icono_hab(pantalla, pref, est, x, y + 2)
                rec = _recarga_pausa(est, clave)
                pantalla.blit(f_p.render(nombre + ("   " + rec if rec else ""), False, UI["oro_hi"]), (x + 20, y))
                for k, lin in enumerate(_ajustar(desc, f_p, mitad - 30)[:2]):
                    pantalla.blit(f_p.render(lin, False, UI["texto"]), (x + 20, y + 18 + 18 * k))
                y += 58
    elif tab == 2:
        pantalla.blit(f_s.render("ANIMALES DEL NIVEL", False, UI["oro_hi"]), (x1, y0))
        pygame.draw.line(pantalla, UI["oro"], (x1, y0 + 22), (x1 + mitad, y0 + 22))
        y = y0 + 32
        for i_a, (a, st) in enumerate(zip(est["animales"], estados_fauna(est))):
            if i_a in est.get("tratados", ()) and st in ("herido", "aislado", "asustado"):
                st = "atendido"
            pantalla.blit(f_p.render(a[3].capitalize() + ": " + st, False, ESP_INFO[a[3]][1]), (x1, y)); y += 22
        pantalla.blit(f_s.render("ESTADOS", False, UI["oro_hi"]), (x2, y0))
        pygame.draw.line(pantalla, UI["oro"], (x2, y0 + 22), (x2 + mitad, y0 + 22))
        y = y0 + 32
        for lin in ("Herido: el fuego está en su celda.", "Aislado: el fuego está a 3 celdas o menos.",
                    "Asustado: el fuego está a 8 celdas o menos.", "Tranquilo: el fuego está lejos.",
                    "En evacuación: va contigo hacia el refugio.", "A salvo: ya llegó al refugio.",
                    "Los animales no mueren: si no pueden huir,", "quedan pendientes de rescate."):
            pantalla.blit(f_p.render(lin, False, UI["texto"]), (x2, y)); y += 22
    else:
        canales = [("mus", "Música"), ("amb", "Ambiente (fuego, viento, aves)"), ("efx", "Efectos")]
        ancho = 300; x0 = marco.centerx - ancho // 2
        for i, (c, nom) in enumerate(canales):
            y = y0 + 20 + i * 64
            _barra_vol(pantalla, x0, y, ancho, nom + "  " + str(int(round(AJ[c] * 100))) + "%", AJ[c], i == sel, AJ["mute"])
        if AJ["mute"]:
            pantalla.blit(f_s.render("SILENCIADO (M)", False, UI["alerta"]), (x0, y0 + 20 + 3 * 64))
    pie = "Tab o 1-4: pestañas   |   Esc, P o Enter: continuar" + ("   |   Audio: arriba/abajo canal, izq/der volumen, M silenciar" if tab == 3 else "")
    pantalla.blit(f_p.render(pie, False, UI["ceniza"]), (marco.x + 30, marco.bottom - 34))

def pantalla_pausa(pantalla, est, fuente, inicio=False):
    """Pausa con ayuda en pestanas. Se abre con P y al empezar la partida."""
    fondo = pantalla.copy()
    w, h = pantalla.get_size()
    tab, sel = 0, 0
    canales = ["mus", "amb", "efx"]
    b_menu = pygame.Rect(w - 330, 6, 150, 28)
    b_salir = pygame.Rect(w - 170, 6, 150, 28)
    reloj = pygame.time.Clock()
    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.event.post(pygame.event.Event(pygame.QUIT))
                guardar_ajustes()
                return "salir"
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE, pygame.K_p, pygame.K_RETURN, pygame.K_KP_ENTER):
                    sonar("ui_volver"); guardar_ajustes()
                    return None
                elif e.key == pygame.K_TAB:
                    tab = (tab + 1) % 4; sonar("ui_mover")
                elif e.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4):
                    tab = e.key - pygame.K_1; sonar("ui_mover")
                elif e.key == pygame.K_m:
                    AJ["mute"] = not AJ["mute"]; aplicar_volumen(); guardar_ajustes()
                elif tab == 3 and e.key == pygame.K_UP:
                    sel = (sel - 1) % 3; sonar("ui_mover")
                elif tab == 3 and e.key == pygame.K_DOWN:
                    sel = (sel + 1) % 3; sonar("ui_mover")
                elif tab == 3 and e.key in (pygame.K_LEFT, pygame.K_RIGHT):
                    cambiar_volumen(0.1 if e.key == pygame.K_RIGHT else -0.1, canales[sel])
                    if canales[sel] == "efx":
                        sonar("ui_mover")
                elif e.key == pygame.K_RIGHT:
                    tab = (tab + 1) % 4; sonar("ui_mover")
                elif e.key == pygame.K_LEFT:
                    tab = (tab - 1) % 4; sonar("ui_mover")
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and not inicio and b_menu.collidepoint(e.pos):
                sonar("ui_aceptar"); guardar_ajustes()
                return "menu"
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and not inicio and b_salir.collidepoint(e.pos):
                sonar("ui_aceptar"); guardar_ajustes()
                return "salir"
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                for i, r in enumerate(_rects_pausa(w, h)[1]):
                    if r.collidepoint(e.pos) and tab != i:
                        tab = i; sonar("ui_mover")
        _dibujar_pausa(pantalla, est, tab, sel, fondo, inicio)
        if not inicio:
            _mp = pygame.mouse.get_pos()
            for _r, _t in ((b_menu, "Menú principal"), (b_salir, "Salir del juego")):
                _ui_boton(pantalla, _r, _t, _r.collidepoint(_mp))
        pygame.display.flip()
        reloj.tick(30)

_PANEL_ICONOS = (
    ("BOMBERO", (("Mochila", "D", None), ("Cortafuegos", "I", "t_cf"), ("Manguera", "G", "t_mang"),
                 ("Proteccion", "H", "t_prot"), ("Torre", "T", "t_torre"))),
    ("VETERINARIA", (("Rescate", "E", None), ("Apoyo", "F", "t_apoyo"),
                     ("Rastreo", "X", "t_rastreo"), ("Senal", "Q", "t_senal"), ("Conocimiento", "K", "t_conoc"))),
)

def panel_resumen(pantalla, est, fnt, px, py):
    """Panel minimo: fila de iconos de habilidades con recarga y una pista de ayuda."""
    for titulo, items in _PANEL_ICONOS:
        pantalla.blit(fnt.render(titulo, True, (90, 40, 10)), (px + 1, py + 1)); pantalla.blit(fnt.render(titulo, True, (255, 200, 90)), (px, py))
        pygame.draw.line(pantalla, (230, 170, 60), (px, py + 17), (px + PANEL_W - 24, py + 17), 2)
        py += 22
        for k, (pref, tecla, clave) in enumerate(items):
            x = px + k * 30
            s = pygame.Surface((12, 13), pygame.SRCALPHA)
            dibujar_icono_hab(s, pref, est, 0, 0)
            pygame.draw.rect(pantalla, (20, 28, 24), (x - 2, py - 2, 28, 30), border_radius=4); pygame.draw.rect(pantalla, (120, 90, 40), (x - 2, py - 2, 28, 30), 1, border_radius=4)
            pantalla.blit(pygame.transform.scale(s, (24, 26)), (x, py))
            t = fnt.render(tecla, True, (255, 235, 150))
            pantalla.blit(t, (x + 12 - t.get_width() // 2, py + 28))
        py += 52
    pantalla.blit(fnt.render("P: ayuda y pausa", True, (200, 200, 200)), (px, py))
    pantalla.blit(fnt.render("O: audio   N: cuaderno", True, (200, 200, 200)), (px, py + 18))
    return py + 44

def ajustes_audio(pantalla):
    """Pantalla de ajustes: tres barras independientes (musica, ambiente, efectos)."""
    fondo = pantalla.copy()
    w, h = pantalla.get_size()
    f_t = pygame.font.Font(None, 40); f_o = pygame.font.Font(None, 28); f_p = pygame.font.Font(None, 22)
    canales = [("mus", "Música"), ("amb", "Ambiente (fuego)"), ("efx", "Efectos")]
    sel = 0
    reloj = pygame.time.Clock()
    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.event.post(pygame.event.Event(pygame.QUIT))
                guardar_ajustes()
                return
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE, pygame.K_o, pygame.K_RETURN, pygame.K_KP_ENTER):
                    sonar("ui_volver")
                    guardar_ajustes()
                    return
                elif e.key == pygame.K_UP:
                    sel = (sel - 1) % 3; sonar("ui_mover")
                elif e.key == pygame.K_DOWN:
                    sel = (sel + 1) % 3; sonar("ui_mover")
                elif e.key == pygame.K_LEFT:
                    cambiar_volumen(-0.1, canales[sel][0])
                    if canales[sel][0] == "efx":
                        sonar("ui_mover")
                elif e.key == pygame.K_RIGHT:
                    cambiar_volumen(0.1, canales[sel][0])
                    if canales[sel][0] == "efx":
                        sonar("ui_mover")
                elif e.key == pygame.K_m:
                    AJ["mute"] = not AJ["mute"]; aplicar_volumen(); guardar_ajustes()
        pantalla.blit(fondo, (0, 0))
        velo = pygame.Surface((w, h), pygame.SRCALPHA); velo.fill((0, 0, 0, 190)); pantalla.blit(velo, (0, 0))
        t = f_t.render("Ajustes de audio", True, (255, 255, 255))
        pantalla.blit(t, (w // 2 - t.get_width() // 2, h // 2 - 130))
        ancho = 260; x0 = w // 2 - ancho // 2
        for i, (c, nom) in enumerate(canales):
            y = h // 2 - 70 + i * 55
            _barra_vol(pantalla, x0, y, ancho, nom + "  " + str(int(round(AJ[c] * 100))) + "%", AJ[c], i == sel, AJ["mute"])
        if AJ["mute"]:
            m = f_o.render("SILENCIADO (M para activar)", True, (255, 120, 120))
            pantalla.blit(m, (w // 2 - m.get_width() // 2, h // 2 + 100))
        ayuda = f_p.render("Arriba/Abajo: canal   Izq/Der: volumen   M: silenciar   Esc u O: cerrar", True, (200, 200, 200))
        pantalla.blit(ayuda, (w // 2 - ayuda.get_width() // 2, h // 2 + 135))
        pygame.display.flip()
        reloj.tick(30)


def frames_fuego():
    """6 formas de llama (3 y sus espejos) y 2 resplandores. Se construyen una vez."""
    if "fuego_frames" not in _SPRITES:
        base = obtener_tiles()["fuego"]
        fr = list(base) + [pygame.transform.flip(s, True, False) for s in base]
        glow = []
        for a in (30, 52):
            g = pygame.Surface((CELDA * 3, CELDA * 3), pygame.SRCALPHA)
            pygame.draw.circle(g, (255, 120, 30, a), (CELDA * 3 // 2, CELDA * 3 // 2), CELDA * 3 // 2)
            glow.append(g)
        _SPRITES["fuego_frames"] = (fr, glow)
    return _SPRITES["fuego_frames"]


MAX_PART = 260

def actualizar_particulas(est, n, niv):
    """Brasas, humo y cenizas. Cada particula: [x, y, vx, vy, edad, vida, tipo, tam]."""
    import math
    P = est.setdefault("part", [])
    ang = math.radians(niv["viento_ang"])
    wx, wy = math.cos(ang) * niv["viento_fuerza"], math.sin(ang) * niv["viento_fuerza"]
    fuego = est["fuego"] if isinstance(est["fuego"], (list, tuple)) else list(est["fuego"])
    if fuego and len(P) < MAX_PART:
        for x, y in random.sample(fuego, min(len(fuego), 3)):
            cx, cy = x * CELDA + CELDA // 2, y * CELDA + CELDA // 2
            if random.random() < 0.55:      # humo
                P.append([cx + random.uniform(-3, 3), cy, wx * 0.5, -0.5 + wy * 0.3,
                          0, random.randint(50, 80), "humo", random.randint(3, 5)])
            if random.random() < 0.30:      # brasa
                P.append([cx, cy, wx * 0.9 + random.uniform(-0.5, 0.5), random.uniform(-2.0, -0.9),
                          0, random.randint(14, 30), "brasa", 2])
    est_c = est["estado"]
    if len(P) < MAX_PART:
        for _ in range(3):                  # ceniza sobre celdas ya quemadas
            r = random.randrange(n * n)
            if est_c[r] == 3 and random.random() < 0.15:
                P.append([(r % n) * CELDA + random.randint(0, CELDA - 1), (r // n) * CELDA - 8,
                          wx * 0.1, 0.3, 0, random.randint(25, 45), "ceniza", 1])
    if est.get("nivel") != "critica" and sum(1 for q in P if q[6] == "hoja") < 28 and random.random() < 0.25:
        L = n * CELDA
        if abs(wx) >= abs(wy):
            hx = -4 if wx > 0 else L + 4
            hy = random.uniform(0, L)
        else:
            hx = random.uniform(0, L)
            hy = -4 if wy > 0 else L + 4
        P.append([hx, hy, wx * 2.2 + 0.3 * (1 if wx >= 0 else -1), wy * 2.2, 0,
                  random.randint(150, 260), "hoja", random.randint(0, 2)])
    for p in P:
        p[0] += p[2]; p[1] += p[3]; p[4] += 1
        if p[6] == "hoja":
            p[1] += math.sin(p[4] / 7.0 + p[7]) * 0.6
        if p[6] == "humo":
            p[7] = min(9, p[7] + 0.05)
    est["part"] = [p for p in P if p[4] < p[5]]


def dibujar_particulas(pantalla, est):
    cache = _SPRITES.setdefault("humo_surf", {})
    for x, y, vx, vy, edad, vida, tipo, tam in est.get("part", []):
        f = 1.0 - edad / vida
        if tipo == "humo":
            r = int(tam)
            tono = 0 if f > 0.75 else (1 if f > 0.5 else 2)
            s = cache.get((r, tono))
            if s is None:
                col = ((200, 145, 105), (165, 152, 145), (140, 140, 140))[tono]
                s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
                pygame.draw.circle(s, col + (110,), (r, r), r)
                pygame.draw.circle(s, col + (255,), (r, r), max(1, int(r * 0.6)))
                cache[(r, tono)] = s
            s.set_alpha(int(100 * f))
            pantalla.blit(s, (int(x) - r, int(y) - r))
        elif tipo == "brasa":
            col = (255, int(60 + 150 * f), 20)
            pygame.draw.rect(pantalla, col, (int(x), int(y), 2, 2))
            if f > 0.35 and (edad // 3) % 2 == 0:
                pantalla.set_at((int(x), int(y)), (255, 240, 170))
            if f > 0.6:
                pantalla.set_at((int(x) + 2, int(y) - 1), (200, 60, 20))
        elif tipo == "hoja":
            _ch = ((90, 150, 60), (60, 120, 50), (170, 130, 60))[int(tam) % 3]
            pygame.draw.rect(pantalla, _ch, (int(x), int(y), 3, 2))
            pantalla.set_at((int(x) + 1, int(y)), tuple(min(255, c + 60) for c in _ch))
        else:
            _cx = int(x) + (edad // 6) % 3 - 1
            pygame.draw.rect(pantalla, (190, 190, 190) if f > 0.4 else (130, 130, 130), (_cx, int(y), 2, 2))
            if f > 0.4:
                pantalla.set_at((_cx, int(y)), (230, 230, 230))


def anim_animal(est, i, esp, sfa, ax, ay, t):
    """Centro en pixeles (x, y) de un animal: posicion suave + temblor + rebote por especie."""
    import math
    px, py, mov = pos_suave(est, "a%d" % i, ax, ay, t)
    dx = dy = 0
    if sfa in ("asustado", "aislado", "herido"):
        dx = 1 if (t // 60) % 2 else -1
    if mov:
        if esp == "loro":
            dy = -int(4 * abs(math.sin(t / 70)))
        elif esp == "jaguar":
            dy = -int(3 * abs(math.sin(t / 90)))
        elif esp == "taitetu":
            dy = -int(2 * abs(math.sin(t / 110)))
        else:
            dy = -1 if (t // 200) % 2 else 0
    elif esp == "loro" and sfa == "asustado":
        dy = -int(2 * abs(math.sin(t / 80)))
    elif sfa == "a salvo":
        dy = -1 if (t // 300 + i) % 2 else 0
    return int(px * CELDA + CELDA // 2) + dx, int(py * CELDA + CELDA // 2) + dy


def dibujar_sombra(pantalla, cx, pies_y, ancho):
    """Elipse oscura translucida bajo los pies (cacheada por ancho)."""
    ancho = max(6, ancho)
    cache = _SPRITES.setdefault("sombras", {})
    s = cache.get(ancho)
    if s is None:
        s = pygame.Surface((ancho, 6), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (0, 0, 0, 90), (0, 0, ancho, 6))
        cache[ancho] = s
    pantalla.blit(s, (cx - ancho // 2, pies_y - 3))


def dibujar_halo(pantalla, cx, pies_y, col):
    """Resplandor suave en el suelo bajo un personaje (cacheado por color)."""
    cache = _SPRITES.setdefault("halos", {})
    s = cache.get(col)
    if s is None:
        s = pygame.Surface((30, 14), pygame.SRCALPHA)
        for k, a in enumerate((18, 28, 40)):
            pygame.draw.ellipse(s, col + (a,), (k * 3, k * 1, 30 - k * 6, 14 - k * 2))
        cache[col] = s
    pantalla.blit(s, (cx - 15, pies_y - 8))


def dibujar_ignis(pantalla, cx, base, nivel, t):
    """Ignis, la llama con cara: representa el incendio. Crece y se enoja con la emergencia."""
    import math
    s = {"inicial": 0.6, "avanzada": 0.85, "critica": 1.1}[nivel]
    dx = (1 if (t // 50) % 2 else -1) if nivel == "critica" else 0

    def P(x, y):
        return (int(cx + x * s + dx), int(base + y * s))

    w1, w2 = 4 * math.sin(t / 90), 4 * math.sin(t / 110 + 1)
    ext = [(-18, 0), (-22, -20), (-13, -36), (-8, -58 + w1), (-2, -40),
           (6, -52 + w2), (12, -34), (22, -20), (18, 0)]
    pygame.draw.polygon(pantalla, (255, 110, 20), [P(x, y) for x, y in ext])
    pygame.draw.polygon(pantalla, (255, 210, 70), [P(x * 0.6, y * 0.6) for x, y in ext])
    parpadeo = nivel == "inicial" and (t % 2600) < 130
    rojo = nivel == "critica"
    for ex in (-7, 7):
        if parpadeo:
            pygame.draw.line(pantalla, (60, 20, 10), P(ex - 3, -22), P(ex + 3, -22), 2)
        else:
            pygame.draw.circle(pantalla, (255, 255, 255), P(ex, -22), max(2, int(4 * s)))
            pygame.draw.circle(pantalla, (220, 20, 20) if rojo else (40, 20, 10),
                               P(ex * 0.8, -22), max(1, int(2 * s)))
    if nivel != "inicial":
        gr = 2 if rojo else 1
        pygame.draw.line(pantalla, (90, 20, 10), P(-12, -31), P(-4, -26), gr + 1)
        pygame.draw.line(pantalla, (90, 20, 10), P(12, -31), P(4, -26), gr + 1)
    if nivel == "inicial":
        r = pygame.Rect(0, 0, max(6, int(10 * s)), max(4, int(8 * s)))
        r.center = P(0, -14)
        pygame.draw.arc(pantalla, (90, 30, 10), r, math.pi, 2 * math.pi, 2)
    elif nivel == "avanzada":
        pygame.draw.line(pantalla, (90, 30, 10), P(-5, -13), P(5, -13), 2)
    else:
        pts = [P(-6, -14), P(-3, -9), P(0, -14), P(3, -9), P(6, -14)]
        pygame.draw.lines(pantalla, (90, 20, 10), False, pts, 2)


def pos_suave(est, k, x, y, ahora):
    """Posicion dibujada (en celdas, decimal): se desliza hacia la celda real."""
    v = est.setdefault("vis", {})
    p = v.get(k)
    if p is None or abs(p[0] - x) > 3 or abs(p[1] - y) > 3:
        p = [float(x), float(y)]
    dx, dy = x - p[0], y - p[1]
    mov = abs(dx) > 0.05 or abs(dy) > 0.05
    if mov:
        p[0] += dx * 0.35
        p[1] += dy * 0.35
    else:
        p[0], p[1] = float(x), float(y)
    v[k] = p
    return p[0], p[1], mov


def sprite_paso(spr, nombre, lado=1):
    """Cuadro de caminata: la fila de abajo (botas) se desplaza 2 px a la izquierda (-1) o derecha (1)."""
    clave = (nombre, "paso", lado)
    if clave not in _SPRITES:
        w, h = spr.get_size()
        s = spr.copy()
        piernas = spr.subsurface((8, h - 4, 16, 4)).copy()
        s.fill((0, 0, 0, 0), (8, h - 4, 16, 4))
        s.blit(piernas, (8 + 2 * lado, h - 4))
        _SPRITES[clave] = s
    return _SPRITES[clave]


def voltear_sprite(spr, nombre):
    """Sprite espejado horizontalmente (cacheado)."""
    clave = (nombre, "volteado")
    if clave not in _SPRITES:
        _SPRITES[clave] = pygame.transform.flip(spr, True, False)
    return _SPRITES[clave]


_LOGO_LETRAS = {
    "T": ["1111111", "1111111", "0011100", "0011100", "0011100", "0011100", "0011100", "0011100", "0011100"],
    "O": ["0111110", "1111111", "1100011", "1100011", "1100011", "1100011", "1100011", "1111111", "0111110"],
    "U": ["1100011", "1100011", "1100011", "1100011", "1100011", "1100011", "1100011", "1111111", "0111110"],
    "K": ["1100011", "1100111", "1101110", "1111100", "1111000", "1111100", "1101110", "1100111", "1100011"],
    "E": ["1111111", "1111111", "1100000", "1111110", "1111110", "1100000", "1100000", "1111111", "1111111"],
    "N": ["1111011", "1111011", "1111011", "1101111", "1101111", "1101111", "1100111", "1100111", "1100111"],
}
LOGO_MS = 4800
_LOGO_CACHE = {}
_LOGO_CELDAS = {}
_LOGO_BRILLO = {}

def _logo_celda(b, flags, fila):
    # Bloque de oro con bisel: borde claro arriba/izquierda, oscuro abajo/derecha y degradado por fila.
    clave = (b, flags, fila)
    s = _LOGO_CELDAS.get(clave)
    if s is not None:
        return s
    k = fila / 8.0
    base = (255, int(216 - 52 * k), int(52 - 30 * k))
    hi = (255, min(255, base[1] + 38), min(255, base[2] + 90))
    lo = (int(base[0] * 0.78), int(base[1] * 0.50), int(base[2] * 0.25))
    s = pygame.Surface((b, b))
    s.fill(base)
    t = max(1, b // 4)
    arriba, izq, abajo, der = flags
    if arriba:
        s.fill(hi, (0, 0, b, t))
    if izq:
        s.fill(hi, (0, 0, t, b))
    if abajo:
        s.fill(lo, (0, b - t, b, t))
    if der:
        s.fill(lo, (b - t, 0, t, b))
    if arriba and izq:
        s.fill((255, 248, 190), (0, 0, t, t))
    _LOGO_CELDAS[clave] = s
    return s

def _logo_brillo(sz, col):
    clave = (sz, col)
    g = _LOGO_BRILLO.get(clave)
    if g is None:
        m = sz * 3
        g = pygame.Surface((m, m), pygame.SRCALPHA)
        g.fill(col + (30,), (0, 0, m, m))
        g.fill(col + (60,), (sz // 2, sz // 2, sz * 2, sz * 2))
        _LOGO_BRILLO[clave] = g
    return g

def _logo_datos(w, h):
    import math, random
    rnd = random.Random(11)
    cols = 6 * 7 + 5
    b = max(3, min(int(w * 0.80 / cols), int(h * 0.34 / 9)))
    o = max(2, b // 3)
    ex = max(2, b // 3)
    x0 = (w - cols * b) // 2
    y0 = int(h * 0.40) - (9 * b) // 2
    ocupado = set()
    for li, ch in enumerate("TOUKEN"):
        for r, fila in enumerate(_LOGO_LETRAS[ch]):
            for c, v in enumerate(fila):
                if v == "1":
                    ocupado.add((li * 8 + c, r))
    celdas = []
    for gx, gy in sorted(ocupado):
        flags = ((gx, gy - 1) not in ocupado, (gx - 1, gy) not in ocupado,
                 (gx, gy + 1) not in ocupado, (gx + 1, gy) not in ocupado)
        tx, ty = x0 + gx * b, y0 + gy * b
        celdas.append((tx, ty, flags, gy, tx + rnd.uniform(-0.55, 0.55) * w, ty + rnd.uniform(-0.55, 0.55) * h,
                       (gx // 8) * 170 + rnd.uniform(0, 450)))
    contorno = pygame.Surface((w, h), pygame.SRCALPHA)
    relleno = pygame.Surface((w, h), pygame.SRCALPHA)
    for tx, ty, flags, gy, sx, sy, dl in celdas:
        contorno.fill((0, 0, 0, 255), (tx - o, ty - o, b + 2 * o, b + 2 * o + ex))
    for tx, ty, flags, gy, sx, sy, dl in celdas:
        contorno.fill((125, 58, 8, 255), (tx, ty + ex, b, b))
        relleno.fill((255, 255, 255, 255), (tx, ty, b, b))
    peq = pygame.Surface((max(2, w // 12), max(2, h // 12)), pygame.SRCALPHA)
    peq.fill((255, 120, 20, 0))
    for tx, ty, flags, gy, sx, sy, dl in celdas:
        peq.fill((255, 120, 20, 255), (tx // 12 - 1, ty // 12 - 1, max(1, b // 12) + 3, max(1, b // 12) + 3))
    glow = pygame.transform.smoothscale(peq, (max(2, w // 3), max(2, h // 3)))
    glow = pygame.transform.smoothscale(glow, (w, h))
    glow.blit(glow, (0, 0))
    paleta = [(255, 120, 20), (255, 170, 30), (255, 215, 50), (220, 80, 10), (140, 50, 10)]
    brasas = [(rnd.uniform(0, w), rnd.uniform(0, h), rnd.uniform(0.3, 1.0), rnd.uniform(0, 6.28),
               max(2, int(b * rnd.choice((0.18, 0.22, 0.3, 0.4, 0.55)))), rnd.choice(paleta)) for _ in range(70)]
    chispas = []
    for _ in range(36):
        c = rnd.choice(celdas)
        ang = rnd.uniform(0, 6.2832)
        vel = rnd.uniform(0.05, 0.22) * (w / 900.0)
        chispas.append((c[0] + b / 2.0, c[1] + b / 2.0, math.cos(ang) * vel, math.sin(ang) * vel - 0.04,
                        max(2, int(b * rnd.choice((0.2, 0.3, 0.4)))), rnd.choice(paleta[:3])))
    velo = pygame.Surface((w, h))
    velo.fill((6, 5, 12))
    return dict(b=b, o=o, ex=ex, x0=x0, y0=y0, cols=cols, celdas=celdas, contorno=contorno, relleno=relleno,
                glow=glow, brasas=brasas, chispas=chispas, velo=velo, tmp=pygame.Surface((w, h), pygame.SRCALPHA),
                cx=w // 2, yl=y0 + 9 * b + ex + o + b, th=max(4, int(b * 0.55)), xf=x0 + cols * b)

_LOGO3D = {}

def _logo3d_letras(d):
    # Una Surface por letra: contorno negro, costado extruido que se oscurece y cara con bisel.
    b, o, x0, y0 = d["b"], d["o"], d["x0"], d["y0"]
    D = max(6, int(b * 0.7))
    W, H = 7 * b + D + 2 * o + 2, 9 * b + D + 2 * o + 2
    grupos = [[] for _ in range(6)]
    for tx, ty, flags, gy, sx, sy, dl in d["celdas"]:
        li = ((tx - x0) // b) // 8
        grupos[li].append((tx - (x0 + li * 8 * b), ty - y0, flags, gy))
    letras = []
    for li, cel in enumerate(grupos):
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        for k in range(D, -1, -1):
            for lx, ly, flags, gy in cel:
                s.fill((0, 0, 0, 255), (lx + k, ly + k, b + 2 * o, b + 2 * o))
        for k in range(D, 0, -1):
            u = k / float(D)
            col = (int(150 - 92 * u), int(66 - 42 * u), int(8 - 2 * u), 255)
            for lx, ly, flags, gy in cel:
                s.fill(col, (o + lx + k, o + ly + k, b, b))
        for lx, ly, flags, gy in cel:
            s.blit(_logo_celda(b, flags, gy), (o + lx, o + ly))
        izq, arr = x0 + li * 8 * b - o, y0 - o
        letras.append((s, izq + W // 2, arr + H // 2))
    return letras

_LOGO_FX = {}

def _logo_fx(w, h):
    veil = pygame.Surface((w, h))
    veil.fill((4, 6, 14))
    tinte = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(0, h, 2):
        u = y / float(h)
        tinte.fill((255, int(60 + 50 * (1 - u)), 10, int(40 + 190 * u * u)), (0, y, w, 2))
    vp = pygame.Surface((48, 30), pygame.SRCALPHA)
    for yy in range(30):
        for xx in range(48):
            dx, dy = (xx - 23.5) / 24.0, (yy - 14.5) / 15.0
            r = min(1.0, (dx * dx + dy * dy) ** 0.5)
            vp.set_at((xx, yy), (0, 0, 0, int(215 * max(0.0, (r - 0.5) / 0.5) ** 1.5)))
    vig = pygame.transform.smoothscale(vp, (w, h))
    hp = pygame.Surface((32, 32), pygame.SRCALPHA)
    for yy in range(32):
        for xx in range(32):
            r = (((xx - 15.5) ** 2 + (yy - 15.5) ** 2) ** 0.5) / 16.0
            hp.set_at((xx, yy), (255, 170, 40, int(255 * max(0.0, 1 - r) ** 2)))
    return dict(veil=veil, tinte=tinte, vig=vig, hp=hp, halo={})

def _logo_llamas(pantalla, t, k, w, h):
    # Cuatro capas de llamas en pixel con punta, de la mas oscura (atras) a la mas clara (adelante).
    import math
    capas = ((max(8, w // 70), (120, 22, 8), 0.30, 1.0), (max(6, w // 95), (215, 55, 10), 0.24, 1.3),
             (max(5, w // 130), (255, 150, 20), 0.17, 1.7), (max(4, w // 170), (255, 226, 90), 0.10, 2.1))
    for capa, (fw, col, cap, vel) in enumerate(capas):
        for i in range(w // fw + 1):
            x = i * fw
            n = (math.sin(t * vel / 180.0 + i * 0.9 + capa) + 0.6 * math.sin(t * vel / 110.0 + i * 2.3)
                 + math.sin(t * vel / 320.0 + i * 0.31))
            alto = int(h * (0.04 + cap * (n + 2.6) / 5.2) * k) // fw * fw
            if alto <= 0:
                continue
            pantalla.fill(col, (x, h - alto, fw, alto))
            pantalla.fill(col, (x + fw // 4, h - alto - fw, max(1, fw // 2), fw))

def _logo_chispas_fuego(pantalla, t, k, w, h):
    import math
    pal = ((255, 120, 20), (255, 170, 30), (255, 215, 50))
    ciclo = h * 0.95
    for i in range(80):
        vel = 0.05 + (i * 37 % 10) / 100.0
        y = h - ((t * vel + i * 131) % ciclo)
        x = (i * 211) % w + math.sin(t / 400.0 + i) * 14
        a = k * max(0.0, 1 - (h - y) / ciclo) ** 0.7
        if a <= 0.02:
            continue
        sz, col = (2, 3, 4, 6)[i % 4], pal[i % 3]
        if sz >= 4 and a > 0.4:
            pantalla.blit(_logo_brillo(sz, col), (int(x) - sz, int(y) - sz))
        pantalla.fill(tuple(int(v * a) for v in col), (int(x), int(y), sz, sz))

def _logo_rayos(pantalla, d, t, k, w, cx, cy):
    import math
    tmp = d["tmp"]
    tmp.fill((255, 255, 255, 0))
    n = 10
    for i in range(n):
        a0 = t / 2500.0 + i * 2 * math.pi / n
        a1 = a0 + 0.09
        pygame.draw.polygon(tmp, (255, 190, 60, int(46 * k)),
                            [(cx, cy), (cx + math.cos(a0) * w, cy + math.sin(a0) * w), (cx + math.cos(a1) * w, cy + math.sin(a1) * w)])
    pantalla.blit(tmp, (0, 0))

# ---- Logo de la intro en pixel art grueso: las letras caen una a una (solo pygame) ----
_LPX_GW, _LPX_GH, _LPX_STRIDE, _LPX_SHEAR = 32, 38, 37, 0.13
_LPX_SW, _LPX_SH, _LPX_OX, _LPX_OY = 48, 48, 3, 3
_LPX_BANDAS = ((255, 246, 130), (255, 232, 74), (255, 208, 44), (255, 180, 28), (255, 150, 20), (238, 112, 12))
_LPX = {}
_LPX_SPR = []

def _lpx_glifo(ch):
    s = pygame.Surface((_LPX_GW, _LPX_GH)); s.fill((0, 0, 0)); B = (255, 255, 255); N = (0, 0, 0)
    def R(x0, y0, x1, y1):
        s.fill(B, (x0, y0, x1 - x0 + 1, y1 - y0 + 1))
    if ch == "T":
        R(0, 0, 31, 9); R(10, 0, 21, 37)
    elif ch == "O":
        pygame.draw.polygon(s, B, [(5, 0), (26, 0), (31, 5), (31, 32), (26, 37), (5, 37), (0, 32), (0, 5)])
        pygame.draw.polygon(s, N, [(13, 10), (18, 10), (20, 12), (20, 25), (18, 27), (13, 27), (11, 25), (11, 12)])
    elif ch == "U":
        R(0, 0, 31, 37); s.fill(N, (11, 0, 10, 28))
        pygame.draw.polygon(s, N, [(0, 37), (0, 33), (4, 37)]); pygame.draw.polygon(s, N, [(31, 37), (31, 33), (27, 37)])
    elif ch == "K":
        R(0, 0, 10, 37)
        pygame.draw.polygon(s, B, [(21, 0), (31, 0), (18, 19), (8, 19)])
        pygame.draw.polygon(s, B, [(8, 19), (18, 19), (31, 37), (21, 37)])
    elif ch == "E":
        R(0, 0, 10, 37); R(0, 0, 31, 9); R(0, 14, 26, 23); R(0, 28, 31, 37)
    else:
        R(0, 0, 9, 37); R(22, 0, 31, 37)
        pygame.draw.polygon(s, B, [(0, 0), (11, 0), (31, 37), (20, 37)])
    return [[s.get_at((x, y))[0] > 127 for x in range(_LPX_GW)] for y in range(_LPX_GH)]

def _lpx_sprite(ch):
    # Letra gruesa: cara con bandas y bisel, relieve de 3 px, contorno oscuro de 2 px y cursiva por filas.
    m = _lpx_glifo(ch); S = set()
    for y in range(_LPX_GH):
        sh = int(round(_LPX_SHEAR * (_LPX_GH - 1 - y)))
        for x in range(_LPX_GW):
            if m[y][x]:
                S.add((_LPX_OX + sh + x, _LPX_OY + y))
    ys = [q[1] for q in S]; y0, y1 = min(ys), max(ys)
    cap = [{(x + k, y + k) for (x, y) in S} for k in (1, 2, 3)]
    full = set(S)
    for c in cap:
        full |= c
    d1 = {(x + i, y + j) for (x, y) in full for i in (-1, 0, 1) for j in (-1, 0, 1)}
    d2 = {(x + i, y + j) for (x, y) in d1 for i in (-1, 0, 1) for j in (-1, 0, 1)}
    spr = pygame.Surface((_LPX_SW, _LPX_SH), pygame.SRCALPHA)
    def poner(x, y, col):
        if 0 <= x < _LPX_SW and 0 <= y < _LPX_SH:
            spr.set_at((x, y), col + (255,))
    for (x, y) in d2:
        poner(x, y, (34, 13, 5))
    for k, col in ((3, (100, 40, 6)), (2, (140, 58, 8)), (1, (176, 78, 10))):
        for (x, y) in cap[k - 1]:
            poner(x, y, col)
    for (x, y) in S:
        col = _LPX_BANDAS[int(min(0.999, (y - y0) / float(max(1, y1 - y0))) * len(_LPX_BANDAS))]
        if ((x, y + 1) not in S) or ((x, y + 2) not in S) or ((x + 1, y) not in S) or ((x + 2, y) not in S):
            col = (214, 92, 10)
        if ((x, y - 1) not in S) or ((x, y - 2) not in S) or ((x - 1, y) not in S) or ((x - 2, y) not in S):
            col = (255, 250, 200)
        poner(x, y, col)
    return spr

def _lpx_datos(w, h):
    if not _LPX_SPR:
        _LPX_SPR.extend(_lpx_sprite(c) for c in "TOUKEN")
    p = max(2, int(round(w / 256.0)))
    LW, LH = w // p, h // p
    X0 = (LW - (5 * _LPX_STRIDE + _LPX_GW)) // 2
    YG = int(LH * 0.40) + _LPX_GH // 2 + 1
    sil = pygame.Surface((LW, LH), pygame.SRCALPHA)
    for i, s in enumerate(_LPX_SPR):
        ms = pygame.mask.from_surface(s).to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0))
        sil.blit(ms, (X0 + i * _LPX_STRIDE - _LPX_OX, YG - (_LPX_OY + _LPX_GH - 1)))
    veil = pygame.Surface((w, h)); veil.fill((4, 6, 14))
    tinte = pygame.Surface((w, h)); tinte.fill((255, 70, 10))
    velo = pygame.Surface((w, h)); velo.fill((6, 5, 12))
    return dict(p=p, LW=LW, LH=LH, X0=X0, YG=YG, sil=sil, veil=veil, tinte=tinte, velo=velo,
                lay=pygame.Surface((LW, LH), pygame.SRCALPHA), band=pygame.Surface((LW, LH), pygame.SRCALPHA))

def _lpx_estela(lay, cx, ytop, n, alto, semilla):
    import random
    r = random.Random(semilla * 7 + 1)
    for i in range(n):
        x = cx - 13 + i * 5 + r.randint(-1, 1)
        for k in range(alto):
            lay.fill((255, 176, 34, int(50 + 205 * (k / float(alto)) ** 1.2)), (x, ytop - alto + k, 2, 1))

def _lpx_salpicadura(lay, cx, yb, u):
    a = 1.0 - u
    ancho = int(36 * (0.5 + 0.5 * a))
    pygame.draw.ellipse(lay, (255, 190, 40, 255), (cx - ancho, yb - 3, 2 * ancho, 6))
    pygame.draw.ellipse(lay, (255, 240, 150, 255), (cx - ancho * 3 // 5, yb - 2, ancho * 6 // 5, 4))
    for dx, hh in ((-34, 9), (-26, 15), (-17, 9), (17, 9), (26, 15), (34, 9)):
        hh = int(hh * a * 1.2)
        if hh < 2:
            continue
        x = int(dx * (1 + 0.35 * u))
        pygame.draw.polygon(lay, (255, 214, 60, 255), [(cx + x - 3, yb), (cx + int(x * 1.18), yb - hh), (cx + x + 3, yb)])
    if a > 0.2:
        for dx, dy in ((-40, -9), (-30, -18), (31, -17), (41, -8)):
            lay.fill((255, 232, 110, 255), (cx + dx + int(dx * 0.3 * u), yb + dy - int(8 * u), 2, 2))

def _lpx_polvo(lay, cx, yb, u, lado):
    a = 1.0 - u
    if a < 0.15:
        return
    ox, oy = int(lado * u * 14), -int(u * 6)
    nube = ((-6, -3, 6), (2, -7, 7), (8, -2, 5), (-1, 0, 5))
    for dx, dy, r in nube:
        pygame.draw.circle(lay, (200, 140, 70, 255), (cx + dx + ox, yb + dy + oy), max(2, int(r * (0.6 + 0.4 * a))) + 1)
    for dx, dy, r in nube:
        r = max(2, int(r * (0.6 + 0.4 * a)))
        pygame.draw.circle(lay, (246, 206, 140, 255), (cx + dx + ox, yb + dy + oy), r)
        pygame.draw.circle(lay, (255, 234, 182, 255), (cx + dx + ox - r // 3, yb + dy + oy - r // 3), max(1, r // 3))

def _lpx_cruz(lay, x, y, r):
    c = (255, 250, 210, 255)
    lay.fill(c, (x - r, y, 2 * r + 1, 1)); lay.fill(c, (x, y - r, 1, 2 * r + 1)); lay.fill(c, (x - 1, y - 1, 3, 3))

def _lpx_llamas(lay, t, y0, hmin, hmax, semilla, paso, LW):
    import math, random
    r = random.Random(semilla)
    capas = (((150, 28, 8), 1.0), ((226, 70, 12), 0.82), ((255, 150, 22), 0.62), ((255, 224, 90), 0.40))
    for x in range(-4, LW + 4, paso):
        base = r.randint(hmin, hmax); ph = r.uniform(0, 6)
        hh0 = base * (0.8 + 0.2 * math.sin(t / 140.0 + ph))
        if hh0 < 6:
            continue
        for col, s in capas:
            hh = int(hh0 * s); ww0 = int(paso * s * 0.95) + 2
            for k in range(0, hh, 3):
                ww = max(1, int(ww0 * (1 - k / float(hh)) ** 0.6)); sw = int(2 * math.sin(k / 5.0 + ph + t / 200.0))
                lay.fill(col + (255,), (x - ww // 2 + sw, y0 - k - 3, ww, 3))

def dibujar_logo(pantalla, t):
    # Logo en pixel art grueso, en secuencia: una letra cae por golpe (0,45 s + 0,4 s cada una) con estela,
    # se aplasta al tocar el suelo y suelta polvo; golpe a los 3,3 s con rayos y onda en el suelo;
    # luego brillo y bosque en llamas hasta el fundido. Misma sincronia con intro_logo.wav.
    import math
    if os.environ.get("LOGO_ANTIGUO"):
        return _dibujar_logo_3d_anterior(pantalla, t)
    w, h = pantalla.get_size()
    d = _LPX.get((w, h))
    if d is None:
        d = _LPX[(w, h)] = _lpx_datos(w, h)
    p, LW, LH, X0, YG, lay = d["p"], d["LW"], d["LH"], d["X0"], d["YG"], d["lay"]
    GW, GH, ST, SW, SH, OX, OY = _LPX_GW, _LPX_GH, _LPX_STRIDE, _LPX_SW, _LPX_SH, _LPX_OX, _LPX_OY
    T0, PASO, VUELO, T_GOLPE = 450, 400, 380, 3300
    ytop = YG - (OY + GH - 1)
    cxl, cyl = X0 + (5 * ST + GW) // 2, YG - GH // 2
    _dibujar_fondo_chaco(pantalla, t)
    av = 255 - 165 * min(1.0, t / 400.0) if t < 2700 else 90 - 70 * min(1.0, (t - 2700) / 900.0)
    d["veil"].set_alpha(int(av)); pantalla.blit(d["veil"], (0, 0))
    kf = max(0.0, min(1.0, (t - 3250) / 700.0))
    if kf > 0:
        d["tinte"].set_alpha(int(105 * kf * (0.85 + 0.15 * math.sin(t / 150.0)))); pantalla.blit(d["tinte"], (0, 0))
    lay.fill((0, 0, 0, 0))
    tb = t - T_GOLPE
    if kf > 0.12:
        _lpx_llamas(lay, t, YG + 4, int(18 * kf), int(44 * kf) + 1, 5, 8, LW)
    if 0 <= tb < 900:
        a = 1.0 - tb / 900.0
        for k in range(17):
            a0 = math.pi + k * math.pi / 16.0 - 0.05; a1 = a0 + 0.10; R = 105
            pygame.draw.polygon(lay, (255, 190, 40, int(185 * a)), [(cxl, cyl), (cxl + math.cos(a0) * R, cyl + math.sin(a0) * R * 0.62),
                                                                      (cxl + math.cos(a1) * R, cyl + math.sin(a1) * R * 0.62)])
    for i in range(6):
        t_imp = T0 + i * PASO
        pp = (t - (t_imp - VUELO)) / float(VUELO)
        if pp <= 0:
            continue
        spr = _LPX_SPR[i]; x = X0 + i * ST - OX; cx = x + SW // 2 - 4
        if pp < 1.0:                                   # cae acelerando, con estela cada vez mas larga
            y = int(ytop - (1.0 - pp * pp) * (YG + 24))
            _lpx_estela(lay, cx, y - 2, 6, 8 + int(16 * pp), i)
            lay.blit(spr, (x, y))
            continue
        dt = t - t_imp
        if dt < 380:
            u = dt / 380.0
            _lpx_polvo(lay, cx - 26, YG + 1, u, -1); _lpx_polvo(lay, cx + 26, YG + 1, u, 1)
            _lpx_salpicadura(lay, cx, YG + 2, u)
        if dt < 140:                                   # se aplasta al tocar el suelo
            u = dt / 140.0; sxs, sys_ = 1 + 0.14 * (1 - u), 1 - 0.16 * (1 - u)
            nw, nh = int(SW * sxs), int(SH * sys_)
            lay.blit(pygame.transform.scale(spr, (nw, nh)), (x - (nw - SW) // 2, YG - int((OY + GH - 1) * sys_)))
        else:
            by = -int(4 * math.sin(math.pi * (dt - 140) / 180.0) * (1 - (dt - 140) / 180.0)) if dt < 320 else 0
            lay.blit(spr, (x, ytop + by))
    if kf > 0.12:
        _lpx_llamas(lay, t, YG + 15, int(6 * kf), int(16 * kf) + 1, 8, 10, LW)
        for i in range(60):
            vel = 0.02 + (i * 37 % 10) / 300.0; ciclo = LH * 0.95
            yy = LH - ((t * vel + i * 13) % ciclo); xx = (i * 211) % LW + int(3 * math.sin(t / 400.0 + i))
            lay.fill(((255, 130, 30, 255), (255, 190, 50, 255), (255, 230, 120, 255))[i % 3], (xx, int(yy), 2, 2))
    if 0 <= tb < 700:
        k = tb / 700.0; rx = int(24 + 100 * k); al = int(255 * (1 - k)); ry = max(2, rx // 9)
        pygame.draw.ellipse(lay, (255, 214, 90, al), (cxl - rx, YG + 10 - ry, 2 * rx, 2 * ry), 2)
        pygame.draw.ellipse(lay, (255, 238, 150, al), (cxl - rx * 72 // 100, YG + 10 - ry * 6 // 10, rx * 144 // 100, ry * 12 // 10), 1)
    if 0 <= tb < 500:
        _lpx_cruz(lay, cxl + 108, ytop - 4, 5); _lpx_cruz(lay, cxl - 110, ytop + 6, 4)
    if 0 <= tb < 140:
        v = int(60 * (1 - tb / 140.0)); lay.fill((v, v, v // 2, 0), special_flags=pygame.BLEND_RGB_ADD)
    if t >= 3500:                                      # barrido de brillo solo sobre las letras
        ks = ((t - 3500) % 1100) / 700.0
        if 0.0 <= ks <= 1.0:
            xc = int(X0 - 20 + ks * (5 * ST + GW + 40)); band = d["band"]; band.fill((0, 0, 0, 0))
            pygame.draw.polygon(band, (255, 252, 205, 230), [(xc + 12, ytop - 2), (xc + 18, ytop - 2), (xc - 12, YG + 4), (xc - 18, YG + 4)])
            band.blit(d["sil"], (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            lay.blit(band, (0, 0))
    big = pygame.transform.scale(lay, (LW * p, LH * p))
    shx = shy = 0
    if 0 <= tb < 300:
        amp = int(2 * (1 - tb / 300.0)) * p
        shx = amp * (1 if (t // 16) % 2 else -1); shy = (amp // 2) * (1 if (t // 23) % 2 else -1)
    pantalla.blit(big, ((w - LW * p) // 2 + shx, (h - LH * p) // 2 + shy))
    if t > LOGO_MS - 700:
        d["velo"].set_alpha(int(255 * min(1.0, (t - (LOGO_MS - 700)) / 700.0)))
        pantalla.blit(d["velo"], (0, 0))

def _dibujar_logo_3d_anterior(pantalla, t):
    # Logo 3D en secuencia: una letra por golpe (0,45 s + 0,4 s cada una), se juntan a los 2,7 s,
    # golpe a los 3,3 s y el bosque se incendia hasta el fundido. Sincronizado con intro_logo.wav.
    import math
    w, h = pantalla.get_size()
    d = _LOGO_CACHE.get((w, h))
    if d is None:
        d = _LOGO_CACHE[(w, h)] = _logo_datos(w, h)
    L = _LOGO3D.get((w, h))
    if L is None:
        L = _LOGO3D[(w, h)] = _logo3d_letras(d)
    fxd = _LOGO_FX.get((w, h))
    if fxd is None:
        fxd = _LOGO_FX[(w, h)] = _logo_fx(w, h)
    b, o, x0, y0 = d["b"], d["o"], d["x0"], d["y0"]
    cx = w // 2
    cy0 = y0 + (9 * b) // 2
    T0, PASO, VUELO, T_JUNTAR, DUR_J, T_GOLPE = 450, 400, 380, 2700, 600, 3300
    GAP, SS = 1.2, 0.9
    sw, sh = L[0][0].get_size()
    halo = fxd["halo"].get((sw, sh))
    if halo is None:
        halo = fxd["halo"][(sw, sh)] = pygame.transform.smoothscale(fxd["hp"], (int(sw * 1.9), int(sh * 1.7)))
    def tenue(c, k):
        return tuple(max(0, min(255, int(v * k))) for v in c)
    def escalar(s, sc, sq):
        if abs(sc - 1.0) < 0.005 and sq == 1.0:
            return s
        return pygame.transform.scale(s, (max(2, int(s.get_width() * sc * sq)), max(2, int(s.get_height() * sc))))
    # Fondo: bosque del menu, oscuro al principio y rojizo con fuego al final
    _dibujar_fondo_chaco(pantalla, t)
    if t < T_JUNTAR:
        av = 255 - 165 * min(1.0, t / 400.0)
    else:
        av = 90 - 70 * min(1.0, (t - T_JUNTAR) / 900.0)
    fxd["veil"].set_alpha(int(av))
    pantalla.blit(fxd["veil"], (0, 0))
    kf = max(0.0, min(1.0, (t - 3250) / 700.0))
    if kf > 0:
        fxd["tinte"].set_alpha(int(210 * kf * (0.85 + 0.15 * math.sin(t / 150.0))))
        pantalla.blit(fxd["tinte"], (0, 0))
        d["glow"].set_alpha(int(230 * kf * (0.85 + 0.15 * math.sin(t / 260.0))))
        pantalla.blit(d["glow"], (0, 0))
        _logo_llamas(pantalla, t, kf, w, h)
    kr = max(0.0, min(1.0, (t - T_GOLPE) / 400.0))
    if kr > 0:
        _logo_rayos(pantalla, d, t, kr, w, cx, cy0)
    pantalla.blit(fxd["vig"], (0, 0))
    # Letras: llegan una a una, quedan separadas en zigzag y luego se juntan
    dirs = ((-1, -0.5), (0, -1), (1, -0.5), (-1, 0.6), (0, 1), (1, 0.6))
    dist = w * 0.55
    tb = t - T_GOLPE
    punch = 1.0 + 0.12 * (1 - tb / 300.0) ** 2 if 0 <= tb < 300 else 1.0
    amp = 0.0
    flash = 0
    for li, (surf, fx_, fy_) in enumerate(L):
        t_imp = T0 + li * PASO
        p = (t - (t_imp - VUELO)) / float(VUELO)
        if p <= 0:
            continue
        sxp = cx + (fx_ - cx) * GAP
        syp = fy_ + (b * 1.6 if li % 2 == 0 else -b * 1.6)
        if t >= T_JUNTAR:
            tg = min(1.0, (t - T_JUNTAR) / float(DUR_J))
            e = tg * tg * (3 - 2 * tg)
            px, py, sc = sxp + (fx_ - sxp) * e, syp + (fy_ - syp) * e, SS + (1 - SS) * e
        else:
            px, py, sc = sxp, syp, SS
        dt = t - t_imp
        if p < 1.0:
            for gz in (5, 4, 3, 2, 1, 0):
                pp = p - gz * 0.06
                if pp <= 0:
                    continue
                q = (1 - pp) ** 3
                im = escalar(surf, SS * (1 + 1.2 * q * q), max(0.1, math.cos(q * 1.5)))
                alfa = int(255 * min(1.0, pp * 3) * (1.0 if gz == 0 else 0.16))
                if alfa < 255:
                    im = im.copy() if im is surf else im
                    im.set_alpha(alfa)
                cxx = px + dirs[li][0] * dist * q * q
                cyy = py + dirs[li][1] * dist * 0.6 * q * q
                pantalla.blit(im, im.get_rect(center=(int(cxx), int(cyy))))
                if gz == 0:
                    for s_ in range(1, 6):
                        qs = (1 - max(0.0, pp - 0.05 * s_)) ** 3
                        tx = px + dirs[li][0] * dist * qs * qs + math.sin(t / 40.0 + s_ * 2 + li) * b * 0.6
                        ty = py + dirs[li][1] * dist * 0.6 * qs * qs + math.cos(t / 33.0 + s_) * b * 0.6
                        sz = max(2, int(b * 0.35 * (1 - s_ / 6.0)))
                        pantalla.fill((255, 190 - 15 * s_, 40), (int(tx), int(ty), sz, sz))
            continue
        if 0 <= dt < 220:
            amp = max(amp, b * 0.5 * (1 - dt / 220.0) ** 2)
        if 0 <= dt < 120:
            flash = max(flash, int(42 * (1 - dt / 120.0)))
        if 0 <= dt < 140 and t < T_JUNTAR:
            py += int(5 * (1 - dt / 140.0)) * (1 if (t // 16) % 2 else -1)
        ha = 120 + 50 * math.sin(t / 200.0 + li) if t >= T_GOLPE else 70 + 40 * max(0.0, 1 - dt / 500.0)
        halo.set_alpha(int(max(0, min(255, ha))))
        pantalla.blit(halo, halo.get_rect(center=(int(px), int(py))))
        im = escalar(surf, sc * punch, 1.0)
        ar = ag = ab = 0
        if 0 <= dt < 320:
            v = int(150 * (1 - dt / 320.0))
            ar, ag, ab = v, v, int(v * 0.6)
        if t >= T_GOLPE:
            v = int(24 + 18 * math.sin(t / 90.0 + li * 1.7))
            ar, ag = ar + v, ag + v // 2
        if ar or ag or ab:
            im = im.copy()
            im.fill((min(255, ar), min(255, ag), min(255, ab)), special_flags=pygame.BLEND_RGB_ADD)
        pantalla.blit(im, im.get_rect(center=(int(px), int(py))))
        if 0 <= dt < 380:
            k = dt / 380.0
            r = int(b * (1.5 + 6 * k))
            pygame.draw.ellipse(pantalla, tenue((255, 200, 80), 1 - k),
                                pygame.Rect(int(px) - r, int(py + 3 * b * sc) - r // 3, 2 * r, 2 * r // 3), 3)
            for jj in range(10):
                ang = jj * math.pi / 5 + li
                rr = b * (1.2 + 5 * k)
                s2 = max(1, int(b * 0.34 * (1 - k)))
                pantalla.fill((255, 226, 120), (int(px + math.cos(ang) * rr), int(py + 3 * b * sc + math.sin(ang) * rr * 0.5), s2, s2))
    if flash:
        pantalla.fill((flash, int(flash * 0.8), int(flash * 0.3)), special_flags=pygame.BLEND_RGB_ADD)
    # Barrido de luz sobre el logo ya armado, repetido
    if t >= 3500:
        ks = ((t - 3500) % 1100) / 700.0
        if 0.0 <= ks <= 1.0:
            x = x0 - 2 * b + ks * (d["cols"] * b + 6 * b)
            tmp = d["tmp"]
            tmp.fill((255, 255, 255, 0))
            pygame.draw.polygon(tmp, (255, 255, 255, 140), [(x, y0 - b), (x + 4 * b, y0 - b), (x + b, y0 + 10 * b), (x - 3 * b, y0 + 10 * b)])
            tmp.blit(d["relleno"], (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            pantalla.blit(tmp, (0, 0))
    # Golpe al encajar: chispas, flash dorado y doble onda expansiva
    if 0 < tb < 1400:
        k = 1 - tb / 1400.0
        for sx, sy, vx, vy, sz, col in d["chispas"]:
            s2 = max(1, int(sz * k))
            pantalla.fill(tuple(int(v * (0.4 + 0.6 * k)) for v in col),
                          (int(sx + vx * tb), int(sy + vy * tb + 0.0002 * tb * tb), s2, s2))
    if 0 <= tb < 400:
        k = tb / 400.0
        v = int(130 * (1 - k))
        pantalla.fill((v, int(v * 0.75), int(v * 0.25)), special_flags=pygame.BLEND_RGB_ADD)
        amp = max(amp, b * 1.2 * (1 - k) ** 2)
        for mult in (0.6, 0.95):
            r = int(w * mult * k)
            if r > 6:
                pygame.draw.ellipse(pantalla, tenue((255, 200, 80), 1 - k), pygame.Rect(cx - r, cy0 - r // 2, 2 * r, r), 3)
    if kf > 0:
        _logo_chispas_fuego(pantalla, t, kf, w, h)
    if amp >= 1:
        pantalla.scroll(int(amp * (1 if (t // 16) % 2 else -1)), int(amp * 0.6 * (1 if (t // 23) % 2 else -1)))
    if t > LOGO_MS - 700:
        d["velo"].set_alpha(int(255 * min(1.0, (t - (LOGO_MS - 700)) / 700.0)))
        pantalla.blit(d["velo"], (0, 0))

def logo_touken(pantalla):
    # Introduccion con el logo. Cualquier tecla o clic la salta. Devuelve "salir" si se cierra la ventana.
    if os.environ.get("SIN_LOGO"):
        return None
    t0 = pygame.time.get_ticks()
    reloj = pygame.time.Clock()
    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return "salir"
            if e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                return None
        t = pygame.time.get_ticks() - t0
        if t >= LOGO_MS:
            return None
        dibujar_logo(pantalla, t)
        pygame.display.flip()
        reloj.tick(60)

def fondo_marca(w, h):
    # Fondo del Chaco sin animacion para las pantallas de seleccion (reemplaza al anterior).
    s = _CHACO_FIJOS.get((w, h))
    if s is None:
        s = pygame.Surface((w, h))
        _dibujar_fondo_chaco(s, 0)
        _CHACO_FIJOS[(w, h)] = s
    return s

def main():
    global CELDA
    os.makedirs("output", exist_ok=True)
    asegurar_motor()
    pygame.init()
    if os.environ.get("CELDA"):
        CELDA = max(3, min(24, int(os.environ["CELDA"])))
    else:   # ajusta el tamano de celda a la altura de la pantalla
        _info_pant = pygame.display.Info(); ALTO_PANT["h"] = _info_pant.current_h; ALTO_PANT["w"] = _info_pant.current_w; CELDA = CELDA_BASE
    sonidos = {}
    try:   # si no hay audio, el juego sigue sin sonido
        pygame.mixer.init()
        sonidos["CORTAFUEGO"] = pygame.mixer.Sound(os.path.join(DIR_SONIDOS, "cortafuegos.wav"))
        sonidos["APAGAR"] = pygame.mixer.Sound(os.path.join(DIR_SONIDOS, "agua.wav"))
        musica = pygame.mixer.Sound(os.path.join(DIR_SONIDOS, "musica.wav"))
        cargar_ajustes()
        sonidos["musica"] = musica
        for _n in ("rescate", "recompensa", "derrota", "proteccion", "conocimiento", "fuego",
                   "ui_mover", "ui_aceptar", "ui_volver", "ui_jugar", "ui_tienda", "ui_salir",
                   "pip_recoger", "pip_soltar", "hab_manguera", "hab_torre", "hab_botiquin", "hab_rastreo",
                   "hab_senal", "alerta_avanzada", "alerta_critica", "alerta_tic",
                   "ui_notif", "ui_moneda", "amb_viento",
                   "chillido_jaguar", "chillido_loro", "chillido_tapir", "chillido_taitetu",
                   "amb_pajaros", "intro_logo"):
            try:
                sonidos[_n] = pygame.mixer.Sound(os.path.join(DIR_SONIDOS, _n + ".wav"))
            except Exception:
                pass
        AJ["snd"] = sonidos
        aplicar_volumen()
    except Exception as ex:
        print("Aviso: sin audio (" + str(ex) + ")")
    pygame.display.set_caption("Guardianes del Chaco - " + nivel_actual()["nombre"])
    fuente = pygame.font.Font(None, 24)
    fuente_p = pygame.font.Font(None, 20)
    reloj = pygame.time.Clock()
    est = {}

    def reiniciar():
        CARRERA["acum_ms"] = 0; CARRERA["t_ult"] = None
        desafio_reset()
        h = est.get("tick", {}).get("hilo")
        if h is not None and h.is_alive():
            h.join()
        shutil.copy(ruta_mapa(nivel_actual()), MAPA_JUEGO)
        os.chmod(MAPA_JUEGO, 0o666)   # el contenedor (mpiuser) debe poder reescribirlo
        n, estado, fuel = leer_mapa(MAPA_JUEGO)
        est.update(n=n, estado=estado, fuel=fuel, paso=0, ronda=0, pend=[], msg="",
                   veg0=max(1, estado.count(1)))
        est["bx"], est["by"] = posicion_inicial(n, estado)
        est["refugio"] = (4, n - 14, 10, 10)
        est["vx"], est["vy"] = 4 + 5, n - 14 + 5
        est["animales"] = crear_animales(n, estado, est["refugio"], animales_nivel(nivel_actual())); est["chillaron"] = set()
        est["carga"] = None
        est["riesgo"] = None; est["ver_riesgo"] = False; est["info_vigia"] = []
        est.update(nivel="inicial", cuenta=None, evaluacion=None, ver_eval=False)
        est["tick"] = dict(hilo=None, res=None, t_fin=pygame.time.get_ticks(), pausa=False)
        est["vida"] = {"b": VIDA_MAX, "v": VIDA_MAX}
        est["derrota"] = False; est["t_dano"] = 0
        est["agua"] = tanque_max(); est["agua_g"] = tanque_g_max(); est["t_cf"] = -99999; est["t_rec"] = 0; est["t_apoyo"] = -99999
        est["dlg"] = nuevo_dialogo(); est["salon_ok"] = False
        est["marcas"] = []; est["tratados"] = set(); est["alerta_ref"] = False; est["t_dref"] = -99999; est["pendientes"] = set(); est["t_prot"] = -99999; est["t_prot_fin"] = 0; est["t_conoc"] = -99999; est["ficha_act"] = None
        dialogos_inicio(est)
        desbloquear(est, "primeros:fuentes")
        if os.environ.get("DIALOGO_PRUEBA"):   # solo para probar el sistema de globos
            decir(est, "b", "¡Buenos días, Yacuiba! Hoy el fuego se va a arrepentir de haber madrugado.", "ocasional")
            decir(est, "v", "Concéntrate. Hay animales que dependen de que no te pongas a bromear.", "importante")
            decir(est, "b", "Sal de ahí, estás hecho una brasa.", "critico", "prueba_vida")
        redibujar()

    def redibujar():
        n = est["n"]
        T = obtener_tiles()
        sup = pygame.Surface((n * CELDA, n * CELDA))
        fuego = []
        agua = []
        estado, fuel = est["estado"], est["fuel"]
        for i in range(n):
            for j in range(n):
                s = estado[i * n + j]
                var = (((i * 73856093) ^ (j * 19349663)) >> 7) & 3
                if s == 1:
                    t = T["veg"][min(2, fuel[i * n + j] // 86)][var]
                else:
                    t = T[s][var]
                    if s == 2:
                        fuego.append((j, i))
                    elif s == 5:
                        agua.append((j, i))
                sup.blit(t, (j * CELDA, i * CELDA))
                if s == 1:
                    h = (((i * 73856093) ^ (j * 19349663)) >> 4) & 7
                    if CELDA < 12 and h < 2:
                        sup.fill((9, 12, 6), (j * CELDA, i * CELDA, CELDA, CELDA), special_flags=pygame.BLEND_RGB_ADD)
                    elif CELDA < 12 and h == 7:
                        sup.fill((9, 12, 6), (j * CELDA, i * CELDA, CELDA, CELDA), special_flags=pygame.BLEND_RGB_SUB)
        suavizar_bordes(sup, estado, n)
        # V11: decorados (arboles 2x2, arbustos, rocas, troncos quemados, orilla del rio)
        C2 = CELDA * 2
        cubiertas = set()
        for i in range(0, n - 2, 3):
            for j in range(0, n - 2, 3):
                idxs = [(i + a) * n + j + b for a in range(3) for b in range(3)]
                if (all(estado[k] == 1 for k in idxs) and min(fuel[k] for k in idxs) >= 130
                        and (((i * 83492791) ^ (j * 2654435761)) >> 5) & 7 < 6):
                    cubiertas.update(idxs)
                    arbol3(sup, j * CELDA, i * CELDA, ((i + j) // 3) % 3)
        for i in range(n):
            for j in range(n):
                idx = i * n + j
                s = estado[idx]
                x0, y0 = j * CELDA, i * CELDA
                h2 = (((i * 40503) ^ (j * 9973)) >> 3) & 15
                if s == 1 and idx not in cubiertas and h2 == 3:
                    if CELDA >= 12:
                        pygame.draw.ellipse(sup, _col_est((28, 64, 30)), (x0 + 1, y0 + 4, CELDA - 2, CELDA - 5))
                        pygame.draw.ellipse(sup, _col_est((52, 108, 46)), (x0 + 2, y0 + 4, CELDA - 5, CELDA - 8))
                        sup.fill(_col_est((110, 170, 90)), (x0 + 4, y0 + 5, 3, 2))
                        sup.set_at((x0 + 9, y0 + 6), _col_est((140, 200, 110)))
                    else:
                        sup.fill((46, 92, 40), (x0 + 1, y0 + 2, CELDA - 2, CELDA - 3))
                        sup.set_at((x0 + 2, y0 + 2), (110, 170, 90))
                elif s == 0 and h2 == 5:
                    if CELDA >= 12:
                        pygame.draw.ellipse(sup, (70, 70, 68), (x0 + 1, y0 + CELDA - 6, CELDA - 2, 5))
                        pygame.draw.ellipse(sup, (112, 112, 108), (x0 + 2, y0 + 4, CELDA - 4, CELDA - 8))
                        pygame.draw.ellipse(sup, (152, 152, 146), (x0 + 4, y0 + 5, CELDA - 10, CELDA - 12))
                        sup.set_at((x0 + 5, y0 + 6), (200, 200, 194))
                    else:
                        sup.fill((80, 80, 78), (x0 + 1, y0 + CELDA - 2, CELDA - 2, 1))
                        sup.fill((130, 130, 125), (x0 + 1, y0 + 2, CELDA - 2, CELDA - 4))
                        sup.set_at((x0 + 1, y0 + 2), (178, 178, 172))
                elif s == 3 and h2 < 3:
                    _tw = max(2, CELDA // 6)
                    sup.fill((24, 20, 18), (x0 + CELDA // 2 - _tw // 2, y0 + 1, _tw, CELDA - 1))
                    sup.set_at((x0 + 1, y0 + 2), (24, 20, 18))
                if s == 1 and idx not in cubiertas and h2 in (7, 9, 11) and CELDA >= 6:
                    _fc = {7: (255, 150, 190), 9: (250, 250, 240), 11: (255, 225, 80)}[h2]
                    if CELDA >= 12:
                        fx_, fy_ = x0 + CELDA // 4 + (h2 % 3) * (CELDA // 6), y0 + CELDA // 4
                        for ddx, ddy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                            sup.set_at((fx_ + ddx, fy_ + ddy), _fc)
                        sup.set_at((fx_, fy_), (255, 225, 80) if h2 != 11 else (255, 250, 240))
                        sup.fill((40, 110, 50), (fx_, fy_ + 2, 1, 3))
                        sup.set_at((fx_ + 1, fy_ + 4), (70, 150, 70))
                    else:
                        sup.set_at((x0 + 2 + h2 % 3, y0 + 3), _fc)
                        sup.set_at((x0 + 3 + h2 % 3, y0 + 3), _fc)
                        sup.set_at((x0 + 2 + h2 % 3, y0 + 4), (40, 110, 50))
                if s == 5:
                    for dj, di, rr in ((0, -1, (0, 0, CELDA, 1)), (0, 1, (0, CELDA - 1, CELDA, 1)),
                                       (-1, 0, (0, 0, 1, CELDA)), (1, 0, (CELDA - 1, 0, 1, CELDA))):
                        ii, jj = i + di, j + dj
                        if 0 <= ii < n and 0 <= jj < n and estado[ii * n + jj] != 5:
                            sup.fill((170, 225, 255), (x0 + rr[0], y0 + rr[1], rr[2], rr[3]))
                elif s in (0, 1, 3):
                    for dj, di, rr in ((0, -1, (0, 0, CELDA, 1)), (0, 1, (0, CELDA - 1, CELDA, 1)),
                                       (-1, 0, (0, 0, 1, CELDA)), (1, 0, (CELDA - 1, 0, 1, CELDA))):
                        ii, jj = i + di, j + dj
                        if 0 <= ii < n and 0 <= jj < n and estado[ii * n + jj] == 5:
                            sup.fill((96, 84, 60) if s != 1 else (22, 56, 34),
                                     (x0 + rr[0], y0 + rr[1], rr[2], rr[3]))
        decorar_mapa(sup, est, cubiertas)
        est["sup"] = sup
        est["fuego"] = fuego
        est["agua_celdas"] = agua

    reiniciar()
    n = est["n"]
    pantalla = pygame.display.set_mode((tam_vista(n)[0] + PANEL_W, tam_vista(n)[1]))
    def _arrancar_audio():
        try:
            _m = sonidos.get("musica")
            if _m:
                _m.play(loops=-1)
            _v = sonidos.get("amb_viento")
            if _v:
                _v.play(loops=-1)
            aplicar_volumen()
        except Exception:
            pass
    _intro = None if os.environ.get("SIN_LOGO") else sonidos.get("intro_logo")
    if not os.environ.get("SIN_LOGO"):
        # Pantalla negra 1 s (y se precalcula el logo) antes de que arranquen sonido y animación
        try:
            pantalla.fill((0, 0, 0)); pygame.display.flip()
            _t0 = pygame.time.get_ticks()
            try:
                dibujar_logo(pantalla, 0)
            except Exception:
                pass
            pantalla.fill((0, 0, 0)); pygame.display.flip()
            while pygame.time.get_ticks() - _t0 < 1000:
                pygame.event.pump(); pygame.time.wait(10)
        except Exception:
            pass
    try:
        if _intro:
            _intro.play()
    except Exception:
        pass
    try:
        if logo_touken(pantalla) == "salir":
            pygame.quit()
            return
    except Exception:
        pass
    try:
        if _intro:
            _intro.fadeout(300)
    except Exception:
        pass
    _arrancar_audio()
    ok_menu = menu_principal(pantalla, fuente); cortina(pantalla) if ok_menu else None
    if ok_menu:
        niv = nivel_actual()
        asegurar_motor(niv)
        if not os.environ.get("CELDA"):
            CELDA = CELDA_BASE
        reiniciar()
        n = est["n"]
        pantalla = pygame.display.set_mode((tam_vista(n)[0] + PANEL_W, tam_vista(n)[1]))
        pygame.display.set_caption("Guardianes del Chaco - " + niv["nombre"])
    if ok_menu:
        intro_nivel(pantalla, fuente, est); est["tick"]["t_fin"] = pygame.time.get_ticks()
    if not ok_menu:
        pygame.quit()
        return
    def empezar_partida():
        # Prepara motor, mapa, ventana e intro del nivel elegido (al pasar de nivel o al volver del menu).
        nonlocal pantalla, n
        global CELDA
        niv = nivel_actual()
        asegurar_motor(niv)
        if not os.environ.get("CELDA"):
            CELDA = CELDA_BASE
        reiniciar()
        n = est["n"]
        pantalla = pygame.display.set_mode((tam_vista(n)[0] + PANEL_W, tam_vista(n)[1]))
        pygame.display.set_caption("Guardianes del Chaco - " + niv["nombre"])
        intro_nivel(pantalla, fuente, est)
        est["tick"]["t_fin"] = pygame.time.get_ticks()
        est["ia_rol"] = MODO["ia"]

    def ir_al_menu():
        # Vuelve al menu principal sin cerrar el juego; si se elige jugar, empieza la partida nueva.
        nonlocal corriendo
        detener_ambiente()
        pygame.display.set_caption("Guardianes del Chaco")
        if menu_principal(pantalla, fuente):
            cortina(pantalla)
            empezar_partida()
        else:
            corriendo = False

    est["ia_rol"] = MODO["ia"]
    corriendo = True
    while corriendo:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                corriendo = False
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    if est.get("ver_eval") and est.get("evaluacion"):
                        est["accion_fin"] = "menu"
                    else:
                        _pp = est["tick"]["pausa"]
                        est["tick"]["pausa"] = True
                        _r = menu_pausa(pantalla)
                        est["tick"]["pausa"] = _pp
                        est["tick"]["t_fin"] = pygame.time.get_ticks()
                        if _r:
                            est["accion_fin"] = _r
                elif e.key == pygame.K_e:
                    if est["carga"] is None:
                        for a in est["animales"]:
                            if a[2] == "libre" and (a[0] - est["vx"]) ** 2 + (a[1] - est["vy"]) ** 2 <= 4:
                                a[2] = "cargado"; est["carga"] = a
                                fx_nuevo(est, "destello", a[0], a[1], 700, (80, 255, 140))
                                sonar("pip_recoger")
                                est["msg"] = "Animal en brazos: llévalo al refugio"
                                break
                    else:
                        est["carga"][2] = "libre"
                        est["carga"][0], est["carga"][1] = est["vx"], est["vy"]
                        est["carga"] = None
                        sonar("pip_soltar")
                elif e.key == pygame.K_v:
                    if est.get("riesgo") is not None:
                        est["ver_riesgo"] = not est["ver_riesgo"]
                    else:
                        pygame.draw.rect(pantalla, (30, 34, 40), (tam_vista(n)[0], 0, PANEL_W, tam_vista(n)[1]))
                        pantalla.blit(fuente.render("Vigia calculando...", True, (255, 220, 100)),
                                      (tam_vista(n)[0] + 10, 10))
                        pygame.display.flip()
                        try:
                            est["riesgo"], est["info_vigia"] = calcular_vigia(n)
                            desbloquear(est, "atlas:vigia")
                            est["ver_riesgo"] = True
                            est["msg"] = ""
                        except Exception as ex:
                            est["msg"] = "Error del Vigia: " + str(ex)
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and est.get("ver_eval") and est.get("evaluacion") and puede_siguiente(est):
                    est["accion_fin"] = "siguiente"
                elif e.key == pygame.K_i and est.get("ver_eval") and est.get("evaluacion"):
                    _r = vista_imagen_resultados(pantalla, est, est["evaluacion"])
                    if _r and _r != "salir":
                        est["img_msg"] = (id(est["evaluacion"]), "Imagen guardada: " + _ruta_corta(_r))
                elif e.key == pygame.K_r:
                    reiniciar()
                elif e.key == pygame.K_m and "musica" in sonidos:
                    AJ["mute"] = not AJ["mute"]; AJ["t"] = pygame.time.get_ticks(); aplicar_volumen(); guardar_ajustes()
                elif e.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                    cambiar_volumen(-0.1)
                elif e.key in (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS):
                    cambiar_volumen(0.1)
                elif e.key == pygame.K_BACKSPACE and est["pend"]:
                    t_, _bk_x, _bk_y = est["pend"].pop()
                    if t_ == "APAGAR":
                        if (_bk_x, _bk_y) in _EQ["g"]:
                            _EQ["g"].discard((_bk_x, _bk_y))
                            est["agua_g"] = min(tanque_g_max(), est["agua_g"] + 1)
                        else:
                            est["agua"] = min(tanque_max(), est["agua"] + 1)
                elif e.key == pygame.K_f:
                    apoyo(est, pygame.time.get_ticks())
                elif e.key == pygame.K_F9:
                    ciclo = ["veterinaria", "bombero", None]
                    est["ia_rol"] = ciclo[(ciclo.index(est.get("ia_rol", "veterinaria")) + 1) % 3]
                    est["msg"] = ("IA controla: " + est["ia_rol"]) if est["ia_rol"] else "Sin IA: dos jugadores"
                elif e.key in (pygame.K_g, pygame.K_t, pygame.K_h, pygame.K_k, pygame.K_x, pygame.K_q):
                    _t0 = est.get(HAB_T.get(e.key))
                    habilidad(est, e.key)
                    if e.key in HAB_T and est.get(HAB_T[e.key]) != _t0:
                        desbloquear(est, "manual:" + HAB_FICHA[e.key])
                elif e.key == pygame.K_o:
                    pausa_prev_ = est["tick"]["pausa"]
                    est["tick"]["pausa"] = True
                    ajustes_audio(pantalla)
                    est["tick"]["pausa"] = pausa_prev_
                    est["tick"]["t_fin"] = pygame.time.get_ticks()
                elif e.key == pygame.K_n:
                    pausa_prev_ = est["tick"]["pausa"]
                    est["tick"]["pausa"] = True
                    cuaderno(pantalla, fuente)
                    est["tick"]["pausa"] = pausa_prev_
                    est["tick"]["t_fin"] = pygame.time.get_ticks()
                elif e.key == pygame.K_p:
                    pausa_prev_ = est["tick"]["pausa"]
                    est["tick"]["pausa"] = True
                    _rp = pantalla_pausa(pantalla, est, fuente)
                    est["tick"]["pausa"] = pausa_prev_
                    est["tick"]["t_fin"] = pygame.time.get_ticks()
                    if _rp in ("menu", "salir"):
                        est["accion_fin"] = _rp
                elif e.key == pygame.K_RETURN:
                    est["tick"]["t_fin"] = 0     # depuracion: adelanta el siguiente tick
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and est.get("ver_eval") and est.get("evaluacion"):
                for _rb, _ab in est.get("fin_btns", []):
                    if _rb.collidepoint(e.pos):
                        est["accion_fin"] = _ab
                        break
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button in (1, 3):
                mx, my = e.pos
                _vw, _vh = tam_vista(n)
                if CAM_ST.get("mini") is not None and CAM_ST["mini"].collidepoint(mx, my):
                    mini_clic(mx, my, n)
                elif my < _vh and mx < _vw and camara_en_mundo(mx, my):
                    tipo = "CORTAFUEGO" if e.button == 1 else "APAGAR"
                    _wx, _wy = camara_a_mundo(mx, my)
                    cx, cy = int(_wx // CELDA), int(_wy // CELDA)
                    ahora_c = pygame.time.get_ticks()
                    if (cx - est["bx"]) ** 2 + (cy - est["by"]) ** 2 > ALCANCE ** 2:
                        est["msg"] = "Fuera de alcance: acércate con el bombero"
                    elif tipo == "APAGAR" and est["agua"] <= 0:
                        est["msg"] = "Tanque vacío: recárgalo junto al río"; decir(est, "b", "Me quedé sin agua. Voy al río, no me extrañen.", "critico", "tanque")
                    elif tipo == "CORTAFUEGO" and ahora_c - est["t_cf"] < CD_CORTAFUEGO_MS:
                        est["msg"] = "Cortafuegos en recuperación"
                    else:
                        est["msg"] = ""
                        est["pend"].append((tipo, cx, cy))
                        if tipo == "APAGAR":
                            est["agua"] -= 1
                        else:
                            est["t_cf"] = ahora_c
                        desbloquear(est, "manual:cortafuego" if tipo == "CORTAFUEGO" else "manual:mochila")
                        if tipo == "CORTAFUEGO":
                            desbloquear(est, "guia:cortafuegos")
                            fx_nuevo(est, "tierra", cx, cy, 500, (150, 105, 80), AGUA_GOTAS)
                        else:
                            fx_nuevo(est, "agua", cx, cy, 600, (120, 200, 255), AGUA_GOTAS)
                        if tipo in sonidos:
                            sonidos[tipo].play()

        _af = est.pop("accion_fin", None)
        if _af == "salir":
            corriendo = False
        elif _af == "reintentar":
            reiniciar()
        elif _af == "siguiente" and puede_siguiente(est):
            NIVEL_SEL["i"] += 1
            empezar_partida()
        elif _af == "menu":
            ir_al_menu()
        ahora = pygame.time.get_ticks()
        carrera_tick(est, ahora)
        if desafio_tick(est, ahora):
            redibujar()
        tk = est["tick"]
        if tk["res"] is None:
            if (not tk["pausa"] and not est["ver_eval"] and est["estado"].count(2) > 0
                    and ahora - tk["t_fin"] >= TICK_MS[est["nivel"]]):
                tk["res"] = {}
                envio, est["pend"] = est["pend"], []
                desafio_contar(est, envio)
                tk["hilo"] = threading.Thread(target=_hilo_tick, args=(est["paso"], envio, tk["res"]), daemon=True)
                tk["hilo"].start()
        elif tk["res"].get("listo"):
            if "err" in tk["res"]:
                est["msg"] = "Error del motor: " + tk["res"]["err"]
            else:
                _, est["estado"], est["fuel"] = tk["res"]["mapa"]
                est["paso"] += PASOS_RONDA; est["ronda"] += 1
                actualizar_emergencia(est)
                est["msg"] = ""
                mover_fauna(est); chillar_fauna(est)
                desbloquear(est, "atlas:propagacion"); desbloquear(est, "guia:foco"); desbloquear(est, "primeros:reportar")
                if est["nivel"] != "inicial":
                    desbloquear(est, "atlas:emergencia")
                    desbloquear(est, "primeros:humo"); desbloquear(est, "primeros:evacuar"); desbloquear(est, "primeros:despues")
                redibujar()
            tk["res"] = None; tk["t_fin"] = ahora
        if est.get("ia_rol", "veterinaria") == "bombero":
            ia_bombero(est, ahora)
        elif ahora - est.get("t_mov", 0) >= 90:   # el bombero se mueve cada 90 ms
            k = pygame.key.get_pressed()
            dx = int(bool(k[pygame.K_RIGHT])) - int(bool(k[pygame.K_LEFT]))
            dy = int(bool(k[pygame.K_DOWN])) - int(bool(k[pygame.K_UP]))
            if dx or dy:
                est["t_mov"] = ahora
                nx, ny = est["bx"] + dx, est["by"] + dy
                if 0 <= nx < n and 0 <= ny < n:
                    est["bx"], est["by"] = nx, ny
                    if est["estado"][ny * n + nx] == 5:
                        est["t_mov"] = ahora + 110    # vadear el rio es mas lento

        if est.get("ia_rol", "veterinaria") == "veterinaria":
            ia_veterinaria(est, ahora)
        elif ahora - est.get("t_movv", 0) >= 90:   # la veterinaria se mueve con W A S D
            k = pygame.key.get_pressed()
            dx = int(bool(k[pygame.K_d])) - int(bool(k[pygame.K_a]))
            dy = int(bool(k[pygame.K_s])) - int(bool(k[pygame.K_w]))
            if dx or dy:
                est["t_movv"] = ahora
                nx, ny = est["vx"] + dx, est["vy"] + dy
                if 0 <= nx < n and 0 <= ny < n:
                    est["vx"], est["vy"] = nx, ny
                    if est["estado"][ny * n + nx] == 5:
                        est["t_movv"] = ahora + 110
        if est["carga"] is not None:
            est["carga"][0], est["carga"][1] = est["vx"], est["vy"]
            rx, ry, rw, rh = est["refugio"]
            if rx <= est["vx"] < rx + rw and ry <= est["vy"] < ry + rh:
                est["carga"][2] = "salvo"
                fx_nuevo(est, "estrellas", est["vx"], est["vy"], 1500, (255, 230, 60))
                fx_nuevo(est, "corazones", est["vx"], est["vy"], 1700, (255, 90, 120))
                fx_nuevo(est, "onda", est["vx"], est["vy"], 900, (120, 255, 160), 3)
                desbloquear(est, "fauna:" + est["carga"][3]); desbloquear(est, "manual:rescate"); desbloquear(est, "primeros:animal")
                if "rescate" in sonidos:
                    sonidos["rescate"].play()
                nsalvos = sum(1 for a in est["animales"] if a[2] == "salvo")
                est["carga"][0] = rx + 1 + ((nsalvos - 1) % 5) * 2
                est["carga"][1] = ry + 2 + ((nsalvos - 1) // 5) * 2
                est["carga"] = None
                est["msg"] = "Animal a salvo" if nsalvos < len(est["animales"]) else "¡Todos los animales a salvo!"
                decir(est, "v", "Uno menos en peligro. Lástima que el resto no lea instrucciones." if nsalvos < len(est["animales"]) else "Todos a salvo. Esta vez no hizo falta el sarcasmo.", "importante", "salvo")

        if not est["ver_eval"] and not est["tick"]["pausa"] and (est["agua"] < tanque_max() or est["agua_g"] < tanque_g_max()) and ahora - est["t_rec"] >= RECARGA_MS:
            bx2, by2 = est["bx"], est["by"]
            if any(0 <= bx2 + dx < n and 0 <= by2 + dy < n and est["estado"][(by2 + dy) * n + bx2 + dx] == 5
                   for dy in range(-RIO_DIST, RIO_DIST + 1) for dx in range(-RIO_DIST, RIO_DIST + 1)):
                if est["agua"] < tanque_max():
                    est["agua"] += 1
                if est["agua_g"] < tanque_g_max():
                    est["agua_g"] += 1
                est["t_rec"] = ahora
        if not est["ver_eval"] and not est["tick"]["pausa"] and ahora - est["t_dano"] >= 600:
            est["t_dano"] = ahora
            rx0, ry0, rw0, rh0 = est["refugio"]
            for k_, (cx_, cy_) in (("b", (est["bx"], est["by"])), ("v", (est["vx"], est["vy"]))):
                if est["estado"][cy_ * n + cx_] == 2 and not (k_ == "b" and ahora < est.get("t_prot_fin", 0)):
                    est["vida"][k_] = max(0, est["vida"][k_] - DANO_LLAMAS); _aviso_vida(est, k_)
                elif rx0 <= cx_ < rx0 + rw0 and ry0 <= cy_ < ry0 + rh0:
                    est["vida"][k_] = min(VIDA_MAX, est["vida"][k_] + CURA_REFUGIO)
            if (est["vida"]["b"] <= 0 or est["vida"]["v"] <= 0) and not est["derrota"]:
                quien = "El bombero" if est["vida"]["b"] <= 0 else "La veterinaria"
                ev = evaluar(est)
                ev["titulo"] = "MISION FALLIDA: " + quien + " cayo"
                ev["estrellas"] = 0
                est["evaluacion"] = ev; est["ver_eval"] = True; est["derrota"] = True; est["final_pend"] = True
                if "derrota" in sonidos:
                    sonidos["derrota"].play()
        vista_w, vista_h = tam_vista(n)
        lienzo_mundo = superficie_mundo(n)
        pant_real = pantalla
        pantalla = lienzo_mundo
        pantalla.fill((20, 20, 20))
        pantalla.blit(est["sup"], (0, 0))
        cuadro = pygame.time.get_ticks() // 110
        agua_t = obtener_tiles()[5]
        for x, y in est.get("agua_celdas", ()):
            pantalla.blit(agua_t[(cuadro // 2 + x * 3 + y * 5) % 4], (x * CELDA, y * CELDA))
        llamas, brillos = frames_fuego()
        for x, y in est["fuego"]:
            if (x + y) % 2 == 0:
                pantalla.blit(brillos[(cuadro // 3 + x) % 2], (x * CELDA - CELDA, y * CELDA - CELDA))
        for x, y in est["fuego"]:
            pantalla.blit(llamas[(cuadro + x * 7 + y * 13) % 6], (x * CELDA, y * CELDA))
        actualizar_particulas(est, n, nivel_actual())
        dibujar_particulas(pantalla, est)
        if est.get("ver_riesgo") and est.get("riesgo") is not None:
            pantalla.blit(est["riesgo"], (0, 0))
        rx, ry, rw, rh = est["refugio"]
        zona = pygame.Surface((rw * CELDA, rh * CELDA), pygame.SRCALPHA)
        zona.fill((80, 200, 120, 80))
        pantalla.blit(zona, (rx * CELDA, ry * CELDA))
        pygame.draw.rect(pantalla, (120, 255, 160), (rx * CELDA, ry * CELDA, rw * CELDA, rh * CELDA), 2)
        pantalla.blit(fuente.render("Refugio", True, (255, 255, 255)), (rx * CELDA, ry * CELDA - 18))
        sa = sprite_generico("animal", SPRITE_ANIMAL, PALETA_ANIMAL)
        _t = pygame.time.get_ticks()
        _pend = est.get("pendientes", ())
        for _i, ((ax, ay, ea, esp), sfa) in enumerate(zip(est["animales"], estados_fauna(est))):
            _cx, _cy = anim_animal(est, _i, esp, sfa, ax, ay, _t)
            _sf = "parpadeo" if (sfa in ("tranquilo", "escondido") and (_t // 120 + _i * 7) % 25 == 0) else sfa
            sa = sprite_animal(esp, _sf)
            _dd = est.setdefault("dir_an", {})
            _ant = _dd.get(_i)
            if _ant is None:
                _dd[_i] = (ax, 1)
            elif ax != _ant[0]:
                _dd[_i] = (ax, 1 if ax > _ant[0] else -1)
            if _dd[_i][1] < 0:
                sa = voltear_sprite(sa, esp + ":" + str(_sf))
            if ea != "cargado":
                dibujar_sombra(pantalla, _cx, _cy + CELDA // 2, int(sa.get_width() * 0.8))
                pantalla.blit(sa, (_cx - sa.get_width() // 2, _cy + CELDA // 2 - sa.get_height()))
            if ea == "cargado":
                dibujar_corazon(pantalla, _cx + sa.get_width() // 2 + 5,
                                _cy + CELDA // 2 - sa.get_height() + 2 - (1 if (_t // 250) % 2 else 0),
                                (255, 90, 120), 2 if (_t // 250) % 2 else 1)
            col_anillo = {"asustado": (255, 230, 60), "aislado": (255, 140, 0), "herido": (255, 40, 40)}.get(sfa)
            if col_anillo:
                pygame.draw.ellipse(pantalla, col_anillo, pygame.Rect(_cx - max(15, int(sa.get_width() * 0.45)), _cy + CELDA // 2 - 6, 2 * max(15, int(sa.get_width() * 0.45)), 12), 3)
            ini, col_e = ESP_INFO[esp]
            t_e = fuente.render(ini, True, col_e)
            pos_e = (_cx - t_e.get_width() // 2, _cy + CELDA // 2 - sa.get_height() - t_e.get_height())
            pantalla.fill((0, 0, 0), t_e.get_rect(topleft=pos_e))
            pantalla.blit(t_e, pos_e)
            if _i in _pend:
                marcador_alerta(pantalla, fuente, _cx, pos_e[1] - 2, _t)
            if ea == "libre" and est["estado"][ay * n + ax] == 2:
                pygame.draw.circle(pantalla, (255, 40, 40), (_cx, _cy), 12, 2)
        pygame.draw.circle(pantalla, (255, 255, 255),
                           (est["bx"] * CELDA + CELDA // 2, est["by"] * CELDA + CELDA // 2),
                           ALCANCE * CELDA, 1)
        if pygame.time.get_ticks() < est.get("t_prot_fin", 0):
            pygame.draw.circle(pantalla, (255, 150, 0),
                               (est["bx"] * CELDA + CELDA // 2, est["by"] * CELDA - 9), 26, 3)
        _t = pygame.time.get_ticks()
        for _k, _nom, _spr in (("b",) + sprite_personaje("bombero"),
                               ("v",) + sprite_personaje("vet")):
            _px, _py, _mov = pos_suave(est, _k, est[_k + "x"], est[_k + "y"], _t)
            if _k == "b" and _t < est.get("t_prot_fin", 0):
                _nom, _spr = equipo_traje_termico(est, _t)
            _salto = 0
            _fase = (_t // 130) % 4
            if _mov and _fase in (1, 3):
                _spr = sprite_paso(_spr, _nom, -1 if _fase == 1 else 1)
                _salto = 2
            _pcx = int(_px * CELDA + CELDA // 2)
            _pie = int(_py * CELDA + CELDA)
            dibujar_halo(pantalla, _pcx, _pie, (255, 140, 40) if _k == "b" else (90, 220, 130))
            dibujar_sombra(pantalla, _pcx, _pie, int(_spr.get_width() * 0.9))
            _eq_x = int(_px * CELDA + CELDA // 2 - _spr.get_width() // 2)
            _eq_y = int(_py * CELDA + CELDA - _spr.get_height() - _salto)
            _eq_d = equipo_preparar(est, _t) if _k == "b" else None
            if _eq_d:
                equipo_dibujar(pantalla, _eq_d, est, _eq_x, _eq_y, _t, "atras")
            pantalla.blit(_spr, (_eq_x, _eq_y))
            if _eq_d:
                equipo_dibujar(pantalla, _eq_d, est, _eq_x, _eq_y, _t, "frente")
                equipo_dibujar(pantalla, _eq_d, est, _eq_x, _eq_y, _t, "agua")
            if _k == "b":
                equipo_termico_dibujar(pantalla, est, _eq_x, _eq_y, _t)
            elif _k == "v":
                equipo_vet_carga(pantalla, est, _eq_x, _eq_y, _t)
                equipo_vet_dibujar(pantalla, est, _eq_x, _eq_y, _t)
        salvos = sum(1 for a in est["animales"] if a[2] == "salvo")
        for k_, (cx_, cy_) in (("b", (est["bx"], est["by"])), ("v", (est["vx"], est["vy"]))):
            frac_ = est["vida"][k_] / VIDA_MAX
            bx_, by_ = cx_ * CELDA + CELDA // 2 - 14, cy_ * CELDA - 52
            pygame.draw.rect(pantalla, (0, 0, 0), (bx_ - 1, by_ - 1, 30, 6), border_radius=2)
            pygame.draw.rect(pantalla, (50, 12, 12), (bx_, by_, 28, 4))
            _cb = (255, 60, 60) if frac_ < 0.35 else (80, 220, 90)
            pygame.draw.rect(pantalla, _cb, (bx_, by_, int(28 * frac_), 4))
            if frac_ > 0:
                pygame.draw.line(pantalla, tuple(min(255, c + 70) for c in _cb), (bx_, by_), (bx_ + max(0, int(28 * frac_) - 1), by_))
        for tipo, x, y in est["pend"]:   # acciones pendientes (mundo)
            col = (255, 255, 255) if tipo == "CORTAFUEGO" else (0, 255, 255)
            pygame.draw.rect(pantalla, col, (x * CELDA, y * CELDA, CELDA, CELDA), 2)
        tinte_emergencia(pantalla, est)
        dibujar_habilidades(pantalla, est, fuente_p, "mundo")
        cam_x, cam_y = camara_actualizar(est, n, vista_w, vista_h)
        camara_blit(pant_real, pantalla, vista_w, vista_h, cam_x, cam_y)
        pantalla = pant_real
        dibujar_flechas_companero(pantalla, est, fuente_p, vista_w, vista_h, (cam_x, cam_y))
        txt_v = fuente.render(f"Vida  Bombero {est['vida']['b']}  Veterinaria {est['vida']['v']}", True, (255, 255, 255))
        pass
        pass
        txt_m = fuente.render((f"Meta: {META_SALVOS} animales y {META_BOSQUE}% bosque" if MODO_ESP["id"] not in ("supervivencia", "desafio") else (f"Supervivencia: meta {META_SALVOS} animales" if MODO_ESP["id"] == "supervivencia" else "Desafío: bombero contra veterinaria")), True, (255, 230, 120))
        pass
        pass
        txt_a = fuente.render(f"Animales a salvo: {salvos}/{len(est['animales'])}", True, (255, 255, 255))
        marco_dorado(pantalla, pygame.Rect(0, 0, max(txt_v.get_width(), txt_m.get_width(), txt_a.get_width()) + 14, 67)); pantalla.blit(txt_v, (6, 24)); pantalla.blit(txt_m, (6, 44))
        pantalla.blit(txt_a, (6, 4))
        dibujar_estrellas_vivo(pantalla, est, max(txt_v.get_width(), txt_m.get_width(), txt_a.get_width()) + 14)
        quemando, veg = est["estado"].count(2), est["estado"].count(1)
        linea1 = (f"Ronda {est['ronda']}  Paso {est['paso']}  En llamas {quemando}  "
                  f"Bosque {veg * 100 // est['veg0']}%  Agua {est['agua']}/{tanque_max()}  Mang {est['agua_g']}/{tanque_g_max()}  "
                  f"Cortafuego {estado_cortafuego(est)}")
        eventos_periodicos(est, pantalla, fuente)
        try:   # fuego ambiente: suena en bucle mientras haya focos
            _fs = AJ["snd"].get("fuego")
            if _fs:
                _hay = quemando > 0 and not est["ver_eval"]
                if _hay and not AJ.get("fuego_on"):
                    _fs.play(loops=-1); AJ["fuego_on"] = True
                elif not _hay and AJ.get("fuego_on"):
                    _fs.fadeout(600); AJ["fuego_on"] = False
        except NameError:
            raise
        except Exception:
            pass
        pajaros_ambiente(est); dibujar_habilidades(pantalla, est, fuente_p, "hud", (vista_w, vista_h))
        dibujar_globo(pantalla, est, fuente_p, (cam_x, cam_y), (vista_w, vista_h))
        dibujar_notif(pantalla, est, fuente_p, (vista_w, vista_h))
        if est["msg"]:
            linea2 = est["msg"]
        elif quemando == 0:
            linea2 = f"Incendio controlado. Bosque conservado: {veg * 100 // est['veg0']}%  (R = reiniciar)"
        else:
            linea2 = "Izq: cortafuegos | Der: agua | P: ayuda y pausa"
        _l1 = fuente.render(linea1, True, (255, 255, 255)); marco_dorado(pantalla, pygame.Rect(0, vista_h - 50, max(_l1.get_width(), fuente.size(linea2)[0]) + 14, 50)); pantalla.blit(_l1, (6, vista_h - 46))
        _l2 = fuente.render(linea2, True, (200, 200, 200)); pantalla.blit(_l2, (6, vista_h - 24))
        dibujar_fondo_panel(pantalla, vista_w, PANEL_W, vista_h); marco_dorado(pantalla, pygame.Rect(vista_w, 0, PANEL_W, vista_h), 0)
        px = vista_w + 10
        pantalla.blit(fuente.render("EL VIGIA", True, (90, 40, 10)), (px + 1, 11)); pantalla.blit(fuente.render("EL VIGIA", True, (255, 170, 60)), (px, 10)); pygame.draw.line(pantalla, (230, 170, 60), (px, min(32, 10 + fuente.get_height())), (px + PANEL_W - 70, min(32, 10 + fuente.get_height())), 2)
        dibujar_icono_cuaderno(pantalla, vista_w + PANEL_W - 50, 8, fuente_p)
        if pygame.time.get_ticks() - AJ["t"] < 2500:
            dibujar_barra_volumen(pantalla, vista_w - 170, 6)
        pantalla.blit(fuente.render("V: mapa de riesgo", True, (200, 200, 200)), (px, 34))
        if est.get("riesgo") is None:
            pantalla.blit(fuente.render("(sin calcular)", True, (150, 150, 150)), (px, 62))
        else:
            pantalla.blit(fuente.render("Capa: " + ("visible" if est["ver_riesgo"] else "oculta"),
                                        True, (120, 255, 160)), (px, 62))
            for k, texto in enumerate(est["info_vigia"]):
                pantalla.blit(fuente.render(texto, True, (230, 230, 230)), (px, 90 + 24 * k))
            for bx in range(PANEL_W - 20):
                pygame.draw.line(pantalla, color_riesgo(bx * 255 // (PANEL_W - 21)),
                                 (px + bx, 200), (px + bx, 214))
            pantalla.blit(fuente.render("0%", True, (200, 200, 200)), (px, 220))
            pantalla.blit(fuente.render("100%", True, (200, 200, 200)), (px + PANEL_W - 55, 220))
            pantalla.blit(fuente.render("Riesgo de quema", True, (200, 200, 200)), (px, 244))
        py = 270
        col_n = {"inicial": (120, 255, 160), "avanzada": (255, 200, 80), "critica": (255, 80, 80)}[est["nivel"]]
        banner_emergencia(pantalla, est, fuente_p, vista_w, py)
        cuenta_grande(pantalla, est, vista_w)
        carrera_hud(pantalla, vista_w)
        desafio_hud(pantalla, est, vista_w)
        normal_hud(pantalla, est, vista_w)
        py += 50
        py = panel_resumen(pantalla, est, fuente_p, px, py)
        dibujar_minimapa(pantalla, est, n, px, py, vista_w, vista_h, (cam_x, cam_y), fuente_p)
        fa = est.get("ficha_act")
        if fa and pygame.time.get_ticks() < fa[2]:
            t_f = fuente_p.render("Nuevo conocimiento desbloqueado: " + fa[0], True, (255, 220, 100))
            r_f = pygame.Rect(0, 0, t_f.get_width() + 24, 30)
            r_f.midtop = (vista_w // 2, 72)
            cuadro_f = pygame.Surface(r_f.size, pygame.SRCALPHA)
            cuadro_f.fill((20, 30, 24, 230))
            pantalla.blit(cuadro_f, r_f.topleft)
            pygame.draw.rect(pantalla, (255, 170, 60), r_f, 2)
            pantalla.blit(t_f, (r_f.x + 12, r_f.y + 7))
        if est.get("ver_eval") and est.get("evaluacion"):
            dibujar_panel_final(pantalla, est, fuente, fuente_p)
        pygame.display.flip()
        reloj.tick(30)
    pygame.quit()


def _sg_seguro(fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception:
        return None

def _sg_txt(sup, txt, f, col, pos, centro=False, sombra=(0, 0, 0)):
    a = f.render(txt, False, col)
    r = a.get_rect(center=pos) if centro else a.get_rect(topleft=pos)
    if sombra:
        sup.blit(f.render(txt, False, sombra), r.move(2, 2))
    sup.blit(a, r)
    return r

def _sg_der(sup, txt, f, col, xr, y):
    a = f.render(txt, False, col)
    r = a.get_rect(topright=(xr, y))
    sup.blit(a, r)
    return r

def _sg_caja(sup, r, hover=False, sel=False):
    _cu_escalon(sup, r.inflate(4, 4), UI["negro"], 3)
    base = UI["brasa"] if hover else (UI["bosque_hi"] if sel else UI["bosque"])
    _cu_escalon(sup, r, base, 3)
    sup.fill(UI["brasa_hi"] if hover else UI["bosque_hi"], (r.x + 3, r.y, r.w - 6, 3))
    sup.fill(UI["brasa_lo"] if hover else UI["bosque_lo"], (r.x + 3, r.bottom - 4, r.w - 6, 4))


def _sg_medalla(sup, cx, cy, pos, r=14):
    cols = {1: (255, 211, 90), 2: (200, 208, 216), 3: (205, 127, 50)}
    c = cols.get(pos, (120, 120, 120))
    pygame.draw.circle(sup, (0, 0, 0), (cx, cy), r + 2)
    pygame.draw.circle(sup, c, (cx, cy), r)
    pygame.draw.circle(sup, tuple(max(0, v - 70) for v in c), (cx, cy), r, 2)
    t = _fpx_menu(max(11, r)).render(str(pos), False, (40, 26, 6))
    sup.blit(t, t.get_rect(center=(cx, cy)))

def _sg_vacio(sup, titulo, texto):
    w, h = sup.get_size()
    ic = _sg_seguro(_cu_icono, "paw", (245, 176, 40), 6)
    if ic is not None:
        sup.blit(ic, ic.get_rect(center=(w // 2, h // 2 - 60)))
    _sg_txt(sup, titulo, _fpx_menu(24), (255, 211, 90), (w // 2, h // 2 + 6), True)
    _sg_txt(sup, texto, _fpx_menu(15), (210, 210, 210), (w // 2, h // 2 + 44), True)

def _sg_normal(sup, ahora, mp):
    import math
    w, h = sup.get_size()
    s = cargar_salon()
    if s.get("partidas", 0) == 0:
        _sg_vacio(sup, "Aún no hay partidas", "Termina una misión y tus mejores resultados aparecerán aquí.")
        return
    datos = [("libro", "Partidas jugadas", str(s["partidas"])),
             ("escudo", "Mejor puntuación", str(s["puntos"])),
             ("paw", "Animales rescatados", str(s["salvos"])),
             ("hoja", "Bosque conservado", str(s["bosque"]) + "%"),
             ("fuego", "Menos rondas", str(s["rondas"]) if s.get("rondas") is not None else "-"),
             ("mas", "Mejor puntuación en", str(s.get("nivel_puntos") or "-"))]
    gap = 16
    cw = (w - 48 - 2 * gap) // 3
    ch = 140
    f_v, f_l = _fpx_menu(34), _fpx_menu(18)
    for k, (ic, lab, val) in enumerate(datos):
        cx0 = 24 + (k % 3) * (cw + gap)
        cy0 = 22 + (k // 3) * (ch + gap) + int(2 * math.sin(ahora / 500.0 + k))
        r = pygame.Rect(cx0, cy0, cw, ch)
        _sg_caja(sup, r, r.collidepoint(mp))
        i = _sg_seguro(_cu_icono, ic, (245, 176, 40), 2)
        if i is not None:
            sup.blit(i, i.get_rect(center=(r.centerx, r.y + 26)))
        _sg_txt(sup, lab, f_l, (200, 210, 200), (r.centerx, r.y + 58), True)
        f = f_v
        while f.size(val)[0] > r.w - 16 and f.get_height() > 14:
            f = _fpx_menu(max(12, f.get_height() // 2 + 6)) if f is f_v else _fpx_menu(14)
            break
        _sg_txt(sup, val, f, (255, 255, 255), (r.centerx, r.y + 92), True)
    yb = 22 + 2 * (ch + gap) + 8
    _sg_txt(sup, "Bosque conservado (mejor partida)", f_l, (200, 210, 200), (24, yb))
    barra = pygame.Rect(24, yb + 24, w - 48, 20)
    pygame.draw.rect(sup, (0, 0, 0), barra.inflate(4, 4))
    pygame.draw.rect(sup, (20, 32, 25), barra)
    pygame.draw.rect(sup, (127, 214, 127), (barra.x, barra.y, int(barra.w * max(0, min(100, s["bosque"])) / 100), barra.h))
    for k in range(1, 10):
        pygame.draw.line(sup, (20, 32, 25), (barra.x + barra.w * k // 10, barra.y), (barra.x + barra.w * k // 10, barra.bottom - 1))

def _sg_podio(sup, cs, ahora):
    import math
    w = sup.get_width()
    base = 150
    pulso = (math.sin(ahora / 300.0) + 1) / 2
    f_t, f_s = _fpx_menu(22), _fpx_menu(13)
    for idx, dx, alto, col in ((1, -175, 62, (120, 132, 145)), (0, 0, 88, (184, 134, 42)), (2, 175, 44, (120, 78, 40))):
        if idx >= len(cs):
            continue
        cx = w // 2 + dx
        r = pygame.Rect(cx - 75, base - alto, 150, alto)
        pygame.draw.rect(sup, (0, 0, 0), r.inflate(6, 6))
        pygame.draw.rect(sup, col, r)
        pygame.draw.rect(sup, tuple(min(255, v + 50) for v in col), (r.x, r.y, r.w, 4))
        if idx == 0:
            pygame.draw.rect(sup, (255, 200 + int(55 * pulso), 90 + int(80 * pulso)), r, 3)
        _sg_txt(sup, fmt_tiempo(cs[idx].get("total_ms", 0)), f_t, (255, 255, 255), (cx, r.y + 22), True)
        if idx == 0:
            _sg_txt(sup, "Mejor marca", f_s, (42, 26, 0), (cx, r.y + 56), True, sombra=None)
        _sg_medalla(sup, cx, r.y - 20, idx + 1, 14)
        if idx == 0:
            L = 4 + int(4 * pulso)
            for sx, sy in ((cx - 30, r.y - 34), (cx + 30, r.y - 30)):
                pygame.draw.line(sup, (255, 240, 160), (sx - L, sy), (sx + L, sy), 2)
                pygame.draw.line(sup, (255, 240, 160), (sx, sy - L), (sx, sy + L), 2)

def _sg_record(sup, S, ahora, mp, org, filas_r):
    w, h = sup.get_size()
    cs = sorted(cargar_carreras()["carreras"], key=lambda c: c.get("total_ms", 0))
    S["n"] = len(cs)
    if not cs:
        _sg_vacio(sup, "Aún no hay carreras completas", "Modos especiales > Modo récord: termina los niveles seguidos.")
        return
    _sg_podio(sup, cs, ahora)
    y0, alto = 176, 34
    items = []
    for i, c in enumerate(cs):
        ab = i in S["abiertas"]
        items.append(("c", i, c, ab))
        if ab:
            zona = None
            niv = c.get("niveles", [])
            for nv in niv:
                if nv.get("zona") != zona:
                    zona = nv.get("zona")
                    sub = sum(x.get("ms", 0) for x in niv if x.get("zona") == zona)
                    items.append(("z", "Estación " + str(zona), fmt_tiempo(sub)))
                items.append(("n", str(nv.get("nombre", "")), fmt_tiempo(nv.get("ms", 0))))
    vis = max(1, (h - y0 - 8) // alto)
    S["max"] = max(0, len(items) - vis)
    if S["seguir"]:
        pos = next((k for k, it in enumerate(items) if it[0] == "c" and it[1] == S["sel"]), 0)
        if pos < S["scroll"]:
            S["scroll"] = pos
        elif pos >= S["scroll"] + vis:
            S["scroll"] = pos - vis + 1
    S["seguir"] = False
    S["scroll"] = max(0, min(S["scroll"], S["max"]))
    f = _fpx_menu(17)
    sup.set_clip(pygame.Rect(0, y0 - 4, w, h - y0 + 4))
    y = y0
    for k in range(S["scroll"], min(len(items), S["scroll"] + vis)):
        it = items[k]
        if it[0] == "c":
            _, i, c, ab = it
            r = pygame.Rect(16, y, w - 32, alto - 4)
            _sg_caja(sup, r, r.collidepoint(mp), i == S["sel"])
            if i < 3:
                _sg_medalla(sup, r.x + 22, r.centery, i + 1, 9)
            _sg_txt(sup, str(c.get("fecha", "")), f, (255, 255, 255), (r.x + 44, r.y + 6))
            _sg_der(sup, fmt_tiempo(c.get("total_ms", 0)), f, (255, 230, 120), r.right - 44, r.y + 6)
            cx, cy = r.right - 22, r.centery
            pts = [(cx - 5, cy - 3), (cx + 5, cy - 3), (cx, cy + 4)] if ab else [(cx - 3, cy - 5), (cx - 3, cy + 5), (cx + 4, cy)]
            pygame.draw.polygon(sup, (255, 255, 255), pts)
            filas_r.append((i, r.move(org)))
        elif it[0] == "z":
            _sg_txt(sup, it[1], f, (255, 211, 90), (60, y + 6))
            _sg_der(sup, it[2], f, (255, 211, 90), w - 40, y + 6)
        else:
            _sg_txt(sup, it[1], f, (235, 235, 235), (84, y + 6), sombra=None)
            _sg_der(sup, it[2], f, (235, 235, 235), w - 40, y + 6)
        y += alto
    sup.set_clip(None)

def _sg_duelos():
    import json
    try:
        with open(DUELOS_RUTA, encoding="utf-8") as fh:
            d = json.load(fh)
        return d.get("duelos", []) if isinstance(d, dict) else []
    except Exception:
        return []

def _sg_cara(sup, pers, cx, cy, col, letra):
    pygame.draw.circle(sup, (0, 0, 0), (cx, cy), 57)
    pygame.draw.circle(sup, col, (cx, cy), 54)
    pygame.draw.circle(sup, (255, 200, 120), (cx, cy), 54, 3)
    try:
        _, spr = sprite_personaje(pers)
        k = max(1, 84 // max(1, spr.get_height()))
        big = pygame.transform.scale(spr, (spr.get_width() * k, spr.get_height() * k))
        sup.blit(big, big.get_rect(center=(cx, cy)))
    except Exception:
        _sg_txt(sup, letra, _fpx_menu(44), (255, 255, 255), (cx, cy), True)

def _sg_desafio(sup, S, ahora, mp):
    w, h = sup.get_size()
    ds = _sg_duelos()
    if not ds:
        _sg_vacio(sup, "Aún no hay duelos", "Modos especiales > Desafío: juega un duelo hasta que se acabe el tiempo.")
        return
    vb = sum(1 for x in ds if x.get("ganador") == "bombero")
    vv = sum(1 for x in ds if x.get("ganador") == "veterinaria")
    ve = len(ds) - vb - vv
    cB, cV = (226, 86, 42), (63, 154, 99)
    f_g, f_l, f = _fpx_menu(44), _fpx_menu(14), _fpx_menu(16)
    for lado, pers, col, n, nom, let in ((0, "bombero", cB, vb, "Bombero", "B"), (1, "vet", cV, vv, "Veterinaria", "V")):
        cx = 100 if lado == 0 else w - 100
        _sg_cara(sup, pers, cx, 64, col, let)
        _sg_txt(sup, str(n), f_g, (255, 255, 255), (cx, 132), True)
        _sg_txt(sup, nom, f_l, (210, 210, 210), (cx, 158), True, sombra=None)
    x0, x1 = 200, w - 200
    barra = pygame.Rect(x0, 56, max(40, x1 - x0), 28)
    tot = vb + vv
    fr = vb / tot if tot else 0.5
    pygame.draw.rect(sup, (0, 0, 0), barra.inflate(6, 6))
    pygame.draw.rect(sup, cV, barra)
    pygame.draw.rect(sup, cB, (barra.x, barra.y, int(barra.w * fr), barra.h))
    pygame.draw.line(sup, (255, 255, 255), (barra.x + int(barra.w * fr), barra.y), (barra.x + int(barra.w * fr), barra.bottom - 1), 2)
    _sg_txt(sup, "Victorias", f_l, (255, 211, 90), (barra.centerx, 36), True, sombra=None)
    if ve:
        _sg_txt(sup, "Empates: " + str(ve), f_l, (210, 210, 210), (barra.centerx, 104), True, sombra=None)
    y0, alto = 176, 34
    vis = max(1, (h - y0 - 8) // alto)
    S["max"] = max(0, len(ds) - vis)
    S["scroll"] = max(0, min(S["scroll"], S["max"]))
    sup.set_clip(pygame.Rect(0, y0 - 4, w, h - y0 + 4))
    y = y0
    for k, x in enumerate(list(reversed(ds))[S["scroll"]:S["scroll"] + vis]):
        r = pygame.Rect(16, y, w - 32, alto - 4)
        _sg_caja(sup, r, r.collidepoint(mp))
        _sg_txt(sup, str(x.get("fecha", "")) + "   " + str(x.get("minutos", "?")) + " min", f, (255, 255, 255), (r.x + 12, r.y + 6), sombra=None)
        xm = r.x + max(300, r.w // 2 - 110)
        a = _sg_txt(sup, "Bombero " + str(x.get("bombero", 0)), f, (255, 150, 100), (xm, r.y + 6), sombra=None)
        b = _sg_txt(sup, "-", f, (255, 255, 255), (a.right + 8, r.y + 6), sombra=None)
        _sg_txt(sup, "Veterinaria " + str(x.get("veterinaria", 0)), f, (130, 235, 160), (b.right + 8, r.y + 6), sombra=None)
        g = x.get("ganador", "empate")
        txt = "Empate" if g == "empate" else "Ganó " + g.capitalize()
        rr = _sg_der(sup, txt, f, (255, 230, 120) if g == "empate" else (cB if g == "bombero" else cV), r.right - 12, r.y + 6)
        if x.get("ruleta"):
            c = (rr.x - 40, r.centery)
            pygame.draw.circle(sup, cV, c, 8)
            pygame.draw.circle(sup, cB, c, 8, draw_top_left=True, draw_bottom_left=True)
            pygame.draw.circle(sup, (255, 255, 255), c, 8, 1)
            _sg_der(sup, "Ruleta", _fpx_menu(12), (255, 211, 90), c[0] - 12, r.y + 9)
        y += alto
    sup.set_clip(None)

def _sg_banner(pantalla, w, ahora):
    _ui_placa(pantalla, "Salón de Guardianes", w // 2, 42)


def _sg_pie(pantalla, w, h, f_p, modo):
    teclas = [("lr", "Modo")]
    if modo == "record":
        teclas += [("ud", "Elegir"), ("enter", "Desplegar")]
    elif modo == "desafio":
        teclas += [("ud", "Desplazar")]
    teclas += [("esc", "Volver")]
    _ui_barra(pantalla, w, h, teclas)


def salon(pantalla, fuente):
    # Salon de Guardianes renovado: banner, pestañas, podio, barras de duelo y transicion entre paginas.
    import math
    w, h = pantalla.get_size()
    f_tab, f_p = _fpx_menu(15), _fpx_menu(14)
    fondo = fondo_marca(w, h)
    rg = random.Random(3)
    estr = [(rg.randrange(w), rg.randrange(max(1, h // 2)), rg.random() * 6.28) for _ in range(40)]
    iconos = ("libro", "escudo", "fuego")
    pag, dir_, t_cambio = 0, 1, -9999
    S = {"modo": None, "sel": 0, "scroll": 0, "abiertas": set(), "seguir": False, "n": 0, "max": 0}
    filas_r = []
    caja = pygame.Rect(40, 144, w - 80, max(240, h - 144 - 64))
    tw = max(120, min(180, (w - 200) // 3))
    tabs = [pygame.Rect(w // 2 - (3 * tw + 20) // 2 + i * (tw + 10), 86, tw, 38) for i in range(3)]
    flc = [pygame.Rect(tabs[0].x - 50, 86, 38, 38), pygame.Rect(tabs[2].right + 12, 86, 38, 38)]
    reloj = pygame.time.Clock()

    def ir(d):
        nonlocal pag, dir_, t_cambio
        pag = (pag + d) % 3
        dir_, t_cambio = d, pygame.time.get_ticks()
        S.update(sel=0, scroll=0, abiertas=set(), seguir=False, n=0)
        sonar("ui_mover")

    def nonlocal_set(i):
        nonlocal pag
        pag = i

    while True:
        modo = SALON_PAGINAS[pag][1]
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return "salir"
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    return None
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    if modo == "record" and S["n"] > 0:
                        salon_alternar(S); sonar("ui_aceptar")
                    elif modo != "record":
                        return None
                elif e.key in (pygame.K_UP, pygame.K_DOWN) and modo in ("record", "desafio"):
                    salon_mover(S, modo, -1 if e.key == pygame.K_UP else 1)
                elif e.key == pygame.K_LEFT:
                    ir(-1)
                elif e.key == pygame.K_RIGHT:
                    ir(1)
            elif e.type == pygame.MOUSEWHEEL:
                S["scroll"] -= e.y * 2
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                hit = False
                for i_, r_ in filas_r:
                    if r_.collidepoint(e.pos):
                        S["sel"] = i_; salon_alternar(S); sonar("ui_aceptar"); hit = True
                        break
                if hit:
                    continue
                if flc[0].collidepoint(e.pos):
                    ir(-1)
                elif flc[1].collidepoint(e.pos):
                    ir(1)
                else:
                    for i_, r_ in enumerate(tabs):
                        if r_.collidepoint(e.pos) and i_ != pag:
                            d_ = 1 if i_ > pag else -1
                            S.update(sel=0, scroll=0, abiertas=set(), seguir=False, n=0)
                            pag, dir_, t_cambio = i_, d_, pygame.time.get_ticks()
                            sonar("ui_mover")
        modo = SALON_PAGINAS[pag][1]
        ahora = pygame.time.get_ticks()
        mp = pygame.mouse.get_pos()
        pantalla.blit(fondo, (0, 0))
        for sx, sy, ph in estr:
            v = 120 + int(100 * (math.sin(ahora / 600.0 + ph) + 1) / 2)
            pantalla.fill((v, v, min(255, v + 30)), (sx, sy, 2, 2))
        _sg_seguro(_sg_banner, pantalla, w, ahora)
        for i_, r_ in enumerate(tabs):
            _ui_pestana(pantalla, r_, SALON_PAGINAS[i_][0], i_ == pag, r_.collidepoint(mp), iconos[i_])
        for k_, r_ in enumerate(flc):
            _ui_flecha(pantalla, r_, -1 if k_ == 0 else 1, r_.collidepoint(mp))
        _ui_panel(pantalla, caja)
        sup = pygame.Surface(caja.size, pygame.SRCALPHA)
        filas_r.clear()
        mp_loc = (mp[0] - caja.x, mp[1] - caja.y)
        if modo == "campana":
            _sg_normal(sup, ahora, mp_loc)
        elif modo == "record":
            _sg_record(sup, S, ahora, mp_loc, caja.topleft, filas_r)
        else:
            _sg_desafio(sup, S, ahora, mp_loc)
        p_ = min(1.0, (ahora - t_cambio) / 240.0)
        p_ = 1 - (1 - p_) ** 3
        sup.set_alpha(int(255 * p_))
        pantalla.set_clip(caja.inflate(-6, -6))
        pantalla.blit(sup, (caja.x + int((1 - p_) * 50 * dir_), caja.y))
        pantalla.set_clip(None)
        _sg_seguro(_sg_pie, pantalla, w, h, f_p, modo)
        pygame.display.flip()
        reloj.tick(30)


if __name__ == "__main__":
    main()
