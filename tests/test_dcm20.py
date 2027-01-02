"""Regression cases for ETAS QS010002 R03, pages 15–23."""

from io import StringIO

import pytest

import dcmReader as d
from dcmReader.__main__ import main

HEADER = "KONSERVIERUNG_FORMAT 2.0\n"
METADATA = """FUNKTIONEN
  FKT Engine "1.1" "Speed control"
END
VARIANTENKODIERUNG
  KRITERIUM Fuel Gas "Bio fuel"
  KRITERIUM Market 1 2
END
MODULKOPF Project "Calibration"
MODULKOPF "Second line"
MODULKOPF Status "Ready"
"""
PARAM = """FESTWERT engine[2].rpm
  LANGNAME "Speed"
  DISPLAYNAME RPM
  VAR Fuel="Bio fuel" Market=2
  FUNKTION Engine
  EINHEIT_W "rpm"
  WERT +1.25E+3
END
"""
SOURCE = HEADER + METADATA + PARAM
DIST = """STUETZSTELLENVERTEILUNG Axis 2
  LANGNAME ""
  EINHEIT_X ""
  ST/X -.2 1.
END
"""


@pytest.mark.parametrize("mode", ["canonical", "preserve"])
def test_metadata(mode):
    source = SOURCE.replace("\n", "\r\n")
    doc = d.loads(source, strict="spec")
    assert doc.module_headers == {"Project": ["Calibration", "Second line"], "Status": ["Ready"]}
    assert doc.variant_criteria == {"Fuel": ["Gas", "Bio fuel"], "Market": [1, 2]}
    entry = doc["engine[2].rpm"]
    assert entry.variants == {"Fuel": "Bio fuel", "Market": 2}
    assert entry.value == 1250
    assert d.dumps(doc) == source
    assert list(d.iter_entries(StringIO(source)))[0].variants == entry.variants
    doc.module_headers["Project"].append('quote " and slash \\')
    del doc.module_headers["Status"]
    doc.module_headers["New"] = ["new"]
    doc.variant_criteria["Fuel"].append("EV")
    entry.variants["Fuel"] = "EV"
    output = d.dumps(doc, mode=mode)
    assert output.count("VAR ") == 1
    assert d.loads(output, strict="spec") == doc


@pytest.mark.parametrize("prefix", ["", "FEST", "GRUPPEN"])
@pytest.mark.parametrize("is_map", [False, True])
def test_axes(prefix, is_map):
    kind = prefix + ("KENNFELD Table 2 2" if is_map else "KENNLINIE Table 2")
    units = 'EINHEIT_X ""\n' + ('EINHEIT_Y ""\n' if is_map else "") + 'EINHEIT_W "V"\n'
    refs = ""
    if prefix == "GRUPPEN":
        refs = "*SSTX Axis\\Module\n" + ("*SSTY Axis\n" if is_map else "")
    data = "ST/Y -.2\nWERT 1 2\nST/Y 1\n" if is_map else ""
    src = HEADER + kind + '\nLANGNAME ""\n' + units + refs + "ST/X -.2 1\n" + data + "WERT 3 4\nEND\n" + DIST
    doc = d.loads(src, strict="spec")
    assert d.loads(d.dumps(doc, mode="canonical"), strict="spec") == doc
    assert list(d.loads(src, strict="spec", include="Table").keys()) == ["Table"]
    if refs:
        for bad in (
            src.replace(refs, ""),
            src.replace("Axis\\Module", "Missing"),
            src.replace("Axis 2", "Axis 1").replace("ST/X -.2 1.", "ST/X -.2"),
        ):
            with pytest.raises(d.DcmValidationError, match="SSTX"):
                d.loads(bad, strict="spec")


