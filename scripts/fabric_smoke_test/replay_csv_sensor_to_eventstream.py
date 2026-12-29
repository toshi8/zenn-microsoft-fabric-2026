"""Zero-pandas lightweight CSV sensor replay to Fabric Eventstream custom endpoint.

Usage (dry-run, zero external packages required):
    python3 scripts/fabric_smoke_test/replay_csv_sensor_to_eventstream.py \
        --file data/contoso-coffee-dummy-data/data/02_manufacturing_iot/sensor_readings/sensor_readings_2026-09.csv \
        --equipment CHL-01 --start "2026-09-20 09:00" --limit 5 --retime --dry-run
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime, timezone


FLOAT_COLS = {"temperature_c", "vibration_mm_s", "current_a", "pressure_kpa", "speed_rpm"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--start", default=None)
    ap.add_argument("--equipment", default=None, help="Comma-separated equipment IDs, e.g. CHL-01,GRD-01")
    ap.add_argument("--speed", type=float, default=60.0, help="Events per real second")
    ap.add_argument("--limit", type=int, default=10, help="Max events to send (0 = all)")
    ap.add_argument("--retime", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    eq_filter = set(args.equipment.split(",")) if args.equipment else None
    producer = None
    if not args.dry_run:
        conn = os.environ.get("EVENTSTREAM_CONNECTION_STRING")
        if not conn:
            sys.exit("ERROR: EVENTSTREAM_CONNECTION_STRING is not set (or pass --dry-run)")
        from azure.eventhub import EventData, EventHubProducerClient

        producer = EventHubProducerClient.from_connection_string(conn)

    sent = 0
    with open(args.file, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if args.start and row["timestamp"] < args.start:
                continue
            if eq_filter and row["equipment_id"] not in eq_filter:
                continue
            rec: dict[str, object] = {}
            for k, v in row.items():
                if v == "" or v is None:
                    rec[k] = None
                elif k in FLOAT_COLS:
                    rec[k] = float(v)
                else:
                    rec[k] = v
            if args.retime:
                rec["source_timestamp"] = rec["timestamp"]
                rec["timestamp"] = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

            payload = json.dumps(rec, ensure_ascii=False)
            if args.dry_run:
                print(payload)
            else:
                batch = producer.create_batch()
                batch.add(EventData(payload))
                producer.send_batch(batch)
            sent += 1
            if args.limit and sent >= args.limit:
                break
            if args.speed > 0 and not args.dry_run:
                time.sleep(1.0 / args.speed)

    if producer:
        producer.close()
    print(f"Processed {sent} sensor events.", file=sys.stderr)


if __name__ == "__main__":
    main()
