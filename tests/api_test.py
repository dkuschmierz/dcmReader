import io
import json
from pathlib import Path

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

import dcmReader as d
from dcmReader.__main__ import main

HEADER = "KONSERVIERUNG_FORMAT 2.0\n"
SAMPLE = Path(__file__).with_name("Sample.dcm")


def test_preserve_and_canonical():
    src = (
        HEADER + '! test\nFESTWERT B\n FUNKTION "B"\n LANGNAME "A"\n WERT 2\n FUTURE x\nEND\n'
        "KENNLINIE C 1\n ST/X 0\n WERT 2\nEND\n"
        'FESTWERT A\n FUNKTION "A"\n LANGNAME "Z"\n WERT 1\nEND'
    )
    doc = d.loads(src)
    assert d.dumps(doc) == src
    doc["C"].values[0] = 42
    edited = d.dumps(doc)
    assert edited.index("FESTWERT B") < edited.index("KENNLINIE C") < edited.index("FESTWERT A")
    assert "FUTURE x" in edited and d.loads(edited)["C"].values[0] == 42
    canonical = d.dumps(doc, mode="canonical")
    assert canonical.index("FESTWERT A") < canonical.index("FESTWERT B")


@pytest.mark.parametrize("mode", ["preserve", "canonical"])
@pytest.mark.parametrize("name", ['""', '"   "', '" Count "', r'"\"Count\""', "Count"])
def test_display_name_round_trip(name, mode):
    source = HEADER + f"FESTWERT A\n DISPLAYNAME {name}\n WERT 1\nEND\n"
    doc = d.loads(source, strict=True)
    if mode == "preserve":
        assert d.dumps(doc) == source
        doc["A"].value = 2

    saved = d.dumps(doc, mode=mode)
    entry = d.loads(saved, strict=True)["A"]
    assert entry.display_name == doc["A"].display_name
    assert entry.value == doc["A"].value
    assert any(line.split(maxsplit=1) == ["DISPLAYNAME", name] for line in saved.splitlines())


def test_document():
    doc = d.load(SAMPLE, strict=True)
    assert doc == d.loads(d.dumps(doc, mode="canonical"))
    assert doc["valueParameter"] is doc.get("valueParameter")
    assert doc.get("missing") is None
    assert len(doc.find("*Parameter")) == 2
    assert len(doc.filter(function="ParameterFunction")) == 2
    assert len(doc.maps) == len(doc.curves) == 3
    assert list(doc.items())[0][0] == "valueParameter"
    assert list(d.load(SAMPLE, include=["value*"]).keys()) == ["valueParameter"]
    assert [e.name for e in d.iter_entries(SAMPLE, include="value*")] == ["valueParameter"]


def test_failed_read(tmp_path):
    p = tmp_path / "a.dcm"
    reader = d.DcmReader()
    p.write_text(HEADER + "FESTWERT A\nWERT 1\nEND\nFESTWERT B\nWERT error\nEND")
    with pytest.raises(d.DcmParseError, match="a.dcm:6 B"):
        reader.read(p)
    assert not reader.get_parameters()
    p.write_text(HEADER + "FESTWERT A\nWERT 1\nEND\n")
    reader.read(p)
    reader.read(p)
    assert len(reader.get_parameters()) == 2


@pytest.mark.parametrize("text", ["", "! empty", "invalid", "KONSERVIERUNG_FORMAT x2.0", "KONSERVIERUNG_FORMAT 3.0"])
def test_format(text):
    with pytest.raises(d.DcmUnsupportedFormatError):
        d.loads(text, strict=True)


@pytest.mark.parametrize("payload", ["WERT nan", "WERT inf", "WERT 1e999", "WERT 1e-999", 'TEXT "x', "WERT"])
def test_numbers(payload):
    with pytest.raises(d.DcmParseError):
        d.loads(HEADER + f"FESTWERT A\n{payload}\nEND")


@pytest.mark.parametrize(
    "body",
    [
        "FESTWERT A\nEND",
        "FESTWERT A\nWERT 1\nWERT 2\nEND",
        "KENNLINIE C 2\nST/X 1\nWERT 2\nEND",
        "VENDOR NEW",
        "FESTWERT X\nFUNKTION Missing\nWERT 1\nEND",
    ],
)
def test_validation(body):
    assert d.loads(HEADER + body).validate()
    with pytest.raises(d.DcmValidationError):
        d.loads(HEADER + body, strict=True)


