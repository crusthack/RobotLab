"""Verify the dataset layout without loading torch or accessing a camera."""

from pathlib import Path
import shutil
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from yolo_dataset_tool import check_contract, load_config, prepare_dataset  # noqa: E402

CONFIG = ROOT / "yolo_vision/config/vision.yaml"


@pytest.mark.parametrize("name", ["baseline", "advanced", "field_v2"])
def test_dataset_manifest(name):
    config = load_config(ROOT / "advanced.yaml" if name == "advanced" else CONFIG, ROOT)
    dataset = ROOT / "datasets" / name
    if name != "field_v2":
        assert config.path_for("dataset") == dataset
    check_contract(dataset / "vision.json", config)
    manifest = yaml.safe_load((dataset / "dataset.yaml").read_text(encoding="utf-8"))
    assert "path" not in manifest
    assert manifest["names"] == config.names
    for split in ("train", "val"):
        images = dataset / manifest[split]
        assert images == dataset / "images" / split
        stems = {p.stem for p in images.glob("*.jpg")}
        assert stems and stems == {p.stem for p in (dataset / "labels" / split).glob("*.txt")}


def test_prepared_dataset_can_move(tmp_path, monkeypatch):
    config = load_config(CONFIG, ROOT)
    original = config.path_for("dataset")
    source = tmp_path / "capture"
    source.mkdir()
    shutil.copy2(original / "vision.json", source)
    for image in sorted((original / "raw/images").glob("*.jpg"))[:2]:
        for asset in (image, original / "raw/labels" / image.with_suffix(".txt").name):
            target = source / asset.relative_to(original)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(asset, target)

    assert prepare_dataset(source, config) == (1, 1)
    relocated = source.rename(tmp_path / "another location")
    monkeypatch.chdir(tmp_path)
    data = relocated / "dataset.yaml"
    manifest = yaml.safe_load(data.read_text(encoding="utf-8"))
    assert "path" not in manifest
    for split in ("train", "val"):
        assert len(list((data.parent / manifest[split]).glob("*.jpg"))) == 1
