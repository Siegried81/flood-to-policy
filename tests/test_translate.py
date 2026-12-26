"""Tests for the brief translation tab.

The model is mocked throughout: what is pinned here is not that a model
translates well, which no test can assert, but that a translation which changed a
figure or a citation never reaches the page. That is the whole value of the
module - the prose is the model's problem, the numbers are this repo's.
"""

from __future__ import annotations

import pytest

from src import translate

SECTION = (
    "At the 100-year return period, 29,727,887 residents are in the flood "
    "extent [S1]. The 50-year river discharge rises by a median 16.9% under "
    "RCP 8.5 [S2], and 810 of 1,345 regions drain into a basin shared with "
    "another country [S3]."
)


def _model(answer):
    """Stand in for the provider call, which is the only network in this path."""
    return lambda prompt, system=None, **_: answer


# --- the digits survive the three separator conventions -------------------------

def test_the_same_number_in_three_languages_is_the_same_number():
    """English writes 1,345, French 1 345, Dutch 1.345 - and the same three
    characters mean thousands in one and a decimal point in another. Comparing
    the strings would reject every correct translation."""
    assert translate.digits("1,345") == ["1345"]
    assert translate.digits("1 345") == ["1345"]
    assert translate.digits("1.345") == ["1345"]
    assert translate.digits("16.9") == translate.digits("16,9") == ["169"]


def test_a_citation_marker_is_not_read_as_a_number():
    """`[S1]` holds a digit, and counting it as a figure would make every
    citation look like a lost number the moment one moved."""
    assert translate.digits("a claim [S1] and 42 people") == ["42"]
    assert translate.citations("a claim [S1] and [S12] again") == ["[S1]", "[S12]"]


def test_a_faithful_translation_passes_and_says_what_it_checked(monkeypatch):
    french = (
        "Pour une periode de retour de 100 ans, 29 727 887 habitants se trouvent "
    "dans l'emprise de l'inondation [S1]. Le debit fluvial de retour 50 ans "
    "augmente d'une mediane de 16,9 % selon le RCP 8.5 [S2], et 810 des "
    "1 345 regions se deversent dans un bassin partage avec un autre pays [S3]."
    )
    monkeypatch.setattr(translate, "complete", _model(french))
    out = translate.translate(SECTION, "fr")
    assert out.language == "fr"
    assert out.numbers == 7
    assert out.citations == 3
    assert "29 727 887" in out.text


# --- and the four ways it is allowed to fail ------------------------------------

def test_a_rounded_figure_is_refused(monkeypatch):
    """The failure that looks most like success. "a median of 17%" reads as a
    clean translation and is a different finding from 16.9%."""
    monkeypatch.setattr(
        translate, "complete",
        _model("Pour une periode de retour de 100 ans, 29 727 887 habitants [S1]. "
               "Le debit de retour 50 ans augmente d'une mediane de 17 % selon le "
               "RCP 8.5 [S2], et 810 des 1 345 regions [S3]."),
    )
    with pytest.raises(translate.TranslationFailed, match="figures changed"):
        translate.translate(SECTION, "fr")


def test_a_figure_written_out_in_words_is_refused(monkeypatch):
    """"29,7 millions" is how a translator would naturally write it, and it
    destroys the digits a reader would check against the table."""
    monkeypatch.setattr(
        translate, "complete",
        _model("Pour une periode de retour de 100 ans, 29,7 millions d'habitants "
               "[S1]. Le debit de retour 50 ans augmente d'une mediane de 16,9 % "
               "selon le RCP 8.5 [S2], et 810 des 1 345 regions [S3]."),
    )
    with pytest.raises(translate.TranslationFailed, match="figures changed"):
        translate.translate(SECTION, "fr")


