import xml.etree.ElementTree as ET
from pathlib import Path

CONFIG = Path("configs/labelstudio/transcription.xml")


def test_config_parses_and_has_fields():
    root = ET.parse(CONFIG).getroot()
    names = {el.get("name"): el.tag for el in root.iter() if el.get("name")}
    assert names == {"audio": "Audio", "text": "TextArea", "hindi_words": "TextArea",
                     "flags": "Choices", "comment": "TextArea"}
    for el in root.iter():
        if el.tag in ("TextArea", "Choices"):
            assert el.get("toName") == "audio"


def test_flags_cover_style_guide_section_10():
    root = ET.parse(CONFIG).getroot()
    flags = {c.get("value") for c in root.iter("Choice")}
    assert {"unclear_majority", "multiple_speakers", "hindi", "other_language", "personal_data"} <= flags


def test_transcript_required_and_single():
    text = next(el for el in ET.parse(CONFIG).getroot().iter("TextArea") if el.get("name") == "text")
    assert text.get("required") == "true" and text.get("maxSubmissions") == "1"
