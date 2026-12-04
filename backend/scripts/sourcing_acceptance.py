"""Summarize metadata-only sourcing logs; no network calls or inferred billing."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.sourcing_metrics import summarize_file


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('--live', action='store_true', help='Declare that the supplied log comes from a real run')
    parser.add_argument('--pricing', type=Path, help='JSON with model, currency, hit/miss/output per million, search per call, validFrom/validTo')
    parser.add_argument('--period-start')
    parser.add_argument('--period-end')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    pricing = json.loads(args.pricing.read_text(encoding='utf-8-sig')) if args.pricing else None
    period = {'start': args.period_start, 'end': args.period_end}
    report = summarize_file(args.log, live=args.live, pricing=pricing, period=period)
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    if args.output:
        args.output.write_text(text + '\n', encoding='utf-8')
    else:
        print(text)


if __name__ == '__main__':
    main()