def test_a_dropped_citation_is_refused(monkeypatch):
    """A brief whose claim lost its marker is an uncited claim, which is the one
    thing the drafting step refuses to produce in the first place."""
    monkeypatch.setattr(
        translate, "complete",
        _model("Pour une periode de retour de 100 ans, 29 727 887 habitants [S1]. "
               "Le debit de retour 50 ans augmente d'une mediane de 16,9 % selon le "
               "RCP 8.5 [S2], et 810 des 1 345 regions."),
    )
    with pytest.raises(translate.TranslationFailed, match="citations changed"):
        translate.translate(SECTION, "fr")


def test_reordered_citations_are_refused(monkeypatch):
    """Swapping two sentences swaps their markers, and every claim then points at
    the other's source. The count is unchanged, so only order catches it."""
    monkeypatch.setattr(
        translate, "complete",
        _model("Pour une periode de retour de 100 ans, 29 727 887 habitants [S2]. "
               "Le debit de retour 50 ans augmente d'une mediane de 16,9 % selon le "
               "RCP 8.5 [S1], et 810 des 1 345 regions [S3]."),
    )
    with pytest.raises(translate.TranslationFailed, match="citations changed"):
        translate.translate(SECTION, "fr")


def test_an_empty_answer_is_refused_rather_than_shown(monkeypatch):
    monkeypatch.setattr(translate, "complete", _model("   "))
    with pytest.raises(translate.TranslationFailed, match="returned nothing"):
        translate.translate(SECTION, "nl")


# --- the target language is a key, never free text ------------------------------

def test_english_is_not_a_target():
    """Offering it invites a round trip, and a translation of a translation is
    how a figure quietly changes."""
    with pytest.raises(ValueError, match="not a target language"):
        translate.translate(SECTION, "en")


def test_an_unknown_language_is_refused_before_the_model_is_called(monkeypatch):
    def explode(*_a, **_k):
        raise AssertionError("the model must not be called with a bad language")
    monkeypatch.setattr(translate, "complete", explode)
    with pytest.raises(ValueError, match="not a target language"):
        translate.translate(SECTION, "elvish")


def test_nothing_to_translate_is_refused():
    with pytest.raises(ValueError, match="nothing to translate"):
        translate.translate("   ", "fr")


def test_the_three_belgian_languages_are_offered():
    """A Belgian authority works in three; the brief has to reach all of them."""
    assert sorted(translate.LANGUAGES) == ["de", "fr", "nl"]


# --- what the digits alone let through ------------------------------------------
#
# Each lie below kept every digit and every citation, so `check` passed it and
# the page showed it. The figures are now compared as digit GROUPS, the scale
# words and the negations per language.

@pytest.mark.parametrize("src, out, why", [
    ("Water deeper than 1.5 m [S1].", "Eau de plus de 15 m [S1].", "decimal point moved"),
    ("Exposure rose 16.9% [S1].", "L'exposition a augmenté de 169 % [S1].", "decimal point moved"),
    ("About 1.2 million people [S1].", "Environ 1,2 milliard de personnes [S1].", "scale word"),
    ("Hainaut should not be prioritised [S1].", "Le Hainaut doit être priorisé [S1].", "negations"),
    ("It does not cover Namur; zero exposure [S1].", "Il couvre Namur ; exposition nulle [S1].", "negations"),
    ("About 1234.567 km [S1].", "Environ 1234567 km [S1].", "decimal point moved"),
    ("About 1234.567 km [S1].", "Environ 1 234 567 km [S1].", "decimal point moved"),
])
def test_a_meaning_change_that_keeps_the_digits_is_refused(monkeypatch, src, out, why):
    monkeypatch.setattr(translate, "complete", _model(out))
    with pytest.raises(translate.TranslationFailed, match=why):
        translate.translate(src, "fr")


