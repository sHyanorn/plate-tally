"""Command line: python -m plate_eval <command>."""

import argparse
import os
from collections.abc import Sequence
from pathlib import Path

import anthropic

from plate_eval import config, kimi, local, phone, runner, sampler, scorer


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
    run_kimi = commands.add_parser(
        "run-kimi", help="call Kimi K3.1 Pro of amendment 5 on Moonshot AI's mainland platform"
    )
    run_kimi.add_argument("--key-file", type=Path, help="a file outside the repository: the key")
    run_kimi.add_argument("--trial", action="store_true", help="the trial outside the sample")
    run_kimi.add_argument("--dry-run", action="store_true", help="print the plan, call nothing")
    run_kimi.add_argument("--ack-halt", action="store_true", help="delete HALTED.txt and continue")
    run_kimi.add_argument(
        "--stop-if-exists", type=Path, help="end between two calls once this file exists"
    )
    import_phone = commands.add_parser(
        "import-phone", help="check the phone export of amendment 4 and place its records"
    )
    import_phone.add_argument("zip", type=Path, help="the export of the measurement build")
    commands.add_parser(
        "build-large-pool", help="write the pool of amendment 6: dishes of at least 450 kcal"
    )
    sample_large = commands.add_parser("sample-large", help="draw L300 of amendment 6")
    sample_large.add_argument(
        "--check", action="store_true", help="compare with the committed L300"
    )
    commands.add_parser("score", help="score the raw records")
    args = parser.parse_args(argv)

    if args.command == "build-pool":
        return sampler.cmd_build_pool()
    if args.command == "sample":
        return sampler.cmd_sample(args.check)
    if args.command == "build-large-pool":
        return sampler.cmd_build_large_pool()
    if args.command == "sample-large":
        return sampler.cmd_sample_large(args.check)
    if args.command == "score":
        return scorer.score()
    if args.command == "import-phone":
        return phone.import_export(args.zip)
    if args.command == "run-kimi":
        if args.dry_run:
            print(kimi.dry_run_report())
            return 0
        if args.key_file is None:
            parser.error("run-kimi needs --key-file")
        if os.environ.get("ANTHROPIC_CUSTOM_HEADERS"):
            print("refusing to start: ANTHROPIC_CUSTOM_HEADERS is set, the SDK would send it")
            return config.EXIT_REFUSED
        try:
            key = kimi.read_key(args.key_file)
        except runner.Refused as e:
            print(f"refusing to start: {e}")
            return config.EXIT_REFUSED
        # An explicit credential keeps ANTHROPIC_API_KEY and ANTHROPIC_AUTH_TOKEN of the
        # environment out of these requests; the SDK sends auth_token as a bearer token.
        client = anthropic.Anthropic(
            auth_token=key,
            base_url=config.KIMI_BASE_URL,
            max_retries=0,
            timeout=config.TIMEOUT_S,
        )
        return kimi.run_kimi(
            client, key, trial=args.trial, ack_halt=args.ack_halt, stop_file=args.stop_if_exists
        )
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