def test_truncated():
    with pytest.raises(d.DcmParseError, match="Missing END"):
        d.loads(HEADER + "FESTWERT A\nWERT 1")


def test_duplicate():
    doc = d.DcmDocument([d.Parameter("A", 1), d.Parameter("A", 2)])
    assert len(doc.get_all("A")) == 2
    with pytest.raises(d.DcmDuplicateNameError):
        doc["A"]
    with pytest.raises(d.DcmDuplicateNameError):
        doc.validate(True)


def test_exact():
    for value in (2**53 + 1, 2**63 - 1, 2**64 - 1, -(2**63)):
        doc = d.loads(HEADER + f"FESTWERT A\nWERT {value}e0\nEND")
        assert doc["A"].value == value
        assert d.loads(d.dumps(doc, mode="canonical"))["A"].value == value


@given(st.integers())
def test_integer(value):
    assert d.loads(d.dumps([d.Parameter("a", value)]))["a"].value == value


@given(st.text(alphabet='äabc 123"\\'))
def test_text(value):
    doc = d.DcmDocument([d.TextString("t", text=value, description=value, variants={"v": value})])
    assert d.loads(d.dumps(doc), strict=True) == doc


def test_programmatic():
    doc = d.DcmDocument()
    doc.add(d.Parameter("IdleSpeed", value=800, unit="rpm"))
    doc.add(d.Curve("Torque", x=[0, 1], values=[0, 10], unit="Nm"))
    doc.add(d.Map("Table", x=[0, 1], y=[0, 1], values=[[1, 2], [3, 4]]))
    doc.add(d.Block("Block", values=[1, "x"]))
    doc.add(d.Distribution("Dist", x=[1, 2]))
    doc.add(d.Function("f", "1.0", "hello"))
    assert d.loads(d.dumps(doc), strict=True) == doc
    assert doc["Torque"].interpolate(0.5) == 5
    assert doc["Table"].dims == ("y", "x")
    assert doc["Table"].size == 4
    with pytest.raises(ValueError):
        doc["Torque"].interpolate(10)
    with pytest.raises(ValueError):
        d.Curve("x", x=[1, 1], values=[1, 2]).interpolate(1)


def test_merge():
    a = d.loads(d.dumps([d.Parameter("a", 1), d.Parameter("b", 2)]))
    b = d.DcmDocument([d.Parameter("a", 1.01), d.Parameter("c", 3)])
    diff = a.compare(b)
    assert diff.modified == {"a": {"values"}}
    assert "b" in diff.removed and "c" in diff.added
    assert "a" in a.compare(b, atol=0.02).unchanged
    with pytest.raises(d.DcmDuplicateNameError):
        a.merge(b)
    assert a.merge(b, conflict="keep")["a"].value == 1
    merged = a.merge(b, conflict="replace")
    assert d.loads(d.dumps(merged))["a"].value == 1.01
    assert a["a"].value == 1


def test_stream_and_encoding(tmp_path):
    doc = d.DcmDocument([d.Parameter("a", text="größe")])
    file = tmp_path / "out.dcm"
    d.dump(doc, file, encoding="cp1252")
    assert d.load(file, encoding="cp1252") == doc
    stream = io.StringIO()
    d.dump(doc, stream)
    stream.seek(0)
    assert d.load(stream) == doc and not stream.closed
    doc["a"].text = "bad\nline"
    with pytest.raises(d.DcmSerializationError):
        d.dump(doc, file)
    assert d.load(file, encoding="cp1252")["a"].text == "größe"


