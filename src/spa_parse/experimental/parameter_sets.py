"""
Experimental: OMNIC parameter-set structs for the info subtypes found in
OMNIC experiment, configuration and report files.

The info subtypes are OMNIC parameter-set IDs; the field names of subtype N
are OMNIC's own parameter names, and the types and offsets follow OMNIC's
definition of each set.

Strings are CString: OMNIC leaves stale text after the NUL in these
buffers (e.g. "Alpha3\0 MAGNA").

These structs start at the info header's aux field (section offset + 6)
and are info_length bytes long: for these subtypes aux is the first field
(it varies, e.g. 0x6666 is the low half of BenchVersion = 0.9).  They are
not registered in INFO_PAYLOADS; use parameter_set(info).

DETECTOR_DC blocks of 32 bytes (8 of the 14 fields) use
DetectorDCParametersShort.  SpectralQualityParameters keeps the checks raw.
"""

from ..binary import BinaryStruct, CString, Enum16, Float32, Int16, Int32, UInt16, UInt32
from ..enums import (
    BEAMPATH_TYPES,
    BENCH_TYPES,
    INFO_TYPES,
    SOURCE_TYPES,
)


# Offset of aux, where these structs start, within the info section.
AUX_OFFSET = 0x06


class DetectorDCParameters(BinaryStruct):
    """INFO_TYPES.DETECTOR_DC (0x9D), OMNIC "DetectorDC"."""

    DCOffsetSample = Float32(0x00)      # e.g. -0.0002
    DCCountSample = Float32(0x04)       # 10.0 or 16.0
    DCOffsetBackground = Float32(0x08)
    DCCountBackground = Float32(0x0C)
    Parameter0 = Float32(0x10)           # Parameter0..5, Float1..3 and
    Parameter1 = Float32(0x14)           # UnApplied are 0 in all records
    Parameter2 = Float32(0x18)
    Parameter3 = Float32(0x1C)
    Parameter4 = Float32(0x20)
    Parameter5 = Float32(0x24)
    Float1 = Float32(0x28)
    Float2 = Float32(0x2C)
    Float3 = Float32(0x30)
    UnApplied = Float32(0x34)           # ScaleLinearizeIFG: 1 before, 0 after linearizing

    SIZE = 0x38


class DetectorDCParametersShort(BinaryStruct):
    """
    The 32-byte form of INFO_TYPES.DETECTOR_DC: the first 8 of the 14 fields
    (Nicolet 6700 samples of RepOD K7WUSF: offsets about -0.048, counts 200,
    Parameter0..3 zero).

    -DCOffset / DCCount is within about 10 % of the stored interferogram's
    mean (correlation 0.90, 18 DTGS files), so DCOffset looks like the
    per-scan mean summed over DCCount scans, with the opposite sign.
    DCOffsetBackground is the same in every file that used the same
    background, so it identifies the background.
    """

    DCOffsetSample = Float32(0x00)
    DCCountSample = Float32(0x04)
    DCOffsetBackground = Float32(0x08)
    DCCountBackground = Float32(0x0C)
    Parameter0 = Float32(0x10)
    Parameter1 = Float32(0x14)
    Parameter2 = Float32(0x18)
    Parameter3 = Float32(0x1C)

    SIZE = 0x20


