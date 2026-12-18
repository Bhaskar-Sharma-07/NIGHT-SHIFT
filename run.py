"""Night Shift CLI runner for orchestrating automation tasks."""

import argparse
import logging
import time
from typing import Optional
import os
from orchestrator.runner import run_cycle
from agents.config import parse_and_validate_config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("NightShiftRunner")


def main() -> None:
    """Start the Night Shift orchestration via CLI."""
    parser = argparse.ArgumentParser(description="Run Night Shift automation tasks.")
    parser.add_argument(
        "--config", default="nightshift.config.yaml", help="Path to config file.",
    )
    parser.add_argument(
        "--state-file", default=".nightshift_state.json", help="Path to state file."
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Simulate actions without making changes."
    )
    parser.add_argument(
        "--once", action="store_true", help="Run exactly one task cycle before exiting."
    )
    parser.add_argument(
        "--interval-seconds", type=int, default=300, help="Interval between cycles in seconds."
    )
    parser.add_argument(
        "--max-jobs", type=int, help="Maximum number of jobs per cycle."
    )
    args = parser.parse_args()

    config_path = os.path.abspath(args.config)
    state_file = os.path.abspath(args.state_file)
    config = parse_and_validate_config(config_path)

    logger.info("Starting Night Shift Orchestration")

    while True:
        try:
            completed_jobs = run_cycle(
                config,
                state_file,
                dry_run=args.dry_run,
                max_jobs=args.max_jobs,
            )
            for job in completed_jobs:
                logger.info(
                    "Completed job: %s",
                    job.get("reviewer_output", {}).get("summary_line", "No summary available"),
                )
        except Exception as err:
            logger.error("Uncaught exception during cycle: %s", err)

        if args.once:
            break

        time.sleep(args.interval_seconds)


if __name__ == "__main__":
    main()