@pytest.mark.parametrize("src, out, language", [
    ("Water deeper than 1.5 m [S1].", "Eau de plus de 1,5 m [S1].", "fr"),
    ("Exposure rose 16.9% [S1].", "Die Exposition stieg um 16,9 % [S1].", "de"),
    ("About 26000 people [S1].", "Ongeveer 26.000 mensen [S1].", "nl"),
    ("About 1,200 people [S1].", "Environ 1200 personnes [S1].", "fr"),
    ("About 1.2 million people [S1].", "Environ 1,2 million de personnes [S1].", "fr"),
    ("About 1.2 billion euros [S1].", "Environ 1,2 milliard d'euros [S1].", "fr"),
    ("About 1.2 billion euros [S1].", "Etwa 1,2 Milliarden Euro [S1].", "de"),
    ("Hainaut should not be prioritised [S1].", "Le Hainaut ne doit pas être priorisé [S1].", "fr"),
    ("Hainaut should not be prioritised [S1].", "Hainaut sollte nicht priorisiert werden [S1].", "de"),
    ("Hainaut should not be prioritised [S1].", "Henegouwen mag niet worden geprioriteerd [S1].", "nl"),
    ("It isn't required [S1].", "Ce n'est pas requis [S1].", "fr"),
    ("Neither Namur nor Liège is covered [S1].", "Ni Namur ni Liège ne sont couverts [S1].", "fr"),
    ("No new body, no new money [S1].", "Ni nouvel organe, ni nouvel argent [S1].", "fr"),
    ("The issue it cannot solve alone; no new body, no new money [S1].", "La question qu'ils ne peuvent résoudre seuls ; aucune nouvelle instance, aucun financement supplémentaire [S1].", "fr"),
    ("Hainaut is no longer exposed [S1].", "Le Hainaut n'est plus exposé [S1].", "fr"),
    ("Only Hainaut is exposed [S1].", "Seul le Hainaut n'est exposé qu'en partie [S1].", "fr"),
    ("This is not only a river risk [S1].", "Ce n'est pas seulement un risque fluvial [S1].", "fr"),
    ("Regulation No. 1293/2013 applies [S1].", "Le règlement n° 1293/2013 s'applique [S1].", "fr"),
    ("About 1234.5 km [S1].", "Environ 1 234,5 km [S1].", "fr"),
    ("Zero exposure was found [S1].", "Une exposition nulle a été trouvée [S1].", "fr"),
    ("Zero exposure was found [S1].", "Zéro exposition a été trouvée [S1].", "fr"),
    ("Zero exposure was found [S1].", "Er werd nul blootstelling gevonden [S1].", "nl"),
    ("Zero cases, no risk [S1].", "Zéro cas, risque nul [S1].", "fr"),
    ("There is no risk [S1].", "Le risque est nul [S1].", "fr"),
    ("The n value is high here [S1].", "La valeur n est élevée ici [S1].", "fr"),
])
def test_a_faithful_translation_still_passes(monkeypatch, src, out, language):
    monkeypatch.setattr(translate, "complete", _model(out))
    assert translate.translate(src, language).text == out


def test_the_digit_groups_keep_the_decimal_boundary_the_digits_lose():
    assert translate.digits("1.5") == translate.digits("15")
    assert translate.groups("1.5") == [("1", "5")] != translate.groups("15")
    assert (translate.groups("29,727,887") == translate.groups("29 727 887")
            == translate.groups("29.727.887") == [("29", "727", "887")])


def test_check_without_a_language_compares_figures_and_citations_only():
    """The language-free call keeps its old contract for any caller that has no
    target language to give; the scale and negation checks need one."""
    translate.check("Hainaut should not be prioritised [S1].", "Le Hainaut doit être priorisé [S1].")
    with pytest.raises(translate.TranslationFailed, match="decimal point"):
        translate.check("Water deeper than 1.5 m [S1].", "Eau de plus de 15 m [S1].")


def test_a_pair_reading_does_not_hide_a_dropped_not(monkeypatch):
    """Either reading of "ni ... ni" may match, but a lost "not" still fails."""
    monkeypatch.setattr(translate, "complete", _model("Ni nouvel organe, ni nouvel argent ; il faut agir [S1]."))
    with pytest.raises(translate.TranslationFailed, match="negations"):
        translate.translate("No new body, no new money; it should not act [S1].", "fr")


