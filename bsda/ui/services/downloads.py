"""Encode allowlisted downloads in memory without server files or external JS."""

import csv
from html import escape
import io
import json
from pathlib import Path
import re

from plotly.offline import get_plotlyjs

from ...schema import NOTICE

PLOTLY_NOTICE = Path(__file__).resolve().parents[1] / "assets" / "PLOTLY_JS_LICENSE.txt"
DATA_RIGHTS = ("Original BSDA synthetic data: copyright (c) 2026 John Patrick D. Panoy; all rights reserved. "
               "Download availability does not grant a general right to redistribute. "
               "Boundary geometry and third-party software retain their separate licenses.")


def filename(stem, extension):
    if extension not in ("csv", "json", "html", "png"):
        raise ValueError("Unsupported export type")
    tag = re.sub(r"[^a-z0-9_-]+", "-", stem.lower(), flags=re.ASCII).strip("-_")[:64]
    return f"bsda-synthetic-{tag or 'export'}.{extension}"


def csv_cell(value):
    if isinstance(value, str) and (value.startswith(("\t", "\r", "\n")) or
                                   value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠"))):
        return "'" + value
    return value


def csv_bytes(rows, fields, metadata):
    fields = tuple(fields)
    meta = {f"bsda_{k}": json.dumps(v, ensure_ascii=False, allow_nan=False) if isinstance(v, (dict, list, tuple))
            else v for k, v in metadata.items()}
    meta["bsda_notice"] = NOTICE
    meta["bsda_data_rights"] = DATA_RIGHTS
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow((*fields, *meta))
    for row in rows:
        writer.writerow([csv_cell(v) for v in (*(row.get(f) for f in fields), *meta.values())])
    return stream.getvalue().encode("utf-8-sig")


def json_bytes(rows, metadata):
    return json.dumps({"notice": NOTICE, "data_rights": DATA_RIGHTS, "metadata": metadata, "records": rows},
                      ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8")


def chart_html(fig, title, metadata):
    """Only application-built figures are accepted by callers."""
    details = escape(json.dumps(metadata, ensure_ascii=False, allow_nan=False, indent=2))
    plotly_notice = escape(PLOTLY_NOTICE.read_text(encoding="utf-8"))
    markup = fig.to_html(full_html=False, include_plotlyjs=False, div_id="bsda-export",
                         config={"displaylogo": False, "responsive": True})
    return (f'<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            'script-src \'unsafe-inline\' \'unsafe-eval\'; style-src \'unsafe-inline\'; '
            'img-src data: blob:; connect-src \'none\'">'
            f'<title>{escape(title)}</title><style>body{{font-family:system-ui;margin:1rem}}'
            f'pre{{white-space:pre-wrap;overflow-wrap:anywhere}}</style><body><h1>{escape(title)}</h1>'
            f'<p>{escape(NOTICE)}</p><p>{escape(DATA_RIGHTS)}</p><script>{get_plotlyjs()}</script>{markup}'
            f'<details><summary>Units and provenance</summary><pre>{details}</pre></details>'
            f'<details><summary>Plotly.js license</summary><pre>{plotly_notice}</pre></details></body></html>').encode("utf-8")
