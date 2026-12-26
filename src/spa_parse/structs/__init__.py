"""
SPA-specific binary layouts, one module per section kind.
"""

from .header import SPAHeader
from .section import SectionMeta, Section
from .spectrum import SpectrumMeta, next_power_of_two
from .flags import ProcessingFlags
from .interferogram import InterferogramMeta
from .arrays import ChildSpectrum, DataArray, Interferogram, Spectrum
from .ratio import RatioState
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
from .member import MemberTitle, MemberTitleShort
from .text import Comment, DescriptionAndHistory, TextSection
from .parameter_sets import PARAMETER_SETS, ParameterSet
from .configuration import (
    MenuItem,
    Signature,
    SignatureText,
    ToolbarButton,
    ToolbarCommand,
    ToolbarState,
    WheelRecord,
)
from .quant import QUANT_BLOCKS, QuantMethod, QuantMethodHeader, QuantOptions, QuantRegion
from .payloads import INFO_PAYLOADS, SECTION_PAYLOADS
from .obc_filters import OBCFILTERS, OBCFiltersField
