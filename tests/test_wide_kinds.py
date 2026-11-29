import pytest

from piily.synth import wide_kinds
from piily.synth.wide_kinds import MENTAL_HEALTH_TERMS, code_kind, is_mental_health_term
from piily.types import Span

LANGUAGES = ("en", "fr", "es", "de", "it", "pt")


def kind(text: str, value: str, family: str, layout: str = "prose") -> str | None:
    start = text.index(value)
    return code_kind(text, Span(start, start + len(value), family), layout)


# ---- a. dates ----

@pytest.mark.parametrize("value", [
    "2026-11-24T09:14:07+01:00", "09.01.2024, 14:02", "24/Nov/2026:09:14:07 +0100", "20261124T091407Z", "Nov 24 09:14:07", "11-29 09:14:02.113",
    "3 Mar 2026 09:14:02 +0100", "31/01/2026, 09:12", "9/23/26, 8:58 PM", "202202271015", "241218:0930", "Sep 17 00:00:00 2001",
    "Sep 13 10:22:41 2024 +0100", "2022:04:07 18:11:25", "27 de septiembre de 2024, 20:36", "2026-11-24T09:14:\u200b07+01:00",
])
def test_a_day_with_a_clock_time_in_one_string_is_a_time_stamp(value: str) -> None:
    assert kind(f"at {value} it", value, "DATE") == "datetime_timestamp"


@pytest.mark.parametrize("value", [
    "24/11/2026", "2026-11-24", "3.4.2024", "24.11.26", "24 novembre 2026", "April 18, 2023", "8 de junio de 2020", "3. März 2024", "1er mars 2024",
    "3rd of March 2024", "20241218", "2026/11/24", "17 de octubre de 2023", "3 de septiembre de 2024", "OCTUBRE 3, 2024",
    "27/Oct/2022", "17MAR2025", "31. Jänner 2025", "24/11/\u00ad2026", "du 3 au 5 mars 2024",
])
def test_a_full_day_without_a_clock_time_is_an_event_date(value: str) -> None:
    assert kind(f"le {value} et", value, "DATE") == "date_event"


@pytest.mark.parametrize("value", ["mars 2024", "02/2023", "8 July", "3. März", "2019", "2019–2020", "12/03", "Dec 25", "junio de 2020"])
def test_a_date_without_a_full_day_is_a_partial_date(value: str) -> None:
    assert kind(f"en {value} y", value, "DATE") == "date_partial"


# ---- b. a family with one type ----

def test_an_amount_has_the_one_type_of_its_family_and_another_family_has_no_rule() -> None:
    assert kind("paid 40,00 EUR", "40,00 EUR", "AMOUNT") == "monetary_amount"
    assert kind("works as a nurse", "nurse", "OCCUPATION") is None
    assert kind("aged 34", "34", "AGE") is None


# ---- c. birth-place cues ----

@pytest.mark.parametrize(("text", "value", "layout"), [
    ("Geburtsort: Kassel", "Kassel", "form"),
    ("M. Roux, né à Lille, habite Lyon.", "Lille", "prose"),
    ("nombre,lugar de nacimiento,ciudad\nAna Ruiz,Puebla,Toluca", "Puebla", "csv"),
    ("She was born in Braga and moved north.", "Braga", "prose"),
    ("Er wurde geb. am 03.05.1987 in Kassel und lebt dort.", "Kassel", "letter"),
    ("nacida el 3/5/1987 en Puebla", "Puebla", "prose"),
    ("nata a Bologna nel 1990", "Bologna", "prose"),
    ("nascido em Braga", "Braga", "prose"),
    ("Naturalidade: Braga", "Braga", "form"),
    ("natural de Oaxaca", "Oaxaca", "prose"),
    ('{"name": "Ana", "place_of_birth": "Braga"}', "Braga", "json"),
    ("<birthPlace>Braga</birthPlace>", "Braga", "xml"),
    ("<lieuNaissance>\n  Lille\n</lieuNaissance>", "Lille", "xml"),
    ("Luogo di nascita\nBologna\nResidenza\nMilano", "Bologna", "form"),
    ("| Nome | Local de nascimento | Cidade |\n|---|---|---|\n| Ana | Braga | Porto |", "Braga", "table"),
    ("NAME        PLACE OF BIRTH    CITY\nAna Ruiz    Puebla            Toluca", "Puebla", "fixed_width"),
    ("Country of birth: Brasil", "Brasil", "form"),  # the cue wins over the gazetteer
    ("Departamento de nacimiento: Santander", "Santander", "form"),
    ("Pays de naissance: [ Canada ]", "Canada", "form"),  # the marks of a form around the value
    ("| PAYS DE NAISSANCE ...... France          |", "France", "form"),
    ("Geboren in\t| Wengen |", "Wengen", "form"),
])
def test_a_place_after_a_birth_place_cue_is_a_place_of_birth(text: str, value: str, layout: str) -> None:
    assert kind(text, value, "LOCATION", layout) == "place_of_birth"


