"""Canonical logical CSV record parsing for archived research sources.

The parser preserves every logical data record, including physically blank
records. Record ordinals are independent of physical line positions.

Rows remain dict-compatible with csv.DictReader for existing consumers:
- missing cells map to None;
- surplus cells are stored under the None key;
- parser metadata lives on attributes, not mapping keys.
"""

from __future__ import annotations

import csv
from collections.abc import Iterator
from typing import Any, TextIO


class CsvRecord(dict[Any, Any]):
    """One logical CSV data record with separate source-position metadata."""

    def __init__(
        self,
        values: dict[Any, Any],
        *,
        data_record_ordinal: int,
        physical_line_start: int,
        physical_line_end: int,
        is_blank: bool,
        missing_fields: tuple[str, ...],
        surplus_fields: tuple[str, ...],
    ) -> None:
        super().__init__(values)
        self.data_record_ordinal = data_record_ordinal
        # Legacy SQLite event keys include the header as record 1.
        self.csv_record_number = data_record_ordinal + 1
        self.physical_line_start = physical_line_start
        self.physical_line_end = physical_line_end
        self.is_blank = is_blank
        self.missing_fields = missing_fields
        self.surplus_fields = surplus_fields
        self.has_missing_fields = bool(missing_fields)
        self.has_surplus_fields = bool(surplus_fields)
        self.is_well_formed = (
            not is_blank
            and not self.has_missing_fields
            and not self.has_surplus_fields
        )


def _make_record(
    headers: list[str],
    fields: list[str],
    *,
    ordinal: int,
    physical_start: int,
    physical_end: int,
) -> CsvRecord:
    is_blank = len(fields) == 0

    mapped: dict[Any, Any] = {
        header: fields[index] if index < len(fields) else None
        for index, header in enumerate(headers)
    }

    surplus = tuple(fields[len(headers):]) if len(fields) > len(headers) else ()
    if surplus:
        # Match DictReader's representation for over-wide records. Existing
        # canonical row serialization already preserves this None-key value.
        mapped[None] = list(surplus)

    missing = tuple(headers[len(fields):]) if len(fields) < len(headers) else ()

    return CsvRecord(
        mapped,
        data_record_ordinal=ordinal,
        physical_line_start=physical_start,
        physical_line_end=physical_end,
        is_blank=is_blank,
        missing_fields=missing,
        surplus_fields=surplus,
    )


def read_csv_records(
    stream: TextIO,
) -> tuple[list[str], Iterator[CsvRecord]]:
    """Read a header and return a lazy iterator over all logical data records.

    The caller owns the text stream. Open file streams with UTF-8-SIG and
    newline="" so BOM decoding and CSV newline handling remain explicit.

    csv.reader.line_num counts physical lines consumed. The logical ordinal
    advances once per parsed record, including blank records and multiline
    records.
    """
    reader = csv.reader(stream, strict=True)
    headers = next(reader, None)

    if not headers:
        return [], iter(())

    header_end_line = reader.line_num

    def records() -> Iterator[CsvRecord]:
        previous_physical_line = header_end_line

        for ordinal, fields in enumerate(reader, start=1):
            physical_end = reader.line_num
            physical_start = previous_physical_line + 1
            previous_physical_line = physical_end

            yield _make_record(
                headers,
                fields,
                ordinal=ordinal,
                physical_start=physical_start,
                physical_end=physical_end,
            )

    return list(headers), records()