# --- approval stamps, refusals, and size ----------------------------------------

STAMPED = ("<!-- approved 2026-11-24 10:12; verified: citations ok; 0 uncited sentences; "
           "grounding 0.91 -->\nMember States must assess flood risk in every river basin [S1].")


def test_an_approval_stamp_is_not_translated_nor_counted_as_figures(monkeypatch):
    """Reproduced: the stamp's date and counts were sent to the model and then
    compared as figures, so every approved.md section failed the digits check."""
    seen = []

    monkeypatch.setenv("ANTHROPIC_SIMPLE_MODEL", "operator-model")

    def model(text, system, claude_model):
        assert claude_model == "operator-model"
        seen.append(text)
        return "Les États membres doivent évaluer le risque d'inondation dans chaque bassin [S1]."

    monkeypatch.setattr(translate, "complete", model)
    result = translate.translate(STAMPED, "fr")
    assert "approved" not in seen[0] and "<!--" not in seen[0]
    assert result.numbers == 0


def test_a_section_that_is_only_a_stamp_has_nothing_to_translate():
    with pytest.raises(ValueError):
        translate.translate("<!-- approved 2026-11-24 -->", "fr")


@pytest.mark.parametrize("answer", [
    "I cannot translate this.",
    "I'm sorry, but I can't help with that request.",
    "Je ne peux pas traduire ce texte, désolé pour la gêne occasionnée.",
])
def test_a_refusal_is_not_returned_as_the_translation(monkeypatch, answer):
    """Reproduced: a source with no figure and no citation has nothing for the
    checks to compare, so a refusal passed every one of them."""
    monkeypatch.setattr(translate, "complete", _model(answer))
    with pytest.raises(translate.TranslationFailed):
        translate.translate("Member States must assess the flood risk in every river basin.", "fr")


def test_a_translation_of_the_wrong_size_is_refused(monkeypatch):
    long_source = ("Member States must assess the flood risk in every river basin and "
                   "report the result to the Commission within the deadline set by the Directive.")
    monkeypatch.setattr(translate, "complete", _model("Voir ci-dessus."))
    with pytest.raises(translate.TranslationFailed, match="times the length"):
        translate.translate(long_source, "fr")


def test_null_values_translated_as_valeurs_nulles_add_no_negation():
    """English "null" is no negation, and its French rendering is spelled like one."""
    source = "Rows with null values are not counted [S1]."
    translate.check(source, "Les lignes à valeurs nulles ne sont pas comptées [S1].", "fr")
    with pytest.raises(translate.TranslationFailed, match="negations changed"):
        translate.check(source, "Les lignes à valeurs nulles sont comptées [S1].", "fr")


@pytest.mark.parametrize("source, translated", [
    ("The share is non-zero [S1].", "La part est nulle [S1]."),
    ("The share is zero [S1].", "La part est non nulle [S1]."),
])
def test_a_reversed_zero_is_refused(source, translated):
    with pytest.raises(translate.TranslationFailed, match="negations"):
        translate.check(source, translated, "fr")


@pytest.mark.parametrize("language, faithful, added_not", [
    ("fr", "Les cartes qui n'indiquent pas la profondeur sous-estiment le risque, comme une carte sans niveaux d'eau [S1].",
     "Les cartes qui n'indiquent pas la profondeur ne sous-estiment pas le risque, comme une carte sans niveaux d'eau [S1]."),
    ("nl", "Kaarten die geen diepte tonen onderschatten het risico, zoals een kaart zonder waterstanden [S1].",
     "Kaarten die geen diepte tonen onderschatten het risico niet, zoals een kaart zonder waterstanden [S1]."),
    ("de", "Karten, die keine Tiefe zeigen, unterschätzen das Risiko, wie eine Karte ohne Wasserstände [S1].",
     "Karten, die keine Tiefe zeigen, unterschätzen das Risiko nicht, wie eine Karte ohne Wasserstände [S1]."),
])
def test_omit_and_lack_may_be_translated_by_a_negation(language, faithful, added_not):
    """A denial held by a verb in English is often a "geen" or a "sans" in the
    target; one negation more than those words explain is still refused."""
    source = "Maps that omit depth underestimate the risk, like a map lacking water levels [S1]."
    translate.check(source, faithful, language)
    with pytest.raises(translate.TranslationFailed, match="negations"):
        translate.check(source, added_not, language)


