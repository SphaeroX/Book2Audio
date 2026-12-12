"""Tests for the shared HTML-to-items parser used by the EPUB and MOBI extractors."""

from __future__ import annotations

from book2audio.extract.html import parse_html


def kinds(markup: str) -> list[tuple[str, str]]:
    return [(item.kind, item.text) for item in parse_html(markup).items]


def test_entities_are_decoded_and_whitespace_normalised():
    doc = parse_html(
        "<p>Gr&uuml;&szlig;e &amp; K&#246;ln &#x2013;\n   mit&nbsp;Abstand&#160;und Ende</p>"
    )

    assert [i.text for i in doc.items] == ["Grüße & Köln – mit Abstand und Ende"]


def test_br_becomes_a_line_break_inside_the_paragraph():
    doc = parse_html("<p>Zeile eins<br/>Zeile zwei<br>  Zeile drei<br /></p>")

    assert [i.text for i in doc.items] == ["Zeile eins\nZeile zwei\nZeile drei"]


def test_nested_inline_elements_are_joined_without_extra_spaces():
    doc = parse_html(
        '<p>Ein <em>sehr <strong>wichtiger</strong></em> Satz mit <span class="i">A</span>nfang'
        "<sup>1</sup>.</p>"
    )

    assert [i.text for i in doc.items] == ["Ein sehr wichtiger Satz mit Anfang1."]


def test_empty_paragraphs_are_dropped():
    assert kinds("<p></p><p>&nbsp;</p><p> \n </p><p><span></span></p><p>Text.</p>") == [
        ("paragraph", "Text.")
    ]


def test_script_style_and_head_content_are_ignored_but_title_is_kept():
    doc = parse_html(
        "<html><head><title>Kapitel eins</title><style>p {color: red}</style>"
        "<script>var x = 1;</script></head><body><p>Nur das.</p>"
        "<script>alert('nein')</script></body></html>"
    )

    assert doc.title == "Kapitel eins"
    assert [i.text for i in doc.items] == ["Nur das."]


def test_headings_keep_their_level_and_join_nested_spans():
    doc = parse_html(
        '<h1 class="c"><span><span class="origpage" title="9"></span>Erste Lektion</span> '
        "<span>Die schönste der Theorien</span></h1><h3>Abschnitt</h3><p>Text.</p>"
    )

    assert [(i.kind, i.level, i.text) for i in doc.items] == [
        ("heading", 1, "Erste Lektion Die schönste der Theorien"),
        ("heading", 3, "Abschnitt"),
        ("paragraph", 1, "Text."),
    ]


def test_whitespace_only_inline_markers_inside_words_are_removed():
    # MOBI page markers: an inline element that only holds a no-break space.
    doc = parse_html(
        '<p>Die Elementarteil<font size="2"><font color="#666">&#160;</font></font>chen und '
        "<i>kursiv</i> <b>fett</b>.</p>"
        '<p><font size="2"><font color="#666"> </font></font><font size="5"><b>Vorwort</b>'
        "</font></p>"
    )

    assert [i.text for i in doc.items] == ["Die Elementarteilchen und kursiv fett.", "Vorwort"]


def test_short_bold_only_paragraphs_become_headings():
    doc = parse_html(
        '<p><font size="5"><b><font color="#8a0808">Über dieses Buch</font></b></font></p>'
        '<p><font size="5"><b>A</b></font>ls junger Mann bummelt Albert Einstein herum.</p>'
        "<p><b>Ein fetter ganzer Satz.</b></p>"
        '<p><font size="6"><b>Großer Titel</b></font></p>'
        "<p><strong>Zwischentitel</strong></p>"
    )

    assert [(i.kind, i.level, i.text) for i in doc.items] == [
        ("heading", 2, "Über dieses Buch"),
        ("paragraph", 1, "Als junger Mann bummelt Albert Einstein herum."),
        ("paragraph", 1, "Ein fetter ganzer Satz."),
        ("heading", 1, "Großer Titel"),
        ("heading", 4, "Zwischentitel"),
    ]


def test_images_split_paragraphs_and_keep_src_and_alt():
    doc = parse_html(
        '<p>Vorher.</p><p><img src="../Images/a.png" alt="Diagramm" width="300" height="200"/>'
        '</p><div>Text <img src="b.jpg"/> danach</div>'
    )

    assert [(i.kind, i.text, i.src, i.alt) for i in doc.items] == [
        ("paragraph", "Vorher.", None, None),
        ("image", "", "../Images/a.png", "Diagramm"),
        ("paragraph", "Text", None, None),
        ("image", "", "b.jpg", None),
        ("paragraph", "danach", None, None),
    ]


def test_tiny_images_are_ignored():
    doc = parse_html('<p><img src="icon.png" width="12" height="12"/>Text.</p>')

    assert kinds('<p><img src="icon.png" width="12" height="12"/>Text.</p>') == [
        ("paragraph", "Text.")
    ]
    assert all(i.kind != "image" for i in doc.items)


