from dataclasses import dataclass, field, replace
from pathlib import Path

from converter.dicom_converter.ivis_2_dicom.ivis_dataclasses.ivis_analyzed_click_info import AnalyzedClickInfo
from converter.dicom_converter.ivis_2_dicom.ivis_dataclasses.ivis_click_info import ClickInfo
from converter.dicom_converter.ivis_2_dicom.ivis_dataclasses.ivis_image_info import IvisImageInfo
from converter.dicom_converter.ivis_2_dicom.ivis_dataclasses.ivis_metadata import IvisMetadata


@dataclass
class IvisScanInfo:
    """ClickInfo and AnalyzedClickInfo of one scan folder."""
    folder: Path
    click_info: ClickInfo
    analyzed: AnalyzedClickInfo
    # Image sections of ClickInfo, used when AnalyzedClickInfo lacks them.
    raw_images: AnalyzedClickInfo = field(default_factory=AnalyzedClickInfo)

    @classmethod
    def from_metadata(
            cls,
            folder: Path,
            click: IvisMetadata | None,
            analyzed: IvisMetadata | None,
    ) -> "IvisScanInfo":
        analyzed_info = AnalyzedClickInfo.from_metadata(analyzed or IvisMetadata())
        click_info = ClickInfo.from_metadata(click or IvisMetadata())
        return cls(
            folder=folder,
            # ClickInfo wins, AnalyzedClickInfo only fills its empty fields.
            click_info=click_info.filled_from(analyzed_info.general),
            analyzed=analyzed_info,
            raw_images=AnalyzedClickInfo.from_metadata(click or IvisMetadata()),
        )

    def get_series(self) -> dict[str, list[tuple[int, IvisImageInfo]]]:
        """
        Return the images existing on disk for each series as
        ``(instance number, image)``: 1 = original, 2 = corrected.
        """
        series = {}
        for name in ("luminescent", "photograph"):
            original = getattr(self.analyzed, name) or getattr(self.raw_images, name)
            corrected = getattr(self.analyzed, f"{name}_corrected")

            if corrected is None:
                # The corrected section of ClickInfo describes the uncorrected
                # data, so reuse the original one without its intensity unit.
                metadata = dict(original.metadata) if original else {}
                for key in ("Intensity Calibration", "Image Units",
                            "Background Corrected", "Flat Field Corrected",
                            "Cosmic Corrected", "Adapative FL corrected",
                            "FL Background Corrected", "Lens Distortion Corrected"):
                    metadata.pop(key, None)
                corrected = IvisImageInfo(
                    section=f"saved {name} corrected image", filename=None,
                    file_path=None, metadata=metadata)

            if original is None:
                original = IvisImageInfo(
                    section=f"{name} image", filename=None, file_path=None)

            images = []
            for number, image, stem in (
                    (1, original, name),
                    (2, corrected, f"{name}FloatCorrected")):
                path = self._locate(image, stem)
                if path:
                    images.append(
                        (number, replace(image, filename=path.name, file_path=path)))

            if images:
                series[name] = images

        return series

    def _locate(self, image: IvisImageInfo, default_stem: str) -> Path | None:
        if image.file_path and image.file_path.is_file():
            return image.file_path

        for file in sorted(self.folder.iterdir()):
            if (file.is_file()
                    and file.suffix.lower() in {".tif", ".tiff"}
                    and file.stem.lower() == default_stem.lower()):
                return file

        return None
