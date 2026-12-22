"""Как открыть все аспекты Thaumcraft 4 на чистом Minecraft + Thaumcraft: сканирование и соединение.

Источники предметов: таблицы вики Thaumcraft 4 (версия 4.2) и гайд по сканированию с форума FTB.
"""
from . import aspects as A

MEANING = {
    "Aer": "воздух", "Aqua": "вода", "Ignis": "огонь", "Ordo": "порядок", "Perditio": "хаос", "Terra": "земля",
    "Victus": "жизнь", "Lux": "свет", "Motus": "движение", "Vacuos": "пустота", "Tempestas": "погода",
    "Potentia": "энергия", "Gelum": "холод", "Permutatio": "обмен", "Venenum": "яд", "Vitreus": "кристалл",
    "Herba": "растение", "Limus": "слизь", "Sano": "лечение", "Mortuus": "смерть", "Bestia": "животное",
    "Iter": "путешествие", "Vinculum": "ловушка", "Volatus": "полёт", "Metallum": "металл", "Tenebrae": "тьма",
    "Fames": "голод", "Praecantatio": "магия", "Exanimis": "нежить", "Spiritus": "душа", "Corpus": "плоть",
    "Arbor": "дерево", "Auram": "аура", "Vitium": "порча", "Alienis": "потустороннее", "Sensus": "чувства",
    "Cognitio": "разум", "Humanus": "человек", "Instrumentum": "инструмент", "Telum": "оружие", "Tutamen": "броня",
    "Fabrico": "ремесло", "Machina": "механизм", "Pannus": "ткань", "Perfodio": "копание", "Lucrum": "богатство",
    "Messis": "урожай", "Meto": "жатва", "Infernus": "ад", "Tempus": "время", "Ira": "гнев", "Invidia": "зависть", "Gula": "обжорство", "Luxuria": "похоть", "Desidia": "лень", "Superbia": "гордыня",
    "Electrum": "электричество", "Magneto": "магнетизм", "Nebrisum": "читерство", "Radio": "радиация", "Strontio": "глупость",
}

ADDON = ["Infernus", "Tempus", "Ira", "Invidia", "Gula", "Luxuria", "Desidia", "Superbia",
         "Electrum", "Magneto", "Nebrisum", "Radio", "Strontio"]          # не из самого Thaumcraft, а из аддонов сервера
ADDON_RECIPES = {"Infernus": ("Ignis", "Praecantatio"), "Tempus": ("Vacuos", "Ordo"), "Ira": ("Telum", "Ignis"), "Invidia": ("Sensus", "Fames"), "Gula": ("Fames", "Vacuos"),
                 "Luxuria": ("Corpus", "Fames"), "Desidia": ("Vinculum", "Spiritus"), "Superbia": ("Volatus", "Vacuos"),
                 "Electrum": ("Potentia", "Machina"), "Magneto": ("Metallum", "Iter"), "Nebrisum": ("Perfodio", "Lucrum"),
                 "Radio": ("Lux", "Potentia"), "Strontio": ("Perditio", "Cognitio")}
ADDON_FROM = {"Infernus": "Forbidden Magic", "Tempus": "Magic Bees", "Ira": "Forbidden Magic", "Invidia": "Forbidden Magic", "Gula": "Forbidden Magic",
              "Luxuria": "Forbidden Magic", "Desidia": "Forbidden Magic", "Superbia": "Forbidden Magic",
              "Electrum": "GregTech", "Magneto": "GregTech", "Nebrisum": "GregTech", "Radio": "GregTech", "Strontio": "GregTech"}

PREPARE = [
    "Сделайте жезл: палка и два железных наконечника (наконечник - 5 железных самородков буквой П, самородки получаются из слитка).",
    "Поставьте книжную полку и нажмите по ней жезлом правой кнопкой - получите книгу Таумономикон.",
    "Сделайте два стола Thaumcraft (рецепт в Таумономиконе) и поставьте рядом. Сделайте письменные принадлежности: "
    "чернильный мешок + стеклянная колба + перо. Нажмите ими по столу - получится стол исследований. Положите в него бумагу.",
    "Добудьте осколки аспектов (светящаяся руда) и сделайте таумометр: золото, стекло и осколки, точный рецепт - в Таумономиконе.",
    "Шесть первичных аспектов известны с самого начала: Aer, Aqua, Ignis, Ordo, Perditio, Terra.",
]