class BenchParameters(BinaryStruct):
    """
    INFO_TYPES.BENCH_PARAMETERS (0x06), OMNIC "Bench".

    The bench's own parameter file ends
    with the same SerialNum ... HighCutoff block.  OMNIC also lists
    Detector and SmartAccID/Name/SerNum/PartNum, which are not stored.
    """

    BenchVersion = Float32(0x00)                    # 0.9
    BenchType = Enum16(0x04, BENCH_TYPES)
    DriverVersion = Float32(0x06)                   # e.g. 8.03
    BeamPath = Enum16(0x0A, BEAMPATH_TYPES)
    Source = Enum16(0x0C, SOURCE_TYPES)
    Beamsplitter = Int16(0x0E)                      # slot number + 1, not a BEAMSPLITTER_TYPES code
    Aperture = Float32(0x10)
    Velocity = Float32(0x14)                        # cm/s, e.g. 0.4747
    SSP = Float32(0x18)                             # sample spacing
    HighPassFilter = Float32(0x1C)                  # Hz
    LowPassFilter = Float32(0x20)                   # Hz
    ADC = UInt16(0x24)                              # bits: 20 or 24
    Gain = Float32(0x26)
    BidirectionalScan = UInt16(0x2A)
    RapidScanState = UInt16(0x2C)
    SDP = UInt32(0x2E)                              # scan data points
    PeakPosition = Int32(0x32)                      # about SDP / 2
    LaserFreq = Float32(0x36)                       # e.g. 15799
    LaserAdjust = Float32(0x3A)
    PeakRange = UInt32(0x3E)
    ZPDPos = UInt32(0x42)
    RetraceVel = Float32(0x46)                      # cm/s, e.g. 5.0
    SampleShuttle = UInt16(0x4A)
    SerialNum = CString(0x4C, 17)               # e.g. "AKX0901272"
    ModelNum = UInt16(0x5D)
    MaxResolution = UInt16(0x5F)
    SettleTime = UInt32(0x61)                       # 200 in all records
    # A bench-driver feature bitmap ("Accessories Bitmap"), built by the
    # bench driver from fixed bits, e.g.
    # 4128807 (0x3F0027); BenchOptics.accessory_id takes it in spectra
    # collected without a smart accessory.
    Accessories = UInt32(0x65)
    MaxAptDia = Float32(0x69)
    LowCutoff = Float32(0x6D)                       # cm-1
    HighCutoff = Float32(0x71)                      # cm-1

    SIZE = 0x75


class SpectralQualityParameters(BinaryStruct):
    """
    INFO_TYPES.SPECTRAL_QUALITY_PARAMETERS (0x78), OMNIC
    "SpecQual": the experiment's quality-check settings, counterpart of
    ExperimentAccessoryInfo (0x79, "SpecQualResults").

    The head mirrors ExperimentAccessoryInfo.  The checks (Window ...
    TotalAbsorbLevel, with a variable-length accessory string) are kept in
    body.  Records are 1053 bytes, or 793 without LongParamSetTitle (older
    version, Version 1).
    """

    Version = UInt16(0x000)                         # 4 or 1 (aux)
    ParamSetTitle = CString(0x002, 80)
    ExperimentTitle = CString(0x052, 64)
    ExperimentDesc = CString(0x092, 255)

    # The checks take 392 bytes in both versions; LongParamSetTitle follows.
    _BODY = 0x191
    _BODY_SIZE = 392
    _LONG_TITLE = _BODY + _BODY_SIZE
    _LONG_TITLE_SIZE = 260

    def _size(self):
        return self.available_size

    SIZE = _size

    def _has_long_title(self):
        return self.available_size >= self._LONG_TITLE + self._LONG_TITLE_SIZE

    @property
    def body(self):
        size = min(self._BODY_SIZE, self.available_size - self._BODY)
        return self._file.read(self._offset + self._BODY, size)

    @property
    def LongParamSetTitle(self):
        if not self._has_long_title():
            return None

        return CString(self._LONG_TITLE, self._LONG_TITLE_SIZE).read(self._file, self._offset)


class BenchAccessoryParameters(BinaryStruct):
    """
    INFO_TYPES.BENCH_ACCESSORY_PARAMETERS (0x2F), OMNIC
    "Accessory" (GC interface, microscope and user ports).
    """

    GCLPRampAmp = Float32(0x00)
    GCLPRampFreq = Float32(0x04)
    GCLPSetTemp = Float32(0x08)
    GCTLRampAmp = Float32(0x0C)
    GCTLRampFreq = Float32(0x10)
    GCTLSetTemp = Float32(0x14)
    GCLPTemp = Float32(0x18)
    GCTLTemp = Float32(0x1C)
    GCFIDInput = Float32(0x20)
    GCRefTemp = Float32(0x24)
    GCCntlStat = UInt16(0x28)
    GCCntlReset = UInt16(0x2A)
    MicViewPort = UInt16(0x2C)
    MicEnaVPort = UInt16(0x2E)
    MicViewType = UInt16(0x30)
    MainUserPort = UInt16(0x32)
    UserPort2 = UInt16(0x34)

    SIZE = 0x36


