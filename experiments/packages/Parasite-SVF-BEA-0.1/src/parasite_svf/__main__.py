"""CLI for the standalone SVF-BEA experiment."""

from __future__ import annotations

import argparse
import json

from .islq import qualify as qualify_islq
from .islq2 import qualify as qualify_islq2
from .islq3 import qualify as qualify_islq3
from .jtrq import build_profile as build_jtrq_profile
from .jtrq import freeze as freeze_jtrq
from .jtrq import qualify as qualify_jtrq
from .jtrq import write_data as write_jtrq_data
from .jtrq2 import qualify as qualify_jtrq2
from .jtrq2 import write_data as write_jtrq2_data
from .nlq import freeze_nlq, qualify_nlq, train_nlq, write_datasets
from .odq import qualify_odq
from .odq_bea import freeze_odq_bea, qualify_odq_bea
from .prlq import freeze as freeze_prlq
from .prlq import preflight as preflight_prlq
from .prlq import qualify as qualify_prlq
from .prlq import write_data as write_prlq_data
from .qualify import qualify
from .rdfq import build_rdfq_profile, freeze_rdfq, qualify_rdfq, write_rdfq_data
from .rdfq2 import acquire_model as acquire_rdfq2_model
from .rdfq2 import freeze as freeze_rdfq2
from .rdfq2 import optimize_profile as optimize_rdfq2
from .rdfq2 import qualify as qualify_rdfq2
from .rdfq2 import write_data as write_rdfq2_data
from .sbq_qualify import freeze_sbq, qualify_sbq