def test_svg_image_elements_count_as_images():
    doc = parse_html(
        '<svg xmlns:xlink="http://www.w3.org/1999/xlink"><image xlink:href="../cover.jpg"/></svg>'
    )

    assert [(i.kind, i.src) for i in doc.items] == [("image", "../cover.jpg")]


def test_figcaption_is_attached_to_the_figure_image():
    doc = parse_html(
        "<figure><img src='c.png' alt='Balken'/><figcaption>Abbildung 1: Jahresmittel"
        "</figcaption></figure><p>Weiter.</p>"
        "<figure><figcaption>Abbildung 2: Oben</figcaption><img src='d.png'/></figure>"
    )

    assert [(i.kind, i.src, i.caption, i.text) for i in doc.items] == [
        ("image", "c.png", "Abbildung 1: Jahresmittel", ""),
        ("paragraph", None, None, "Weiter."),
        ("image", "d.png", "Abbildung 2: Oben", ""),
    ]


def test_caption_class_after_an_image_is_its_caption():
    doc = parse_html(
        '<div class="abbildung"><img alt="" src="foto.jpg"/><div class="legende">'
        '<p class="first">Autorenfoto © Basso Cannarsa</p></div></div><p>Danach.</p>'
    )

    assert [(i.kind, i.caption, i.text) for i in doc.items] == [
        ("image", "Autorenfoto © Basso Cannarsa", ""),
        ("paragraph", None, "Danach."),
    ]


def test_tables_become_rows_of_cells_and_their_text_is_not_body_text():
    doc = parse_html(
        "<p>Davor.</p><table><caption>Tabelle 1: Messwerte</caption>"
        "<thead><tr><th>Jahr</th><th>Wert</th></tr></thead>"
        "<tbody><tr><td>2020</td><td><p>14,2</p> <b>°C</b></td></tr>"
        "<tr><td></td><td></td></tr></tbody></table><p>Danach.</p>"
    )

    assert [(i.kind, i.text) for i in doc.items] == [
        ("paragraph", "Davor."),
        ("table", ""),
        ("paragraph", "Danach."),
    ]
    table = doc.items[1]
    assert table.rows == [["Jahr", "Wert"], ["2020", "14,2 °C"]]
    assert table.caption == "Tabelle 1: Messwerte"


def test_list_items_blockquotes_and_loose_text_become_paragraphs():
    assert kinds(
        "<body>Loser Text.<ul><li>Eins</li><li>Zwei <a href='#x'>Link</a></li></ul>"
        "<blockquote>Zitat.</blockquote><div>Div-Text.<div>Innen.</div></div></body>"
    ) == [
        ("paragraph", "Loser Text."),
        ("paragraph", "Eins"),
        ("paragraph", "Zwei Link"),
        ("paragraph", "Zitat."),
        ("paragraph", "Div-Text."),
        ("paragraph", "Innen."),
    ]


def test_anchors_point_to_the_next_item():
    doc = parse_html(
        '<a id="start" /><p>Erster.</p><mbp:pagebreak/><a id="filepos99" />'
        '<p>Zweiter <span id="mitte"></span>Teil.</p><h1 id="kap">Kapitel</h1>'
        '<p>Letzter.</p><a name="ende"></a>'
    )

    assert [i.text for i in doc.items] == ["Erster.", "Zweiter Teil.", "Kapitel", "Letzter."]
    assert doc.anchors == {"start": 0, "filepos99": 1, "mitte": 1, "kap": 2, "ende": 4}


def test_malformed_markup_is_tolerated():
    doc = parse_html("<html><body><p>Offen<p>Noch einer</b></i><div>Ende")

    assert [i.text for i in doc.items] == ["Offen", "Noch einer", "Ende"]


def test_soft_hyphens_and_zero_width_characters_are_removed():
    doc = parse_html("<p>Ther\xadmo​dynamik﻿ ist schön.</p>")

    assert [i.text for i in doc.items] == ["Thermodynamik ist schön."]


def test_small_print_or_figure_label_right_after_an_image_is_its_caption():
    doc = parse_html(
        '<p><img src="a.jpg"/></p><p align="center"><font size="2">Autorenfoto © Basso</font></p>'
        '<p><img src="b.jpg"/></p><p>Abb. 2: Spektrum des Lichts</p>'
        '<p><img src="c.jpg"/></p><p>Ein ganz normaler Absatz danach.</p>'
    )

    assert [(i.kind, i.caption, i.text) for i in doc.items] == [
        ("image", "Autorenfoto © Basso", ""),
        ("image", "Abb. 2: Spektrum des Lichts", ""),
        ("image", None, ""),
        ("paragraph", None, "Ein ganz normaler Absatz danach."),
    ]
