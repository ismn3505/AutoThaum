"""Данные об аспектах Thaumcraft 4 (+ аспекты сервера) и правила соединения."""
import json, os, sys

PRIMALS = ["Aer", "Aqua", "Ignis", "Ordo", "Perditio", "Terra"]

# аспект -> (компонент1, компонент2). None = состав неизвестен.
RECIPES = {
    "Victus": ("Aqua", "Terra"), "Lux": ("Aer", "Ignis"), "Motus": ("Aer", "Ordo"),
    "Vacuos": ("Aer", "Perditio"), "Tempestas": ("Aer", "Aqua"), "Potentia": ("Ordo", "Ignis"),
    "Gelum": ("Ignis", "Perditio"), "Permutatio": ("Perditio", "Ordo"), "Venenum": ("Aqua", "Perditio"),
    "Vitreus": ("Terra", "Ordo"), "Herba": ("Victus", "Terra"), "Limus": ("Victus", "Aqua"),
    "Sano": ("Victus", "Ordo"), "Mortuus": ("Victus", "Perditio"), "Bestia": ("Motus", "Victus"),
    "Iter": ("Motus", "Terra"), "Vinculum": ("Motus", "Perditio"), "Volatus": ("Aer", "Motus"),
    "Metallum": ("Terra", "Vitreus"), "Tenebrae": ("Vacuos", "Lux"), "Fames": ("Victus", "Vacuos"),
    "Praecantatio": ("Vacuos", "Potentia"), "Exanimis": ("Motus", "Mortuus"), "Spiritus": ("Victus", "Mortuus"),
    "Corpus": ("Mortuus", "Bestia"), "Arbor": ("Aer", "Herba"), "Auram": ("Praecantatio", "Aer"),
    "Vitium": ("Praecantatio", "Perditio"), "Alienis": ("Vacuos", "Tenebrae"), "Sensus": ("Aer", "Spiritus"),
    "Cognitio": ("Ignis", "Spiritus"), "Humanus": ("Bestia", "Cognitio"), "Instrumentum": ("Humanus", "Ordo"),
    "Telum": ("Instrumentum", "Ignis"), "Tutamen": ("Instrumentum", "Terra"), "Fabrico": ("Humanus", "Instrumentum"),
    "Machina": ("Motus", "Instrumentum"), "Pannus": ("Instrumentum", "Bestia"), "Perfodio": ("Humanus", "Terra"),
    "Lucrum": ("Humanus", "Fames"), "Messis": ("Herba", "Humanus"), "Meto": ("Messis", "Instrumentum"),
    # аспекты сервера (составы со слов игрока)
    "Infernus": ("Ignis", "Praecantatio"),
    "Tempus": ("Vacuos", "Ordo"),
    "Ira": ("Telum", "Ignis"),        # Forbidden Magic; состав с вики и из TC Research Helper
    "Invidia": ("Sensus", "Fames"),   # оттуда же
    "Gula": ("Fames", "Vacuos"),      # Forbidden Magic, оттуда же
    # остальные аспекты аддонов (составы из TC Research Helper); пока игрок их не видел, в схемы не ставятся
    "Luxuria": ("Corpus", "Fames"), "Desidia": ("Vinculum", "Spiritus"), "Superbia": ("Volatus", "Vacuos"),   # Forbidden Magic
    "Electrum": ("Potentia", "Machina"), "Magneto": ("Metallum", "Iter"), "Nebrisum": ("Perfodio", "Lucrum"),  # GregTech
    "Radio": ("Lux", "Potentia"), "Strontio": ("Perditio", "Cognitio"),
}

# новые аспекты аддонов: по умолчанию считаются неоткрытыми (их может не быть в сборке)
ADDON_GROUPS = {"GregTech": ["Electrum", "Magneto", "Nebrisum", "Radio", "Strontio"],
                "Forbidden Magic": ["Luxuria", "Desidia", "Superbia"]}
NEW_ADDON = {a for g in ADDON_GROUPS.values() for a in g}
# выключены по умолчанию: GregTech (в сборке GribLand его нет; Forbidden Magic и Magic Bees есть)
DEFAULT_LOCKED = set(ADDON_GROUPS["GregTech"])

# аспекты, которые игрок ещё не открыл: в схемы не ставятся
LOCKED = set()

ALL = sorted(list(RECIPES) + PRIMALS)   # порядок как в списке на столе (по алфавиту)

# цвета для отрисовки (запасной вариант, если нет иконки)
COLORS = {
    "Aer": (255, 255, 126), "Aqua": (62, 217, 255), "Ignis": (255, 90, 1), "Ordo": (213, 212, 236),
    "Perditio": (64, 64, 64), "Terra": (86, 192, 0),
}


def _app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_custom():
    """aspects_custom.json рядом с программой: {"Invidia": ["Sensus", "Fames"]}"""
    p = os.path.join(_app_dir(), "aspects_custom.json")
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                for k, v in json.load(f).items():
                    if k in ALL or True:
                        RECIPES[k] = tuple(v) if v else None
                        LOCKED.discard(k)
        except Exception:
            pass


load_custom()
ALL[:] = sorted(set(list(RECIPES) + PRIMALS))


# Соединяются ли два одинаковых аспекта рядом (проверить в игре)
SAME_LINKS = False


def components(a):
    return RECIPES.get(a) if a not in PRIMALS else None


def related(a, b):
    """Соседние клетки соединены, если один аспект входит в состав другого."""
    if a == b:
        return SAME_LINKS
    ca, cb = components(a), components(b)
    return (ca is not None and b in ca) or (cb is not None and a in cb)
