"""Stage final presentation from an already reviewed draft, not a release act.

The report can cite the predetermined final artifact review location without
creating that proof prematurely. Native outputs must subsequently be rendered,
visually inspected, hashed and revalidated by a fresh full evidence selection.
"""

import argparse
import json

import evidence_context as ec


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--selection", required=True)
    parser.add_argument("--final-artifact-cut", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    selection = (ec.QA / args.selection).resolve(strict=True)
    target = (ec.QA / args.output).resolve()
    final_review = (ec.QA / args.final_artifact_cut / "result.json").resolve()
    assert all(path.is_relative_to(ec.QA.resolve()) for path in (selection, target, final_review))
    assert not target.exists() and not final_review.exists()
    manifest = json.loads((selection / "manifest.json").read_text("utf-8"))
    verified = ec.assemble(manifest)
    assert verified["release"]["status"] == ec.MARKER
    saved = json.loads((selection / "context.json").read_text("utf-8"))
    assert saved["release"] == verified["release"]
    assert saved["requirement_validation"] == verified["requirement_validation"]
    assert saved["source_freshness_checked_against_current_files"]
    # Keep all descriptive observations and their old immutable references.
    # Only the presentation-stage artifact citation is deferred until its real
    # exact-file proof is captured; this object must never serve as that proof.
    saved["qa"]["artifacts"]["evidence"] = str(final_review.relative_to(ec.QA))
    saved["qa"]["artifacts"]["summary"] = (
        "Revisión visual del Word completo y de todas las hojas/tiras de la matriz, "
        "reimportación exacta y hashes de los archivos finales. La decisión definitiva "
        "se revalida después de esa revisión, sin regenerar los entregables.")
    saved["presentation_staging"] = {
        "stage_only": True, "not_final_release_act": True,
        "based_on_reviewed_selection": str(selection.relative_to(ec.QA)),
        "required_final_artifact_review": str(final_review.relative_to(ec.QA)),
        "must_revalidate_after_final_visual_review": True,
    }
    with target.open("x", encoding="utf-8") as stream:
        json.dump(saved, stream, ensure_ascii=False, indent=2)
    print(json.dumps({"stage": "CANDIDATE_PENDING_FINAL_FILE_REVIEW", "final_release_issued": False}))


if __name__ == "__main__":
    main()