@pytest.mark.parametrize(("text", "value"), [
    # the kind of area between the cue and the place, without a limit of words (11 of the 18 places of kinds/hand_check.json)
    ("Cyprien est né dans une petite commune du canton de Vaud, dans une famille modeste.", "Vaud"),
    ("Daniel nació y creció en una colonia popular de una ciudad de Michoacán, el segundo de tres.", "Michoacán"),
    ("Giuliana nació y se crió en una ciudad del interior de la provincia de Córdoba, en el seno de", "Córdoba"),
    ("El examinado nació en la provincia de Salta, segundo de cuatro hermanos", "Salta"),
    ("Rosario nació en un municipio de la región Caribe y creció en una familia extensa", "Caribe"),
    ("A examinanda nasceu e cresceu na área de Loures, num contexto familiar estável", "Loures"),
    ("Edson relata ter nascido em cidade do interior de Minas Gerais, em uma família", "Minas Gerais"),
    ("nasceu numa localidade rural do distrito de Leiria, numa família numerosa", "Leiria"),
    ("Edite nasceu e cresceu numa localidade do interior da região Centro, sendo a mais velha", "Centro"),
    ("He was born in a small village near Haifa and left at six.", "Haifa"),
    ("Sie wurde in einem kleinen Dorf bei Gulu geboren.", "Gulu"),
    # the date of the birth between the cue and the place
    ("la persona trabajadora, nacida el 26 de julio de 1977 en Málaga.", "Málaga"),
    ("sono nata il 16 luglio 2000 a Bassano del Grappa e vi scrivo", "Bassano del Grappa"),
    ("Mme Roux, née le 3 mai 1987 à Lille, habite Lyon.", "Lille"),
    ("geboren am 25. März 1964 in Wiener Neustadt", "Wiener Neustadt"),
    ("born on 3 May 1987 in Leeds", "Leeds"),
    # German: the verb after the place
    ("Er wurde 1975 in Österreich geboren.", "Österreich"),
    ("Sie ist in Bayern geboren und aufgewachsen.", "Bayern"),
])
def test_area_words_and_the_date_of_the_birth_may_stand_between_the_cue_and_the_place(text: str, value: str) -> None:
    assert kind(text, value, "LOCATION") == "place_of_birth"


def birth_cue(text: str, value: str) -> str | None:
    start = text.index(value)
    return wide_kinds.birth_place_cue(text, Span(start, start + len(value), "LOCATION"), "prose")


@pytest.mark.parametrize(("text", "value"), [
    # pilot 5, wide_pilot5-en-004274: "born and raised in regional [New South Wales]" was "far", and the model made it REGION_OR_COUNTRY (no mask)
    ("Lesley was born and raised in regional New South Wales, the second of three children.", "New South Wales"),
    ("He was born and raised in a remote part of coastal Queensland.", "Queensland"),
    ("She was born and brought up in outback Western Australia.", "Western Australia"),
    ("Nació y fue criada en la provincia de La Pampa, la menor de cuatro hermanos.", "La Pampa"),
    ("Nasceu e foi criado em Blumenau, numa família de operários.", "Blumenau"),
    ("Nasceu e se criou no interior de Santa Catarina.", "Santa Catarina"),
])
def test_a_place_after_born_and_raised_with_a_word_for_the_kind_of_area_is_a_place_of_birth(text: str, value: str) -> None:
    """Batch 5, item M4: the words for the kind of area ("regional", "remote", "coastal") and the other forms of "and raised" ("brought up",
    "fue criada", "foi criado", "se criou") stand between the cue and the place without the limit of BIRTH_CUE_WORDS."""
    assert birth_cue(text, value) == "near" and kind(text, value, "LOCATION") == "place_of_birth"


@pytest.mark.parametrize(("text", "value"), [
    ("Daniela nació y creció en la provincia de La Pampa.", "La Pampa"),  # the two forms that pilot 5 had right (lead file, blind-read-ruling)
    ("Vicente nasceu e cresceu em Blumenau.", "Blumenau"),
    ("He was born and raised in Leeds.", "Leeds"),
])
def test_the_forms_of_born_and_raised_that_code_read_before_batch_5_are_still_a_place_of_birth(text: str, value: str) -> None:
    assert birth_cue(text, value) == "near" and kind(text, value, "LOCATION") == "place_of_birth"