class DisplayParameters(BinaryStruct):
    """
    INFO_TYPES.DISPLAY_PARAMETERS (0x20), OMNIC "Display": a spectral window.

    The Show... and similar flags are 0/1 uint16.  Field<n> has no known name.
    """

    ShowAnnotation = UInt16(0x00)
    ShowXAxis = UInt16(0x02)
    ShowYAxis = UInt16(0x04)
    ShowTitleControl = UInt16(0x06)
    ShowToolPalette = UInt16(0x08)
    ShowXViewControl = UInt16(0x0A)
    ShowReadOut = UInt16(0x0C)
    ShowSpectralDisplay = UInt16(0x0E)
    ShowScrollBar = UInt16(0x10)
    ShowGrid = UInt16(0x12)
    Mode = Int16(0x14)
    XAxisMode = Int16(0x16)
    XStart = Float32(0x18)
    XEnd = Float32(0x1C)
    Panes = UInt16(0x20)
    PaneLocks = UInt32(0x22)
    SamplingInfo = UInt16(0x26)
    SIConfig = UInt16(0x28)
    CurTool = Int16(0x2A)
    XCrossHairLoc = Float32(0x2C)
    YCrossHairLoc = Float32(0x30)
    PeakLoc = Float32(0x34)
    StartPeakBase = Float32(0x38)
    EndPeakBase = Float32(0x3C)
    PeakHeight = Float32(0x40)
    StartAreaRegion = Float32(0x44)
    EndAreaRegion = Float32(0x48)
    StartAreaBase = Float32(0x4C)
    EndAreaBase = Float32(0x50)
    Area = Float32(0x54)
    XCrossHairVal = Float32(0x58)
    YCrossHairVal = Float32(0x5C)
    SelectedColor = UInt32(0x60)
    YAxisMode = Int16(0x64)
    YStartScale = Float32(0x66)
    YEndScale = Float32(0x6A)
    RegionStart = Float32(0x6E)
    RegionEnd = Float32(0x72)
    BoxTop = Float32(0x76)
    BoxBottom = Float32(0x7A)
    BoxLeft = Float32(0x7E)
    BoxRight = Float32(0x82)
    ConnectAnnotation = UInt16(0x86)
    XandYDefaultAnnotation = UInt16(0x88)
    AllAnnotation = UInt16(0x8A)
    ScaleAll = UInt16(0x8C)
    AutoStack = UInt16(0x8E)
    Field47 = UInt16(0x90)
    XAxisUnits = UInt16(0x92)
    UncorrectedArea = Float32(0x94)
    UncorrectedPeakHeight = Float32(0x98)
    OverlayTitles = UInt16(0x9C)
    Field52 = UInt16(0x9E)
    Field53 = UInt16(0xA0)

    SIZE = 0xA2


PARAMETER_SETS = {
    INFO_TYPES.DETECTOR_DC: DetectorDCParameters,
    INFO_TYPES.BENCH_PARAMETERS: BenchParameters,
    INFO_TYPES.SPECTRAL_QUALITY_PARAMETERS: SpectralQualityParameters,
    INFO_TYPES.BENCH_ACCESSORY_PARAMETERS: BenchAccessoryParameters,
    INFO_TYPES.DISPLAY_PARAMETERS: DisplayParameters,
}


def parameter_set(info):
    """
    The experimental struct for an ExperimentInfo section, or None.

    It starts at the aux field and covers info_length bytes.  A record
    shorter than the struct raises SizeMismatchError.
    """
    from ..structs.payloads import build_payload

    registry = PARAMETER_SETS

    if info.info_type == INFO_TYPES.DETECTOR_DC and info.info_length == DetectorDCParametersShort.SIZE:
        registry = {INFO_TYPES.DETECTOR_DC: DetectorDCParametersShort}

    return build_payload(
        registry,
        info.info_type,
        info._file,
        info.offset + AUX_OFFSET,
        info.info_length,
    )
