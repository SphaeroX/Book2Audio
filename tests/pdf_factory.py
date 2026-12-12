"""Builds small PDF fixtures with PyMuPDF (no binary files in the repository)."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pymupdf

PAGE_WIDTH, PAGE_HEIGHT = 595, 842
LEFT = 72
BODY_SIZE = 11
PITCH = 14

HEADER_TEXT = "Testbuch der Physik"

# Expected table content of the sample document.
TABLE_ROWS = [["Jahr", "Wert", "Einheit"], ["2020", "14,2", "°C"], ["2021", "14,8", "°C"]]


def bar_chart_png(width: int = 240, height: int = 160) -> bytes:
    """A small bar chart drawn pixel by pixel."""
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, width, height), False)
    pix.clear_with(255)
    base = height - 20
    pix.set_rect(pymupdf.IRect(20, base, width - 10, base + 2), (0, 0, 0))  # x axis
    pix.set_rect(pymupdf.IRect(20, 10, 22, base + 2), (0, 0, 0))  # y axis
    for i, (value, color) in enumerate(
        [(60, (200, 40, 40)), (110, (40, 120, 200)), (85, (40, 160, 80))]
    ):
        x = 40 + i * 60
        pix.set_rect(pymupdf.IRect(x, base - value, x + 36, base), color)
    return pix.tobytes("png")


def tiny_icon_png() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 12, 12), False)
    pix.clear_with(120)
    return pix.tobytes("png")


def _header_footer(page: pymupdf.Page, number: int) -> None:
    page.insert_text((LEFT, 36), HEADER_TEXT, fontsize=9, fontname="helv")
    page.insert_text((PAGE_WIDTH / 2 - 15, PAGE_HEIGHT - 30), f"Seite {number}", fontsize=9)


def _lines(page: pymupdf.Page, y: float, lines: list[str], *, indent_first: bool = True) -> float:
    for i, line in enumerate(lines):
        x = LEFT + (18 if indent_first and i == 0 else 0)
        page.insert_text((x, y), line, fontsize=BODY_SIZE, fontname="helv")
        y += PITCH
    return y


def build_sample_pdf(path: Path) -> Path:
    """Three pages: headings, hyphenated paragraphs, an embedded chart, a ruled table,
    a vector drawing, running header/footer and a paragraph that continues across pages."""
    doc = pymupdf.open()
    chart = bar_chart_png()
    icon = tiny_icon_png()

    # Page 1
    page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    _header_footer(page, 1)
    page.insert_image(pymupdf.Rect(PAGE_WIDTH - 90, 24, PAGE_WIDTH - 78, 36), stream=icon)
    page.insert_text((LEFT, 100), "Kapitel 1: Wärme und Licht", fontsize=20, fontname="hebo")
    y = _lines(
        page,
        140,
        [
            "Die Ther-",
            "modynamik beschreibt, wie Wärme und Arbeit zusammenhängen. Der Physiker",
            "Murray Gell-",
            "Mann ist hier nur ein Beispiel für einen Namen mit Bindestrich.",
        ],
    )
    y = _lines(
        page,
        y + 4,
        [
            "Ein zweiter Absatz beginnt eingerückt. Er erklärt den Ein- und",
            "Ausgang von Energie in einem geschlossenen System ohne Verluste.",
        ],
    )
    chart_rect = pymupdf.Rect(LEFT, y + 10, LEFT + 240, y + 170)
    page.insert_image(chart_rect, stream=chart)
    page.insert_text(
        (LEFT, chart_rect.y1 + 14), "Abbildung 1: Jahresmittel der Temperatur", fontsize=9
    )

    # Page 2
    page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    _header_footer(page, 2)
    page.insert_text((LEFT, 100), "1.1 Messwerte", fontsize=14, fontname="hebo")
    y = _lines(
        page,
        130,
        [
            "Die folgende Tabelle fasst die gemessenen Werte zusammen. Sie stammen aus",
            "zwei Jahren.",
        ],
    )
    page.insert_text((LEFT, y + 16), "Tabelle 1: Messwerte", fontsize=9)
    top = y + 26
    col_w, row_h = 90, 20
    for r, row in enumerate(TABLE_ROWS):
        for c, cell in enumerate(row):
            rect = pymupdf.Rect(
                LEFT + c * col_w, top + r * row_h, LEFT + (c + 1) * col_w, top + (r + 1) * row_h
            )
            page.draw_rect(rect, color=(0, 0, 0), width=0.8)
            page.insert_text((rect.x0 + 4, rect.y1 - 6), cell, fontsize=10)
    y = top + len(TABLE_ROWS) * row_h + 30
    y = _lines(
        page,
        y,
        [
            "Nach der Tabelle folgt ein langer Absatz, der am Ende der Seite noch nicht",
            "abgeschlossen ist und deshalb auf der nächsten Seite",
        ],
    )

    # Page 3
    page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    _header_footer(page, 3)
    y = _lines(page, 80, ["weitergeht, bis der Satz hier endet."], indent_first=False)
    # A small vector bar chart with labels.
    base_y = y + 120
    page.draw_line((LEFT, base_y), (LEFT + 200, base_y), color=(0, 0, 0), width=1)
    page.draw_line((LEFT, base_y), (LEFT, base_y - 100), color=(0, 0, 0), width=1)
    for i, h in enumerate([40, 80, 60]):
        x = LEFT + 20 + i * 55
        page.draw_rect(
            pymupdf.Rect(x, base_y - h, x + 35, base_y), color=None, fill=(0.2, 0.4, 0.8)
        )
        page.insert_text((x + 10, base_y + 12), f"Q{i + 1}", fontsize=8)
    page.insert_image(pymupdf.Rect(LEFT + 300, y + 20, LEFT + 420, y + 100), stream=chart)
    _lines(page, base_y + 50, ["Zum Schluss ein letzter Absatz mit Größe, Maß und Übermut."])

    doc.set_metadata({"title": "Testbuch der Wärmelehre", "author": "Erika Mustermann"})
    doc.set_language("de-DE")
    doc.save(path)
    doc.close()
    return path


def build_text_pdf(path: Path, paragraphs: list[str], *, title: str = "Langer Text") -> Path:
    """Wrap plain paragraphs onto as many pages as needed (body text only)."""
    doc = pymupdf.open()
    page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    y = 72.0
    for paragraph in paragraphs:
        for i, line in enumerate(textwrap.wrap(paragraph, width=80)):
            if y > PAGE_HEIGHT - 72:
                page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
                y = 72.0
            page.insert_text((LEFT + (18 if i == 0 else 0), y), line, fontsize=BODY_SIZE)
            y += PITCH
    doc.set_metadata({"title": title})
    doc.save(path)
    doc.close()
    return path


# --- non-fiction demo document with a chart, a table and a decorative vignette (Task_06) ---

DEMO_TITLE = "Kleine Wärmelehre"
DEMO_AUTHOR = "Erika Mustermann"

# Known values of the line chart: minutes -> tea temperature in °C (room at 20 °C; follows
# Newton's law of cooling, the difference to the room halves about every twelve minutes).
DEMO_CHART_POINTS = [(0, 90), (10, 60), (20, 43), (30, 33), (40, 27), (50, 24), (60, 22)]
DEMO_ROOM_TEMPERATURE = 20
DEMO_CHART_CAPTION = "Abbildung 1: Abkühlung einer Tasse Tee bei 20 °C Raumtemperatur"

# Known table: thermal conductivity in W/(m·K); extreme values copper (max) and air (min).
DEMO_TABLE_ROWS = [
    ["Stoff", "Wärmeleitfähigkeit in W/(m·K)"],
    ["Kupfer", "400"],
    ["Aluminium", "235"],
    ["Glas", "1,0"],
    ["Holz", "0,15"],
    ["Luft", "0,025"],
]
DEMO_TABLE_CAPTION = "Tabelle 1: Wärmeleitfähigkeit einiger Stoffe"

DEMO_HEADINGS = ["Kapitel 3: Wie Wärme wandert", "Gute und schlechte Wärmeleiter"]
DEMO_PARAGRAPHS = [
    "Wärme ist nie still. Sie wandert stets vom wärmeren zum kälteren Körper und hört erst "
    "damit auf, wenn beide gleich warm sind. Wie schnell das geht, hängt vor allem vom "
    "Temperaturunterschied ab: Je größer er ist, desto rascher fließt die Wärme.",
    "Gut beobachten lässt sich das an einer Tasse Tee, die in einem Zimmer mit 20 °C steht. "
    "Abbildung 1 zeigt, wie sich die Temperatur des Tees in der ersten Stunde verändert.",
    "Isaac Newton hat diesen Verlauf schon um 1700 beschrieben, man nennt ihn deshalb das "
    "newtonsche Abkühlungsgesetz. Für die Küche bedeutet es: Wer seinen Tee trinkwarm mag, "
    "muss anfangs nur kurz warten, später dagegen sehr lange.",
    "Neben dem Temperaturunterschied zählt das Material, durch das die Wärme fließen muss. "
    "Physiker messen das mit der Wärmeleitfähigkeit. Tabelle 1 vergleicht einige Stoffe aus "
    "dem Alltag.",
    "Deshalb fühlt sich ein Metallgeländer im Winter viel kälter an als ein Holzgeländer, "
    "obwohl beide dieselbe Temperatur haben. Und deshalb halten Doppelfenster und "
    "Daunenjacken so gut warm: Sie schließen ruhende Luft ein.",
]


def _render_png(width: float, height: float, draw, *, zoom: float = 2.0) -> bytes:
    """Draw vector content on a scratch page and return it as a PNG (text stays crisp)."""
    scratch = pymupdf.open()
    page = scratch.new_page(width=width, height=height)
    draw(page)
    png = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png")
    scratch.close()
    return png


def demo_chart_png() -> bytes:
    """Line chart of DEMO_CHART_POINTS with labelled axes, value labels and room line."""
    width, height = 400.0, 260.0
    x0, y0, x1, y1 = 60.0, 20.0, 380.0, 210.0  # plot area (y grows downwards)

    def sx(minutes: float) -> float:
        return x0 + (x1 - x0) * minutes / 60

    def sy(celsius: float) -> float:
        return y1 - (y1 - y0) * celsius / 100

    def draw(page: pymupdf.Page) -> None:
        black, grey, blue = (0, 0, 0), (0.6, 0.6, 0.6), (0.1, 0.3, 0.75)
        page.draw_line((x0, y1), (x1, y1), color=black, width=1)
        page.draw_line((x0, y1), (x0, y0), color=black, width=1)
        for celsius in range(0, 101, 20):
            page.draw_line((x0 - 4, sy(celsius)), (x0, sy(celsius)), color=black, width=1)
            page.insert_text((x0 - 24, sy(celsius) + 3), str(celsius), fontsize=9)
        for minutes in range(0, 61, 10):
            page.draw_line((sx(minutes), y1), (sx(minutes), y1 + 4), color=black, width=1)
            page.insert_text((sx(minutes) - 5, y1 + 15), str(minutes), fontsize=9)
        page.insert_text((x0 + 110, y1 + 32), "Zeit in Minuten", fontsize=10)
        page.insert_text((14, y0 + 150), "Temperatur in °C", fontsize=10, rotate=90)
        room = sy(DEMO_ROOM_TEMPERATURE)
        page.draw_line((x0, room), (x1, room), color=grey, width=1, dashes="[4 3] 0")
        page.insert_text((x0 + 8, room - 5), "Raumtemperatur 20 °C", fontsize=9)
        points = [pymupdf.Point(sx(m), sy(c)) for m, c in DEMO_CHART_POINTS]
        page.draw_polyline(points, color=blue, width=2)
        for (_, celsius), point in zip(DEMO_CHART_POINTS, points, strict=True):
            page.draw_circle(point, 3, color=blue, fill=blue)
            page.insert_text((point.x + 4, point.y - 6), str(celsius), fontsize=9)

    return _render_png(width, height, draw)


def demo_vignette_png() -> bytes:
    """A purely decorative ornament (tapering lines, dots and a small flower)."""
    width, height = 180.0, 40.0

    def draw(page: pymupdf.Page) -> None:
        ink = (0.45, 0.35, 0.25)
        cx, cy = width / 2, height / 2
        for side in (-1, 1):
            page.draw_line((cx + side * 16, cy), (cx + side * 80, cy), color=ink, width=1.2)
            for step, radius in ((24, 2.5), (40, 2.0), (56, 1.5), (72, 1.0)):
                page.draw_circle((cx + side * step, cy - 6), radius, color=ink, fill=ink)
                page.draw_circle((cx + side * step, cy + 6), radius, color=ink, fill=ink)
        for dx, dy in ((0, -8), (0, 8), (-8, 0), (8, 0)):
            page.draw_circle((cx + dx, cy + dy), 5, color=ink, fill=None, width=1)
        page.draw_circle((cx, cy), 3, color=ink, fill=ink)

    return _render_png(width, height, draw)


def build_nonfiction_demo_pdf(path: Path) -> Path:
    """Small non-fiction excerpt (well under 2,500 characters): explanatory text, a line
    chart with known values, a small ruled table and a decorative vignette."""
    doc = pymupdf.open()
    page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    wrap = 82

    def paragraph(y: float, text: str) -> float:
        return _lines(page, y, textwrap.wrap(text, width=wrap)) + 8

    page.insert_text((LEFT, 90), DEMO_HEADINGS[0], fontsize=20, fontname="hebo")
    y = paragraph(125, DEMO_PARAGRAPHS[0])
    y = paragraph(y, DEMO_PARAGRAPHS[1])
    chart_rect = pymupdf.Rect(LEFT + 20, y + 4, LEFT + 20 + 320, y + 4 + 208)
    page.insert_image(chart_rect, stream=demo_chart_png())
    page.insert_text((LEFT + 20, chart_rect.y1 + 14), DEMO_CHART_CAPTION, fontsize=9)
    paragraph(chart_rect.y1 + 40, DEMO_PARAGRAPHS[2])

    page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    page.insert_text((LEFT, 90), DEMO_HEADINGS[1], fontsize=14, fontname="hebo")
    y = paragraph(118, DEMO_PARAGRAPHS[3])
    page.insert_text((LEFT, y + 8), DEMO_TABLE_CAPTION, fontsize=9)
    top = y + 18
    widths, row_h = (110, 190), 18
    for r, row in enumerate(DEMO_TABLE_ROWS):
        x = LEFT
        for c, cell in enumerate(row):
            rect = pymupdf.Rect(x, top + r * row_h, x + widths[c], top + (r + 1) * row_h)
            page.draw_rect(rect, color=(0, 0, 0), width=0.8)
            page.insert_text((rect.x0 + 4, rect.y1 - 5), cell, fontsize=10)
            x += widths[c]
    y = paragraph(top + len(DEMO_TABLE_ROWS) * row_h + 26, DEMO_PARAGRAPHS[4])

    # At least 36 pt high, otherwise the PDF reader drops it as a tiny icon.
    vignette = pymupdf.Rect(PAGE_WIDTH / 2 - 90, y + 6, PAGE_WIDTH / 2 + 90, y + 46)
    page.insert_image(vignette, stream=demo_vignette_png())

    doc.set_metadata({"title": DEMO_TITLE, "author": DEMO_AUTHOR})
    doc.set_language("de-DE")
    doc.save(path)
    doc.close()
    return path


def build_image_only_pdf(path: Path) -> Path:
    doc = pymupdf.open()
    page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    page.insert_image(pymupdf.Rect(72, 72, 312, 232), stream=bar_chart_png())
    doc.save(path)
    doc.close()
    return path