@pytest.mark.parametrize(("text", "value"), [
    ("He was born in 1970 and lives in Leeds.", "Leeds"),  # the risk that the lead names for item M4: a home is no place of birth
    ("She was born and raised in regional Victoria and now lives in Leeds.", "Leeds"),
    ("Born in Leeds and raised in regional Victoria.", "Victoria"),  # another place stands between: the model reads it
    ("Nació en 1985 y fue trasladada a Rosario.", "Rosario"),
    ("Nasceu em 1980 e foi para Lisboa aos seis anos.", "Lisboa"),
    ("Nasceu e foi criada em Braga, mas mora em Faro.", "Faro"),
    ("He was born and raised in regional areas; the family later settled in Hobart.", "Hobart"),
])
def test_the_words_of_born_and_raised_do_not_make_another_place_a_place_of_birth(text: str, value: str) -> None:
    assert birth_cue(text, value) != "near" and kind(text, value, "LOCATION") != "place_of_birth"


@pytest.mark.parametrize(("text", "value"), [
    # "fue" is also "went" and "was", "foi" too, "criou" is also "founded" (fix round 1 of batch 5: the probes of two reviewers)
    ("Nació en 1980 y fue a Madrid a estudiar.", "Madrid"),
    ("Nació en 1962 y fue en Bilbao donde conoció a su mujer.", "Bilbao"),
    ("Nació en 1968 y fue de Lima a Cusco.", "Lima"),
    ("Nació en 1985 y fue a la ciudad de Rosario con su tía.", "Rosario"),
    ("Nació el 3 de mayo de 1987 y fue en Salta donde conoció a su marido.", "Salta"),
    ("Nasceu em 1975 e foi em Coimbra que estudou.", "Coimbra"),
    ("Nasceu em 1980 e foi a Lisboa em 1999.", "Lisboa"),
    ("Nasceu em 1970 e criou no Porto uma empresa.", "Porto"),
    ("Nasceu no dia 3 de maio de 1981 e foi da Bahia para o Rio.", "Bahia"),
    ("Nasceu a 2 de maio de 1990 e foi no norte de Portugal que cresceu.", "Portugal"),
    ("Born on 2 June 1990 and in central Leeds since 2015.", "Leeds"),  # "central", "inner" and "outer" are no words of a birth place
])
def test_a_word_of_and_raised_that_is_also_another_verb_counts_only_in_its_whole_phrase(text: str, value: str) -> None:
    """Batch 5, item M4, fix round 1. "fue", "foi", "criou", "criado", "criada" and "brought" were free words between the cue and the place: after a
    birth year they made the next place "near", and code then gives PLACE_OF_BIRTH (a masked class) without a read of the model."""
    assert birth_cue(text, value) == "far" and kind(text, value, "LOCATION") != "place_of_birth"


@pytest.mark.parametrize(("text", "value"), [
    ("Nacido y criado en Tucumán.", "Tucumán"),
    ("Nascida e criada em Braga.", "Braga"),
    ("Nació y fue criado en Córdoba.", "Córdoba"),
    ("Nasceu e se criou em Pelotas.", "Pelotas"),
    ("He was born and brought up in Hull.", "Hull"),
])
def test_the_whole_phrases_of_and_raised_keep_the_place_a_place_of_birth(text: str, value: str) -> None:
    assert birth_cue(text, value) == "near" and kind(text, value, "LOCATION") == "place_of_birth"


def test_a_phrase_of_and_raised_does_not_shorten_the_words_that_count_against_the_limit() -> None:
    """The limit of BIRTH_CUE_WORDS counts every word between the cue and the place, also the words of "and brought up"."""
    assert wide_kinds.BIRTH_CUE_WORDS == 3
    assert birth_cue("He was born and brought up by nuns near Leeds.", "Leeds") == "far"
    assert not {"fue", "foi", "criou", "criado", "criada", "brought", "central", "inner", "outer"} & wide_kinds.BETWEEN_WORDS


