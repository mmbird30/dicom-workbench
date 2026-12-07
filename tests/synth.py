"""生成带 CSA 头的合成 Siemens Mosaic BOLD 序列（类脑椭球模体），用于测试和演示。"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, JPEG2000Lossless, generate_uid

ROW_SP = COL_SP = 3.5
DZ = 4.2
MR_IMAGE_STORAGE = "1.2.840.10008.5.1.4.1.1.4"


def csa2(tags) -> bytes:
    out = b"SV10" + b"\x04\x03\x02\x01" + struct.pack("<2I", len(tags), 77)
    for name, vr, values in tags:
        out += name.encode().ljust(64, b"\x00")
        out += struct.pack("<i", len(values)) + vr.encode().ljust(4, b"\x00")
        out += struct.pack("<3i", 0, len(values), 77)
        for v in values:
            b = (f"{v:.8f}" if isinstance(v, float) else str(v)).encode() + b"\x00"
            out += struct.pack("<4i", len(b), len(b), 77, len(b)) + b
            out += b"\x00" * ((4 - len(b) % 4) % 4)
    return out


@dataclass
class Truth:
    n_slices: int
    tile: int
    n_times: int
    row_dir: np.ndarray
    col_dir: np.ndarray
    normal: np.ndarray
    p0: np.ndarray
    series_uid: str

    def volume(self, t: int) -> np.ndarray:
        return phantom(self.n_slices, self.tile, t)

    def position(self, k: int) -> np.ndarray:
        return self.p0 + self.normal * DZ * k


def phantom(n_slices: int, size: int, t: int) -> np.ndarray:
    """(n_slices, size, size) uint16，确定性生成。"""
    y, x = np.mgrid[-1:1:size * 1j, -1:1:size * 1j]
    vol = np.zeros((n_slices, size, size), dtype=np.float32)
    rng_tex = np.random.default_rng(7)
    tex = rng_tex.normal(0, 1, (size, size)).astype(np.float32)
    k = np.fft.fftfreq(size)
    lowpass = np.exp(-(k[:, None] ** 2 + k[None, :] ** 2) / 0.004)
    tex = np.real(np.fft.ifft2(np.fft.fft2(tex) * lowpass))
    tex /= np.abs(tex).max() + 1e-6
    rng = np.random.default_rng(1000 + t)
    for z in range(n_slices):
        zz = -0.95 + 1.9 * z / max(1, n_slices - 1)
        r_head = 1 - zz ** 2
        if r_head <= 0:
            continue
        head = (x / 0.80) ** 2 + (y / 0.92) ** 2 <= r_head
        brain = (x / 0.72) ** 2 + (y / 0.84) ** 2 <= r_head * 0.86
        img = np.where(head, 380.0, 0.0)
        img = np.where(brain, 900.0 + 180 * tex, img)
        vent = (((x - 0.13) / 0.08) ** 2 + ((y + 0.05) / 0.28) ** 2 <= 1 - (zz * 2.2) ** 2) | \
               (((x + 0.13) / 0.08) ** 2 + ((y + 0.05) / 0.28) ** 2 <= 1 - (zz * 2.2) ** 2)
        img = np.where(vent & brain, 1500.0, img)
        blob = np.exp(-(((x - 0.35) ** 2 + (y + 0.3) ** 2) / 0.02 + (zz - 0.2) ** 2 / 0.05))
        img += 60 * blob * np.sin(2 * np.pi * t / 20) * brain
        img += rng.normal(0, 25, img.shape) * (img > 0)
        vol[z] = img
    return np.clip(vol, 0, 4095).astype(np.uint16)


def make_series(out_dir: Path, n_slices=36, tile=64, n_times=12, series_number=10,
                description="ep2d_bold_moco_p2", patient_id="DEMO001",
                compress_times=(), seed_name="demo", row_sp=ROW_SP, col_sp=COL_SP) -> Truth:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    a, b = np.deg2rad(12), np.deg2rad(-7)
    rx = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    ry = np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]])
    rot = ry @ rx
    row_dir, col_dir = rot[:, 0], rot[:, 1]
    normal = np.cross(row_dir, col_dir)
    p0 = np.array([-111.4, -97.2, -52.6])
    m = int(np.ceil(np.sqrt(n_slices)))
    md = tile * m
    fix = (md - tile) / 2.0
    ipp_mosaic = p0 - col_dir * row_sp * fix - row_dir * col_sp * fix
    study_uid = generate_uid(entropy_srcs=[seed_name, "study"])
    series_uid = generate_uid(entropy_srcs=[seed_name, "series", str(series_number)])
    truth = Truth(n_slices, tile, n_times, row_dir, col_dir, normal, p0, series_uid)
    csa = csa2([
        ("NumberOfImagesInMosaic", "US", [n_slices]),
        ("AcquisitionMatrixText", "SH", [f"{tile}p*{tile}"]),
        ("SliceNormalVector", "FD", [float(v) for v in normal]),
        ("MosaicRefAcqTimes", "FD", [float((k * 2 % n_slices) * 2000 / n_slices) for k in range(n_slices)]),
    ])
    for t in range(n_times):
        vol = phantom(n_slices, tile, t)
        arr = np.zeros((md, md), dtype=np.uint16)
        for k in range(n_slices):
            rb, cb = divmod(k, m)
            arr[rb * tile:(rb + 1) * tile, cb * tile:(cb + 1) * tile] = vol[k]
        ds = Dataset()
        ds.file_meta = FileMetaDataset()
        ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
        ds.file_meta.MediaStorageSOPClassUID = MR_IMAGE_STORAGE
        sop = generate_uid(entropy_srcs=[seed_name, "sop", str(series_number), str(t)])
        ds.file_meta.MediaStorageSOPInstanceUID = sop
        ds.SOPClassUID, ds.SOPInstanceUID = MR_IMAGE_STORAGE, sop
        ds.StudyInstanceUID, ds.SeriesInstanceUID = study_uid, series_uid
        ds.Modality, ds.Manufacturer = "MR", "SIEMENS"
        ds.ManufacturerModelName = "Prisma"
        ds.PatientID, ds.PatientName = patient_id, "DEMO^SUBJECT"
        ds.StudyDate, ds.StudyDescription = "20261029", "BRAIN_FMRI"
        ds.SeriesNumber, ds.InstanceNumber, ds.AcquisitionNumber = series_number, t + 1, t + 1
        ds.SeriesDescription = description
        ds.ImageType = ["ORIGINAL", "PRIMARY", "M", "ND", "NORM", "MOSAIC"]
        ds.ImageOrientationPatient = [f"{v:.8f}" for v in (*row_dir, *col_dir)]
        ds.ImagePositionPatient = [f"{v:.6f}" for v in ipp_mosaic]
        ds.PixelSpacing = [row_sp, col_sp]
        ds.SliceThickness, ds.SpacingBetweenSlices = 3.5, DZ
        ds.RepetitionTime, ds.EchoTime = 2000, 30
        ds.Rows = ds.Columns = md
        ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
        ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 12, 11, 0
        ds.WindowCenter, ds.WindowWidth = 800, 1600
        ds.add_new((0x0019, 0x0010), "LO", "SIEMENS MR HEADER")
        ds.add_new((0x0019, 0x100A), "US", n_slices)
        ds.add_new((0x0029, 0x0010), "LO", "SIEMENS CSA HEADER")
        ds.add_new((0x0029, 0x1010), "OB", csa)
        ds.PixelData = arr.tobytes()
        if t in compress_times:
            ds.compress(JPEG2000Lossless)
        ds.save_as(out_dir / f"MR{series_number:03d}_{t + 1:04d}", enforce_file_format=True)
    return truth


def make_plain_series(out_dir: Path, n=5, series_number=2, description="t1_mprage_sag",
                      patient_id="DEMO001", seed_name="demo"):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    study_uid = generate_uid(entropy_srcs=[seed_name, "study"])
    series_uid = generate_uid(entropy_srcs=[seed_name, "series", str(series_number)])
    vol = phantom(n, 128, 0)
    for i in range(n):
        ds = Dataset()
        ds.file_meta = FileMetaDataset()
        ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
        ds.file_meta.MediaStorageSOPClassUID = MR_IMAGE_STORAGE
        sop = generate_uid(entropy_srcs=[seed_name, "plain", str(series_number), str(i)])
        ds.file_meta.MediaStorageSOPInstanceUID = sop
        ds.SOPClassUID, ds.SOPInstanceUID = MR_IMAGE_STORAGE, sop
        ds.StudyInstanceUID, ds.SeriesInstanceUID = study_uid, series_uid
        ds.Modality, ds.Manufacturer = "MR", "SIEMENS"
        ds.PatientID, ds.PatientName = patient_id, "DEMO^SUBJECT"
        ds.StudyDate, ds.StudyDescription = "20261029", "BRAIN_FMRI"
        ds.SeriesNumber, ds.InstanceNumber = series_number, i + 1
        ds.SeriesDescription = description
        ds.ImageType = ["ORIGINAL", "PRIMARY", "M", "ND"]
        ds.Rows = ds.Columns = 128
        ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
        ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 12, 11, 0
        ds.PixelData = vol[i].tobytes()
        ds.save_as(out_dir / f"IMG{i:04d}.dcm", enforce_file_format=True)


def make_demo_study(root: Path, n_times=12, n_slices=36, tile=64) -> Truth:
    root = Path(root)
    truth = make_series(root / "BOLD", n_slices=n_slices, tile=tile, n_times=n_times,
                        compress_times=(1,))
    make_series(root / "BOLD_REST2", n_slices=30, tile=64, n_times=max(2, n_times // 2),
                series_number=12, description="ep2d_bold_rest_run2")
    make_plain_series(root / "T1", n=8, series_number=2, description="t1_mprage_sag_p2_iso")
    make_plain_series(root / "LOC", n=3, series_number=1, description="localizer")
    (root / "DICOMDIR_readme.txt").write_text("not dicom")
    return truth


if __name__ == "__main__":
    import sys
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "demo_data")
    times = int(sys.argv[2]) if len(sys.argv) > 2 else 12
    make_demo_study(target, n_times=times)
    print(f"已生成演示数据：{target.resolve()}")