def test_cli(tmp_path, capsys):
    path = str(SAMPLE)
    assert main(["info", path, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["map"] == 3
    for cmd in (
        ["list", path, "--type", "map"],
        ["validate", path, "--strict"],
        ["show", path, "valueParameter"],
        ["diff", path, path],
        ["sort", path, "-o", str(tmp_path / "out.dcm")],
        ["export", path, "-o", str(tmp_path / "data.csv")],
    ):
        assert main(cmd) == 0
    assert "valueParameter" in (tmp_path / "data.csv").read_text(encoding="utf-8")


def test_optional(tmp_path):
    for package in ("xarray", "pandas", "scipy", "openpyxl"):
        pytest.importorskip(package)
    table = d.Map("a", x=[0, 1], y=[0, 1], values=[[0, 1], [2, 3]])
    assert table.interpolate(0.5, 0.5) == 1.5
    np.testing.assert_array_equal(table.to_dataframe().values, table.values)
    assert table.to_xarray().dims == ("y", "x")
    assert main(["export", str(SAMPLE), "-o", str(tmp_path / "data.xlsx")]) == 0


def test_rename_and_typed_collections():
    doc = d.DcmDocument([d.FixedCurve("c", x=[1], values=[1]), d.GroupMap("m", x=[1], y=[1], values=[[1]])])
    curves = doc.curves
    doc["c"].name = "renamed"
    assert doc["renamed"] is curves["renamed"]
    assert "c" not in doc
    assert doc == d.loads(d.dumps(doc), strict=True)


def test_preserve_crlf_and_unknowns():
    source = "! header\r\nKONSERVIERUNG_FORMAT 3.0\r\nVENDOR X\r\n KEY 1\r\nEND\r\nFESTWERT A\r\n WERT 2\r\nEND"
    doc = d.loads(source)
    assert d.dumps(doc) == source
    doc["A"].value = 3
    assert d.dumps(doc).startswith(source.split("FESTWERT")[0])
    assert d.loads(d.dumps(doc))["A"].value == 3


def test_matrix_and_textstring():
    doc = d.loads(
        HEADER + 'TEXTSTRING Msg\nTEXT "one "\nTEXT "two"\nEND\nFESTWERTEBLOCK X 2 @ 1\n WERT 1 2\nEND', strict=True
    )
    assert doc["Msg"].text == "one two"
    assert doc["X"].shape == (1, 2)
    assert d.loads(d.dumps(doc, mode="canonical")) == doc


@pytest.mark.parametrize(
    "dimensions, rows, index, expected",
    [
        ("2", 'TEXT "true" "true"', 1, ["true", "false"]),
        ("1 @ 2", 'TEXT "true"\nTEXT "true"', (1, 0), [["true"], ["false"]]),
    ],
)
def test_edit_longer_block_text(dimensions, rows, index, expected):
    doc = d.loads(HEADER + f"FESTWERTEBLOCK Flags {dimensions}\n{rows}\nEND\n", strict=True)
    doc["Flags"].values[index] = "false"
    assert doc["Flags"].values.tolist() == expected
    saved = d.loads(d.dumps(doc), strict=True)
    assert saved["Flags"].values.tolist() == expected


def test_comparison_summary():
    old = d.DcmDocument([d.Curve("C", x=[1, 2], values=[1, 2], unit="Nm")])
    new = d.DcmDocument([d.Curve("C", x=[1, 2], values=[3, 2], unit="Nm")])
    assert "Changed cells: 1/2, maximum delta: 2 Nm" in old.compare(new).summary()
    new["C"].x[0] = 0
    diff = old.compare(new)
    assert "coordinates" in diff.modified["C"]
    assert "Changed cells" not in diff.summary()


def test_ragged_validation():
    block = d.Block("bad", values=[[1, 2], [3]])
    with pytest.raises(d.DcmDimensionError):
        d.DcmDocument([block]).validate(True)


def test_json_status(tmp_path, capsys):
    bad = tmp_path / "invalid.dcm"
    bad.write_text(HEADER + "FESTWERT A\nEND")
    assert main(["validate", str(bad), "--json"]) == 1
    assert "A:" in json.loads(capsys.readouterr().out)[0]
    assert main(["show", str(bad), "missing", "--json"]) == 2
    assert "error" in json.loads(capsys.readouterr().err)
    assert main(["diff", str(SAMPLE), str(bad), "--json"]) == 1
    assert "A" in json.loads(capsys.readouterr().out)["added"]


def test_plots():
    mpl = pytest.importorskip("matplotlib")
    pytest.importorskip("xarray")
    mpl.use("Agg")
    import matplotlib.pyplot as plt

    d.Curve("C", x=[1, 2], values=[1, 2]).plot()
    plt.close("all")