@pytest.mark.parametrize(("text", "value"), [
    # the birth date stands between the cue and the phrase: the text gives the year of the birth, then the place of the childhood
    ("He was born in 1970 and brought up in Leeds.", "Leeds"),
    ("Nació en 1975 y fue criada en Rosario.", "Rosario"),
    ("Nasceu em 1968 e foi criada em Santos.", "Santos"),
    ("Nacida en 1988 y criada de Marta desde 2001.", "Marta"),
    ("Born in a small village and brought up in Leeds.", "Leeds"),  # the village is the place of birth
])
def test_a_phrase_of_and_raised_counts_only_right_after_the_birth_cue(text: str, value: str) -> None:
    """Batch 5, item M4, fix round 2 (probe of a reviewer: results/logs/v2_build/batch5/review-prompt/m4_round2.py). After fix round 1 the three
    phrases of AND_RAISED counted at any place between the cue and the place, so a place where the person was raised, after a birth date, was
    "near" and code gave it PLACE_OF_BIRTH. At commit fdf0544 these places were "far" (the model reads them)."""
    assert birth_cue(text, value) == "far" and kind(text, value, "LOCATION") != "place_of_birth"


@pytest.mark.parametrize(("text", "value"), [
    # the four places of the pilots that had no PLACE_OF_BIRTH (pilot 5b: it-000668, fr-004095; pilot 5: pt-002433, it-000086)
    ("La signora è nata e cresciuta in provincia di Rovigo, seconda di tre figli.", "Rovigo"),
    ("Né et élevé en région parisienne, le prévenu vit seul.", "région parisienne"),
    ("Sou uruguaia e nasci e cresci na cidade de Salto, no norte do país.", "Salto"),
    ("Marcella era nata e cresciuta in un paese della Calabria.", "Calabria"),  # the gazetteer said region_or_state: the mask was lost
    # French: "né(e) et élevé(e)", "né(e) et a grandi"
    ("Née et élevée à Roubaix, elle a quitté le Nord à vingt ans.", "Roubaix"),
    ("Il est né et a grandi à Clermont-Ferrand.", "Clermont-Ferrand"),
    ("Je suis née et j'ai grandi dans un petit village près de Quimper.", "Quimper"),
    ("Nés et élevés au Québec, les deux frères parlent français.", "Québec"),
    # Italian: "nato/a e cresciuto/a", "nato e vissuto"
    ("Nato e cresciuto a Bari, vive ora a Torino.", "Bari"),
    ("Nati e cresciuti in Sicilia, i due fratelli emigrarono nel 1961.", "Sicilia"),
    ("Nato e vissuto a Trento, non ha mai lasciato la città.", "Trento"),
    # Spanish and Portuguese: the first person and the plural of the birth verb, and their forms of "and raised"
    ("Nací en Valparaíso en 1979.", "Valparaíso"),
    ("Yo nací y crecí en Medellín.", "Medellín"),
    ("Nací y me crié en Rosario.", "Rosario"),
    ("Nací y fui criada en Tucumán.", "Tucumán"),
    ("Mis abuelos nacieron en Galicia.", "Galicia"),
    ("Nasci em Coimbra em 1984.", "Coimbra"),
    ("Nasci e fui criado em Pelotas.", "Pelotas"),
    ("Nasci e me criei no interior de Goiás.", "Goiás"),
    ("Nascemos em Luanda e viemos para Lisboa em 1975.", "Luanda"),
])
def test_born_and_raised_in_french_and_italian_and_the_first_person_in_spanish_and_portuguese_are_a_birth_cue(text: str, value: str) -> None:
    """Final step, item 1 (pilot 5b, row 20: 2 birth places without PLACE_OF_BIRTH, the only fail on the default mask). "né(e)" and "nato/a"
    counted only with a place preposition right after them, and "nací", "nasci" were no cue at all."""
    assert birth_cue(text, value) == "near" and kind(text, value, "LOCATION") == "place_of_birth"