@pytest.mark.parametrize(
    "before,after",
    [
        ('"1.1" "Speed control"', '"1.1"'),
        ('"1.1" "Speed control"', ""),
        ("Market=2", "Market=3"),
        ("Market=2", "Market=2 Market=1"),
        ("Market=2", "Market="),
        ("Market=2", "Unknown=2"),
        ("Market 1 2", "Market 1 1"),
        ("Market 1 2", "Market"),
        ("Market 1 2", "Fuel 1 2"),
        ("Engine", "1bad"),
        ("engine[2].rpm", "bad name"),
        ("+1.25E+3", "1_000"),
        ("+1.25E+3", '1\nTEXT "true"'),
        ('LANGNAME "Speed"', "LANGNAME Speed"),
        ('EINHEIT_W "rpm"', ""),
        ("FUNKTION Engine", 'FUNKTION "Engine"'),
        ("DISPLAYNAME RPM", "DISPLAYNAME bad name"),
        ("MODULKOPF Project", "MODULKOPF"),
        ("VARIANTENKODIERUNG", "VARIANTENKODIERUNG junk"),
    ],
)
def test_invalid(before, after):
    with pytest.raises(d.DcmError):
        d.loads(SOURCE.replace(before, after), strict="spec")


@pytest.mark.parametrize(
    "kind,body",
    [
        ("FESTWERT A", 'TEXT "yes"'),
        ("FESTWERTEBLOCK A 2", 'TEXT "true" "false"'),
        ("FESTWERTEBLOCK A 2 @ 2", 'TEXT "true" "false"\nTEXT "false" "true"'),
        ("FESTWERTEBLOCK A 2 @ 1", "WERT 1 2"),
        ("FESTWERTEBLOCK A 2 @ 2", "WERT 1 2\nWERT 3 4"),
    ],
)
def test_values(kind, body):
    source = HEADER + kind + '\nLANGNAME ""\nEINHEIT_W ""\n' + body + "\nEND\n"
    doc = d.loads(source, strict="spec")
    assert d.loads(d.dumps(doc, mode="canonical"), strict="spec") == doc


@pytest.mark.parametrize(
    "body",
    [
        'FESTWERTEBLOCK A 2 @ 1\nLANGNAME ""\nEINHEIT_W ""\nWERT 1\nWERT 2',
        'KENNLINIE A 1\nLANGNAME ""\nEINHEIT_X ""\nEINHEIT_W ""\nWERT 1\nST/X 2',
        'FESTWERT A\nEINHEIT_W ""\nLANGNAME ""\nWERT 1',
        'FESTWERT A\nLANGNAME ""\nVAR Fuel=Gas\nEINHEIT_W ""\nWERT 1',
        'FESTWERT A\nLANGNAME ""\nEINHEIT_W ""\nTEXT bare',
    ],
)
def test_invalid_payload(body):
    with pytest.raises(d.DcmError):
        d.loads(HEADER + body + "\nEND\n", strict="spec")


def test_cli(tmp_path):
    path = tmp_path / "input.dcm"
    path.write_text(SOURCE)
    assert main(["validate", str(path), "--spec"]) == 0
    path.write_text(SOURCE.replace("Market=2", "Market=7"))
    assert main(["validate", str(path), "--spec"]) != 0


def test_add_function_and_merge_metadata():
    doc = d.loads(SOURCE, strict="spec")
    doc.add(d.Function("Second", "1", "extra"))
    saved = d.dumps(doc)
    assert saved.count("FUNKTIONEN") == 1
    assert d.loads(saved, strict="spec") == doc
    extra = d.loads(HEADER + 'MODULKOPF Release "R1"\n', strict="spec")
    merged = doc.merge(extra)
    assert "MODULKOPF Release" in doc.compare(merged).added
    assert d.loads(d.dumps(merged), strict="spec") == merged


def test_multiple_assignments_and_escapes():
    parser = d.DcmParser()
    assert parser.parse_variant("VAR A=1 B=2") == {"A": 1, "B": 2}
    assert parser.parse_variant(r'VAR A = "1" B="text = \"x\"" C=1E-2') == {
        "A": "1",
        "B": 'text = "x"',
        "C": 0.01,
    }


def test_full_spec_vs_compatibility():
    minimal = HEADER + "FESTWERT A\nWERT 1\nEND\n"
    doc = d.loads(minimal, strict=True)
    assert doc.validate(spec=True)
    doc["A"].description = ""
    doc["A"].unit = ""
    assert not doc.validate(spec=True)
    assert d.loads(d.dumps(doc), strict="spec") == doc
