"""
The parameter sets started here; they are now part of spa_parse
(structs/parameter_sets.py) and ExperimentInfo.payload returns them.  These
names remain for existing code.
"""

from ..structs.parameter_sets import (
    PARAMETER_SETS,
    BenchAccessoryParameters,
    BenchParameters,
    DetectorDCParameters,
    DisplayParameters,
    SpectralQualityParameters,
)

# The 32-byte form is the start of the same layout.
DetectorDCParametersShort = DetectorDCParameters


def parameter_set(info):
    """The parameter set of an ExperimentInfo (its payload), or None if it is another kind of block."""
    return info.payload if info.info_type in PARAMETER_SETS else None
