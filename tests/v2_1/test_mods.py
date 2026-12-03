import re
from pathlib import Path

import pytest

import sippy
from transformator.v2_1.descriptive.mods import parse_mods
from transformator.v2_1.utils import TransformatorError

newspaper_mods = Path(
    "tests/sip-examples/2.1/newspaper_c44a0b0d-6e2f-4af2-9dab-3a9d447288d0/"
    "uuid-c44a0b0d-6e2f-4af2-9dab-3a9d447288d0/metadata/descriptive/mods.xml"
)


def parse_entity_fields(path: Path) -> dict:
    [entity] = parse_mods(path).values()
    return entity.keywords


def test_genre():
    fields = parse_entity_fields(newspaper_mods)

    assert fields["genre"] == sippy.LangStrings(
        root=[
            sippy.LangString(lang="en", value="newspaper"),
            sippy.LangString(lang="en", value="amateur newspapers"),
            sippy.LangString(lang="nl", value="krant"),
            sippy.LangString(lang="nl", value="amateurkrant"),
        ]
    )


def test_genre_without_language_is_dutch(tmp_path: Path):
    mods_xml = re.sub(
        r'<mods:genre xml:lang="nl">krant</mods:genre>',
        "<mods:genre>krant</mods:genre>",
        newspaper_mods.read_text(),
    )
    path = tmp_path / "mods.xml"
    path.write_text(mods_xml)

    assert parse_entity_fields(path)["genre"] == sippy.LangStrings(
        root=[
            sippy.LangString(lang="en", value="newspaper"),
            sippy.LangString(lang="en", value="amateur newspapers"),
            sippy.LangString(lang="nl", value="krant"),
            sippy.LangString(lang="nl", value="amateurkrant"),
        ]
    )


def test_no_genre(tmp_path: Path):
    mods_xml = newspaper_mods.read_text()
    without_genre = "\n".join(
        line for line in mods_xml.splitlines() if "<mods:genre" not in line
    )
    path = tmp_path / "mods.xml"
    path.write_text(without_genre)

    assert parse_entity_fields(path)["genre"] is None


def with_types_of_resource(tmp_path: Path, *values: str) -> Path:
    elements = "".join(
        f"<mods:typeOfResource>{value}</mods:typeOfResource>" for value in values
    )
    mods_xml = re.sub(
        r"<mods:typeOfResource>.*</mods:typeOfResource>",
        elements,
        newspaper_mods.read_text(),
    )
    path = tmp_path / "mods.xml"
    path.write_text(mods_xml)
    return path


def test_type_of_resource():
    fields = parse_entity_fields(newspaper_mods)

    assert fields["type"] == sippy.EntityClass.newspaper_edition
    assert fields["format"] == sippy.String(value="newspaper")


def test_no_type_of_resource(tmp_path: Path):
    with pytest.raises(TransformatorError):
        parse_mods(with_types_of_resource(tmp_path))


def test_two_types_of_resource(tmp_path: Path):
    path = with_types_of_resource(tmp_path, "Newspaper Edition", "Newspaper Edition")
    with pytest.raises(TransformatorError):
        parse_mods(path)


@pytest.mark.parametrize("value", ["newspaper edition", "NEWSPAPER EDITION"])
def test_type_of_resource_ignores_case(tmp_path: Path, value: str):
    fields = parse_entity_fields(with_types_of_resource(tmp_path, value))

    assert fields["type"] == sippy.EntityClass.newspaper_edition


@pytest.mark.parametrize("value", ["Text", "Notated music", "Newspaper"])
def test_unsupported_type_of_resource(tmp_path: Path, value: str):
    with pytest.raises(TransformatorError):
        parse_mods(with_types_of_resource(tmp_path, value))


def with_subjects(tmp_path: Path, subjects: str) -> Path:
    mods_xml = re.sub(
        r"<mods:subject>.*</mods:subject>",
        subjects,
        newspaper_mods.read_text(),
        flags=re.DOTALL,
    )
    path = tmp_path / "mods.xml"
    path.write_text(mods_xml)
    return path


