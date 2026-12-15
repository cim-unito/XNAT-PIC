from pathlib import Path

from converter.dicom_converter.ivis_2_dicom.ivis_dataclasses.ivis_scan_info import \
    IvisScanInfo
from converter.dicom_converter.ivis_2_dicom.ivis_dicom_generator import \
    IvisDicomGenerator
from converter.dicom_converter.ivis_2_dicom.ivis_metadata_parser import \
    IvisMetadataParser
from enums.converter_level import ConverterLevel


class Ivis2DicomConverter:
    def __init__(self):
        self._src = None
        self._dst = None

    def convert(self, src_dst: list[str], level: ConverterLevel) -> tuple[int, list[tuple[Path, Exception]]]:
        self._src = Path(src_dst[0])
        self._dst = Path(src_dst[1])

        click_file, analyzed_file = self._find_metadata_files()
        if not click_file and not analyzed_file:
            raise ValueError("ClickInfo metadata file not found.")

        scan_info = IvisScanInfo.from_metadata(
            self._src,
            IvisMetadataParser(click_file).parse() if click_file else None,
            IvisMetadataParser(analyzed_file).parse() if analyzed_file else None,
        )

        return IvisDicomGenerator(scan_info).generate_dicom(self._dst, level)

    def _find_metadata_files(self) -> tuple[Path | None, Path | None]:
        """
        Search for ClickInfo (general metadata) and AnalyzedClickInfo (image
        metadata). If neither exists, use as ClickInfo any file that contains
        the word clickinfo.
        """
        files = [f for f in self._src.iterdir() if f.is_file()]

        def find(stem: str) -> Path | None:
            return next((f for f in files if f.stem.lower() == stem), None)

        click_file = find("clickinfo")
        analyzed_file = find("analyzedclickinfo")

        if not click_file and not analyzed_file:
            click_file = next(
                (f for f in files if "clickinfo" in f.name.lower()), None)

        return click_file, analyzed_file
