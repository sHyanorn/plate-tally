"""Command line: python -m plate_eval <command>."""

import argparse
from collections.abc import Sequence
from pathlib import Path

import anthropic

from plate_eval import config, local, phone, runner, sampler, scorer


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="plate_eval")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("build-pool", help="download the dataset metadata and write the pool")
    sample = commands.add_parser("sample", help="draw the fixed random sample from the pool")
    sample.add_argument("--check", action="store_true", help="compare with the committed sample")
    run = commands.add_parser("run", help="call the models on the sample")
    run.add_argument("--dry-run", action="store_true", help="print the plan and cost, call nothing")
    run.add_argument("--ack-halt", action="store_true", help="delete HALTED.txt and continue")
    run_local = commands.add_parser(
        "run-local", help="call the local cells of amendments 1 and 3 on llama-server"
    )
    run_local.add_argument("--server", type=Path, help="the llama-server binary")
    run_local.add_argument("--models", type=Path, help="the directory of the four model files")
    run_local.add_argument("--trial", action="store_true", help="the trial outside the sample")
    run_local.add_argument("--dry-run", action="store_true", help="print the plan, call nothing")
    run_local.add_argument("--ack-halt", action="store_true", help="delete HALTED.txt and continue")
    import_phone = commands.add_parser(
        "import-phone", help="check the phone export of amendment 4 and place its records"
    )
    import_phone.add_argument("zip", type=Path, help="the export of the measurement build")
    commands.add_parser("score", help="score the raw records")
    args = parser.parse_args(argv)

    if args.command == "build-pool":
        return sampler.cmd_build_pool()
    if args.command == "sample":
        return sampler.cmd_sample(args.check)
    if args.command == "score":
        return scorer.score()
    if args.command == "import-phone":
        return phone.import_export(args.zip)
    if args.command == "run-local":
        if args.dry_run:
            print(local.dry_run_report())
            return 0
        if args.server is None or args.models is None:
            parser.error("run-local needs --server and --models")
        client = anthropic.Anthropic(
            base_url=config.LOCAL_BASE_URL,
            api_key=config.LOCAL_API_KEY,
            max_retries=0,
            timeout=config.LOCAL_TIMEOUT_S,
        )
        return local.run_local(
            client,
            local.server_for(args.server, args.models),
            args.models,
            trial=args.trial,
            ack_halt=args.ack_halt,
            version=local.llama_version(args.server),
        )
    if args.dry_run:
        print(runner.dry_run_report())
        return 0
    client = anthropic.Anthropic(max_retries=0, timeout=config.TIMEOUT_S)
    return runner.run(client, ack_halt=args.ack_halt)