def test_keywords():
    fields = parse_entity_fields(newspaper_mods)

    assert fields["keywords"] == sippy.LangStrings(
        root=[
            sippy.LangString(lang="fr", value="chat blanc"),
            sippy.LangString(lang="en", value="cats"),
            sippy.LangString(lang="nl", value="katten"),
        ]
    )


def test_no_subject(tmp_path: Path):
    path = with_subjects(tmp_path, "")
    assert parse_entity_fields(path)["keywords"] is None


def test_subject_without_topic(tmp_path: Path):
    path = with_subjects(
        tmp_path, "<mods:subject><mods:geographic>Gent</mods:geographic></mods:subject>"
    )
    assert parse_entity_fields(path)["keywords"] is None


def test_keywords_keep_order(tmp_path: Path):
    path = with_subjects(
        tmp_path,
        '<mods:subject><mods:topic xml:lang="nl">b</mods:topic></mods:subject>'
        "<mods:subject><mods:geographic>Gent</mods:geographic></mods:subject>"
        '<mods:subject><mods:topic xml:lang="nl">a</mods:topic>'
        '<mods:topic xml:lang="en">c</mods:topic></mods:subject>',
    )
    assert parse_entity_fields(path)["keywords"] == sippy.LangStrings(
        root=[
            sippy.LangString(lang="nl", value="b"),
            sippy.LangString(lang="nl", value="a"),
            sippy.LangString(lang="en", value="c"),
        ]
    )


def test_keyword_without_language_is_dutch(tmp_path: Path):
    path = with_subjects(
        tmp_path, "<mods:subject><mods:topic>katten</mods:topic></mods:subject>"
    )
    assert parse_entity_fields(path)["keywords"] == sippy.LangStrings(
        root=[sippy.LangString(lang="nl", value="katten")]
    )


def with_main_titles(tmp_path: Path, titles: str) -> Path:
    mods_xml = newspaper_mods.read_text().replace(
        '<mods:title xml:lang="fr">Le Chat Blanc</mods:title>', titles, 1
    )
    path = tmp_path / "mods.xml"
    path.write_text(mods_xml)
    return path


def test_title_falls_back_to_the_first():
    fields = parse_entity_fields(newspaper_mods)

    assert fields["name"] == sippy.UniqueLangStrings.codes(nl="Le Chat Blanc")


def test_dutch_title_wins(tmp_path: Path):
    path = with_main_titles(
        tmp_path,
        '<mods:title xml:lang="fr">Le Chat Blanc</mods:title>'
        '<mods:title xml:lang="nl">De Witte Kat</mods:title>',
    )
    assert parse_entity_fields(path)["name"] == sippy.UniqueLangStrings.codes(
        nl="De Witte Kat"
    )


def test_title_without_language_is_dutch(tmp_path: Path):
    path = with_main_titles(
        tmp_path,
        '<mods:title xml:lang="fr">Le Chat Blanc</mods:title>'
        "<mods:title>De Witte Kat</mods:title>",
    )
    assert parse_entity_fields(path)["name"] == sippy.UniqueLangStrings.codes(
        nl="De Witte Kat"
    )


def with_replaced(tmp_path: Path, old: str, new: str) -> Path:
    mods_xml = newspaper_mods.read_text()
    assert old in mods_xml
    path = tmp_path / "mods.xml"
    path.write_text(mods_xml.replace(old, new))
    return path


def test_dates():
    fields = parse_entity_fields(newspaper_mods)

    assert fields["date_created"] == sippy.EDTF_level1(value="XXXX-XX-XX")
    assert fields["date_published"] == sippy.EDTF_level1(value="2022-08-02")


def test_no_date_issued(tmp_path: Path):
    element = '<mods:dateIssued encoding="edtf">2022-08-02</mods:dateIssued>'
    path = with_replaced(tmp_path, element, "")

    with pytest.raises(TransformatorError, match="exactly one mods:dateIssued"):
        parse_mods(path)


def test_two_dates_issued(tmp_path: Path):
    element = '<mods:dateIssued encoding="edtf">2022-08-02</mods:dateIssued>'
    path = with_replaced(tmp_path, element, element * 2)

    with pytest.raises(TransformatorError, match="found 2"):
        parse_mods(path)


