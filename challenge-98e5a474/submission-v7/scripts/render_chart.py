#!/usr/bin/env python3
"""Render a source-data chart to editable SVG plus PNG/PDF previews.

Reads observations directly from CSV; never imputes, aggregates, normalizes or
invents values. Supports an optional series column, numeric or categorical x,
and an optional error column. A mapping JSON links every plotted point/bar to
its original CSV line, series, colour and marker.

Usage:
  python3 render_chart.py --csv data.csv --x time --y response --series group \
    --kind line --title "Measured response" --xlabel "Time (h)" \
    --ylabel "Response (unit)" --source "source.pdf, Table 2" \
    --out /app/output/figure03
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import sys
import html
sys.dont_write_bytecode=True
from pathlib import Path

COLORS = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000"]
MARKERS = ["o", "s", "^", "D", "v", "P", "X"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def number(value: str, column: str, line: int) -> float:
    try:
        result = float(value)
    except ValueError as exc:
        raise ValueError(f"Non-numeric {column!r} at CSV line {line}: {value!r}") from exc
    if not math.isfinite(result):
        raise ValueError(f"Non-finite {column!r} at CSV line {line}")
    return result


def read_data(args) -> tuple[list[dict], list[str]]:
    path = args.csv
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = [args.x, args.y] + ([args.series] if args.series else []) + ([args.error] if args.error else [])
        if not reader.fieldnames:
            raise ValueError("CSV has no header")
        missing = [name for name in required if name not in reader.fieldnames]
        if missing:
            raise ValueError(f"CSV lacks required columns: {missing}; available: {reader.fieldnames}")
        rows: list[dict] = []
        series_order: list[str] = []
        previous_line=1
        for record_number, raw in enumerate(reader, 1):
            line=previous_line+1;line_end=reader.line_num;previous_line=line_end
            for name in required:
                if not (raw.get(name) or "").strip():
                    raise ValueError(f"Missing {name!r} at CSV line {line}; no imputation is performed")
            x_raw = raw[args.x].strip()
            y_raw = raw[args.y].strip()
            error_raw = raw[args.error].strip() if args.error else None
            series = raw[args.series].strip() if args.series else args.y
            if series not in series_order:
                series_order.append(series)
            rows.append({
                "line": line, "line_end": line_end, "record": record_number, "x_raw": x_raw, "y_raw": y_raw, "y": number(y_raw, args.y, line),
                "series": series,
                "error_raw": error_raw,
                "error": number(error_raw, args.error, line) if args.error else None,
            })
            if rows[-1]["error"] is not None and rows[-1]["error"] < 0:
                raise ValueError(f"Negative error magnitude at CSV line {line}; error values must be non-negative")
    if not rows:
        raise ValueError("CSV contains no observations")
    if len(series_order) > len(COLORS):
        raise ValueError(f"At most {len(COLORS)} series are supported without an explicit expanded palette")
    return rows, series_order


def render_svg_chart(args, rows, series_order, numeric_x, x_values, categories):
    from export_svg import export_all
    W,H=args.width_mm,args.height_mm
    if W<100 or H<75: raise ValueError("chart canvas below 100x75mm; choose explicit legible dimensions")
    left,top,right,bottom=20,18,W-12,H-27
    if args.series: right-=max(25,min(45,max(len(s) for s in series_order)*1.6+10))
    if right-left<35: raise ValueError("legend leaves insufficient plotting area; widen chart")
    ymin=min(r["y"]-(r["error"] or 0) for r in rows); ymax=max(r["y"]+(r["error"] or 0) for r in rows)
    if args.kind=="bar": ymin=min(ymin,0);ymax=max(ymax,0)
    if ymin==ymax==0: ymax=1  # display range only; keep every observation exactly zero
    span=ymax-ymin or max(abs(ymin),1)
    if args.kind!='bar' or ymin<0:ymin-=span*0.08
    if args.kind!='bar' or ymax>0:ymax+=span*0.08
    def nice_step(span):
        raw=span/5;power=10**math.floor(math.log10(raw));return next(x*power for x in (1,2,2.5,5,10) if x*power>=raw)
    ystep=nice_step(ymax-ymin);ymin=math.floor(ymin/ystep)*ystep;ymax=math.ceil(ymax/ystep)*ystep
    rawxs=[x_values[r['x_raw']] for r in rows];xmin,xmax=min(rawxs),max(rawxs)
    pad=(0.6 if not numeric_x or args.kind=='bar' else (xmax-xmin)*0.06 or 0.5);xmin-=pad;xmax+=pad
    def px(x):return left+(x-xmin)/(xmax-xmin)*(right-left)
    def py(y):return bottom-(y-ymin)/(ymax-ymin)*(bottom-top)
    def esc(x):return html.escape(str(x),quote=True)
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}" font-family="Arial">',f'<rect width="{W}" height="{H}" fill="white"/>']
    def line(x1,y1,x2,y2,color='#333333',width=0.25):parts.append(f'<line x1="{x1:.3f}" y1="{y1:.3f}" x2="{x2:.3f}" y2="{y2:.3f}" stroke="{color}" stroke-width="{width}"/>')
    def text(x,y,t,size=2.8,anchor='middle',extra=''):parts.append(f'<text x="{x:.3f}" y="{y:.3f}" font-size="{size}" text-anchor="{anchor}" {extra}>{esc(t)}</text>')
    line(left,top,left,bottom);line(left,bottom,right,bottom)
    for i in range(round((ymax-ymin)/ystep)+1):
        value=ymin+ystep*i;y=py(value);line(left,y,right,y,'#dddddd',0.15);text(left-2,y+0.9,format(value,'.5g'),2.6,'end')
    if numeric_x:
        step=nice_step(xmax-xmin);first=math.ceil(xmin/step)*step
        for i in range(math.floor((xmax-first)/step)+1):
            value=first+step*i;x=px(value);line(x,bottom,x,bottom+1);text(x,bottom+4,format(value,'.5g'),2.6)
    else:
        for category in categories:
            x=px(x_values[category]);line(x,bottom,x,bottom+1);text(x,bottom+4,category,2.6)
    text((left+right)/2,H-11,args.xlabel,3.1);text(5,(top+bottom)/2,args.ylabel,3.1,extra=f'transform="rotate(-90 5 {(top+bottom)/2})"')
    text(W/2,7,args.title,3.6,extra='font-weight="bold"')
    mapping=[]
    def marker(x,y,index,color):
        if index%3==0:parts.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="0.85" fill="{color}"/>')
        elif index%3==1:parts.append(f'<rect x="{x-0.85:.3f}" y="{y-0.85:.3f}" width="1.7" height="1.7" fill="{color}"/>')
        else:parts.append(f'<polygon points="{x:.3f},{y-1:.3f} {x-1:.3f},{y+0.8:.3f} {x+1:.3f},{y+0.8:.3f}" fill="{color}"/>')
    for index,series in enumerate(series_order):
        selected=[r for r in rows if r['series']==series]
        if args.kind=='line':selected.sort(key=lambda r:x_values[r['x_raw']])
        color=COLORS[index]
        positions=[]
        for row in selected:
            xpos=x_values[row['x_raw']]
            if args.kind=='bar':xpos+=-0.4+0.8/len(series_order)*(index+0.5)
            x,y=px(xpos),py(row['y']);positions.append((x,y))
            parts.append(f'<g id="csv-row-{row["line"]}" data-csv-line="{row["line"]}" data-series="{esc(series)}">')
            if args.kind=='bar':
                bw=(right-left)/(xmax-xmin)*0.8/len(series_order)
                parts.append(f'<rect x="{x-bw/2:.3f}" y="{min(y,py(0)):.3f}" width="{bw:.3f}" height="{abs(y-py(0)):.3f}" fill="{color}"/>')
                if row['y']==0: text(x,y-2,'0',2.6)  # show observed zero, not an invented bar height
            else:marker(x,y,index,color)
            if row['error'] is not None:
                low,high=py(row['y']-row['error']),py(row['y']+row['error']);line(x,low,x,high,color);line(x-1,low,x+1,low,color);line(x-1,high,x+1,high,color)
            parts.append('</g>')
            mapping.append({'csv_line':row['line'],'csv_line_end':row['line_end'],'csv_record':row['record'],'x':row['x_raw'],'x_coordinate':xpos,'y_source_text':row['y_raw'],'y_plotted_numeric':row['y'],'error_source_text':row['error_raw'],'error_plotted_numeric':row['error'],'series':series,'color':color,'marker':'bar' if args.kind=='bar' else ['circle','square','triangle'][index%3],'svg_xy_mm':[x,y]})
        if args.kind=='line':
            pts=' '.join(f'{x:.3f},{y:.3f}' for x,y in positions);parts.append(f'<polyline points="{pts}" stroke="{color}" stroke-width="0.4" fill="none"/>')
        if args.series:
            y=top+index*6
            if args.kind=='bar':parts.append(f'<rect x="{right+6}" y="{y-0.8}" width="2" height="1.6" fill="{color}"/>')
            else:marker(right+7,y,index,color)
            text(right+10,y+0.9,series,2.8,'start')
    parts.append('</svg>')
    args.out.parent.mkdir(parents=True,exist_ok=True);svg=args.out.with_suffix('.svg');svg.write_text('\n'.join(parts)+'\n',encoding='utf-8')
    export=export_all(svg,args.out,['png','pdf'],args.dpi)
    report={'schema':'source-chart/v2','status':'success' if not export['errors'] else 'partial','source_csv':args.csv.name,'source_csv_sha256':sha256(args.csv),'source_reference':args.source,'kind':args.kind,'x_axis':'numeric' if numeric_x else 'categorical','observation_count':len(rows),'series':series_order,'legend_count':len(series_order) if args.series else 0,'transformations':'none; line observations sorted by x only; source values and row references retained','outputs':{'svg':svg.name,**{f:Path(v['path']).name for f,v in export['outputs'].items()}},'mapping':mapping,'export_errors':export['errors'],'runtime':{'python':sys.version.split()[0],'backend':export.get('backend')},'visual_review':'not performed'}
    args.out.with_suffix('.mapping.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--x", required=True)
    parser.add_argument("--y", required=True)
    parser.add_argument("--series")
    parser.add_argument("--error")
    parser.add_argument("--kind", required=True, choices=("scatter", "line", "bar"))
    parser.add_argument("--title", required=True)
    parser.add_argument("--xlabel", required=True, help="Include the source unit when applicable")
    parser.add_argument("--ylabel", required=True, help="Include the source unit when applicable")
    parser.add_argument("--source", required=True, help="Source file and page/table/row extraction location")
    parser.add_argument("--out", required=True, type=Path, help="Output basename without extension")
    parser.add_argument("--width-mm", type=float, default=180)
    parser.add_argument("--height-mm", type=float, default=120)
    parser.add_argument("--dpi", type=int, default=300)
    args = parser.parse_args()
    if args.dpi < 300:
        raise ValueError("Use at least 300 dpi; use 600 for line-art requirements")
    if args.width_mm <= 0 or args.height_mm <= 0:
        raise ValueError("Figure dimensions must be positive")

    rows, series_order = read_data(args)
    numeric_x = args.kind != "bar"
    x_values: dict[str, float] = {}
    if numeric_x:
        try:
            for row in rows:
                x_values[row["x_raw"]] = number(row["x_raw"], args.x, row["line"])
        except ValueError:
            # Categorical x is legitimate for categorical scatter/line plots; the
            # mapping records this choice instead of silently treating text as numbers.
            numeric_x = False
            x_values = {}
    if any(r["x_raw"].lower() in ("nan","inf","-inf","infinity","-infinity") for r in rows):raise ValueError("non-finite x is not a category")
    categories = list(dict.fromkeys(row["x_raw"] for row in rows))
    if args.kind == "bar":
        seen: set[tuple[str, str]] = set()
        for row in rows:
            key = (row["x_raw"], row["series"])
            if key in seen:
                raise ValueError(
                    f"Repeated bar category/series pair {key!r}; bars would overlap. "
                    "Use scatter/line for replicate observations or provide a source-authorized summary table."
                )
            seen.add(key)
    if not numeric_x:
        x_values = {label: float(i) for i, label in enumerate(categories)}

    report = render_svg_chart(args, rows, series_order, numeric_x, x_values, categories)
    print(json.dumps({k:v for k,v in report.items() if k != "mapping"},ensure_ascii=False,indent=2))
    return 0 if report["status"] == "success" else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, csv.Error) as exc:
        print(f"render_chart: {exc}", file=sys.stderr)
        raise SystemExit(2)
