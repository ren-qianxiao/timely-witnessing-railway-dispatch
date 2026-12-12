"""Extract co-observed LTE coverage from bounded slices of Ofcom's public CSV."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timedelta
import hashlib
import io
from itertools import combinations
import json
from math import isfinite
from pathlib import Path
import time

import requests

from rail_trace_replay import ROOT


URL = "https://static.ofcom.org.uk/static/research/connected-nations2019/lte-jun18tojun19-yt.csv"
LENGTH = 2_328_193_875
ETAG = '"8ac56b53-652f2088a9ffa"'
CHUNKS = 24
CHUNK_LENGTH = 2_000_000
OPERATORS = ("EE", "O2", "Three", "Vodafone")
OUTPUT = ROOT / "journal_jcte" / "evidence"
RAW = ROOT / "ofcom_slices"


def ranges():
    return tuple((i, (2*i+1)*LENGTH//(2*CHUNKS) - CHUNK_LENGTH//2, CHUNK_LENGTH)
                 for i in range(CHUNKS))


def fetch(start, length):
    end = start + length - 1
    headers = {"Range": f"bytes={start}-{end}", "If-Match": ETAG, "Accept-Encoding": "identity"}
    for attempt in range(3):
        try:
            with requests.get(URL, headers=headers, stream=True, timeout=(12, 35)) as response:
                response.raise_for_status()
                if (response.status_code != 206 or response.headers.get("ETag") != ETAG or
                        response.headers.get("Content-Range") != f"bytes {start}-{end}/{LENGTH}"):
                    raise ValueError("Source range, size, or version mismatch")
                content = response.content
                if len(content) != length:
                    raise ValueError("Incomplete range")
                return content
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(2 * (attempt+1))
    raise RuntimeError("Unreachable download state")


def load_piece(spec, *, check_hash=None):
    chunk, start, length = spec
    path = RAW / f"ofcom_{chunk:02d}.csvpart"
    cached = path.read_bytes() if path.exists() else b""
    content = cached if len(cached) == length else fetch(start, length)
    fingerprint = hashlib.sha256(content).hexdigest()
    if check_hash is not None and fingerprint != check_hash:
        raise ValueError(f"Ofcom slice hash differs for {chunk}")
    if not cached or len(cached) != length:
        path.write_bytes(content)
    meta = dict(chunk=chunk, start_byte=start, length=length, sha256=fingerprint)
    return meta, content


def observations(content, fieldnames):
    """Use each train/time pair's best measured calibrated LTE signal per operator."""
    first_break = content.index(b"\n")
    last_break = content.rindex(b"\n")
    text = content[first_break+1:last_break+1].decode("utf-8")
    seen = defaultdict(dict)
    stats = Counter()
    for row in csv.DictReader(io.StringIO(text), fieldnames=fieldnames):
        stats["source_rows"] += 1
        operator = row["operator"]
        try:
            time_text = row["datetime"]
            signal = float(row["cal_rsrp"])
            stamp = datetime.fromisoformat(time_text)
        except (ValueError, TypeError):
            stats["excluded"] += 1
            continue
        if operator not in OPERATORS or not isfinite(signal) or not -170 <= signal <= -30:
            stats["excluded"] += 1
            continue
        token = row["train"], stamp
        by_operator = seen[token]
        by_operator[operator] = max(by_operator.get(operator, -171), signal)
    stats["train_timestamps"] = len(seen)
    return seen, stats


def generate(chunk, seen, widths):
    records = []
    for width in widths:
        by_pair = defaultdict(list)
        for (train, stamp), signals in seen.items():
            start = stamp.replace(second=stamp.second//width*width, microsecond=0)
            for a,b in combinations(OPERATORS, 2):
                if a in signals and b in signals:
                    by_pair[(train, a, b, start)].append((signals[a],signals[b]))
        ranges_by_train = defaultdict(list)
        for train, _, _, start in by_pair:
            ranges_by_train[train].append(start)
        edges = {train: {min(ts), max(ts)} for train, ts in ranges_by_train.items()}
        for (train, a, b, start), samples in sorted(by_pair.items()):
            if len(samples) < 3 or start in edges[train]:
                continue
            record = dict(chunk=chunk, train=train, operator_a=a, operator_b=b, interval_seconds=width,
                          start=start.isoformat(), end=(start+timedelta(seconds=width)).isoformat(),
                          paired_timestamps=len(samples))
            for threshold in (-100, -105, -110):
                record[f"a_{threshold}"] = sum(x >= threshold for x,_ in samples)
                record[f"b_{threshold}"] = sum(y >= threshold for _,y in samples)
            records.append(record)
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    RAW.mkdir(exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    manifest = OUTPUT / "ofcom_slice_manifest.json"
    prior = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else None
    checks = {row["chunk"]:row["sha256"] for row in prior["slices"]} if prior else {}
    header = fetch(0, 8192).splitlines()[0].decode("utf-8-sig")
    columns = next(csv.reader([header]))
    meta = []
    records = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = [pool.submit(load_piece, spec, check_hash=checks.get(spec[0])) for spec in ranges()]
        for task in jobs:
            source, content = task.result()
            seen, stats = observations(content, columns)
            bins = generate(source["chunk"], seen, (30, 60))
            print(source["chunk"], stats, "paired bins", len(bins), flush=True)
            meta.append({**source, **stats, "paired_bins":len(bins)})
            records.extend(bins)
    with (OUTPUT/"ofcom_paired_coverage.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    manifest.write_text(json.dumps(dict(url=URL, etag=ETAG, total_bytes=LENGTH, header=columns,
                                        slices=meta), indent=2)+"\n", encoding="utf-8")
    print("Paired observation bins:", len(records), flush=True)


if __name__ == "__main__":
    main()
