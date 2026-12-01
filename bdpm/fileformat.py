"""File-level checks: what a database cannot see once the data is loaded.

Encoding, line endings, last line, number of fields per line... These are checked on the raw
bytes, before any parsing, because a wrong guess here silently corrupts every value
(for example "comprimé" read as "comprimÃ©").
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

from bdpm.sources import SourceFile


@dataclass
class FileProfile:
    file: str
    encoding: str  # "utf-8" or "cp1252"
    has_bom: bool
    line_ending: str  # "CRLF", "LF" or "mixed"
    ends_with_newline: bool
    rows: int
    expected_fields: int
    field_counts: dict[int, int] = field(default_factory=dict)
    bad_rows: list[int] = field(default_factory=list)  # line numbers (1-based) with a wrong field count

    @property
    def rows_with_wrong_field_count(self) -> int:
        return sum(n for count, n in self.field_counts.items() if count != self.expected_fields)

    def as_dict(self) -> dict:
        data = asdict(self)
        data["rows_with_wrong_field_count"] = self.rows_with_wrong_field_count
        return data


def decode(raw: bytes) -> tuple[str, str]:
    """The BDPM mixes encodings: try UTF-8 first (strict), then Windows-1252."""
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("cp1252"), "cp1252"


def split_lines(text: str) -> list[str]:
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    return [line[:-1] if line.endswith("\r") else line for line in lines]


def parse_lines(text: str, width: int):
    """Yield (line number, fields found, fields padded to `width`) for each line.

    Short lines are padded with None (the real field count is kept, so nothing is hidden).
    An empty field means "not provided" and becomes None, so that completeness can be measured.
    """
    for number, line in enumerate(split_lines(text), start=1):
        fields = line.split("\t")
        count = len(fields)
        fields = (fields + [""] * width)[:width]
        yield number, count, [value if value != "" else None for value in fields]


def profile_file(path: Path, source: SourceFile) -> FileProfile:
    raw = path.read_bytes()
    text, encoding = decode(raw)
    crlf = raw.count(b"\r\n")
    lf = raw.count(b"\n")
    line_ending = "CRLF" if crlf == lf else "LF" if crlf == 0 else "mixed"
    lines = split_lines(text)
    counts = Counter(line.count("\t") + 1 for line in lines)
    expected = len(source.columns)
    bad = [i for i, line in enumerate(lines, start=1) if line.count("\t") + 1 != expected]
    return FileProfile(
        file=source.file,
        encoding=encoding,
        has_bom=raw.startswith(b"\xef\xbb\xbf"),
        line_ending=line_ending,
        ends_with_newline=raw.endswith(b"\n"),
        rows=len(lines),
        expected_fields=expected,
        field_counts=dict(sorted(counts.items())),
        bad_rows=bad[:20],
    )