def test_omit_and_lack_may_also_keep_a_verb():
    """The extra negation is allowed, not required."""
    translate.check("Some maps lack depth [S1].", "Certaines cartes manquent de profondeur [S1].", "fr")


@pytest.mark.parametrize("language, faithful, reversed_", [
    ("fr", "On manque de données [S1]. Les plans doivent être priorisés [S2].",
     "On manque de données [S1]. Les plans ne doivent pas être priorisés [S2]."),
    ("nl", "Er is een gebrek aan gegevens [S1]. Plannen moeten voorrang krijgen [S2].",
     "Er is een gebrek aan gegevens [S1]. Plannen moeten geen voorrang krijgen [S2]."),
    ("de", "Es mangelt an Daten [S1]. Pläne sollten Vorrang haben [S2].",
     "Es mangelt an Daten [S1]. Pläne sollten keinen Vorrang haben [S2]."),
])
def test_a_lack_in_one_sentence_does_not_excuse_a_not_in_another(language, faithful, reversed_):
    """The extra negation belongs to the sentence that holds the word."""
    source = "There is a lack of data [S1]. Plans should be prioritised [S2]."
    translate.check(source, faithful, language)
    with pytest.raises(translate.TranslationFailed, match="at least one sentence"):
        translate.check(source, reversed_, language)


def test_sentences_that_do_not_line_up_are_compared_together():
    """"d.w.z." ends like a sentence; the pairing must not refuse a right translation."""
    translate.check("Use full maps (that is, with depth). Some maps lack it [S1].",
                    "Gebruik volledige kaarten (d.w.z. met diepte). Sommige kaarten hebben die niet [S1].", "nl")


def test_a_wrapped_line_does_not_change_the_verdict():
    """Pasted text breaks lines anywhere, so "not" and "niet" can sit on different ones."""
    source = "Some maps lack depth. Plans must\nnot be prioritised [S1]."
    faithful = "Sommige kaarten missen diepte. Plannen mogen niet\nworden geprioriteerd [S1]."
    reversed_ = "Sommige kaarten hebben geen diepte. Plannen moeten\nworden geprioriteerd [S1]."
    for unwrap in (str, lambda text: text.replace("\n", " ")):
        translate.check(unwrap(source), unwrap(faithful), "nl")
        with pytest.raises(translate.TranslationFailed, match="negations"):
            translate.check(unwrap(source), unwrap(reversed_), "nl")


@pytest.mark.parametrize("before, after", [("## ", ""), ("**", "**"), ("| ", " |"), ("- ", ""), ("1. ", "")])
def test_a_not_cannot_move_from_a_line_to_the_next(before, after):
    """A heading, a table row or a list item is a block even with no blank line after it."""
    def text(first: str, title: str, advice: str) -> str:
        lead = before if before in ("- ", "1. ") else ""
        return f"{first}\n\n{before}{title}{after}\n{lead}{advice}"

    source = text("Some maps lack depth.", "Do not rank Hainaut", "Rank Liège first")
    translate.check(source, text("Sommige kaarten missen diepte.", "Rangschik Henegouwen niet", "Rangschik Luik eerst"), "nl")
    with pytest.raises(translate.TranslationFailed, match="at least one sentence"):
        translate.check(source, text("Sommige kaarten missen diepte.", "Rangschik Henegouwen", "Rangschik Luik niet eerst"), "nl")
