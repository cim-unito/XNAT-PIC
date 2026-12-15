import hashlib
import re
import socket
import uuid
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image
from pydicom.dataset import FileMetaDataset, FileDataset
from pydicom.uid import SecondaryCaptureImageStorage, generate_uid, \
    ExplicitVRLittleEndian, PYDICOM_IMPLEMENTATION_UID, UID
from pydicom.valuerep import format_number_as_ds

from converter.dicom_converter.ivis_2_dicom.ivis_dataclasses.ivis_image_info import IvisImageInfo
from converter.dicom_converter.ivis_2_dicom.ivis_dataclasses.ivis_scan_info import IvisScanInfo
from converter.dicom_converter.ivis_2_dicom.ivis_private_tags import \
    ADDITIONAL_ELEMENT, COMMENTS_ELEMENT, IMAGE_PRIVATE_TAGS, \
    PRIVATE_CREATOR, PRIVATE_GROUP, ROIS_ELEMENT, TAGS_ELEMENT
from enums.converter_level import ConverterLevel
from enums.dicom_modality import DicomModality


class IvisDicomGenerator:
    SERIES_NUMBERS = {"luminescent": 1, "photograph": 2}

    def __init__(self, scan_info: IvisScanInfo):
        self._scan_info = scan_info

    def generate_dicom(self, dst: Path, level: ConverterLevel) -> tuple[int, list[tuple[Path, Exception]]]:
        series = self._scan_info.get_series()
        if not series:
            return 1, [(
                self._scan_info.folder,
                ValueError("No luminescent or photograph image found."),
            )]

        total_scans_tmp = 0
        failed_scans_tmp = []
        study_instance_uid = generate_uid()
        study_date = self._get_study_date(series)
        general_tags = self._extract_general_tags()

        for series_name, images in series.items():
            series_instance_uid = generate_uid()

            if level == ConverterLevel.EXPERIMENT:
                dst_tmp = dst / series_name
            else:
                dst_name = self._sanitize_path_component(dst.name)
                dst_tmp = dst.parent.parent / dst_name / series_name

            for instance_number, image in images:
                total_scans_tmp += 1
                try:
                    file_meta = self._build_meta_file()
                    ds = self._build_dataset(file_meta, study_instance_uid)
                    ds.SpecificCharacterSet = "ISO_IR 192"
                    ds.SeriesInstanceUID = series_instance_uid
                    ds.SeriesNumber = self.SERIES_NUMBERS[series_name]
                    ds.SeriesDescription = series_name
                    ds.InstanceNumber = instance_number
                    ds.ImageComments = Path(image.filename).stem

                    ds = self._set_patient_info(dst_tmp, ds)
                    ds = self._set_section_tag(general_tags, ds)
                    ds = self._set_acquisition_datetime(image, ds)
                    ds.StudyDate = study_date

                    img = self._load_image(image.file_path)
                    img, rescale = self._encode_pixels(img)
                    ds = self._set_photometric_interpretation(img, ds)
                    ds = self._set_bits_allocated(img, ds)
                    ds = self._set_windowing_configuration(img, ds)
                    if rescale:
                        ds = self._set_rescale(img, rescale, image, ds)
                    else:
                        ds = self._set_identity_rescale(
                            series_name, instance_number, image, ds)
                    ds.PixelData = img.tobytes()

                    ds = self._set_private_tags(image, ds)

                    out_path = dst_tmp / f"{Path(image.filename).stem}.dcm"
                    self._write_dicom(out_path, ds)

                except Exception as exc:
                    failed_scans_tmp.append((image.file_path, exc))

        return total_scans_tmp, failed_scans_tmp

    def _extract_general_tags(self) -> dict:
        info = self._scan_info.click_info
        tags = {
            "SoftwareVersions": info.software_version[:64],
            "PatientSex": info.sex,
            "PatientSpeciesDescription": info.animal_model[:64],
            "StrainDescription": info.animal_strain,
            "StudyID": info.experiment[:16],
            "OperatorsName": info.user_id[:64],
            "InstitutionalDepartmentName": info.group[:64],
            "DeviceSerialNumber": info.camera_system_id[:64],
            "StationName": info.camera_system_alias[:16],
            "ManufacturerModelName": info.system_configuration[:64],
            "Manufacturer": "PerkinElmer",
            "DetectorType": self._normalize_cs(info.camera_type),
            "DetectorID": info.camera_ccd_type[:16],
        }

        if info.click_index:
            tags["AcquisitionNumber"] = int(info.click_index)
        if info.animal_number:
            tags["PatientID"] = info.animal_number[:64]

        if info.has_graph_controls:
            tags["PixelIntensityRelationship"] = (
                "INVERSE" if info.reversed == "1" else "LIN"
            )
            if info.rotation:
                tags["ImageRotation"] = int(info.rotation)

        return tags

    def _set_private_tags(self, image: IvisImageInfo, ds: FileDataset) -> FileDataset:
        analyzed = self._scan_info.analyzed
        elements = []
        additional = []
        known_keys = {key: (element, vr)
                      for element, (key, vr) in IMAGE_PRIVATE_TAGS.items()}

        for key, value in image.metadata.items():
            text = "; ".join(map(str, value)) if isinstance(value, list) else str(value)
            text = text.strip()
            if not text:
                continue

            element, vr = known_keys.get(key, (None, None))
            converted = self._convert_private_value(text, vr) if vr else None
            if converted is None:
                additional.append(f"{key}: {text}")
            else:
                elements.append((element, vr, converted))

        for element, text in (
                (ROIS_ELEMENT, analyzed.rois),
                (TAGS_ELEMENT, analyzed.tags),
                (COMMENTS_ELEMENT, analyzed.comments),
                (ADDITIONAL_ELEMENT, "\n".join(additional))):
            if text:
                elements.append((element, "UT", text))

        if elements:
            ds.add_new((PRIVATE_GROUP, 0x0010), "LO", PRIVATE_CREATOR)
            for element, vr, value in elements:
                ds.add_new((PRIVATE_GROUP, element), vr, value)

        return ds

    @staticmethod
    def _convert_private_value(text: str, vr: str) -> str | int | None:
        """Return the value for the given VR, None if it cannot hold it."""
        if vr == "US":
            return int(text) if text.isdecimal() and int(text) <= 65535 else None

        if vr == "DS":
            try:
                valid = len(text) <= 16 and np.isfinite(float(text)) and "_" not in text
            except ValueError:
                return None
            return text if valid else None

        # A backslash would split an LO into several values.
        return text if len(text) <= 64 and "\\" not in text else None

    @staticmethod
    def _encode_pixels(img: np.ndarray) -> tuple[np.ndarray, tuple[str, str] | None]:
        """
        Scale floating point images to uint16. Returns the stored pixels and
        (slope, intercept) as DS strings, None when no scaling is needed.
        """
        if not np.issubdtype(img.dtype, np.floating):
            return img, None

        values = img.astype(np.float64)
        if not np.isfinite(values).all():
            raise ValueError("The image contains NaN or infinite values.")

        vmin, vmax = values.min(), values.max()
        slope = (vmax - vmin) / 65535 if vmax > vmin else 1.0

        # Quantize with the rounded values that will be written in the file.
        slope_ds = format_number_as_ds(float(slope))
        intercept_ds = format_number_as_ds(float(vmin))
        stored = np.rint((values - float(intercept_ds)) / float(slope_ds))

        return np.clip(stored, 0, 65535).astype(np.uint16), (slope_ds, intercept_ds)

    @staticmethod
    def _set_rescale(img: np.ndarray, rescale: tuple[str, str],
                     image: IvisImageInfo, ds: FileDataset) -> FileDataset:
        slope, intercept = map(float, rescale)
        ds.RescaleSlope, ds.RescaleIntercept = rescale
        ds.RescaleType = str(
            image.get_metadata_value("Intensity Calibration") or "US")

        # The window applies to rescaled values.
        low = int(img.min()) * slope + intercept
        high = int(img.max()) * slope + intercept
        ds.WindowCenter = format_number_as_ds((low + high) / 2)
        ds.WindowWidth = format_number_as_ds((high - low) or 1.0)

        return ds

    @staticmethod
    def _set_identity_rescale(series_name: str, instance_number: int,
                              image: IvisImageInfo, ds: FileDataset) -> FileDataset:
        """Unscaled pixels: raw images and photographs are camera counts."""
        ds.RescaleSlope = "1"
        ds.RescaleIntercept = "0"
        if series_name == "luminescent" and instance_number == 2:
            ds.RescaleType = str(
                image.get_metadata_value("Intensity Calibration") or "US")
        else:
            ds.RescaleType = "counts"

        return ds

    @staticmethod
    def _get_study_date(series: dict) -> str:
        """Earliest acquisition date, shared by every file of the study."""
        dates = [
            dt for images in series.values() for _, image in images
            if (dt := IvisDicomGenerator._parse_acquisition_datetime(image))
        ]
        return min(dates, default=datetime.now()).strftime("%Y%m%d")

    @staticmethod
    def _build_meta_file() -> FileMetaDataset:
        # --- File Meta Dataset ---
        file_meta = FileMetaDataset()

        # --- File Meta Information Version ---
        file_meta.FileMetaInformationVersion = b"\x00\x01"

        # --- Media Storage SOP Class UID ---
        file_meta.MediaStorageSOPClassUID = SecondaryCaptureImageStorage

        # --- Media Storage SOP Instance UID ---
        new_uid = generate_uid()
        file_meta.MediaStorageSOPInstanceUID = new_uid

        # --- Transfer Syntax UID ---
        file_meta.TransferSyntaxUID = ExplicitVRLittleEndian

        # --- Implementation Class UID ---
        file_meta.ImplementationClassUID = IvisDicomGenerator._generate_implementation_uid()

        return file_meta

    @staticmethod
    def _build_dataset(file_meta: FileMetaDataset, study_instance_uid: UID) -> FileDataset:
        ds = FileDataset(filename_or_obj="",
                         dataset={},
                         file_meta=file_meta,
                         preamble=b"\0" * 128)

        now = datetime.now()
        ds.InstanceCreationDate = now.strftime('%Y%m%d')
        ds.InstanceCreationTime = now.strftime('%H%M%S')
        ds.SOPClassUID = file_meta.get("MediaStorageSOPClassUID")
        ds.SOPInstanceUID = file_meta.get("MediaStorageSOPInstanceUID")
        ds.Modality = DicomModality.OI.value
        ds.ImageType = ["DERIVED", "SECONDARY", "OTHER"]
        ds.StudyInstanceUID = study_instance_uid
        ds.SeriesInstanceUID = generate_uid()
        ds.SeriesNumber = 1

        return ds

    @staticmethod
    def _set_patient_info(dst_tmp: Path, ds: FileDataset) -> FileDataset:
        ds.PatientName = dst_tmp.parts[-2]
        ds.PatientID = dst_tmp.parts[-2]

        return ds

    @staticmethod
    def _load_image(path: Path) -> np.ndarray:
        img = Image.open(path)
        np_img = np.array(img)

        return np_img

    @staticmethod
    def _set_photometric_interpretation(img: np.ndarray, ds: FileDataset) -> FileDataset:
        if img.ndim == 2:
            rows, cols = img.shape
            ds.SamplesPerPixel = 1
            ds.PhotometricInterpretation = "MONOCHROME2"

        elif img.ndim == 3 and img.shape[2] == 3:
            rows, cols, _ = img.shape
            ds.SamplesPerPixel = 3
            ds.PhotometricInterpretation = "RGB"
            ds.PlanarConfiguration = 0  # RGBRGBRGB

        else:
            raise ValueError("Unsupported image format. Supported formats: MONOCHROME2 and RGB")

        ds.Rows = rows
        ds.Columns = cols

        return ds

    @staticmethod
    def _set_bits_allocated(img: np.ndarray, ds: FileDataset) -> FileDataset:
        if img.dtype == np.uint8:
            ds.BitsAllocated = 8
            ds.BitsStored = 8
            ds.HighBit = 7
            ds.PixelRepresentation = 0
        elif img.dtype == np.uint16:
            ds.BitsAllocated = 16
            ds.BitsStored = 16
            ds.HighBit = 15
            ds.PixelRepresentation = 0
        else:
            raise ValueError(
                f"Unsupported pixel data type: {img.dtype}. "
                "Supported types are uint8 and uint16."
            )

        return ds

    @staticmethod
    def _set_windowing_configuration(img: np.ndarray, ds: FileDataset) -> FileDataset:
        vmin = int(img.min())
        vmax = int(img.max())
        ds.SmallestImagePixelValue = vmin
        ds.LargestImagePixelValue = vmax

        if vmin == vmax:
            window_center = vmin
            window_width = 1
        else:
            window_center = int((vmin + vmax) / 2.0)
            window_width = int((vmax - vmin))

        ds.WindowCenter = str(window_center)
        ds.WindowWidth = str(window_width)

        return ds

    @staticmethod
    def _set_section_tag(section_tags: dict, ds: FileDataset) -> FileDataset:
        for tag, value in section_tags.items():
            setattr(ds, tag, value)

        return ds

    @staticmethod
    def _write_dicom(out_path: Path, ds: FileDataset):
        out_path.parent.mkdir(parents=True, exist_ok=True)
        ds.is_little_endian = True
        ds.is_implicit_VR = False
        ds.save_as(out_path, write_like_original=False)
        print(f"[OK] Saved: {out_path}")

    @staticmethod
    def _generate_implementation_uid() -> UID:
        try:
            # MAC address of computer
            mac_address = uuid.getnode()

            # Hostname of computer
            hostname = socket.gethostname()

            # Combination of data in a string
            unique_string = f"{mac_address}-{hostname}"

            # One-way hash to avoid exposing system information
            hash_object = hashlib.sha256(unique_string.encode())
            hex_dig = hash_object.hexdigest()

            numeric_hash = int(hex_dig, 16)
            numeric_hash_str = str(numeric_hash)

            # Keep only 64 digits
            implementation_uid = numeric_hash_str[:64]

            uid = UID(implementation_uid)

            # Validate UID
            if not uid.is_valid:
                raise ValueError("Generated ImplementationClassUID is invalid")

            return uid

        except Exception:
            return PYDICOM_IMPLEMENTATION_UID

    @staticmethod
    def _sanitize_path_component(value: str) -> str:
        value = re.sub(r'[.<>:"/\\|?*\x00-\x1f]', "_", value.strip())
        value = value.rstrip(" .")

        if not value:
            raise ValueError("Invalid path component.")

        return value

    @staticmethod
    def _normalize_cs(value: str | None) -> str:
        if value is None:
            return ""
        text = str(value).strip().upper()
        text = re.sub(r"[^A-Z0-9 _]", "_", text)
        return text[:16]

    @staticmethod
    def _parse_acquisition_datetime(image: IvisImageInfo) -> datetime | None:
        raw_date = image.get_metadata_value("Acquisition Date")
        raw_time = image.get_metadata_value("Acquisition Time")

        try:
            return datetime.strptime(
                f"{str(raw_date).strip()} {str(raw_time).strip()}",
                "%A, %B %d, %Y %H:%M:%S"
            )
        except ValueError:
            return None

    @staticmethod
    def _set_acquisition_datetime(image: IvisImageInfo, ds: FileDataset) -> FileDataset:
        dt = IvisDicomGenerator._parse_acquisition_datetime(image) or datetime.now()

        ds.AcquisitionDate = dt.strftime("%Y%m%d")
        ds.AcquisitionTime = dt.strftime("%H%M%S")

        return ds