@pytest.mark.parametrize(("born", "birth_place", "other", "other_place"), [
    # the same new cue: the birth place is near, a home, a place after a new clause and a place of the childhood after the birth date are not
    ("Née et élevée à Roubaix.", "Roubaix", "Née et élevée à Roubaix, elle habite Lille.", "Lille"),
    ("Nata e cresciuta a Padova.", "Padova", "Nata e cresciuta a Padova e residente a Verona.", "Verona"),
    ("Nasci em Faro.", "Faro", "Nasci em 1990 e moro em Faro.", "Faro"),
    ("Nací en Lima.", "Lima", "Nací en Lima y vivo en Cusco.", "Cusco"),
    ("Nací y fui criada en Rosario.", "Rosario", "Nací en 1975 y fui criada en Rosario.", "Rosario"),
    ("Nasci e fui criado em Santos.", "Santos", "Nasci em 1968 e fui criado em Santos.", "Santos"),
    ("Nací y me crié en Salta.", "Salta", "Nací en 1980 y me crié en Salta.", "Salta"),
    # the same words without a birth of a person: the first of two brothers, a cream, an idea, births of children
    ("Il est né et élevé à Nantes.", "Nantes", "L'aîné et élevé chez sa tante à Nantes, il rentre en 1999.", "Nantes"),
    ("È nata e cresciuta a Mantova.", "Mantova", "La panna è nata e la ricetta arriva da Mantova.", "Mantova"),
    ("È nata e cresciuta a Bologna.", "Bologna", "L'idea è nata e si è sviluppata a Bologna.", "Bologna"),
    ("Nacieron en Zaragoza.", "Zaragoza", "Nacieron dos hijos y la familia se mudó a Zaragoza.", "Zaragoza"),
])
def test_the_new_birth_cues_do_not_make_another_place_a_place_of_birth(born: str, birth_place: str, other: str, other_place: str) -> None:
    """Final step, item 1: PLACE_OF_BIRTH is masked by default, so a new cue must not give it to a home or to a place of the childhood."""
    assert birth_cue(born, birth_place) == "near" and kind(born, birth_place, "LOCATION") == "place_of_birth"
    assert birth_cue(other, other_place) != "near" and kind(other, other_place, "LOCATION") != "place_of_birth"


@pytest.mark.xfail(strict=True, reason="known look-alike of the birth cue: code cannot tell an animal on a meat label from a person")
def test_the_birth_of_an_animal_on_a_meat_label_is_no_place_of_birth() -> None:
    """Final step, item 1, the known look-alike of the lead check (1 of 30 other places wrong with the new cue). "Le veau est né et élevé en
    France" names the origin of a calf. The cue "né et élevé en" reads it as the birth place of a person, as "né en" did before the step
    ("Le veau est né en France"). The error is a mask too many, not a mask too few. The test is strict: it fails when code gets the case right."""
    text = "Le veau est né et élevé en France."
    assert birth_cue(text, "France") != "near" and kind(text, "France", "LOCATION") == "country"


@pytest.mark.xfail(strict=True, reason="known look-alikes of the birth cue: code reads no subject and no \"far from\"")
@pytest.mark.parametrize(("text", "value"), [
    ("Un'azienda nata e cresciuta in Brianza, oggi presente in dodici paesi.", "Brianza"),  # the subject is a company
    ("Né et élevé loin de Paris, il découvre la capitale à vingt ans.", "Paris"),  # "far from": the place is not the birth place
])
def test_a_company_that_was_born_and_raised_and_a_birth_far_from_a_place_are_no_place_of_birth(text: str, value: str) -> None:
    """Final step, item 1, fix round 1: two more kinds of look-alike that the reviewer's 60 sentences showed (other places right: 30 of 30
    before the step, 26 of 30 after; 0 such sentences in 3,729 pilot texts and 21,595 old texts). Like the calf they give a mask too many.
    "born far from [Paris]" was such a case before the step. The test is strict: it fails when code gets a case right."""
    assert birth_cue(text, value) != "near" and kind(text, value, "LOCATION") != "place_of_birth"


@pytest.mark.parametrize(("text", "value", "cue"), [
    ("Herr Naci Yilmaz aus Duisburg stellt den Antrag.", "Duisburg", None),
    ("Mr Naci Demir lives in Hackney.", "Hackney", None),
    ("Sra. Nasci Oliveira, residente em Braga.", "Braga", None),
    ("Frau Nasci wohnt in Köln.", "Köln", None),  # fix round 2: "wohnt" does not follow the verb, so the name is no cue ("far" in round 1)
])
def test_the_given_name_naci_and_the_surname_nasci_before_a_name_are_no_birth_cue(text: str, value: str, cue: str | None) -> None:
    """Final step, item 1, fix round 1: "nací" and "nasci" are also names (Naci Yilmaz, Nasci Oliveira), in every language. A place of the
    sheet right after such a name rejected the document (check_birth_places) and a place of the annotator became PLACE_OF_BIRTH."""
    assert birth_cue(text, value) == cue and kind(text, value, "LOCATION") != "place_of_birth"


