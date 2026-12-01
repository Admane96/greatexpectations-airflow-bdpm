"""The raw files: integrity of the reference and file-level defects (encoding, line endings, fields)."""

from pathlib import Path

import pytest

from bdpm.extract import reference_snapshot, sha256_of
from bdpm.fileformat import decode, parse_lines, profile_file, split_lines
from bdpm.run import step_check_files
from bdpm.sources import BY_TABLE, FILES, REFERENCE_SHA256

# What the reference files really look like (the official description does not say).
EXPECTED_FORMAT = {
    "CIS_bdpm.txt": ("cp1252", "CRLF"),
    "CIS_CIP_bdpm.txt": ("utf-8", "LF"),
    "CIS_COMPO_bdpm.txt": ("cp1252", "CRLF"),
    "CIS_HAS_SMR_bdpm.txt": ("cp1252", "CRLF"),
    "CIS_HAS_ASMR_bdpm.txt": ("cp1252", "CRLF"),
    "HAS_LiensPageCT_bdpm.txt": ("utf-8", "CRLF"),
    "CIS_GENER_bdpm.txt": ("cp1252", "CRLF"),
    "CIS_CPD_bdpm.txt": ("cp1252", "CRLF"),
    "CIS_CIP_Dispo_Spec.txt": ("cp1252", "CRLF"),
    "CIS_MITM.txt": ("cp1252", "CRLF"),
}


@pytest.fixture(scope="module")
def folder() -> Path:
    return reference_snapshot()


@pytest.mark.parametrize("name", sorted(REFERENCE_SHA256))
def test_reference_file_is_unchanged(folder, name):
    """SHA-256: the reference is exactly the file downloaded from the official website."""
    assert sha256_of(folder / name) == REFERENCE_SHA256[name]


@pytest.mark.parametrize("source", FILES, ids=[f.file for f in FILES])
def test_file_format_is_the_known_one(folder, source):
    """Encoding and line endings differ from file to file: they are pinned, so a change is detected."""
    profile = profile_file(folder / source.file, source)
    assert (profile.encoding, profile.line_ending) == EXPECTED_FORMAT[source.file]
    assert not profile.has_bom


@pytest.mark.parametrize(
    "source",
    [f for f in FILES if f.table != "conditions_prescription"],
    ids=[f.file for f in FILES if f.table != "conditions_prescription"],
)
def test_every_line_has_the_documented_number_of_fields(folder, source):
    profile = profile_file(folder / source.file, source)
    assert profile.rows_with_wrong_field_count == 0, profile.field_counts


def test_known_defect_prescription_file_has_three_broken_lines(folder):
    """Characterization: 3 conditions end with an extra carriage return, which creates 3 fake lines."""
    profile = profile_file(folder / "CIS_CPD_bdpm.txt", BY_TABLE["conditions_prescription"])
    assert profile.rows_with_wrong_field_count == 3
    assert profile.bad_rows == [28001, 28003, 28005]


def test_known_defect_mitm_file_has_no_final_end_of_line(folder):
    """Characterization: the last line of CIS_MITM.txt is not terminated, unlike every other file."""
    profiles = {f.file: profile_file(folder / f.file, f) for f in FILES}
    assert [name for name, p in profiles.items() if not p.ends_with_newline] == ["CIS_MITM.txt"]


def test_accents_are_read_correctly_in_every_encoding(folder):
    """ "comprimé" must stay "comprimé" whatever the encoding of the file (no "comprimÃ©")."""
    for name in ("CIS_bdpm.txt", "CIS_CIP_bdpm.txt"):
        text, _ = decode((folder / name).read_bytes())
        assert "comprimé" in text
        assert "Ã©" not in text


# ---------------------------------------------------------------- unit tests of the readers
def test_decode_prefers_utf8_then_falls_back_to_windows_1252():
    assert decode("é".encode()) == ("é", "utf-8")
    assert decode("é".encode("cp1252")) == ("é", "cp1252")


def test_split_lines_handles_windows_and_unix_endings_and_a_missing_last_one():
    assert split_lines("a\r\nb\r\n") == ["a", "b"]
    assert split_lines("a\nb") == ["a", "b"]


def test_short_lines_are_padded_and_their_real_field_count_kept():
    rows = list(parse_lines("1\tx\n2\n", width=2))
    assert rows == [(1, 2, ["1", "x"]), (2, 1, ["2", None])]


# ---------------------------------------------------------------- format drift
def test_a_change_of_encoding_is_reported_as_an_alert(folder, tmp_path):
    """Monitoring: if the provider re-encodes a file (here CIS_bdpm.txt in UTF-8), the run raises an alert."""
    for f in FILES:
        (tmp_path / f.file).write_bytes((folder / f.file).read_bytes())
    text, _ = decode((folder / "CIS_bdpm.txt").read_bytes())
    (tmp_path / "CIS_bdpm.txt").write_bytes(text.encode("utf-8"))
    result = step_check_files("live-test", str(tmp_path))
    assert "CIS_bdpm.txt: encoding changed from cp1252 to utf-8" in result["alerts"]
