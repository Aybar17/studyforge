"""Propiedades de tokenize/restore y de la conversión a MathJax (hypothesis)."""

from hypothesis import given, settings
from hypothesis import strategies as st

from studyforge.anki_exporter import md_to_anki_html
from studyforge.parser import extract_math, latex_to_mathjax, parse_text, restore, tokenize

# Alfabeto con los caracteres que activan las reglas del tokenizador.
ALFABETO = st.sampled_from([*"ab x\n$\\`*_#>[]()~:-.0123", "$$", "```", "~~~", r"\$", "**"])
TEXTO = st.lists(ALFABETO, max_size=60).map("".join)


@given(TEXTO)
@settings(max_examples=500)
def test_restore_deshace_tokenize(text):
    masked, segments = tokenize(text)
    assert restore(masked, segments) == text


@given(TEXTO)
@settings(max_examples=300)
def test_marcadores_no_quedan_en_el_texto(text):
    masked, segments = tokenize(text)
    assert "\x00" not in restore(masked, segments)


@given(TEXTO)
@settings(max_examples=300)
def test_mathjax_sin_formulas_es_identidad(text):
    if not extract_math(text):
        assert latex_to_mathjax(text) == text


@given(TEXTO)
@settings(max_examples=300)
def test_parser_y_exportador_no_fallan(text):
    note = parse_text(text)
    for block in note.blocks:
        assert block.kind
        md_to_anki_html(block.content)


@given(st.from_regex(r"[a-z]{1,8}", fullmatch=True), st.from_regex(r"[a-z+=^]{1,8}", fullmatch=True))
def test_formula_en_linea_se_extrae(antes, cuerpo):
    spans = extract_math(f"{antes} ${cuerpo}$ fin")
    assert [(s.content, s.display) for s in spans] == [(cuerpo, False)]