# (что сканировать, какие новые аспекты откроет, все известные аспекты предмета, примечание)
SCAN = [
    (None, ["Victus"], ["Victus"], "Отдельно от других аспектов Victus не встречается, поэтому сначала соедините его на столе исследований. "
                                   "Без него не отсканировать почти ничего живого."),
    ("Факел", ["Lux"], ["Lux"], ""),
    ("Уголь (лучше угольный блок)", ["Potentia"], ["Potentia", "Ignis"], ""),
    ("Блок травы", ["Herba"], ["Terra", "Herba"], ""),
    ("Бревно, любое обычное", ["Arbor"], ["Arbor"], ""),
    ("Миска", ["Vacuos"], ["Vacuos"], "Подойдёт и сундук."),
    ("Стекло", ["Vitreus"], ["Vitreus"], ""),
    ("Снежок, снег или лёд", ["Gelum"], ["Gelum"], ""),
    ("Деревянный люк", ["Motus"], ["Motus", "Arbor"], ""),
    ("Слизь", ["Limus"], ["Limus"], "Выпадает из слизней."),
    ("Обсидиан", ["Tenebrae"], ["Ignis", "Terra", "Tenebrae"], "Подойдут и грибы."),
    ("Резной песчаник", ["Praecantatio"], ["Perditio", "Praecantatio", "Terra"], "Подойдёт и замшелый булыжник."),
    ("Железный слиток (лучше железный блок)", ["Metallum"], ["Metallum"], ""),
    ("Кость", ["Mortuus"], ["Mortuus", "Victus"], "Выпадает из скелетов."),
    ("Яйцо", ["Bestia"], ["Victus", "Limus", "Bestia"], "Можно отсканировать и саму курицу."),
    ("Перо", ["Volatus"], ["Aer", "Volatus"], ""),
    ("Ломтик арбуза", ["Fames"], ["Fames"], ""),
    ("Песок душ", ["Spiritus", "Vinculum"], ["Terra", "Spiritus", "Vinculum"],
     "Находится в Нижнем мире. Если вы там ещё не были, получите оба аспекта соединением."),
    ("Бумага", ["Cognitio"], ["Cognitio"], ""),
    ("Гнилая плоть", ["Corpus", "Humanus"], ["Corpus", "Humanus"], "Выпадает из зомби."),
    ("Кремень", ["Instrumentum"], ["Terra", "Instrumentum"], "Выпадает из гравия."),
    ("Любой краситель", ["Sensus"], ["Sensus"], "Например, из цветка. Подойдёт и сам цветок."),
    ("Верстак", ["Fabrico"], ["Fabrico"], "Если не сработало, отсканируйте шерсть."),
    ("Тыква", ["Messis"], ["Messis"], "Подойдёт и пшеница."),
    ("Нить", ["Pannus"], ["Pannus"], "Подойдёт и шерсть."),
    ("Стрела", ["Telum"], ["Telum"], ""),
    ("Кожа или любая броня", ["Tutamen"], ["Bestia", "Pannus", "Tutamen"], ""),
    ("Деревянная кирка", ["Perfodio"], ["Arbor", "Perfodio"], "Подойдёт любая кирка."),
    ("Деревянная мотыга", ["Meto"], ["Arbor", "Meto"], "Подойдёт любая мотыга."),
    ("Рычаг или кнопка", ["Machina"], ["Machina"], "Подойдёт и калитка."),
    ("Лодка", ["Iter"], ["Arbor", "Aqua", "Iter"], "Подойдёт и калитка."),
    ("Золотой слиток (лучше золотой блок)", ["Lucrum"], ["Metallum", "Lucrum"], "Подойдёт и изумруд."),
    ("Зомби", ["Exanimis"], ["Exanimis", "Humanus", "Terra"], "Наведите таумометр на живого моба и держитесь на расстоянии."),
    ("Ведро молока", ["Sano"], ["Metallum", "Vacuos", "Sano", "Victus", "Fames"], "Подойдёт и зелье лечения."),
    ("Паучий глаз", ["Venenum"], ["Bestia", "Sensus", "Venenum"], ""),
    ("Воронка или раздатчик", ["Permutatio"], ["Permutatio", "Metallum", "Machina", "Vacuos"], ""),
    ("Жемчуг Края", ["Alienis"], ["Alienis", "Iter", "Praecantatio"], "Выпадает из эндерменов."),
    ("Эфирная эссенция с нужным аспектом", ["Auram", "Tempestas"], ["Auram", "Tempestas"],
     "Из Thaumcraft: выпадает из летающих огоньков (виспов), аспект у неё случайный. В обычных предметах Minecraft "
     "этих двух аспектов нет, проще их соединить."),
    ("Заражённая слизь", ["Vitium"], ["Vitium", "Limus"],
     "Из Thaumcraft, с заражённых земель. Там опасно, проще соединить."),
]


def recipe(a):
    return ADDON_RECIPES.get(a) or A.components(a)


def combine_order():
    """Составные аспекты в таком порядке, что обе части каждого уже получены раньше."""
    todo = [a for _, new, _, _ in SCAN for a in new] + ADDON
    known, out = set(A.PRIMALS), []
    while todo:
        ready = [a for a in todo if all(c in known for c in recipe(a))]
        if not ready:
            raise ValueError("нет пути к аспектам: " + ", ".join(todo))
        for a in ready:
            out.append(a)
        known.update(ready)
        todo = [a for a in todo if a not in known]
    return out


def check():
    """Проверка: порядок сканирования выполним и охвачены все аспекты. Возвращает список ошибок."""
    errs, known = [], set(A.PRIMALS)
    for item, new, has, _ in SCAN:
        for a in has:
            if a not in known and not all(c in known for c in recipe(a)):
                errs.append(f"{item}: {a} требует {recipe(a)}")
            if a not in known and a not in new:
                errs.append(f"{item}: {a} новый, но не указан")
        known.update(new)
    want = set(A.ALL) - set(ADDON)
    if known != want:
        errs.append(f"не совпадает набор: нет {want - known}, лишние {known - want}")
    if set(MEANING) != set(A.ALL):
        errs.append("переводы: " + str(set(MEANING) ^ set(A.ALL)))
    if set(combine_order()) != set(A.ALL) - set(A.PRIMALS):
        errs.append("соединение охватывает не все аспекты")
    return errs
