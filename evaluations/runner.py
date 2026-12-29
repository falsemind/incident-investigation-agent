"""Run the reviewed development split from the repository root without installing a wheel."""

import argparse
import asyncio
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path


def usd(value: str) -> int:
    """Convert a positive dollar ceiling to exact nanodollars."""
    try:
        amount = Decimal(value)
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError("expected a dollar amount") from exc
    exponent = amount.as_tuple().exponent
    if not isinstance(exponent, int) or not 0 < amount <= 100 or exponent < -9:
        raise argparse.ArgumentTypeError("expected $0.000000001 to $100 with up to nine decimal places")
    return int(amount * 1_000_000_000)


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate a fixed incident excerpt with no tools or retrieval.")
    parser.add_argument("--split", choices=["development"], required=True)
    cases = parser.add_mutually_exclusive_group(required=True)
    cases.add_argument("--case")
    cases.add_argument("--all", action="store_true", help="Run all approved development cases sequentially")
    parser.add_argument("--config", choices=["b0"], required=True)
    parser.add_argument("--provider", choices=["fake", "openai"], required=True)
    parser.add_argument(
        "--approve-hosted", action="store_true", help="Approve sending the reviewed public excerpt to Luna"
    )
    parser.add_argument("--max-tokens", type=int, help="Combined hosted input and output tokens across this command")
    parser.add_argument("--max-usd", type=usd, help="Command-wide estimated spend ceiling in USD")
    parser.add_argument("--max-output-tokens", type=int, default=1536)
    args = parser.parse_args()
    if args.provider == "openai" and not (args.approve_hosted and args.max_usd and args.max_tokens):
        parser.error("openai requires --approve-hosted, --max-tokens and --max-usd")
    if args.max_tokens is not None and args.max_tokens <= 0:
        parser.error("token ceiling must be positive")
    if not 128 <= args.max_output_tokens <= 4096:
        parser.error("output allowance must be between 128 and 4096 tokens")
    if args.provider == "fake" and args.approve_hosted:
        parser.error("hosted approval applies only to openai")

    from .experiment import execute
    from .investigate import Budget

    budget = Budget(args.max_tokens or 0, args.max_usd or 0, args.max_output_tokens)
    try:
        return asyncio.run(execute(Path.cwd(), args.case, args.provider, budget))
    except (OSError, ValueError, KeyError) as exc:
        # Evaluator and provider exceptions may embed private values. Never echo their contents.
        print(
            f"Run blocked ({type(exc).__name__}). Check the reviewed bundle and local output directory.",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    # The existing uv project is virtual, so only pytest configures the src directory.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    raise SystemExit(main())