def test_date_issued_must_be_edtf(tmp_path: Path):
    path = with_replaced(
        tmp_path,
        '<mods:dateIssued encoding="edtf">',
        '<mods:dateIssued encoding="w3cdtf">',
    )

    with pytest.raises(TransformatorError, match="dateIssued must have"):
        parse_mods(path)


def test_licenses():
    fields = parse_entity_fields(newspaper_mods)

    assert fields["license"] == [
        sippy.Concept(
            id="https://data.hetarchief.be/id/license/VIAA-PUBLIEK-METADATA-LTD",
            pref_label=sippy.UniqueLangStrings.codes(nl="VIAA-PUBLIEK-METADATA-LTD"),
        )
    ]


def test_other_notes_are_no_licenses(tmp_path: Path):
    path = with_replaced(
        tmp_path,
        '<mods:note type="license">VIAA-PUBLIEK-METADATA-LTD</mods:note>',
        "<mods:note>VIAA-PUBLIEK-METADATA-LTD</mods:note>",
    )

    assert parse_entity_fields(path)["license"] == []


def place_names(path: Path) -> list[list[tuple[str, str]]]:
    return [
        [(s.lang, s.value) for s in place.name.root]
        for place in parse_entity_fields(path)["spatial"]
    ]


newspaper_place = """<mods:place>
      <mods:placeTerm type="text" xml:lang="en">Ghent, Belgium</mods:placeTerm>
      <mods:placeTerm type="text" xml:lang="nl">Gent, België</mods:placeTerm>
      <mods:placeTerm type="code">BEL</mods:placeTerm>
    </mods:place>"""


def test_place():
    assert place_names(newspaper_mods) == [
        [("en", "Ghent, Belgium"), ("nl", "Gent, België")]
    ]


def test_no_place(tmp_path: Path):
    path = with_replaced(tmp_path, newspaper_place, "")

    assert place_names(path) == []


def test_place_with_only_a_code(tmp_path: Path):
    place = '<mods:place><mods:placeTerm type="code">BEL</mods:placeTerm></mods:place>'
    path = with_replaced(tmp_path, newspaper_place, place)

    assert place_names(path) == []


def test_place_falls_back_to_the_first_term(tmp_path: Path):
    place = (
        "<mods:place>"
        '<mods:placeTerm type="text" xml:lang="fr">Gand</mods:placeTerm>'
        '<mods:placeTerm type="text" xml:lang="en">Ghent</mods:placeTerm>'
        "</mods:place>"
    )
    path = with_replaced(tmp_path, newspaper_place, place)

    assert place_names(path) == [[("nl", "Gand"), ("fr", "Gand"), ("en", "Ghent")]]


def test_place_term_without_language_is_dutch(tmp_path: Path):
    place = (
        "<mods:place>"
        '<mods:placeTerm type="text">Gent</mods:placeTerm>'
        '<mods:placeTerm type="text" xml:lang="nl">Gent, België</mods:placeTerm>'
        "</mods:place>"
    )
    path = with_replaced(tmp_path, newspaper_place, place)

    assert place_names(path) == [[("nl", "Gent")]]


def test_abraham_id():
    assert parse_entity_fields(newspaper_mods)["local_identifier"] == [
        sippy.LocalIdentifier(
            type="https://data.hetarchief.be/ns/object/abraham_id",
            value="c:bnc:99999",
        )
    ]


def test_no_series(tmp_path: Path):
    mods_xml = re.sub(
        r"<mods:relatedItem.*?</mods:relatedItem>",
        "",
        newspaper_mods.read_text(),
        flags=re.DOTALL,
    )
    path = tmp_path / "mods.xml"
    path.write_text(mods_xml)

    assert parse_entity_fields(path)["local_identifier"] == []


def test_abraham_id_only_from_the_series(tmp_path: Path):
    mods_xml = newspaper_mods.read_text().replace(
        '<mods:relatedItem type="series">', '<mods:relatedItem type="host">'
    )
    path = tmp_path / "mods.xml"
    path.write_text(mods_xml)

    assert parse_entity_fields(path)["local_identifier"] == []
