"""Send one planned message to one consenting person, now. The only way anything in this project reaches a real phone.

Each household id stands in for a person listed in data/notify/contacts.json. The message is the one the run planned for that
home, sent now instead of at the planned time; its wording still names the planned hour. Without URJASETU_NOTIFY_LIVE=1 it is
a dry run that sends nothing. See RUNNING.md, "Notifications".

Run:
    python scripts/notify_send.py --list
    python scripts/notify_send.py --household hh_004 --kind event_call
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from urjasetu.notify import CHANNEL, DryRunSender, Gate
from urjasetu.pipeline import ROOT, run_pipeline
from urjasetu.telephony import CALLS_REGISTRY, ExotelSender

CONTACTS = ROOT / "data" / "notify" / "contacts.json"
DLT_TEMPLATES = ROOT / "data" / "notify" / "dlt_template_ids.json"  # "kind:language" -> approved DLT template ID
OUT_DIR = ROOT / "out"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--household", help="the home whose planned message to send")
    ap.add_argument("--kind", choices=sorted(CHANNEL), default="event_call")
    ap.add_argument("--list", action="store_true", help="list homes with a planned message of this kind, and stop")
    ap.add_argument("--load", choices=["auto", "synthetic", "emarc"], default="auto")
    ap.add_argument("--outages", choices=["auto", "synthetic", "esmi"], default="auto")
    ap.add_argument("--prices", choices=["auto", "none", "iex"], default="auto")
    args = ap.parse_args()

    r = run_pipeline(load=args.load, outages=args.outages, prices=args.prices)
    planned = [m for m in r.messages or [] if m.kind == args.kind]
    gate = Gate.from_environment(CONTACTS)
    if args.list or not args.household:
        print(f"Homes with a planned {args.kind} in this run (SIMULATED homes; * = listed with consent in {CONTACTS.name}):")
        for household_id in sorted({m.household_id for m in planned}):
            print(f"  {household_id}{' *' if gate.contacts.get(household_id, {}).get('consent') else ''}")
        return
    message = next((m for m in planned if m.household_id == args.household), None)
    if message is None:
        sys.exit(f"{args.household} has no planned {args.kind} in this run; --list shows which homes do")

    if gate.live:
        try:
            sender = ExotelSender.from_environment(OUT_DIR / "notifications_live.jsonl", CALLS_REGISTRY, DLT_TEMPLATES)
        except RuntimeError as err:
            sys.exit(str(err))
        log = sender.path
    else:
        from urjasetu.lab.safe_io import unique_name

        # a NEW dry-run record per invocation (never overwrites an earlier one)
        log = OUT_DIR / "notify" / unique_name() / "notification_send_dry_run.jsonl"
        sender = DryRunSender(log)
    outcome = sender.deliver([message], gate)[0]
    print(f"{args.kind} for {args.household}, planned for {message.send_at}, in {outcome['language']}: {outcome['status']}")
    print(f"Logged without the phone number to {log}")


if __name__ == "__main__":
    main()