@pytest.mark.parametrize(("text", "value"), [
    ("Naci aus Duisburg stellt den Antrag.", "Duisburg"),  # a small word of another language
    ("Il sig. Nasci di Milano ha firmato.", "Milano"),
    ("Contact: Naci (based in Leeds)", "Leeds"),  # a bracket
    ("Dott. Nasci (sede di Bologna)", "Bologna"),
    ("Vorname: Naci\nDuisburg", "Duisburg"),  # a line break: the place stands alone in the next line
    ("Naci Yilmaz aus Duisburg", "Duisburg"),  # a no-break space and two spaces before the surname
    ("Naci  Yilmaz aus Duisburg", "Duisburg"),
])
def test_the_name_naci_or_nasci_before_a_word_that_does_not_follow_the_verb_is_no_birth_cue(text: str, value: str) -> None:
    """Final step, item 1, fix round 2: the guard of round 1 held only before a word with a capital after one plain space. These seven
    places of the reviewer were "near" (a PLACE_OF_BIRTH of the annotator, a reject of a sheet place). The name has a capital and no
    accent; in that form the word is a cue only right before a word that follows the verb (wide_kinds.AFTER_FIRST_PERSON)."""
    assert birth_cue(text, value) is None and kind(text, value, "LOCATION") != "place_of_birth"


@pytest.mark.parametrize(("text", "value"), [
    ("NACÍ EN SEVILLA EN 1970.", "SEVILLA"),  # "nací" with its accent is no name
    ("Nací En Sevilla.", "Sevilla"),
    ("NASCI EM LUANDA.", "LUANDA"),  # without the accent: the word after it is a word of the verb
])
def test_the_first_person_of_the_birth_verb_in_a_line_in_capitals_is_a_birth_cue(text: str, value: str) -> None:
    """Final step, item 1, fix round 2: the guard of round 1 also took the cue from the verb before a word with a capital, so a birth
    place in a line in capitals or in title case stayed LOCATION."""
    assert birth_cue(text, value) == "near" and kind(text, value, "LOCATION") == "place_of_birth"


@pytest.mark.parametrize(("text", "value", "expected"), [
    ("la exportación de gas natural de Bolivia", "Bolivia", "country"),
    ("o Parque Natural da Madeira", "Madeira", "region_or_state"),
    ("She was born to parents from Poland.", "Poland", "country"),
    ("He was born 1980. Lives in Canada", "Canada", "country"),  # the cue of the sentence before is no cue
    ("née le 25-7-2003 et inscrite en licence. Je réside à Metz depuis mon arrivée en France.", "France", "country"),
    ("Sig.ra Trentin\tnata il 15/05/1981\t\t\tvive in Italia\til CVV 154", "Italia", None),  # a new field, and the home
    ("born 1990 lives in Graz", "Graz", None),
    ("née le 3 mai 1987 habite Lyon", "Lyon", None),
    ("nata in provincia di Chieti e residente nel comune di Sulmona", "Sulmona", None),
    ("born in Leeds and lives in York", "York", None),
    ("est né dans une famille modeste de la province de Luxembourg.", "Luxembourg", None),  # other words: the model reads it
    ("Juan was born in Fresno, California, the second of three children", "California", None),
])
def test_a_cue_that_does_not_name_the_place_gives_no_place_of_birth(text: str, value: str, expected: str | None) -> None:
    assert kind(text, value, "LOCATION") == expected


@pytest.mark.parametrize(("text", "value", "layout"), [
    ("ein Kunde aus Graz", "Graz", "prose"),
    ("nombre,lugar de nacimiento,ciudad\nAna Ruiz,Puebla,Toluca", "Toluca", "csv"),
    ("| Nome | Local de nascimento | Cidade |\n|---|---|---|\n| Ana | Braga | Porto |", "Porto", "table"),
    ("NAME        PLACE OF BIRTH    CITY\nAna Ruiz    Puebla            Toluca", "Toluca", "fixed_width"),
    ("Luogo di nascita\nBologna\nResidenza\nMilano", "Milano", "form"),
    ("Date of birth: 3 May 1987. Address: Braga", "Braga", "form"),
    ("pastéis de nata de Belém", "Belém", "prose"),
    ("the newborn stayed in Leeds", "Leeds", "prose"),
])
def test_a_place_without_a_birth_place_cue_is_no_place_of_birth(text: str, value: str, layout: str) -> None:
    assert kind(text, value, "LOCATION", layout) is None


@pytest.mark.parametrize(("text", "value"), [
    ("M. Roux, né à Lille, habite Lyon.", "Lyon"),
    ("born in Springfield, Illinois", "Illinois"),  # the gazetteer knows the state, but the text may give it as the birth place
    ("Born: 12/03/1987 Residence: France", "France"),
    ("born on 3 May 1987 in the old hospital of Brasil", "Brasil"),
])
def test_a_place_far_after_a_birth_cue_is_left_to_the_model(text: str, value: str) -> None:
    assert kind(text, value, "LOCATION") is None


