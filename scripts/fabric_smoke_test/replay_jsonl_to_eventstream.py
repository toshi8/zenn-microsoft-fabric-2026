"""Replay JSON Lines (08_app_logs or 06_customer_support) to a Fabric Eventstream custom endpoint.

Usage (dry-run without Azure/Fabric credentials):
    python3 scripts/fabric_smoke_test/replay_jsonl_to_eventstream.py \
        --file data/contoso-coffee-dummy-data/data/08_app_logs/events/app_events_2026-09-20.jsonl \
        --limit 5 --retime --dry-run

Usage (live send to Fabric Eventstream Custom Endpoint):
    export EVENTSTREAM_CONNECTION_STRING="Endpoint=sb://...;SharedAccessKeyName=...;SharedAccessKey=...;EntityPath=..."
    python3 scripts/fabric_smoke_test/replay_jsonl_to_eventstream.py \
        --file data/contoso-coffee-dummy-data/data/08_app_logs/events/app_events_2026-09-20.jsonl \
        --limit 50 --speed 20 --retime
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True, help="Path to .jsonl file")
    ap.add_argument("--limit", type=int, default=10, help="Max events to send (0 = all)")
    ap.add_argument("--speed", type=float, default=20.0, help="Events per second")
    ap.add_argument("--retime", action="store_true", help="Stamp current ISO timestamp into ingested_at")
    ap.add_argument("--dry-run", action="store_true", help="Print normalized JSON events without sending")
    args = ap.parse_args()

    producer = None
    if not args.dry_run:
        conn = os.environ.get("EVENTSTREAM_CONNECTION_STRING")
        if not conn:
            sys.exit("ERROR: EVENTSTREAM_CONNECTION_STRING is not set (or pass --dry-run)")
        from azure.eventhub import EventData, EventHubProducerClient

        producer = EventHubProducerClient.from_connection_string(conn)

    sent = 0
    with open(args.file, encoding="utf-8") as f:
        for line in f:
            if args.limit and sent >= args.limit:
                break
            raw = json.loads(line)
            # Normalize v5 nested vs v4.9.3 flat schema on the fly or forward raw+envelope
            if "schema_version" in raw:
                norm = {
                    "event_id": raw.get("event_id"),
                    "schema_version": "5",
                    "event_name": raw.get("event_name"),
                    "source_timestamp": raw.get("event_timestamp"),
                    "platform": (raw.get("device") or {}).get("platform"),
                    "app_version": (raw.get("device") or {}).get("app_version"),
                    "session_id": (raw.get("session") or {}).get("session_id"),
                    "member_id_hash": (raw.get("user") or {}).get("member_id_hash"),
                    "screen_name": (raw.get("screen") or {}).get("name"),
                    "product_id": (raw.get("params") or {}).get("product_id"),
                    "order_id": (raw.get("params") or {}).get("order_id"),
                    "error_code": (raw.get("params") or {}).get("error_code"),
                    "error_message": (raw.get("params") or {}).get("error_message"),
                }
            elif "eventId" in raw:
                norm = {
                    "event_id": raw.get("eventId"),
                    "schema_version": "4.9.3",
                    "event_name": raw.get("name"),
                    "source_timestamp": raw.get("ts"),
                    "platform": raw.get("os"),
                    "app_version": raw.get("appVer"),
                    "session_id": raw.get("sid"),
                    "member_id_hash": raw.get("memberHash"),
                    "screen_name": raw.get("screenName"),
                    "product_id": raw.get("itemId"),
                    "order_id": raw.get("orderNo"),
                    "error_code": raw.get("err"),
                    "error_message": None,
                }
            else:
                norm = dict(raw)

            if args.retime:
                norm["ingested_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")

            payload = json.dumps(norm, ensure_ascii=False)
            if args.dry_run:
                print(payload)
            else:
                batch = producer.create_batch()
                batch.add(EventData(payload))
                producer.send_batch(batch)
            sent += 1
            if args.speed > 0 and not args.dry_run:
                time.sleep(1.0 / args.speed)

    if producer:
        producer.close()
    print(f"Processed {sent} events.", file=sys.stderr)


if __name__ == "__main__":
    main()
