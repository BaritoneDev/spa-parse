"""
Which struct describes which section or experiment-information subtype.

Sections and subtypes that are not listed have no typed payload yet; their
bytes are available through Section.raw / ExperimentInfo.raw.
"""

from ..binary import SizeMismatchError
from ..enums import INFO_TYPES, SECTION_TYPES
from .annotations import Annotations, BasicAnnotations
from .arrays import ChildSpectrum, Interferogram, Spectrum
from .bench import BenchOptics
from .custom_info import CustomInfoBoxes
from .experiment_info import (
    ExperimentAccessoryInfo,
    ExperimentAccessoryInfoShort,
    ExperimentInfo,
    LaserFrequencyInfo,
    PeakTableInfo,
    StepscanInfo,
    SystemStatusInfo,
)
from .flags import ProcessingFlags
from .interferogram import InterferogramMeta
from .member import MemberTitle, MemberTitleShort
from .ratio import RatioState
from .spectrum import SpectrumMeta
from .text import Comment, DescriptionAndHistory


SECTION_PAYLOADS = {
    SECTION_TYPES.METADATA_SPECTRUM: SpectrumMeta,
    SECTION_TYPES.SPECTRUM: Spectrum,
    SECTION_TYPES.SAMPLE_INTERFEROGRAM: Interferogram,
    SECTION_TYPES.BACKGROUND_INTERFEROGRAM: Interferogram,
    SECTION_TYPES.USER_TEXT_COMMENT_BOX: Comment,
    SECTION_TYPES.DESCRIPTION_AND_HISTORY: DescriptionAndHistory,
    SECTION_TYPES.METADATA_SAMPLE_INTERFEROGRAM: InterferogramMeta,
    SECTION_TYPES.METADATA_BACKGROUND_INTERFEROGRAM: InterferogramMeta,
    SECTION_TYPES.BASIC_ANNOTATIONS: BasicAnnotations,
    SECTION_TYPES.PROCESSING_FLAGS: ProcessingFlags,
    SECTION_TYPES.BENCH_SETTINGS_AND_OPTICS: BenchOptics,
    SECTION_TYPES.MEMBER_TITLE: (MemberTitle, MemberTitleShort),
    SECTION_TYPES.EXPERIMENT_INFORMATION: ExperimentInfo,
    SECTION_TYPES.CUSTOM_INFO_1_2: CustomInfoBoxes,
    SECTION_TYPES.ANNOTATIONS: Annotations,
    SECTION_TYPES.NEWER_LAYOUT_ZEROS: RatioState,
    **{section_type: ChildSpectrum for section_type in ChildSpectrum.METAS},
    **{section_type: InterferogramMeta for section_type in ChildSpectrum.METAS.values()},
}

INFO_PAYLOADS = {
    INFO_TYPES.STEPSCAN: StepscanInfo,
    INFO_TYPES.EXPERIMENT_AND_ACCESSORY: (ExperimentAccessoryInfo, ExperimentAccessoryInfoShort),
    INFO_TYPES.SYSTEM_STATUS: SystemStatusInfo,
    INFO_TYPES.LASERFREQ: LaserFrequencyInfo,
    INFO_TYPES.PEAK_TABLE: PeakTableInfo,
}


def build_payload(registry, key, file, offset, size, strict=True):
    """
    Build the struct registered for key over [offset, offset + size), the
    region its header gives it.

    A registry entry can be a tuple of layouts: the one whose SIZE equals
    size is used, else the first.

    Returns None for unregistered keys.  The struct is checked against the
    size (BinaryStruct.check_size): it must fill the region exactly, except
    for the padding its TRAILING allows.  Raises SizeMismatchError.

    strict=False is for OMNIC's own files; it is passed on to the struct,
    which decides what else to accept (ExperimentInfo.check_size).
    """
    cls = registry.get(key)

    if cls is None:
        return None

    if isinstance(cls, tuple):
        cls = next((c for c in cls if c.declared_size() == size), cls[0])

    if size < cls.minimum_size():
        raise SizeMismatchError(
            f"{cls.__name__}: needs at least {cls.minimum_size()} bytes, "
            f"its header gives {size}"
        )

    payload = cls(file, offset, size)
    payload._strict = strict
    payload.check_size()

    return payload