# ---- d. the gazetteer ----

def test_a_country_a_region_and_a_larger_area_have_their_type_and_a_tie_name_has_none() -> None:
    assert kind("lebt in Brasil", "Brasil", "LOCATION") == "country"
    assert kind("Umzug nach Bayern", "Bayern", "LOCATION") == "region_or_state"
    assert kind("a trip across Europe", "Europe", "LOCATION") == "supranational_area"
    assert kind("Umzug nach Berlin", "Berlin", "LOCATION") is None
    assert kind("Lyon, Haute-Savoie", "Haute-Savoie", "LOCATION") is None


# ---- e. code shapes ----

@pytest.mark.parametrize(("text", "value", "expected"), [
    ("Diagnose: E11.9", "E11.9", "diagnosis_code"),
    ("AU wegen M54.5 G", "M54.5 G", "diagnosis_code"),
    ("ICD-10: B20", "B20", "diagnosis_code"),
    ("CID-10 J45 em 2019", "J45", "diagnosis_code"),
    ("verordnet: N02BE01", "N02BE01", "treatment_code"),
    ("Prozedur 5-820.00", "5-820.00", "treatment_code"),
    ("OPS 1-632", "1-632", "treatment_code"),
    ("LOINC 2345-7", "2345-7", "treatment_code"),
    ("fracture of T12", "T12", None),
    ("low B12", "B12", None),
    ("drinks 2-3 beers", "2-3", None),
    ("type 2 diabetes", "type 2 diabetes", None),
])
def test_a_health_span_that_is_a_code_by_its_shape_has_a_code_type(text: str, value: str, expected: str | None) -> None:
    assert kind(text, value, "HEALTH") == expected


# ---- f. the mental-health list ----

@pytest.mark.parametrize("value", [
    "Demenz", "autismo", "burnout", "Burn-out", "TDAH", "ADHD", "dementia", "vascular dementia", "depression", "Erschöpfungsdepression",
    "troubles bipolaires", "trastorno obsesivo-compulsivo", "attacchi di panico", "disturbo d’ansia", "dislexia", "Legasthenie",
    "learning disability", "déficience intellectuelle", "self-harm", "ideação suicida", "Psychotherapie", "psychiatric admission",
    "anorexia nervosa", "schizophrénie paranoïde", "PTSD", "post-traumatic stress disorder", "Asperger's syndrome", "bipolaren Störung",
    "DEPRESSÃO", "depresion mayor", "Wochenbettdepression", "depressiven Episode", "Angstneurose", "Neurosen",
    "hypochondria", "Hypochondrie", "hipocondría", "ipocondria", "hypocondrie", "hipocondríaco", "DSA", "bipolar disorder", "schizoaffektive Störung",
])
def test_a_term_of_the_mental_health_list_is_a_type_of_the_class_mental_health(value: str) -> None:
    assert is_mental_health_term(value)
    assert kind(f"Dx: {value}.", value, "HEALTH") in ("mental_health_condition", "self_harm_or_suicidality", "psychotherapy_or_psychiatric_care")


@pytest.mark.parametrize(("value", "expected"), [
    ("self-harm", "self_harm_or_suicidality"), ("ideação suicida", "self_harm_or_suicidality"), ("Suizidversuche", "self_harm_or_suicidality"),
    ("tentative de suicide", "self_harm_or_suicidality"), ("conductas autolesivas previas", "self_harm_or_suicidality"),
    ("pensieri autolesivi", "self_harm_or_suicidality"), ("Selbstverletzungen", "self_harm_or_suicidality"),
    ("depression with suicidal ideation", "self_harm_or_suicidality"),
    ("Psychotherapie", "psychotherapy_or_psychiatric_care"), ("suivi psychothérapeutique", "psychotherapy_or_psychiatric_care"),
    ("tratamiento psicoterapéutico", "psychotherapy_or_psychiatric_care"), ("psychiatric admission", "psychotherapy_or_psychiatric_care"),
    ("acompanhamento psiquiátrico", "psychotherapy_or_psychiatric_care"), ("hospitalisation psychiatrique", "psychotherapy_or_psychiatric_care"),
    ("stationäre psychiatrische Behandlung", "psychotherapy_or_psychiatric_care"), ("psichiatria", "psychotherapy_or_psychiatric_care"),
    ("Verhaltenstherapie", "psychotherapy_or_psychiatric_care"),
    ("psychiatric disorder", "mental_health_condition"), ("trouble psychiatrique", "mental_health_condition"),
    ("psychiatrische Erkrankung", "mental_health_condition"), ("antecedentes psiquiátricos", "mental_health_condition"),
    ("depression", "mental_health_condition"), ("Demenz", "mental_health_condition"), ("autismo", "mental_health_condition"),
])
def test_the_term_group_gives_the_type_inside_the_class_mental_health(value: str, expected: str) -> None:
    assert kind(f"Dx: {value}.", value, "HEALTH") == expected
    assert wide_kinds.mental_health_kind(value) == expected


