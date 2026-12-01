"""Ilustraciones pixel art del Cuaderno de Guardianes (una por ficha, 64x48 px)."""
import math, random
import pygame

W, H = 64, 48
def surf(): return pygame.Surface((W, H))

ANIMAL_FN = None   # lo asigna guardianes.py: funcion (especie, estado) -> Surface 24x18 sin escalar

def animal(esp, estado="normal"):
    return ANIMAL_FN(esp, estado)

def mezcla(a, b, t): return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

def fondo(s, top, bot, gy, suelo, bandas=7):
    for y in range(gy):
        k = min(bandas - 1, y * bandas // max(1, gy))
        pygame.draw.line(s, mezcla(top, bot, k / (bandas - 1)), (0, y), (W, y))
    pygame.draw.rect(s, suelo, (0, gy, W, H - gy))
    oscuro = mezcla(suelo, (0, 0, 0), 0.25)
    rnd = random.Random(gy)
    for _ in range(30):
        s.set_at((rnd.randint(0, W - 1), rnd.randint(gy + 1, H - 1)), oscuro)
    pygame.draw.line(s, mezcla(suelo, (255, 255, 255), 0.15), (0, gy), (W, gy))

def arbol(s, x, base, h, col=(34, 110, 52), tronco=(86, 56, 32)):
    pygame.draw.rect(s, tronco, (x - 1, base - h // 2, 3, h // 2))
    r = max(3, h // 3)
    pygame.draw.circle(s, mezcla(col, (0, 0, 0), .3), (x + 1, base - h // 2 - r // 2 + 1), r)
    pygame.draw.circle(s, col, (x, base - h // 2 - r // 2), r)
    pygame.draw.circle(s, mezcla(col, (255, 255, 255), .25), (x - r // 3, base - h // 2 - r // 2 - r // 3), max(1, r // 3))

def pino(s, x, base, h, col=(24, 92, 56)):
    pygame.draw.rect(s, (80, 52, 30), (x - 1, base - 3, 3, 3))
    for i in range(3):
        w = h // 3 + 2 - i
        yb = base - 3 - i * (h // 4)
        pygame.draw.polygon(s, mezcla(col, (255, 255, 255), .12 * i), [(x - w, yb), (x + w, yb), (x, yb - h // 2)])

def llama(s, cx, by, h):
    w = max(4, int(h * .75))
    def poli(k, c):
        ww, hh = w * k, h * k
        pts = [(cx - ww / 2, by), (cx - ww * .38, by - hh * .45), (cx - ww * .15, by - hh * .4),
               (cx - ww * .05, by - hh), (cx + ww * .12, by - hh * .5), (cx + ww * .3, by - hh * .62), (cx + ww / 2, by)]
        pygame.draw.polygon(s, c, [(int(a), int(b)) for a, b in pts])
    poli(1, (210, 40, 30)); poli(.68, (255, 140, 30)); poli(.38, (255, 225, 80))

def humo(s, cx, y, n=4, base=(150, 150, 150)):
    for i in range(n):
        g = mezcla(base, (60, 60, 60), i / max(1, n))
        pygame.draw.circle(s, g, (cx + (3 if i % 2 else -2) + i, y - i * 5), 4 + i)

def gota(s, x, y, col=(80, 170, 255)):
    pygame.draw.polygon(s, col, [(x, y - 3), (x - 2, y), (x + 2, y)])
    pygame.draw.circle(s, col, (x, y + 1), 2)
    s.set_at((x - 1, y), (210, 240, 255))

def flecha(s, a, b, col, g=1):
    pygame.draw.line(s, col, a, b, g)
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    for d in (2.6, -2.6):
        pygame.draw.line(s, col, b, (int(b[0] - 5 * math.cos(ang + d * .35 + (0 if d > 0 else 0))), int(b[1] - 5 * math.sin(ang + d * .35))), g)

def sombra(s, cx, y, w):
    pygame.draw.ellipse(s, (0, 0, 0), (cx - w // 2, y - 2, w, 4))

def poner_animal(s, esp, x, y, estado="normal", k=2, flip=False):
    a = animal(esp, estado)
    a = pygame.transform.scale(a, (24 * k, 18 * k))
    if flip: a = pygame.transform.flip(a, True, False)
    sombra_s = pygame.Surface((24 * k, 5), pygame.SRCALPHA)
    pygame.draw.ellipse(sombra_s, (0, 0, 0, 110), (2, 0, 24 * k - 4, 5))
    s.blit(sombra_s, (x, y + 16 * k - 1)); s.blit(a, (x, y))

def hierba(s, x0, x1, y, col=(60, 150, 70)):
    rnd = random.Random(x0 + y)
    for _ in range((x1 - x0) // 4):
        x = rnd.randint(x0, x1)
        pygame.draw.line(s, col, (x, y), (x, y - 2)); s.set_at((x + 1, y - 3), col)

# ----------------- FAUNA -----------------
def i_tapir():
    s = surf(); fondo(s, (130, 200, 190), (200, 235, 200), 34, (52, 120, 60))
    for x, h in ((6, 26), (22, 30), (52, 28), (60, 22)): arbol(s, x, 34, h, (22, 84, 48))
    pygame.draw.rect(s, (70, 150, 190), (0, 38, W, 3))   # arroyo
    poner_animal(s, "tapir", 8, 14); hierba(s, 0, 63, 47)
    return s
def i_jaguar():
    s = surf(); fondo(s, (60, 40, 90), (240, 150, 80), 34, (40, 70, 44))
    pygame.draw.circle(s, (255, 235, 170), (52, 8), 5); pygame.draw.circle(s, (240, 170, 100), (50, 7), 5)
    pygame.draw.circle(s, (255, 235, 170), (52, 8), 4)
    pygame.draw.rect(s, (60, 40, 28), (3, 6, 4, 34)); pygame.draw.line(s, (60, 40, 28), (5, 14), (22, 10), 2)
    arbol(s, 58, 34, 22, (20, 64, 40))
    poner_animal(s, "jaguar", 14, 14); hierba(s, 0, 63, 47, (40, 100, 50))
    return s
def i_taitetu():
    s = surf(); fondo(s, (240, 200, 120), (255, 235, 175), 34, (200, 160, 100))
    for x in (7, 56):   # cactus
        pygame.draw.rect(s, (60, 130, 70), (x, 20, 3, 15)); pygame.draw.rect(s, (60, 130, 70), (x - 3, 25, 3, 2))
        pygame.draw.rect(s, (60, 130, 70), (x - 3, 22, 2, 4)); pygame.draw.rect(s, (60, 130, 70), (x + 3, 23, 3, 2)); pygame.draw.rect(s, (60, 130, 70), (x + 5, 20, 2, 4))
    poner_animal(s, "taitetu", 10, 14)
    pygame.draw.circle(s, (255, 250, 200), (14, 7), 4)
    return s
def i_loro():
    s = surf(); fondo(s, (120, 190, 230), (200, 235, 245), 36, (40, 110, 55))
    pygame.draw.rect(s, (90, 60, 34), (44, 4, 9, 44)); pygame.draw.rect(s, (30, 20, 12), (47, 16, 4, 6))  # hueco-nido
    pygame.draw.rect(s, (90, 60, 34), (8, 28, 40, 3)); pygame.draw.rect(s, (115, 80, 46), (8, 28, 40, 1))
    pygame.draw.circle(s, (30, 100, 50), (50, 6), 10)
    poner_animal(s, "loro", 6, 0, k=2)
    return s
# ----------------- GUIA -----------------
def i_causas():
    s = surf(); fondo(s, (110, 120, 130), (220, 190, 150), 30, (120, 84, 50))
    for y in (34, 38, 42, 46): pygame.draw.line(s, (90, 62, 36), (0, y), (W, y))
    for x in range(2, 30, 6): llama(s, x, 31, 11 + (x % 3) * 2)
    for x in range(34, 62, 6): pygame.draw.line(s, (90, 160, 70), (x, 34), (x, 30)); pygame.draw.line(s, (90, 160, 70), (x, 38), (x, 35))
    humo(s, 14, 18, 4); humo(s, 26, 16, 3)
    flecha(s, (34, 10), (58, 10), (240, 240, 240))
    return s
def i_foco():
    s = surf(); fondo(s, (30, 38, 50), (60, 70, 70), 40, (30, 60, 40))
    pino(s, 8, 40, 20); pino(s, 18, 40, 24); llama(s, 13, 40, 14)
    pygame.draw.rect(s, (230, 230, 235), (34, 8, 20, 34), border_radius=3); pygame.draw.rect(s, (30, 34, 44), (36, 11, 16, 25))
    pygame.draw.rect(s, (200, 40, 40), (36, 11, 16, 6)); pygame.draw.rect(s, (255, 255, 255), (43, 12, 2, 3))
    pygame.draw.rect(s, (255, 255, 255), (38, 20, 12, 2)); pygame.draw.rect(s, (255, 255, 255), (38, 25, 8, 2))
    pygame.draw.circle(s, (230, 230, 235), (44, 39), 2)
    for r in (7, 11): pygame.draw.arc(s, (255, 220, 60), (44 - r, 6 - r + 6, 2 * r, 2 * r), 0.5, 2.6, 1)
    return s
def i_cortafuegos():
    s = surf(); fondo(s, (150, 170, 190), (230, 210, 190), 34, (60, 130, 60))
    pygame.draw.rect(s, (205, 170, 110), (24, 34, 16, 14))
    for y in range(34, 48, 3): pygame.draw.line(s, (180, 145, 90), (24, y), (39, y))
    for x in (4, 12, 19): llama(s, x, 35, 14 - x % 4)
    for x in (47, 54, 60): arbol(s, x, 36, 20, (34, 110, 52))
    flecha(s, (16, 12), (34, 12), (255, 255, 255)); pygame.draw.line(s, (255, 60, 60), (36, 8), (40, 16), 2); pygame.draw.line(s, (255, 60, 60), (40, 8), (36, 16), 2)
    humo(s, 8, 18, 3)
    return s
# ----------------- MANUAL -----------------
def i_mochila():
    s = surf(); fondo(s, (40, 56, 50), (70, 90, 70), 38, (46, 80, 52))
    pygame.draw.rect(s, (40, 110, 200), (14, 8, 16, 26), border_radius=4); pygame.draw.rect(s, (80, 160, 240), (16, 10, 4, 22))
    pygame.draw.rect(s, (30, 60, 130), (14, 28, 16, 6)); pygame.draw.rect(s, (200, 200, 200), (19, 5, 6, 3))
    pygame.draw.rect(s, (230, 190, 60), (10, 12, 3, 20)); pygame.draw.rect(s, (230, 190, 60), (31, 12, 3, 20))
    pygame.draw.line(s, (200, 200, 200), (30, 18), (38, 22), 2); pygame.draw.rect(s, (200, 200, 200), (38, 21, 6, 3))
    for i, (x, y) in enumerate(((46, 26), (50, 29), (54, 26))): gota(s, x, y)
    llama(s, 54, 42, 12)
    return s
def i_cortafuego():
    s = surf(); fondo(s, (150, 170, 190), (230, 210, 190), 30, (205, 170, 110))
    pygame.draw.rect(s, (60, 130, 60), (0, 30, 18, 18)); pygame.draw.rect(s, (60, 130, 60), (46, 30, 18, 18))
    for x in (4, 12): arbol(s, x, 34, 16)
    llama(s, 54, 40, 12); llama(s, 60, 41, 9)
    # pala
    pygame.draw.line(s, (120, 80, 40), (28, 6), (36, 30), 2); pygame.draw.polygon(s, (190, 190, 200), [(33, 28), (41, 31), (38, 38), (30, 35)])
    pygame.draw.line(s, (255, 255, 255), (22, 40), (42, 40), 1)
    return s
def i_manguera():
    s = surf(); fondo(s, (60, 50, 60), (130, 90, 70), 38, (60, 70, 50))
    pygame.draw.rect(s, (200, 40, 40), (2, 28, 14, 14)); pygame.draw.rect(s, (240, 240, 240), (4, 30, 10, 2)); pygame.draw.circle(s, (30, 30, 30), (6, 44), 3); pygame.draw.circle(s, (30, 30, 30), (13, 44), 3)
    pygame.draw.line(s, (230, 190, 60), (16, 32), (24, 24), 3)
    for t in range(0, 24, 2):
        x = 24 + t; y = 24 - int(8 * math.sin(t / 24 * math.pi) * 1.0) + t // 6
        pygame.draw.circle(s, (120, 190, 255), (x, y), 2 if t % 4 == 0 else 1)
    for x, h in ((46, 12), (53, 15), (60, 11)): llama(s, x, 40, h)
    return s
def i_torre():
    s = surf(); fondo(s, (100, 150, 200), (220, 230, 220), 38, (46, 110, 56))
    for dx in (-1, 1):
        pygame.draw.line(s, (100, 66, 36), (24 + dx * 5, 38), (24 + dx * 2, 16), 2)
    pygame.draw.line(s, (100, 66, 36), (19, 30), (29, 24), 1); pygame.draw.line(s, (100, 66, 36), (29, 30), (19, 24), 1)
    pygame.draw.rect(s, (130, 90, 50), (16, 9, 16, 8)); pygame.draw.polygon(s, (170, 50, 40), [(14, 9), (34, 9), (24, 2)])
    pygame.draw.rect(s, (190, 230, 255), (20, 11, 8, 3))
    for x, y in ((44, 34), (54, 30), (58, 38)):
        llama(s, x, y + 4, 8); pygame.draw.rect(s, (255, 60, 60), (x - 4, y - 8, 8, 12), 1)
    pygame.draw.arc(s, (255, 255, 255), (4, -6, 40, 40), -0.6, 0.35, 1)
    return s
def i_termica():
    s = surf(); fondo(s, (60, 30, 30), (150, 70, 40), 38, (50, 40, 36))
    for x, h in ((6, 16), (16, 12), (48, 14), (58, 18)): llama(s, x, 42, h)
    pygame.draw.rect(s, (200, 205, 215), (24, 20, 16, 18), border_radius=3); pygame.draw.rect(s, (150, 155, 170), (24, 30, 16, 8))
    pygame.draw.rect(s, (200, 205, 215), (20, 22, 5, 14)); pygame.draw.rect(s, (200, 205, 215), (39, 22, 5, 14))
    pygame.draw.circle(s, (220, 60, 40), (32, 14), 8); pygame.draw.rect(s, (230, 190, 50), (25, 13, 14, 2)); pygame.draw.rect(s, (30, 30, 40), (27, 15, 10, 5))
    pygame.draw.rect(s, (200, 205, 215), (25, 38, 6, 8)); pygame.draw.rect(s, (200, 205, 215), (33, 38, 6, 8))
    pygame.draw.circle(s, (255, 200, 50), (32, 29), 3, 1)
    return s
def i_rescate():
    s = surf(); fondo(s, (130, 190, 160), (200, 230, 190), 30, (60, 130, 66))
    z = pygame.Surface((26, 18), pygame.SRCALPHA); z.fill((80, 200, 120, 120)); s.blit(z, (34, 26))
    pygame.draw.rect(s, (120, 255, 160), (34, 26, 26, 18), 1)
    poner_animal(s, "jaguar", 3, 16, "herido", k=1)
    poner_animal(s, "jaguar", 38, 27, "feliz", k=1)
    flecha(s, (24, 22), (36, 22), (255, 255, 255))
    pygame.draw.polygon(s, (255, 90, 120), [(54, 18), (50, 14), (52, 11), (54, 13), (56, 11), (58, 14)])
    for x in (5, 12): arbol(s, x + 40, 28, 14, (30, 100, 50))
    return s
def i_rastreo():
    s = surf(); s.fill((12, 30, 22))
    for r in (8, 15, 22): pygame.draw.circle(s, (40, 120, 80), (32, 26), r, 1)
    pygame.draw.line(s, (40, 120, 80), (32, 2), (32, 46)); pygame.draw.line(s, (40, 120, 80), (6, 26), (58, 26))
    pygame.draw.line(s, (120, 255, 160), (32, 26), (50, 12), 2)
    for x, y in ((44, 20), (22, 34), (38, 36)):
        pygame.draw.circle(s, (255, 230, 60), (x, y), 3); pygame.draw.circle(s, (255, 255, 255), (x, y), 1)
    for x, y in ((14, 14), (50, 38)): s.set_at((x, y), (120, 255, 160))
    return s
def i_senal():
    s = surf(); fondo(s, (90, 50, 40), (190, 100, 50), 36, (50, 70, 44))
    llama(s, 8, 42, 14); llama(s, 16, 43, 10); humo(s, 12, 24, 3)
    poner_animal(s, "tapir", 24, 20, "asustado", k=1)
    pygame.draw.ellipse(s, (255, 230, 60), (30, 36, 24, 8), 2)
    pygame.draw.polygon(s, (255, 220, 40), [(42, 4), (50, 18), (34, 18)]); pygame.draw.rect(s, (30, 30, 30), (41, 8, 2, 5)); pygame.draw.rect(s, (30, 30, 30), (41, 14, 2, 2))
    return s
def i_apoyo():
    s = surf(); fondo(s, (40, 60, 56), (80, 120, 90), 38, (50, 90, 56))
    gota(s, 18, 22, (80, 170, 255)); pygame.draw.polygon(s, (80, 170, 255), [(18, 8), (8, 24), (28, 24)]); pygame.draw.circle(s, (80, 170, 255), (18, 24), 10); pygame.draw.circle(s, (210, 240, 255), (14, 22), 2)
    pygame.draw.rect(s, (255, 255, 255), (15, 5, 1, 1))
    for cx in (46,):
        pygame.draw.circle(s, (230, 60, 90), (cx - 5, 18), 6); pygame.draw.circle(s, (230, 60, 90), (cx + 5, 18), 6)
        pygame.draw.polygon(s, (230, 60, 90), [(cx - 11, 21), (cx + 11, 21), (cx, 34)]); pygame.draw.circle(s, (255, 170, 190), (cx - 6, 16), 2)
    for x, y in ((6, 6), (54, 8)):
        pygame.draw.rect(s, (255, 255, 255), (x, y + 2, 7, 2)); pygame.draw.rect(s, (255, 255, 255), (x + 2, y, 2, 7))
    pygame.draw.rect(s, (255, 255, 255), (6, 40, 20, 2)); pygame.draw.rect(s, (255, 255, 255), (40, 40, 20, 2))
    return s
def i_ia():
    s = surf(); s.fill((16, 28, 40))
    for x in range(0, 64, 8): pygame.draw.line(s, (24, 44, 60), (x, 0), (x, 48))
    for y in range(0, 48, 8): pygame.draw.line(s, (24, 44, 60), (0, y), (64, y))
    pygame.draw.line(s, (180, 180, 190), (32, 4), (32, 10), 2); pygame.draw.circle(s, (255, 70, 70), (32, 4), 3)
    pygame.draw.rect(s, (170, 180, 195), (18, 10, 28, 22), border_radius=5); pygame.draw.rect(s, (110, 120, 140), (18, 26, 28, 6))
    pygame.draw.rect(s, (30, 40, 50), (22, 15, 20, 9), border_radius=2)
    pygame.draw.rect(s, (80, 230, 255), (25, 17, 4, 5)); pygame.draw.rect(s, (80, 230, 255), (35, 17, 4, 5))
    pygame.draw.rect(s, (30, 40, 50), (25, 28, 14, 2)); pygame.draw.rect(s, (170, 180, 195), (14, 16, 4, 8)); pygame.draw.rect(s, (170, 180, 195), (46, 16, 4, 8))
    pygame.draw.rect(s, (130, 140, 160), (24, 33, 16, 12)); pygame.draw.rect(s, (255, 170, 60), (29, 36, 6, 6))
    return s
# ----------------- ATLAS -----------------
def i_propagacion():
    s = surf(); s.fill((16, 30, 22)); n = 10; c = 5
    rnd = random.Random(3)
    for gy in range(n):
        for gx in range(n):
            d = gx + (1 - gy * .0) - 4 + rnd.random() * 1.5
            col = (30, 40, 30) if d < 0 else (255, 200, 60) if d < 1 else (230, 80, 30) if d < 2.4 else (50, 140, 60) if rnd.random() > .15 else (34, 110, 52)
            pygame.draw.rect(s, col, (7 + gx * c, 4 + gy * c, c - 1, c - 1))
    flecha(s, (22, 44), (56, 44), (255, 255, 255)); pygame.draw.rect(s, (255, 255, 255), (6, 41, 1, 1))
    return s
def i_vigia():
    s = surf(); s.fill((16, 30, 22)); n = 8; c = 6
    for gy in range(n):
        for gx in range(n):
            p = max(0.0, 1 - math.hypot(gx - 2, gy - 3) / 6)
            col = mezcla((40, 130, 70), (240, 60, 40), p) if p > .25 else (40, 130, 70)
            pygame.draw.rect(s, mezcla((40, 130, 70), col, 1), (3 + gx * c, 0 + gy * c, c - 1, c - 1))
    pygame.draw.rect(s, (245, 245, 245), (52, 6, 10, 10), border_radius=2)
    for x, y in ((55, 9), (59, 13), (57, 11)): pygame.draw.rect(s, (30, 30, 30), (x, y, 2, 2))
    pygame.draw.rect(s, (245, 245, 245), (52, 22, 10, 10), border_radius=2)
    for x, y in ((54, 24), (58, 24), (54, 28), (58, 28)): pygame.draw.rect(s, (30, 30, 30), (x, y, 2, 2))
    pygame.draw.circle(s, (255, 170, 60), (7, 44), 2); pygame.draw.circle(s, (255, 170, 60), (14, 44), 2)
    return s
def i_emergencia():
    s = surf(); s.fill((16, 30, 22))
    seg = ((60, 190, 90), 12), ((255, 170, 40), 20), ((230, 50, 40), 30)
    for i, (col, hh) in enumerate(seg):
        x = 8 + i * 18
        pygame.draw.rect(s, col, (x, 42 - hh, 14, hh)); pygame.draw.rect(s, mezcla(col, (255, 255, 255), .35), (x, 42 - hh, 14, 2))
    for i in range(3): pygame.draw.rect(s, (200, 200, 200), (8 + i * 18, 42, 14, 1))
    llama(s, 51, 12, 8)
    pygame.draw.polygon(s, (255, 230, 60), [(6, 12), (18, 12), (12, 3)]); pygame.draw.rect(s, (30, 30, 30), (11, 6, 2, 3)); pygame.draw.rect(s, (30, 30, 30), (11, 10, 2, 1))
    return s
def i_motor():
    s = surf(); s.fill((16, 28, 40))
    def chip(x, y, k, col):
        pygame.draw.rect(s, (60, 70, 90), (x, y, 12, 12))
        for i in range(0, 12, 3): pygame.draw.rect(s, (200, 180, 90), (x - 2, y + i + 1, 2, 1)); pygame.draw.rect(s, (200, 180, 90), (x + 12, y + i + 1, 2, 1))
        if k == 1: pygame.draw.rect(s, col, (x + 4, y + 4, 4, 4))
        else:
            for dx in (2, 7):
                for dy in (2, 7): pygame.draw.rect(s, col, (x + dx, y + dy, 3, 3))
    chip(4, 4, 1, (255, 170, 60)); chip(24, 4, 4, (90, 220, 255))
    chip(4, 28, 1, (120, 255, 160)); chip(24, 28, 1, (120, 255, 160)); pygame.draw.line(s, (200, 200, 200), (16, 34), (24, 34))
    chip(44, 28, 4, (255, 120, 200)); pygame.draw.line(s, (200, 200, 200), (38, 34), (44, 34))
    chip(44, 4, 4, (255, 120, 200)); chip(44, 4, 4, (255, 120, 200))
    return s
# ----------------- PRIMEROS AUXILIOS -----------------
def i_leves():
    s = surf(); fondo(s, (200, 225, 235), (225, 240, 245), 38, (170, 190, 200))
    pygame.draw.rect(s, (160, 170, 180), (22, 2, 4, 10)); pygame.draw.rect(s, (160, 170, 180), (22, 2, 18, 4)); pygame.draw.rect(s, (130, 140, 150), (36, 6, 5, 4))
    for y in (13, 18, 23, 28): pygame.draw.rect(s, (90, 170, 255), (37, y, 2, 3))
    pygame.draw.rect(s, (240, 190, 150), (8, 30, 46, 10), border_radius=4); pygame.draw.rect(s, (224, 160, 120), (8, 36, 46, 4))
    pygame.draw.rect(s, (230, 90, 70), (32, 31, 8, 6), border_radius=2)
    for x in (6, 44, 50): gota(s, x, 42)
    return s
def i_graves():
    s = surf(); fondo(s, (200, 215, 225), (230, 235, 240), 40, (110, 115, 120))
    pygame.draw.rect(s, (245, 245, 245), (6, 16, 40, 20), border_radius=3); pygame.draw.rect(s, (245, 245, 245), (40, 22, 16, 14), border_radius=3)
    pygame.draw.rect(s, (160, 210, 240), (44, 24, 8, 6))
    pygame.draw.rect(s, (220, 40, 50), (21, 20, 10, 3)); pygame.draw.rect(s, (220, 40, 50), (24, 17, 4, 10)); pygame.draw.rect(s, (220, 40, 50), (6, 31, 50, 2))
    pygame.draw.rect(s, (255, 60, 60), (12, 12, 5, 4)); pygame.draw.rect(s, (60, 120, 255), (18, 12, 5, 4))
    for x in (14, 46): pygame.draw.circle(s, (30, 30, 30), (x, 38), 4); pygame.draw.circle(s, (170, 170, 170), (x, 38), 1)
    return s
def i_humo():
    s = surf(); fondo(s, (90, 90, 95), (150, 150, 150), 40, (60, 70, 60))
    humo(s, 14, 34, 5); humo(s, 52, 30, 4)
    pygame.draw.circle(s, (240, 190, 150), (32, 22), 11)
    pygame.draw.rect(s, (80, 60, 40), (21, 11, 22, 6), border_radius=3)
    pygame.draw.rect(s, (30, 30, 30), (26, 19, 3, 3)); pygame.draw.rect(s, (30, 30, 30), (36, 19, 3, 3))
    pygame.draw.rect(s, (70, 130, 220), (22, 24, 20, 9), border_radius=3); pygame.draw.line(s, (50, 100, 180), (22, 26), (16, 24)); pygame.draw.line(s, (50, 100, 180), (42, 26), (48, 24))
    for y in (26, 29): pygame.draw.line(s, (130, 180, 255), (25, y), (39, y))
    pygame.draw.rect(s, (60, 100, 160), (20, 33, 24, 12))
    return s
def i_evacuar():
    s = surf(); fondo(s, (50, 40, 46), (140, 80, 50), 40, (50, 60, 44))
    llama(s, 6, 42, 16); llama(s, 15, 43, 12)
    pygame.draw.rect(s, (40, 170, 90), (26, 8, 32, 26), border_radius=3); pygame.draw.rect(s, (255, 255, 255), (26, 8, 32, 26), 1, border_radius=3)
    pygame.draw.circle(s, (255, 255, 255), (36, 15), 3); pygame.draw.line(s, (255, 255, 255), (36, 18), (34, 25), 2)
    pygame.draw.line(s, (255, 255, 255), (36, 20), (41, 22), 2); pygame.draw.line(s, (255, 255, 255), (34, 25), (30, 30), 2); pygame.draw.line(s, (255, 255, 255), (34, 25), (38, 30), 2)
    flecha(s, (40, 38), (58, 38), (255, 255, 255), 2); pygame.draw.rect(s, (110, 80, 50), (41, 34, 2, 6))
    return s
def i_animal_herido():
    s = surf(); fondo(s, (130, 190, 190), (200, 230, 200), 34, (60, 130, 66))
    poner_animal(s, "jaguar", 6, 14, "herido", k=2)
    pygame.draw.rect(s, (250, 250, 250), (27, 38, 5, 6)); pygame.draw.rect(s, (220, 40, 50), (29, 39, 1, 4)); pygame.draw.rect(s, (220, 40, 50), (28, 40, 3, 1))
    pygame.draw.circle(s, (255, 220, 40), (54, 14), 8); pygame.draw.rect(s, (30, 30, 30), (53, 9, 2, 6)); pygame.draw.rect(s, (30, 30, 30), (53, 17, 2, 2))
    return s
def i_reportar():
    s = surf(); fondo(s, (50, 70, 90), (130, 160, 180), 40, (50, 90, 56))
    pygame.draw.rect(s, (245, 245, 245), (6, 4, 40, 24), border_radius=4); pygame.draw.polygon(s, (245, 245, 245), [(12, 28), (20, 28), (10, 36)])
    llama(s, 26, 24, 14); flecha(s, (8, 8), (18, 8), (60, 120, 220))
    pygame.draw.rect(s, (200, 200, 205), (46, 16, 14, 28), border_radius=3); pygame.draw.rect(s, (30, 34, 44), (48, 19, 10, 18))
    pygame.draw.rect(s, (80, 230, 140), (49, 21, 8, 3)); pygame.draw.rect(s, (255, 255, 255), (49, 27, 8, 1))
    pygame.draw.circle(s, (230, 230, 235), (53, 41), 1)
    return s
def i_despues():
    s = surf(); fondo(s, (130, 140, 150), (200, 190, 175), 36, (50, 44, 40))
    for x, h in ((8, 22), (20, 26), (46, 20)):
        pygame.draw.rect(s, (30, 26, 24), (x, 36 - h, 3, h)); pygame.draw.line(s, (30, 26, 24), (x + 1, 36 - h + 6), (x - 4, 36 - h + 2)); pygame.draw.line(s, (30, 26, 24), (x + 1, 36 - h + 10), (x + 6, 36 - h + 6))
    for x, y in ((4, 38), (16, 41), (30, 39), (42, 42), (56, 38)): s.set_at((x, y), (255, 120, 40)); s.set_at((x + 1, y), (200, 60, 30))
    pygame.draw.line(s, (80, 190, 80), (32, 36), (32, 28), 2); pygame.draw.circle(s, (110, 220, 100), (29, 28), 3); pygame.draw.circle(s, (110, 220, 100), (35, 26), 3)
    humo(s, 12, 14, 2, (170, 170, 170))
    return s
def i_fuentes():
    s = surf(); fondo(s, (60, 50, 40), (110, 90, 70), 38, (86, 64, 44))
    pygame.draw.polygon(s, (240, 230, 200), [(8, 12), (30, 16), (30, 40), (8, 36)]); pygame.draw.polygon(s, (250, 242, 215), [(56, 12), (34, 16), (34, 40), (56, 36)])
    pygame.draw.line(s, (90, 60, 30), (32, 16), (32, 40), 2)
    for i in range(4):
        pygame.draw.line(s, (120, 110, 90), (11, 18 + i * 4), (27, 21 + i * 4)); pygame.draw.line(s, (120, 110, 90), (37, 21 + i * 4), (53, 18 + i * 4))
    pygame.draw.circle(s, (255, 200, 60), (46, 8), 5, 1); pygame.draw.line(s, (255, 200, 60), (49, 12), (54, 18), 2)
    return s

ILUS = {
 "fauna:tapir": i_tapir, "fauna:jaguar": i_jaguar, "fauna:taitetu": i_taitetu, "fauna:loro": i_loro,
 "guia:causas": i_causas, "guia:foco": i_foco, "guia:cortafuegos": i_cortafuegos,
 "manual:mochila": i_mochila, "manual:cortafuego": i_cortafuego, "manual:manguera": i_manguera, "manual:torre": i_torre,
 "manual:termica": i_termica, "manual:rescate": i_rescate, "manual:rastreo": i_rastreo, "manual:senal": i_senal,
 "manual:apoyo": i_apoyo, "manual:ia": i_ia,
 "atlas:propagacion": i_propagacion, "atlas:vigia": i_vigia, "atlas:emergencia": i_emergencia, "atlas:motor": i_motor,
 "primeros:leves": i_leves, "primeros:graves": i_graves, "primeros:humo": i_humo, "primeros:evacuar": i_evacuar,
 "primeros:animal": i_animal_herido, "primeros:reportar": i_reportar, "primeros:despues": i_despues, "primeros:fuentes": i_fuentes,
}


# ----------------- API -----------------
_CACHE = {}

def _silueta(s):
    """Version bloqueada: imagen oscurecida con un candado encima."""
    o = pygame.Surface((W, H))
    for y in range(H):
        for x in range(W):
            o.set_at((x, y), mezcla(tuple(s.get_at((x, y)))[:3], (12, 22, 17), 0.86))
    pygame.draw.rect(o, (230, 190, 70), (27, 22, 10, 9), border_radius=2)
    pygame.draw.rect(o, (170, 130, 40), (27, 28, 10, 3))
    pygame.draw.arc(o, (230, 190, 70), (28, 13, 8, 12), 0, math.pi, 2)
    pygame.draw.line(o, (230, 190, 70), (28, 19), (28, 22)); pygame.draw.line(o, (230, 190, 70), (35, 19), (35, 22))
    pygame.draw.rect(o, (40, 30, 10), (31, 25, 2, 3))
    return o

def ilustracion(clave, bloqueada=False, escala=3):
    """Surface de la ilustracion de una ficha (clave tipo 'fauna:tapir'), cacheada. None si no hay."""
    k = (clave, bloqueada, escala)
    if k not in _CACHE:
        f = ILUS.get(clave)
        if f is None:
            return None
        s = f()
        if bloqueada:
            s = _silueta(s)
        _CACHE[k] = pygame.transform.scale(s, (W * escala, H * escala))
    return _CACHE[k]
