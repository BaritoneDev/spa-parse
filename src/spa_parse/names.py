"""
Python attribute and HDF5 group names for SPA section and info types.
"""

from .enums import INFO_TYPES, SECTION_TYPES


__all__ = [
    "SECTION_NAMES",
    "HDF_GROUP_NAMES",
    "INFO_NAMES",
]

# Attribute name used for a section's decoded payload.
SECTION_NAMES = {
    SECTION_TYPES.METADATA_SPECTRUM: "spectrum_meta",
    SECTION_TYPES.SPECTRUM: "spectrum",
    SECTION_TYPES.USER_TEXT_COMMENT_BOX: "comment",
    SECTION_TYPES.DESCRIPTION_AND_HISTORY: "description_history",
    SECTION_TYPES.METADATA_SAMPLE_INTERFEROGRAM: "ifg_meta",
    SECTION_TYPES.METADATA_BACKGROUND_INTERFEROGRAM: "ifg_bg_meta",
    SECTION_TYPES.SAMPLE_INTERFEROGRAM: "ifg",
    SECTION_TYPES.BACKGROUND_INTERFEROGRAM: "ifg_bg",
    SECTION_TYPES.BASIC_ANNOTATIONS: "annotations",
    SECTION_TYPES.PROCESSING_FLAGS: "processing_flags",
    SECTION_TYPES.BENCH_SETTINGS_AND_OPTICS: "bench_optics",
    SECTION_TYPES.MEMBER_TITLE: "member_title",
    SECTION_TYPES.EXPERIMENT_INFORMATION: "experiment_info",
    SECTION_TYPES.CUSTOM_INFO_1_2: "custom_info",
    SECTION_TYPES.ANNOTATIONS: "annotations",
    SECTION_TYPES.NEWER_LAYOUT_ZEROS: "ratio_state",
    SECTION_TYPES.METADATA_CHILD_2: "child_2_meta",
    SECTION_TYPES.CHILD_2: "child_2",
    SECTION_TYPES.METADATA_CHILD_3: "child_3_meta",
    SECTION_TYPES.CHILD_3: "child_3",
    SECTION_TYPES.METADATA_CHILD_4: "child_4_meta",
    SECTION_TYPES.CHILD_4: "child_4",
    SECTION_TYPES.METADATA_CHILD_5: "child_5_meta",
    SECTION_TYPES.CHILD_5: "child_5",
    SECTION_TYPES.METADATA_SPLIT_SECOND_HALF: "split_second_half_meta",
    SECTION_TYPES.SPLIT_SECOND_HALF: "split_second_half",
    SECTION_TYPES.METADATA_CHILD_11: "child_11_meta",
    SECTION_TYPES.CHILD_11: "child_11",
}

# HDF5 group name; metadata and data of the same kind share a group.
HDF_GROUP_NAMES = {
    SECTION_TYPES.METADATA_SPECTRUM: "spectrum",
    SECTION_TYPES.SPECTRUM: "spectrum",
    SECTION_TYPES.USER_TEXT_COMMENT_BOX: "comment",
    SECTION_TYPES.DESCRIPTION_AND_HISTORY: "description_history",
    SECTION_TYPES.METADATA_SAMPLE_INTERFEROGRAM: "ifg",
    SECTION_TYPES.METADATA_BACKGROUND_INTERFEROGRAM: "ifg_bg",
    SECTION_TYPES.SAMPLE_INTERFEROGRAM: "ifg",
    SECTION_TYPES.BACKGROUND_INTERFEROGRAM: "ifg_bg",
    SECTION_TYPES.BASIC_ANNOTATIONS: "annotations",
    SECTION_TYPES.PROCESSING_FLAGS: "processing_flags",
    SECTION_TYPES.BENCH_SETTINGS_AND_OPTICS: "bench_optics",
    SECTION_TYPES.MEMBER_TITLE: "member_title",
    SECTION_TYPES.EXPERIMENT_INFORMATION: "experiment_info",
    SECTION_TYPES.CUSTOM_INFO_1_2: "custom_info",
    SECTION_TYPES.ANNOTATIONS: "annotations",
    SECTION_TYPES.NEWER_LAYOUT_ZEROS: "ratio_state",
    SECTION_TYPES.METADATA_CHILD_2: "child_2",
    SECTION_TYPES.CHILD_2: "child_2",
    SECTION_TYPES.METADATA_CHILD_3: "child_3",
    SECTION_TYPES.CHILD_3: "child_3",
    SECTION_TYPES.METADATA_CHILD_4: "child_4",
    SECTION_TYPES.CHILD_4: "child_4",
    SECTION_TYPES.METADATA_CHILD_5: "child_5",
    SECTION_TYPES.CHILD_5: "child_5",
    SECTION_TYPES.METADATA_SPLIT_SECOND_HALF: "split_second_half",
    SECTION_TYPES.SPLIT_SECOND_HALF: "split_second_half",
    SECTION_TYPES.METADATA_CHILD_11: "child_11",
    SECTION_TYPES.CHILD_11: "child_11",
}

# Attribute name for each EXPERIMENT_INFORMATION subtype.
INFO_NAMES = {
    INFO_TYPES.STEPSCAN: "stepscan_meta",
    INFO_TYPES.EXPERIMENT_AND_ACCESSORY: "experiment_accessory",
    INFO_TYPES.SYSTEM_STATUS: "system",
    INFO_TYPES.DETECTOR_DC: "detector_dc",
    INFO_TYPES.LASERFREQ: "laserfreq",
    INFO_TYPES.PEAK_TABLE: "peak_table",
    # Experiment / configuration file parameter sets.
    INFO_TYPES.BENCH_PARAMETERS: "bench_parameters",
    INFO_TYPES.DISPLAY_PARAMETERS: "display_parameters",
    INFO_TYPES.DATA_COLLECTION_PARAMETERS: "data_collection_parameters",
    INFO_TYPES.SEARCH_PARAMETERS: "search_parameters",
    INFO_TYPES.BENCH_ACCESSORY_PARAMETERS: "bench_accessory_parameters",
    INFO_TYPES.SERIES_COLLECT_PARAMETERS: "series_collect_parameters",
    INFO_TYPES.OPTIONS_PARAMETERS: "options_parameters",
    INFO_TYPES.REPORT_PARAMETERS: "report_parameters",
    INFO_TYPES.REPORT_FIELD_PARAMETERS: "report_field_parameters",
    INFO_TYPES.SPECTRAL_QUALITY_PARAMETERS: "spectral_quality_parameters",
    INFO_TYPES.SSC: "ssc",
    INFO_TYPES.EXINFO: "exinfo",
    INFO_TYPES.NIR_DARK: "nir_dark",
    INFO_TYPES.SPECTRUM_HEADER: "spectrum_header",
    INFO_TYPES.SERIES_DISPLAY: "series_display",
}
