"""
Experimental layouts: fitted to OMNIC's own files and name lists, not yet
verified.  Names and offsets may change without notice.
"""

from .parameter_sets import (
    PARAMETER_SETS,
    BenchAccessoryParameters,
    BenchParameters,
    DetectorDCParameters,
    DetectorDCParametersShort,
    DisplayParameters,
    SpectralQualityParameters,
    parameter_set,
)
from . import transform_extensions
from .transform import (
    apodization,
    dc_correct,
    fft_size,
    recompute_spectrum,
    resample,
    single_beam,
    transform_interferogram,
)
