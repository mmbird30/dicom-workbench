import csv
import sys
from pathlib import Path

import numpy as np
import pydicom
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from dicom_workbench.core import scan  # noqa: E402
from dicom_workbench.tools.mosaic.processor import Options, Processor  # noqa: E402
from dicom_workbench.core.csa import read_csa_image  # noqa: E402
from synth import make_demo_study  # noqa: E402


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    root = tmp_path_factory.mktemp("study")
    truth = make_demo_study(root, n_times=4, n_slices=36, tile=64)
    return root, truth


def test_scan(study):
    root, _ = study
    res = scan(root)
    assert res.n_skipped == 1
    by_desc = {s.description: s for s in res.series}
    bold = by_desc["ep2d_bold_moco_p2"]
    assert bold.is_mosaic and bold.n_slices == 36 and bold.n_times == 4
    assert bold.tile_shape == (64, 64) and bold.estimated_output == 144
    assert by_desc["ep2d_bold_rest_run2"].n_slices == 30
    assert not by_desc["t1_mprage_sag_p2_iso"].is_mosaic
    assert [s.number for s in res.series] == [1, 2, 10, 12]


def test_csa(study):
    root, truth = study
    ds = pydicom.dcmread(next((root / "BOLD").iterdir()))
    csa = read_csa_image(ds)
    assert csa["NumberOfImagesInMosaic"] == [36]
    assert np.allclose(csa["SliceNormalVector"], truth.normal, atol=1e-6)


def test_process(study, tmp_path):
    root, truth = study
    res_scan = scan(root)
    selected = [s.series_uid for s in res_scan.mosaic_series]
    progress = []
    p = Processor(res_scan, selected, tmp_path / "out", Options(),
                  progress=lambda d, t, m: progress.append((d, t)))
    res = p.run()
    assert not res.n_errors and not res.cancelled
    assert res.n_split_series == 2
    assert res.n_split_images == 4 * 36 + 2 * 30
    assert res.n_copied == 8 + 3
    assert progress[-1][0] == progress[-1][1] == p.total

    bold = [r for r in res.series_results if r.series.description == "ep2d_bold_moco_p2"][0]
    files = sorted(bold.output_dir.glob("IM*.dcm"))
    assert len(files) == 144
    sops = set()
    for f in files:
        ds = pydicom.dcmread(f)
        t, k = int(ds.TemporalPositionIdentifier) - 1, int(ds.InStackPositionNumber) - 1
        assert int(ds.InstanceNumber) == t * 36 + k + 1
        assert np.array_equal(ds.pixel_array, truth.volume(t)[k]), (t, k)
        assert np.allclose(np.array(ds.ImagePositionPatient, float), truth.position(k), atol=1e-3)
        assert "MOSAIC" not in [x.upper() for x in ds.ImageType]
        assert (0x0019, 0x100A) not in ds and (0x0029, 0x1010) not in ds
        assert ds.SeriesInstanceUID == bold.new_series_uid != truth.series_uid
        assert ds.SourceImageSequence[0].ReferencedSOPInstanceUID
        assert ds.SeriesDescription == "ep2d_bold_moco_p2_UNMOSAIC"
        sops.add(ds.SOPInstanceUID)
    assert len(sops) == 144

    # 报告与对照表
    assert res.report_path.exists() and res.log_path.exists()
    with open(res.mapping_path, encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh))
    assert len(rows) == 1 + 144 + 60
    assert "处理报告" in res.report_path.read_text(encoding="utf-8")


def test_deterministic_and_slice_order(study, tmp_path):
    root, _ = study
    res_scan = scan(root)
    sel = [s.series_uid for s in res_scan.mosaic_series]
    r1 = Processor(res_scan, sel, tmp_path / "a", Options(copy_others=False)).run()
    r2 = Processor(res_scan, sel, tmp_path / "b", Options(copy_others=False, order="slice")).run()
    assert r1.n_copied == 0
    u1 = {(x["source_sop_instance_uid"], x["slice"]): x["new_sop_instance_uid"] for x in r1.uid_rows}
    u2 = {(x["source_sop_instance_uid"], x["slice"]): x["new_sop_instance_uid"] for x in r2.uid_rows}
    assert u1 == u2
    row = [x for x in r2.uid_rows if x["series_description"] == "ep2d_bold_moco_p2"
           and x["time_point"] == 2 and x["slice"] == 3][0]
    assert row["instance_number"] == (3 - 1) * 4 + 2


def test_cancel(study, tmp_path):
    root, _ = study
    res_scan = scan(root)
    sel = [s.series_uid for s in res_scan.mosaic_series]
    calls = {"n": 0}

    def cancelled():
        calls["n"] += 1
        return calls["n"] > 3
    res = Processor(res_scan, sel, tmp_path / "c", Options(), cancelled=cancelled).run()
    assert res.cancelled and res.report_path.exists()


def test_output_inside_input_rejected(study):
    root, _ = study
    res_scan = scan(root)
    with pytest.raises(ValueError):
        Processor(res_scan, [], root / "out", Options()).run()


def test_cli_default_output_with_order(tmp_path):
    from synth import make_series

    from dicom_workbench.gui.app import run_cli
    src = tmp_path / "study"
    make_series(src, n_slices=4, tile=16, n_times=2)
    assert run_cli([str(src), "--order", "slice", "--no-copy"]) == 0
    assert len(list((tmp_path / "study_split").rglob("IM*.dcm"))) == 8
    assert not (tmp_path / "slice").exists()
    assert run_cli([]) == 2


def test_unequal_pixel_spacing(tmp_path):
    # 行、列间距不同时，若两者在几何计算中写反，层位置会偏离
    from synth import make_series
    truth = make_series(tmp_path / "in", n_slices=9, tile=16, n_times=1, row_sp=3.0, col_sp=3.6)
    res = Processor(scan(tmp_path / "in"), [truth.series_uid], tmp_path / "out", Options()).run()
    assert not res.n_errors
    for f in next(r for r in res.series_results if r.action == "split").output_dir.glob("IM*.dcm"):
        ds = pydicom.dcmread(f)
        k = int(ds.InStackPositionNumber) - 1
        assert np.allclose(np.array(ds.ImagePositionPatient, float), truth.position(k), atol=1e-3), k
