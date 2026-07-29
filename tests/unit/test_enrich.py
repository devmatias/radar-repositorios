"""Unit tests das regras de seleção/desempate de enrich.py (T011, US2),
research.md §1."""

from __future__ import annotations

from radar.enrich import select_license, select_manifest, select_readme


def _file(name):
    return {"name": name, "type": "file", "download_url": f"https://raw.example/{name}"}


def test_select_readme_prefers_exact_readme_md():
    contents = [_file("README.zh-CN.md"), _file("README.md"), _file("setup.py")]
    assert select_readme(contents)["name"] == "README.md"


def test_select_readme_falls_back_to_alphabetically_first():
    contents = [_file("README.zh-CN.md"), _file("README.rst")]
    assert select_readme(contents)["name"] == "README.rst"


def test_select_readme_none_when_absent():
    assert select_readme([_file("setup.py")]) is None


def test_select_readme_is_case_insensitive():
    contents = [_file("readme.MD")]
    assert select_readme(contents)["name"] == "readme.MD"


def test_select_license_prefers_exact_license_no_extension():
    contents = [_file("LICENSE.md"), _file("LICENSE")]
    assert select_license(contents)["name"] == "LICENSE"


def test_select_license_accepts_licence_spelling():
    contents = [_file("LICENCE.txt")]
    assert select_license(contents)["name"] == "LICENCE.txt"


def test_select_license_none_when_absent():
    assert select_license([_file("README.md")]) is None


def test_select_manifest_pyproject():
    contents = [_file("pyproject.toml"), _file("setup.cfg")]
    assert select_manifest(contents)["name"] == "pyproject.toml"


def test_select_manifest_package_json():
    contents = [_file("package.json")]
    assert select_manifest(contents)["name"] == "package.json"


def test_select_manifest_none_for_unrecognized_format():
    """Cargo.toml/go.mod ficam fora de escopo desta feature (Assumptions)."""
    assert select_manifest([_file("Cargo.toml")]) is None
