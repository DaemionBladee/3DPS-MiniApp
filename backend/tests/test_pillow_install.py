"""Verify the build guard rejects a reintroduced ImageMath component."""

from pathlib import Path

import pytest

from scripts.restrict_pillow import restrict


@pytest.mark.parametrize("filename", ["ImageMath.py", "_imagingmath.so", "__pycache__/ImageMath.pyc"])
def test_check_rejects_imagemath(tmp_path: Path, filename: str) -> None:
    metadata = tmp_path / "pillow-13.0.0.dist-info"
    metadata.mkdir()
    (metadata / "METADATA").write_text("Name: pillow\nVersion: 13.0.0\n")
    module = tmp_path / "PIL" / filename
    module.parent.mkdir(parents=True)
    (tmp_path / "PIL" / "Image.py").touch()
    module.touch()
    with pytest.raises(RuntimeError, match="Unexpected ImageMath file"):
        restrict(tmp_path, check=True)
    assert module.exists()
