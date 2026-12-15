PRIVATE_GROUP = 0x0011
PRIVATE_CREATOR = "IVIS_PERKINELMER"

# element -> (AnalyzedClickInfo key, VR). Keep the names aligned with
# IVIS_PRIVATE_TAGS in uploader/services/dicom/dicom_tag_reader_service.py.
IMAGE_PRIVATE_TAGS = {
    0x1001: ("Binning Factor", "US"),
    0x1002: ("f Number", "US"),
    0x1003: ("Field of View", "DS"),
    0x1004: ("Filter Position", "US"),
    0x1005: ("Emission filter", "LO"),
    0x1006: ("Exposure Time Sec", "DS"),
    0x1007: ("Read Bias Level", "DS"),
    0x1008: ("Demand Temperature", "DS"),
    0x1009: ("Measured Temperature", "DS"),
    0x1010: ("Data Multiplier", "US"),
    0x1011: ("Background Exposure (Seconds)", "DS"),
    0x1012: ("Luminescent Exposure (Seconds)", "DS"),
    0x1013: ("Luminescent Exposure Units", "LO"),
    0x1014: ("Excitation filter", "LO"),
    0x1015: ("Acquisition Seconds", "LO"),
    0x1016: ("Pixel Width", "LO"),
    0x1017: ("Pixel Height", "LO"),
    0x1018: ("Image Units", "LO"),
    0x1019: ("Object radius", "LO"),
    0x1020: ("Subject size", "LO"),
    0x1021: ("Subject Type", "LO"),
    0x1022: ("Error Wave", "LO"),
    0x1023: ("Image Subtype", "LO"),
    0x1024: ("Fluorescence level", "LO"),
    0x1025: ("Fluorescence level string", "LO"),
    0x1026: ("Probe Count", "LO"),
    0x1027: ("Probe", "LO"),
    0x1028: ("Cosmic", "LO"),
    0x1029: ("Cosmic Corrected", "LO"),
    0x1030: ("Background Corrected", "LO"),
    0x1031: ("Flat Field Corrected", "LO"),
    0x1032: ("Adapative FL corrected", "LO"),  # sic, Living Image spelling
    0x1033: ("FL Background Corrected", "LO"),
    0x1034: ("Lens Distortion Corrected", "LO"),
    0x1035: ("AOI Corrected", "LO"),
    0x1036: ("AOI Corrected Probe", "LO"),
    0x1037: ("Intensity Calibration", "LO"),
    0x1038: ("Reuse Image from ClickNumber", "LO"),
    0x1043: ("Acquisition Date", "LO"),
    0x1044: ("Acquisition Time", "LO"),
}

ROIS_ELEMENT = 0x1039
TAGS_ELEMENT = 0x1040
COMMENTS_ELEMENT = 0x1041
ADDITIONAL_ELEMENT = 0x1042
