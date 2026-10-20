from pathlib import Path

import sippy
from transformator.v2_1.descriptive.mods import parse_mods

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
            sippy.LangString(lang="nl", value="newspaper"),
            sippy.LangString(lang="nl", value="amateur newspapers"),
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
