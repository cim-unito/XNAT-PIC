from dataclasses import dataclass, field

from converter.dicom_converter.ivis_2_dicom.ivis_dataclasses.ivis_click_info import ClickInfo
from converter.dicom_converter.ivis_2_dicom.ivis_dataclasses.ivis_image_info import IvisImageInfo
from converter.dicom_converter.ivis_2_dicom.ivis_dataclasses.ivis_metadata import IvisMetadata


@dataclass
class AnalyzedClickInfo:
    """Image metadata and analysis annotations of an IVIS acquisition."""
    luminescent: IvisImageInfo | None = None
    photograph: IvisImageInfo | None = None
    luminescent_corrected: IvisImageInfo | None = None
    photograph_corrected: IvisImageInfo | None = None
    rois: str = ""
    tags: str = ""
    comments: str = ""
    # Subject and user fields, used when they are empty in ClickInfo.
    general: ClickInfo = field(default_factory=ClickInfo)

    @classmethod
    def from_metadata(cls, metadata: IvisMetadata) -> "AnalyzedClickInfo":
        def image(section_name: str) -> IvisImageInfo | None:
            return next(
                (i for i in metadata.get_images()
                 if i.section.lower() == section_name),
                None,
            )

        def text(section_name: str) -> str:
            lines = []
            for section in metadata.get_sections():
                if section.name.lower() == section_name:
                    # The header may carry a value ("*** Comments: text").
                    header = section.get_metadata_value(section.name)
                    if header and not any(
                            line.strip().startswith(f"{section.name}:")
                            for line in section.raw_lines):
                        lines.append(str(header))
                    # Raw lines keep the text following a '#'.
                    lines.extend(section.raw_lines)
            return "\n".join(line.strip() for line in lines if line.strip())

        return cls(
            luminescent=image("luminescent image"),
            photograph=image("photographic image"),
            luminescent_corrected=image("saved luminescent corrected image"),
            photograph_corrected=image("saved photographic corrected image"),
            rois=text("rois"),
            tags=text("tags"),
            comments=text("comments"),
            general=ClickInfo.from_metadata(metadata),
        )
