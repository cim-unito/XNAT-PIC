from dataclasses import dataclass, fields

from converter.dicom_converter.ivis_2_dicom.ivis_dataclasses.ivis_metadata import IvisMetadata


@dataclass
class ClickInfo:
    """General metadata of an IVIS acquisition (empty string = not available)."""
    software_version: str = ""
    click_index: str = ""

    animal_number: str = ""
    sex: str = ""
    animal_model: str = ""
    animal_strain: str = ""
    experiment: str = ""

    user_id: str = ""
    group: str = ""

    camera_system_id: str = ""
    camera_system_alias: str = ""
    system_configuration: str = ""
    camera_type: str = ""
    camera_ccd_type: str = ""

    has_graph_controls: bool = False
    reversed: str = ""
    rotation: str = ""

    @classmethod
    def from_metadata(cls, metadata: IvisMetadata) -> "ClickInfo":
        sections = {section.name: section for section in metadata.get_sections()}

        def value(section_name: str, key: str) -> str:
            section = sections.get(section_name)
            found = section.get_metadata_value(key) if section else None
            return "" if found is None else str(found).strip()

        return cls(
            software_version=value("ClickNumber", "Living Image Version"),
            click_index=value("ClickNumber", "ClickNumber Index"),
            animal_number=value("User Label Name Set", "Animal Number"),
            sex=value("User Label Name Set", "Sex"),
            animal_model=value("User Label Name Set", "Animal Model"),
            animal_strain=value("User Label Name Set", "Animal Strain"),
            experiment=value("User Label Name Set", "Experiment"),
            user_id=value("User Input", "User ID"),
            group=value("User Input", "Group"),
            camera_system_id=value("Camera System Info", "Camera System ID"),
            camera_system_alias=value("Camera System Info", "Camera System alias"),
            system_configuration=value("Camera System Info", "System Configuration"),
            camera_type=value("Camera System Info", "Camera Type"),
            camera_ccd_type=value("Camera System Info", "Camera CCD Type"),
            has_graph_controls="Graph Controls" in sections,
            reversed=value("Graph Controls", "Reversed"),
            rotation=value("Graph Controls", "Rotation"),
        )

    def filled_from(self, other: "ClickInfo") -> "ClickInfo":
        """Return a copy whose empty fields are taken from ``other``."""
        return ClickInfo(**{
            f.name: getattr(self, f.name) or getattr(other, f.name)
            for f in fields(self)
        })
