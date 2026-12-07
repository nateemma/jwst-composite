"""SC-007: every existing per-target config in the repository loads without edits.

Uses the real target directories when they are present (they are not in git); otherwise
the test is skipped. Configs that will be generated (nircam, composite) are validated in
memory, as `jwstcomp run` does.
"""

from pathlib import Path

import pytest

from jwstcomp import config, pipeline

ROOT = Path(__file__).resolve().parents[2]
TARGETS = [d for d in pipeline.discover_targets(ROOT) if config.config_paths(d)]


@pytest.mark.skipif(not TARGETS, reason="no target directories with configs present")
@pytest.mark.parametrize("target", TARGETS, ids=lambda d: d.name)
def test_existing_configs_load(target):
    plan = pipeline.prepare(target)
    names = {c.path.name for c in plan.configs}
    for path in config.config_paths(target):
        assert path.name in names