def main() -> int:
    parser = argparse.ArgumentParser(prog="parasite_svf")
    subcommands = parser.add_subparsers(dest="command", required=True)
    command = subcommands.add_parser("qualify")
    command.add_argument("--panel", choices=("all",), default="all")
    command.add_argument("--repeats", type=int, default=3)
    command.add_argument("--artifact-dir", required=True)
    command.add_argument("--stop-on-failure", action="store_true", required=True)
    sbq = subcommands.add_parser("sbq-qualify")
    sbq.add_argument("--panel", required=True)
    sbq.add_argument("--artifact-dir", required=True)
    sbq.add_argument("--sealed-dir")
    freeze = subcommands.add_parser("sbq-freeze")
    freeze.add_argument("--artifact-dir", required=True)
    odq = subcommands.add_parser("odq-qualify")
    odq.add_argument("--artifact-dir", required=True)
    odq_bea_freeze = subcommands.add_parser("odq-bea-freeze")
    odq_bea_freeze.add_argument("--odq-dir", required=True)
    odq_bea_freeze.add_argument("--artifact-dir", required=True)
    odq_bea = subcommands.add_parser("odq-bea-qualify")
    odq_bea.add_argument("--odq-dir", required=True)
    odq_bea.add_argument("--sealed-dir", required=True)
    odq_bea.add_argument("--panel", required=True)
    odq_bea.add_argument("--artifact-dir", required=True)
    nlq_data = subcommands.add_parser("nlq-data")
    nlq_data.add_argument("--training", required=True)
    nlq_data.add_argument("--calibration", required=True)
    nlq_train = subcommands.add_parser("nlq-train")
    nlq_train.add_argument("--base-model", required=True)
    nlq_train.add_argument("--training", required=True)
    nlq_train.add_argument("--calibration", required=True)
    nlq_train.add_argument("--artifact-dir", required=True)
    nlq_freeze = subcommands.add_parser("nlq-freeze")
    nlq_freeze.add_argument("--compiler-dir", required=True)
    nlq_freeze.add_argument("--base-model", default=".models/all-MiniLM-L6-v2")
    nlq_freeze.add_argument("--artifact-dir", required=True)
    nlq = subcommands.add_parser("nlq-qualify")
    nlq.add_argument("--compiler-dir", required=True)
    nlq.add_argument("--base-model", default=".models/all-MiniLM-L6-v2")
    nlq.add_argument("--sealed-dir", required=True)
    nlq.add_argument("--panel", required=True)
    nlq.add_argument("--artifact-dir", required=True)
    rdfq_data = subcommands.add_parser("rdfq-data")
    rdfq_data.add_argument("--anchors", required=True)
    rdfq_profile = subcommands.add_parser("rdfq-build-profile")
    rdfq_profile.add_argument("--base-model", required=True)
    rdfq_profile.add_argument("--anchors", required=True)
    rdfq_profile.add_argument("--calibration", required=True)
    rdfq_profile.add_argument("--preflight", required=True)
    rdfq_profile.add_argument("--artifact-dir", required=True)
    rdfq_freeze = subcommands.add_parser("rdfq-freeze")
    rdfq_freeze.add_argument("--profile-dir", required=True)
    rdfq_freeze.add_argument("--base-model", required=True)
    rdfq_freeze.add_argument("--artifact-dir", required=True)
    rdfq = subcommands.add_parser("rdfq-qualify")
    rdfq.add_argument("--sealed-dir", required=True)
    rdfq.add_argument("--panel", required=True)
    rdfq.add_argument("--artifact-dir", required=True)
    rdfq2_model = subcommands.add_parser("rdfq2-acquire-model")
    rdfq2_model.add_argument("--model", required=True)
    rdfq2_model.add_argument("--revision", required=True)
    rdfq2_model.add_argument("--artifact-dir", required=True)
    rdfq2_data = subcommands.add_parser("rdfq2-data")
    rdfq2_data.add_argument("--optimization", required=True)
    rdfq2_data.add_argument("--calibration", required=True)
    rdfq2_data.add_argument("--preflight", required=True)
    rdfq2_optimize = subcommands.add_parser("rdfq2-optimize")
    rdfq2_optimize.add_argument("--base-model", required=True)
    rdfq2_optimize.add_argument("--optimization", required=True)
    rdfq2_optimize.add_argument("--calibration", required=True)
    rdfq2_optimize.add_argument("--preflight", required=True)
    rdfq2_optimize.add_argument("--artifact-dir", required=True)
    rdfq2_freeze = subcommands.add_parser("rdfq2-freeze")
    rdfq2_freeze.add_argument("--profile-dir", required=True)
    rdfq2_freeze.add_argument("--base-model", required=True)
    rdfq2_freeze.add_argument("--artifact-dir", required=True)
    rdfq2 = subcommands.add_parser("rdfq2-qualify")
    rdfq2.add_argument("--sealed-dir", required=True)
    rdfq2.add_argument("--panel", required=True)
    rdfq2.add_argument("--artifact-dir", required=True)
    jtrq_data = subcommands.add_parser("jtrq-data")
    jtrq_data.add_argument("--anchors", required=True)
    jtrq_data.add_argument("--calibration", required=True)
    jtrq_data.add_argument("--preflight", required=True)
    jtrq_profile = subcommands.add_parser("jtrq-build-profile")
    jtrq_profile.add_argument("--base-model", required=True)
    jtrq_profile.add_argument("--anchors", required=True)
    jtrq_profile.add_argument("--calibration", required=True)
    jtrq_profile.add_argument("--preflight", required=True)
    jtrq_profile.add_argument("--artifact-dir", required=True)
    jtrq_freeze = subcommands.add_parser("jtrq-freeze")
    jtrq_freeze.add_argument("--profile-dir", required=True)
    jtrq_freeze.add_argument("--base-model", required=True)
    jtrq_freeze.add_argument("--artifact-dir", required=True)
    jtrq = subcommands.add_parser("jtrq-qualify")
    jtrq.add_argument("--sealed-dir", required=True)
    jtrq.add_argument("--panel", required=True)
    jtrq.add_argument("--artifact-dir", required=True)
    jtrq2_data = subcommands.add_parser("jtrq2-data")
    jtrq2_data.add_argument("--optimization", required=True)
    jtrq2_data.add_argument("--calibration", required=True)
    jtrq2_data.add_argument("--qualification", required=True)
    jtrq2 = subcommands.add_parser("jtrq2-qualify")
    jtrq2.add_argument("--base-model", required=True)
    jtrq2.add_argument("--jtrq1-profile", required=True)
    jtrq2.add_argument("--optimization", required=True)
    jtrq2.add_argument("--calibration", required=True)
    jtrq2.add_argument("--qualification", required=True)
    jtrq2.add_argument("--artifact-dir", required=True)
    islq = subcommands.add_parser("islq-qualify")
    islq.add_argument("--base-model", required=True)
    islq.add_argument("--artifact-dir", required=True)
    islq2 = subcommands.add_parser("islq2-qualify")
    islq2.add_argument("--base-model", required=True)
    islq2.add_argument("--artifact-dir", required=True)
    islq3 = subcommands.add_parser("islq3-qualify")
    islq3.add_argument("--base-model", required=True)
    islq3.add_argument("--artifact-dir", required=True)
    prlq_data = subcommands.add_parser("prlq-data")
    prlq_data.add_argument("--preflight", required=True)
    prlq_preflight = subcommands.add_parser("prlq-preflight")
    prlq_preflight.add_argument("--base-model", required=True)
    prlq_preflight.add_argument("--preflight", required=True)
    prlq_preflight.add_argument("--artifact-dir", required=True)
    prlq_freeze = subcommands.add_parser("prlq-freeze")
    prlq_freeze.add_argument("--preflight-dir", required=True)
    prlq_freeze.add_argument("--base-model", required=True)
    prlq_freeze.add_argument("--artifact-dir", required=True)
    prlq = subcommands.add_parser("prlq-qualify")
    prlq.add_argument("--sealed-dir", required=True)
    prlq.add_argument("--panel", required=True)
    prlq.add_argument("--base-model", required=True)
    prlq.add_argument("--artifact-dir", required=True)
    arguments = parser.parse_args()
    result = (
        qualify_prlq(arguments.sealed_dir, arguments.panel, arguments.base_model, arguments.artifact_dir)
        if arguments.command == "prlq-qualify"
        else freeze_prlq(arguments.preflight_dir, arguments.base_model, arguments.artifact_dir)
        if arguments.command == "prlq-freeze"
        else preflight_prlq(arguments.base_model, arguments.preflight, arguments.artifact_dir)
        if arguments.command == "prlq-preflight"
        else write_prlq_data(arguments.preflight)
        if arguments.command == "prlq-data"
        else qualify_islq3(arguments.base_model, arguments.artifact_dir)
        if arguments.command == "islq3-qualify"
        else qualify_islq2(arguments.base_model, arguments.artifact_dir)
        if arguments.command == "islq2-qualify"
        else qualify_islq(arguments.base_model, arguments.artifact_dir)
        if arguments.command == "islq-qualify"
        else write_jtrq2_data(arguments.optimization, arguments.calibration, arguments.qualification)
        if arguments.command == "jtrq2-data"
        else qualify_jtrq2(
            arguments.base_model, arguments.jtrq1_profile, arguments.optimization,
            arguments.calibration, arguments.qualification, arguments.artifact_dir,
        )
        if arguments.command == "jtrq2-qualify"
        else write_jtrq_data(arguments.anchors, arguments.calibration, arguments.preflight)
        if arguments.command == "jtrq-data"
        else build_jtrq_profile(
            arguments.base_model, arguments.anchors, arguments.calibration,
            arguments.preflight, arguments.artifact_dir,
        )
        if arguments.command == "jtrq-build-profile"
        else freeze_jtrq(arguments.profile_dir, arguments.base_model, arguments.artifact_dir)
        if arguments.command == "jtrq-freeze"
        else qualify_jtrq(arguments.sealed_dir, arguments.panel, arguments.artifact_dir)
        if arguments.command == "jtrq-qualify"
        else acquire_rdfq2_model(arguments.model, arguments.revision, arguments.artifact_dir)
        if arguments.command == "rdfq2-acquire-model"
        else write_rdfq2_data(arguments.optimization, arguments.calibration, arguments.preflight)
        if arguments.command == "rdfq2-data"
        else optimize_rdfq2(
            arguments.base_model, arguments.optimization, arguments.calibration,
            arguments.preflight, arguments.artifact_dir,
        )
        if arguments.command == "rdfq2-optimize"
        else freeze_rdfq2(arguments.profile_dir, arguments.base_model, arguments.artifact_dir)
        if arguments.command == "rdfq2-freeze"
        else qualify_rdfq2(arguments.sealed_dir, arguments.panel, arguments.artifact_dir)
        if arguments.command == "rdfq2-qualify"
        else write_rdfq_data(arguments.anchors)
        if arguments.command == "rdfq-data"
        else build_rdfq_profile(
            arguments.base_model, arguments.anchors, arguments.calibration,
            arguments.preflight, arguments.artifact_dir,
        )
        if arguments.command == "rdfq-build-profile"
        else freeze_rdfq(arguments.profile_dir, arguments.base_model, arguments.artifact_dir)
        if arguments.command == "rdfq-freeze"
        else qualify_rdfq(arguments.sealed_dir, arguments.panel, arguments.artifact_dir)
        if arguments.command == "rdfq-qualify"
        else write_datasets(arguments.training, arguments.calibration)
        if arguments.command == "nlq-data"
        else train_nlq(arguments.base_model, arguments.training, arguments.calibration, arguments.artifact_dir)
        if arguments.command == "nlq-train"
        else freeze_nlq(arguments.compiler_dir, arguments.base_model, arguments.artifact_dir)
        if arguments.command == "nlq-freeze"
        else qualify_nlq(arguments.panel, arguments.sealed_dir, arguments.compiler_dir, arguments.base_model, arguments.artifact_dir)
        if arguments.command == "nlq-qualify"
        else freeze_odq_bea(arguments.odq_dir, arguments.artifact_dir)
        if arguments.command == "odq-bea-freeze"
        else qualify_odq_bea(
            arguments.panel, arguments.sealed_dir, arguments.odq_dir, arguments.artifact_dir
        )
        if arguments.command == "odq-bea-qualify"
        else qualify_odq(arguments.artifact_dir)
        if arguments.command == "odq-qualify"
        else freeze_sbq(arguments.artifact_dir)
        if arguments.command == "sbq-freeze"
        else qualify_sbq(arguments.panel, arguments.artifact_dir, arguments.sealed_dir)
        if arguments.command == "sbq-qualify"
        else qualify(arguments.artifact_dir, repeats=arguments.repeats)
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