@pytest.mark.parametrize("value", [
    "respiratory depression", "dépression respiratoire", "Atemdepression", "ST-segment depression", "ST depression", "depresión del segmento ST",
    "depresión medular", "Knochenmarkdepression", "immunodépression", "dolor en hipocondrio derecho", "douleur de l'hypocondre droit",
    "dolore all'ipocondrio destro", "dor no hipocôndrio direito", "pain in the right hypochondriac region", "Schmerz im rechten Hypochondrium",
    "bipolar hemiarthroplasty", "Bipolarprothese", "prothèse bipolaire", "pinza bipolar", "Plasmodium falciparum schizonts", "schizocytes",
    "esquizontes", "DSA der Beinarterien", "DSA of the cerebral vessels",
])
def test_a_listed_word_with_another_clinical_meaning_is_no_mental_health_term(value: str) -> None:
    assert not is_mental_health_term(value)
    assert wide_kinds.mental_health_kind(value) is None
    assert kind(f"Befund: {value}.", value, "HEALTH") is None


def test_another_meaning_in_a_span_does_not_hide_a_term_of_the_list() -> None:
    assert wide_kinds.mental_health_kind("respiratory depression in a patient with schizophrenia") == "mental_health_condition"
    assert wide_kinds.mental_health_kind("Depression nach bipolarer Hemiarthroplastik") == "mental_health_condition"


@pytest.mark.parametrize("value", [
    "Schlafstörung", "stressed", "insomnia", "sleep apnoea", "Alzheimer's disease", "Parkinson", "sad", "nervous", "tired", "fatigue",
    "borderline hypertension", "photophobia", "Photophobie", "Aponeurose", "toc", "anorexia", "migraine", "ânsia de vômito", "diabetes",
    "hipoacusia neurosensorial", "ipoacusia neurosensoriale bilaterale", "Antidepressiva", "antidepressivos", "antidepressant",
])
def test_a_health_word_outside_the_list_is_no_mental_health_term(value: str) -> None:
    assert not is_mental_health_term(value)
    assert kind(f"Dx: {value}.", value, "HEALTH") is None


@pytest.mark.parametrize("value", ["PHQ-9 depression score 19", "alcohol-induced psychosis", "Depression bei Alkoholabhängigkeit", "psicosis por cannabis"])
def test_a_score_with_a_value_and_a_substance_fact_are_left_to_the_model(value: str) -> None:
    assert is_mental_health_term(value)
    assert kind(f"Dx: {value}.", value, "HEALTH") is None


def test_the_list_stands_in_the_six_languages_with_the_border_terms_of_the_decision() -> None:
    assert tuple(MENTAL_HEALTH_TERMS) == LANGUAGES
    for lang, terms in MENTAL_HEALTH_TERMS.items():
        assert len(terms) >= 60 and len(set(terms)) == len(terms), lang
    border = {"en": ("dementia", "ADHD", "autism", "dyslexia", "learning disorder", "intellectual disability", "burnout"),
              "fr": ("démence", "TDAH", "autisme", "dyslexie", "trouble des apprentissages", "déficience intellectuelle", "burn-out"),
              "es": ("demencia", "TDAH", "autismo", "dislexia", "trastorno del aprendizaje", "discapacidad intelectual", "burnout"),
              "de": ("Demenz", "ADHS", "Autismus", "Legasthenie", "Lernstörung", "geistige Behinderung", "Burnout"),
              "it": ("demenza", "ADHD", "autismo", "dislessia", "disturbo dell'apprendimento", "disabilità intellettiva", "burnout"),
              "pt": ("demência", "TDAH", "autismo", "dislexia", "transtorno de aprendizagem", "deficiência intelectual", "burnout")}
    for lang, words in border.items():
        own = [wide_kinds.term_pattern(term) for term in MENTAL_HEALTH_TERMS[lang]]
        for word in words:
            folded = wide_kinds.without_accents(word)
            assert any(wide_kinds.re.fullmatch(pattern, folded, wide_kinds.re.IGNORECASE) for pattern in own), (lang, word)
