#!/usr/bin/env python3
"""run_pipeline.py — CLI entry point for the Crumb & Co. content pipeline.

Usage:
    python run_pipeline.py                    # Full run with manual HITL gates
    python run_pipeline.py --auto             # Auto-approve all HITL gates
    python run_pipeline.py --offline          # Zero network access
    python run_pipeline.py --no-server        # CLI only, no FastAPI
    python run_pipeline.py --auto --offline --no-server  # Full autonomous offline run
    python run_pipeline.py --resume RUN_ID    # Re-run under an existing run_id
    python run_pipeline.py --url example.com  # Drive from a REAL business website
    python run_pipeline.py --handle somebakery # Drive from a REAL public Instagram handle
"""

import argparse
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Crumb & Co. Multi-Agent Content Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run_pipeline.py --auto --no-server    # Headless, auto-approve
  python run_pipeline.py --auto --offline      # Offline + auto-approve
  python run_pipeline.py --resume abc123       # Resume a previous run
        """,
    )
    parser.add_argument(
        "--auto", action="store_true",
        help="Auto-approve all HITL gates (logs 'auto-approved', not 'approved')"
    )
    parser.add_argument(
        "--offline", action="store_true",
        help="Run with zero network access — uses local fallback tools only"
    )
    parser.add_argument(
        "--no-server", action="store_true",
        help="Run pipeline directly, no FastAPI server needed"
    )
    parser.add_argument(
        "--resume", type=str, default="",
        help="Re-run the pipeline under an existing run_id (fresh execution, same run record)"
    )
    parser.add_argument(
        "--url", type=str, default="",
        help="Drive the pipeline from a REAL business website (public pages only)"
    )
    parser.add_argument(
        "--handle", type=str, default="",
        help="Drive the pipeline from a REAL public Instagram handle (with or without @)"
    )

    args = parser.parse_args()

    # Build the real-business source from --url / --handle (either or both).
    # An instagram.com/... value passed to --url is treated as a handle.
    business_source: dict = {}
    url = args.url.strip()
    handle = args.handle.strip().lstrip("@").strip("/ ")
    if url:
        ig_match = None
        import re as _re
        ig_match = _re.search(r"instagram\.com/([A-Za-z0-9_.]{2,40})", url)
        if ig_match:
            handle = handle or ig_match.group(1)
        else:
            if not url.startswith(("http://", "https://")):
                url = "https://" + url
            business_source["website_url"] = url
    if handle:
        business_source["instagram_handle"] = handle

    if business_source and args.offline:
        print("  ⚠️  --url/--handle need network access; ignoring them in --offline mode.\n")
        business_source = {}

    print("=" * 60)
    print("  🍰 Crumb & Co. — Multi-Agent Content Pipeline")
    print("=" * 60)
    print(f"  Mode: {'auto' if args.auto else 'manual'} | "
          f"{'offline' if args.offline else 'online'} | "
          f"{'no-server' if args.no_server else 'with-server'}")
    print(f"  Resume: {args.resume or 'new run'}")
    if business_source:
        target = business_source.get("website_url") or (
            "@" + business_source["instagram_handle"]
        )
        print(f"  Business: REAL — {target}")
    else:
        print("  Business: synthetic (config/business.yaml)")
    print("=" * 60)
    print()

    from agents.orchestrator import run_pipeline

    try:
        run_state = run_pipeline(
            run_id=args.resume or "",
            auto_approve=args.auto,
            offline=args.offline,
            business_source=business_source or None,
        )

        print()
        print("=" * 60)
        print("  ✅ Pipeline Complete!")
        print("=" * 60)
        print(f"  Run ID:      {run_state.run_id}")
        print(f"  Status:      {run_state.status.value}")
        print(f"  Total Spend: ₹{run_state.spend.total_inr:.2f}")
        print(f"  Assets:      {len(run_state.assets)}")
        print()
        print("  📁 Outputs:")
        print("     outputs/BUSINESS_RATIONALE.md")
        print("     outputs/source_pack/")
        print("     outputs/analysis.md")
        print("     outputs/strategy.md")
        print("     outputs/content_plan.md")
        print("     outputs/assets/ (7 days)")
        print("     outputs/spend_log.csv")
        print("     outputs/zero_cost_manifest.json")
        print("     outputs/deliverables.zip")
        print("=" * 60)

        return 0

    except KeyboardInterrupt:
        print("\n\n⚠️ Pipeline interrupted by user.")
        return 1

    except Exception as e:
        print(f"\n\n❌ Pipeline failed: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
