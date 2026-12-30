from __future__ import annotations

import pytest

from tools import update_dependencies


def test_collect_pins_finds_exact_dependencies_only() -> None:
    text = """\
[project]
dependencies = ["Example_Pkg==1.0", "loose>=2", "wild==3.*"]

[dependency-groups]
dev = ["dev-tool[extra]==4.5; python_version >= '3.12'"]
"""

    pins, names = update_dependencies.collect_pins(text)

    assert pins == {
        "Example_Pkg==1.0": "Example_Pkg>=1.0",
        "dev-tool[extra]==4.5; python_version >= '3.12'": (
            "dev-tool[extra]>=4.5; python_version >= '3.12'"
        ),
    }
    assert names == {
        "Example_Pkg==1.0": "example-pkg",
        "dev-tool[extra]==4.5; python_version >= '3.12'": "dev-tool",
    }


def test_update_pins_preserves_unmatched_requirements_and_layout() -> None:
    text = """\
[project]
dependencies = ["pkg==1.0", "other>=2"]
"""

    expected = """\
[project]
dependencies = ["pkg==2.0", "other>=2"]
"""

    updated = update_dependencies.update_pins(text, {"pkg==1.0": "pkg==2.0"})

    assert updated == expected


def test_update_pins_rejects_missing_requirement() -> None:
    text = """\
[project]
dependencies = ["pkg==1.0"]
"""

    with pytest.raises(ValueError, match="Cannot safely rewrite"):
        update_dependencies.update_pins(text, {"missing==1.0": "missing==2.0"})


@pytest.fixture
def relaxed_pins() -> dict[str, str]:
    return {"pkg==1.0": "pkg>=1.0"}


@pytest.fixture
def package_names() -> dict[str, str]:
    return {"pkg==1.0": "pkg"}


def test_resolved_pins_uses_single_locked_version(
    relaxed_pins: dict[str, str],
    package_names: dict[str, str],
) -> None:
    packages = [{"name": "pkg", "version": "2.3.4"}]

    result = update_dependencies.resolved_pins(packages, relaxed_pins, package_names)

    assert result == {"pkg>=1.0": "pkg==2.3.4"}


@pytest.mark.parametrize(
    "packages",
    [
        pytest.param([], id="missing"),
        pytest.param(
            [{"name": "pkg", "version": "1"}, {"name": "pkg", "version": "2"}],
            id="multiple",
        ),
    ],
)
def test_resolved_pins_rejects_ambiguous_or_missing_version(
    packages: list[dict[str, str]],
    relaxed_pins: dict[str, str],
    package_names: dict[str, str],
) -> None:
    with pytest.raises(ValueError, match="Expected one locked version"):
        update_dependencies.resolved_pins(packages, relaxed_pins, package_names)
