"""
SPA-specific binary layouts, one module per section kind.
"""

from .header import SPAHeader
from .section import SectionMeta, Section
from .spectrum import SpectrumMeta, next_power_of_two
from .flags import ProcessingFlags
from .interferogram import InterferogramMeta
from .arrays import DataArray, Interferogram, Spectrum
from .bench import BenchOptics
from .custom_info import CustomInfoBoxes
from .experiment_info import (
    ExperimentAccessoryInfo,
    ExperimentAccessoryInfoShort,
    ExperimentInfo,
    LaserFrequencyInfo,
    PeakTable,
    PeakTableInfo,
    StepscanInfo,
    SystemStatusInfo,
    parse_peak_table,
)
from .annotations import Annotation, Annotations, BasicAnnotation, BasicAnnotations
from .text import Comment, DescriptionAndHistory, TextSection
from .payloads import INFO_PAYLOADS, SECTION_PAYLOADS
from .obc_filters import OBCFILTERS, OBCFiltersField
