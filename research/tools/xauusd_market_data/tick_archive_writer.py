"""Verified streaming writer for HFM LIVE XAUUSD tick archive objects.

The function is designed to be passed directly to source_admission.apply_snapshot
or reconcile_quarantine. It writes occurrence quality and typed facts through
DuckDB Appenders on the caller's open transaction; it never commits or advances
a checkpoint itself.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import os
import stat
import zlib
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO

import duckdb

from archive_catalogue import safe_join, source_object_id
from csv_records import read_csv_records
from source_admission import FactWriteContext, FactWriteResult
from tick_fact_storage import (
    EXPECTED_SYMBOL,
    TICK_FACT_BATCH_SIZE if False else TICK_V1_HEADERS,
)
