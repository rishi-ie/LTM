from __future__ import annotations

from dataclasses import replace

from parasite.integrity import mumbrane_from_g1, verify_representation_agreement

from ltm.adapters import from_g1
from ltm_r2.codec import make_program
from ltm_r2.schemas import MumbraneVectorBundle
from topology_g1.schemas import NodeKind, Provenance, TopologyNode, ValidityInterval

from .contracts import SentenceCompilation, SourceDocument


def materialize(document: SourceDocument, compilation: SentenceCompilation):
    dependencies = {row.sentence_id: row for row in compilation.dependencies}
    geometries = {row.sentence_id: row for row in compilation.geometries}
    validity = ValidityInterval(document.valid_from, document.valid_to)
    nodes = tuple(
        TopologyNode(
            row.sentence_id, 2, NodeKind.OBSERVATION,
            tuple(sorted({
                "dependency": dependencies[row.sentence_id].state,
                "text": row.exact_text,
            }.items())),
            document.scope_key, validity,
            (Provenance(document.source_id, row.byte_start, row.byte_end, document.source_hash),),
        )
        for row in compilation.sentences
    )
    relations: tuple = ()
    fieldir, archive = from_g1(nodes, relations)
    base = mumbrane_from_g1(nodes, relations, ((document.source_id, document.text),))
    verify_representation_agreement(nodes, relations, base, fieldir, archive)

    ordered = tuple(sorted(nodes, key=lambda item: item.node_id))
    vectors: list[tuple[float, ...]] = []
    bundles: list[MumbraneVectorBundle] = []
    units = []
    for unit, node in zip(base.units, ordered):
        geometry = geometries[node.node_id]
        bundle_index = None
        if geometry.complete:
            vector_index = len(vectors)
            vectors.append(geometry.vector)
            bundle_index = len(bundles)
            bundles.append(MumbraneVectorBundle(vector_index, None, None, None, None))
        units.append(replace(unit, vector_bundle_index=bundle_index))
    program = make_program(
        tuple(units), base.ports, base.coordinates, tuple(bundles), tuple(vectors),
        base.symbols, base.source_archive,
    )
    if program.ports or len(program.units) != len(compilation.sentences):
        raise ValueError("G223_MUMBRANE_SHAPE_MISMATCH")
    return nodes, fieldir, archive, program

