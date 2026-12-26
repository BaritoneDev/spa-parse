import re
from dataclasses import dataclass

from ..binary import (
    BinaryStruct,
    Bool16,
    Enum16,
    Enum32,
    FixedString,
    Float32,
    SizeMismatchError,
    UInt16,
    UInt32,
    decode_text,
)
from ..enums import (
    ACCESSORY_TYPE,
    INFO_TYPES,
    QUALITY_STATUS,
    QUALITY_TESTS,
    QUALITY_TESTS_2,
    RESULT_FORMATS,
    STEPMODE_FLAGS,
    STEPMODE_TYPES,
    SURVEYSCAN,
    TRSADDACDC,
    TRSDCCOLLECT,
    WINDOW_TYPES,
)
from .obc_filters import OBCFiltersField


# ============================================================================
# Container
# ============================================================================

class ExperimentInfo(BinaryStruct):
    """
    SECTION_TYPES.EXPERIMENT_INFORMATION: an info header plus a subtype
    payload.

    Layout:

        0x00  UInt16  info_type
        0x02  UInt32  info_length  bytes after this field, aux included
        0x06  UInt16  aux          (STEPMODE flags/type for STEPSCAN,
                                    RESULT_FORMATS for PEAK_TABLE)
        0x08  ...     payload      info_length - 2 bytes
        ...   ...     tail         to the end of the section: alignment
                                   padding, or a length-prefixed text or
                                   metafile block (PEAK_TABLE)

    The section length is 6 + info_length rounded up to a multiple of 4,
    except for PEAK_TABLE, whose section continues with the text block.
    """

    info_type = Enum16(0x00, INFO_TYPES)
    info_length = UInt32(0x02)
    aux = UInt16(0x06)

    HEADER_SIZE = 0x08

    SIZE = None

    def check_size(self):
        """
        Check info_length against the section (available_size).

        The info block (6 + info_length bytes, from info_type through the
        payload) must fit.  The section then ends after NUL padding to a
        multiple of 4, or, for PEAK_TABLE, after the length-prefixed text
        block padded to 4.  All samples follow this.  Raises
        SizeMismatchError.

        In OMNIC's own files only the info block has to fit: OMNIC pads from
        an uncleared buffer, and a rewritten parameter set can leave the
        tail of a longer old one behind.
        """
        available = self._available_size

        if available is None:
            return

        if available < 6:
            raise SizeMismatchError(f"ExperimentInfo: {available}-byte section has no info header")

        end = 6 + self.info_length

        if end > available:
            raise SizeMismatchError(
                f"ExperimentInfo: info_length {self.info_length} runs past the "
                f"{available}-byte section"
            )

        if not self._strict:
            return

        if self.info_type == INFO_TYPES.PEAK_TABLE:
            tail = self._file.read(self._offset + end, available - end)
            length = int.from_bytes(tail[:4], "little") if len(tail) >= 4 else 0

            if not 4 < length <= len(tail) or (end + length + 3) // 4 * 4 != available:
                raise SizeMismatchError(
                    f"ExperimentInfo: PEAK_TABLE text block of {length} bytes does not "
                    f"end the {available}-byte section"
                )

            return

        padding = self._file.read(self._offset + end, available - end)

        if len(padding) > 3 or (end + len(padding)) % 4 or padding.strip(b"\x00"):
            raise SizeMismatchError(
                f"ExperimentInfo: {len(padding)} bytes after the {end}-byte info block "
                f"are not padding to a multiple of 4"
            )

    @property
    def payload_offset(self):
        return self._offset + self.HEADER_SIZE

    @property
    def payload_size(self):
        size = max(self.info_length - 2, 0)

        if self._available_size is not None:
            size = min(size, self._available_size - self.HEADER_SIZE)

        return size

    @property
    def payload(self):
        """
        The subtype struct, or None if the subtype is not ported yet.  Also
        None for a block in OMNIC's own files that does not hold the struct,
        such as a SYSTEM_STATUS with OMNIC's memory pointers instead of the
        texts (use .raw).

        For a PARAMETER_SETS subtype it is the ParameterSet, which starts at
        aux and can be shorter than its newest layout.
        """
        from .parameter_sets import PARAMETER_SETS
        from .payloads import INFO_PAYLOADS, build_payload

        if self.info_type in PARAMETER_SETS:
            return build_payload(
                PARAMETER_SETS,
                self.info_type,
                self._file,
                self._offset + 6,
                self.info_length,
                strict=self._strict,
            )

        try:
            return build_payload(
                INFO_PAYLOADS,
                self.info_type,
                self._file,
                self.payload_offset,
                self.payload_size,
                strict=self._strict,
            )
        except SizeMismatchError:
            if self._strict:
                raise

            return None

    @property
    def raw(self):
        """The subtype payload bytes."""
        return self._file.read(self.payload_offset, self.payload_size)

    @property
    def tail_raw(self):
        """Bytes after the payload up to the end of the section."""
        if self._available_size is None:
            return b""

        start = self.payload_offset + self.payload_size
        end = self._offset + self._available_size

        return self._file.read(start, end - start)

    @property
    def tail_block(self):
        """
        The contents of the length-prefixed block after the payload, or None.

        The uint32 prefix counts the whole block: itself and the contents.
        PEAK_TABLE stores its result here: text with its NUL terminator, or
        the bits of a Windows metafile (RESULT_FORMATS).
        """
        tail = self.tail_raw

        if len(tail) < 4:
            return None

        length = int.from_bytes(tail[:4], "little")

        if not 4 < length <= len(tail):
            return None

        return tail[4:length]

    @property
    def tail_text(self):
        """
        The length-prefixed text block after the payload, or None.

        PEAK_TABLE stores a text result here, as plain CR LF text for
        RESULT_FORMATS.TEXT and as RTF for RTF; a metafile gives None.
        """
        if self.result_format in (RESULT_FORMATS.WMF, RESULT_FORMATS.EMF):
            return None

        block = self.tail_block

        if block is None:
            return None

        return decode_text(block.rstrip(b"\x00"), self._file.encoding)

    @property
    def result_format(self):
        """aux as RESULT_FORMATS for PEAK_TABLE, else None."""
        if self.info_type != INFO_TYPES.PEAK_TABLE:
            return None

        try:
            return RESULT_FORMATS(self.aux)
        except ValueError:
            return self.aux

    @property
    def peak_table(self):
        """
        The parsed peak list of a plain-text "PEAKTABLE", or None.

        The RTF copy holds the same numbers and is not parsed, nor are the
        other results, such as a "SEARCHTABLE" (a library-search hit list
        with columns).
        """
        if self.result_format != RESULT_FORMATS.TEXT:
            return None

        if self.payload.name != "PEAKTABLE":
            return None

        text = self.tail_text

        if text is None:
            return None

        return parse_peak_table(text)

    @property
    def stepmode_flags(self):
        """aux as STEPMODE_FLAGS for STEPSCAN, else None."""
        if self.info_type != INFO_TYPES.STEPSCAN:
            return None

        return STEPMODE_FLAGS(self.aux)

    @property
    def stepmode_type(self):
        """aux as STEPMODE_TYPES for STEPSCAN, else None."""
        if self.info_type != INFO_TYPES.STEPSCAN:
            return None

        try:
            return STEPMODE_TYPES(self.aux)
        except ValueError:
            return self.aux


class OwnedExperimentInfo(ExperimentInfo):
    """
    An information block whose info_type is stored as 0, in some of OMNIC's
    experiment files: the class of the object it belongs to
    (Section.owner_class) tells the type.
    """

    def __init__(self, file, offset, available_size, owner_class):
        super().__init__(file, offset, available_size)
        self._owner_class = owner_class
        self._strict = False

    @property
    def info_type(self):
        return INFO_TYPES(self._owner_class)


# ============================================================================
# Subtype payloads
# ============================================================================
#
# Offsets are relative to the payload, i.e. 8 bytes after the section start.

class StepscanInfo(BinaryStruct):
    """
    INFO_TYPES.STEPSCAN payload (86 bytes, i.e. info_length - 2).

    Checked on 23 step-scan samples.  Field names and widths follow OMNIC
    newer OMNIC's step-scan parameter set (31 fields with aux); TRSNPtsAvg and
    PMAmplitude are u32, and their upper halves are 0 in all 520 step-scan
    samples.  The uint16 at 0x56 is the alignment
    padding after info_length; it is zero in all samples.  The step mode
    flags/type are in the info header (ExperimentInfo.aux).
    """

    # ms per step.  Within SettlingFactorRange steps of the ZPD (either
    # side) the settling time is SettlingTime * SettlingFactor.
    SettlingTime = UInt16(0x00)
    IntegrationTime = UInt16(0x02)
    SSDelayTime = UInt16(0x04)
    PMModFreq = UInt16(0x06)
    SynchFreq = Float32(0x08)
    SettlingFactor = UInt16(0x0C)
    PEChannels = UInt16(0x0E)
    MCIGainA = UInt16(0x10)
    MCIHPFilter = UInt16(0x12)
    MCILPFilter = UInt16(0x14)
    MCIGainB = UInt16(0x16)
    TRSNPtsAvg = UInt32(0x18)           # points averaged; 0 counts as 1
    TRSDelay = UInt32(0x1C)             # post-trigger delay: ns + 50
    TRSIDwell = UInt32(0x20)            # initial point spacing, ns
    TRSNumPoints = UInt16(0x24)
    TRSMinTrigTime = Float32(0x26)
    TRSDCCollect = Enum16(0x2A, TRSDCCOLLECT)
    TRSAddACDC = Enum16(0x2C, TRSADDACDC)
    TRSRange = Float32(0x2E)
    SurveyScan = Enum16(0x32, SURVEYSCAN)
    PMPhase = Float32(0x34)             # keeps the last PEM setting in other modes
    OBCFilters = OBCFiltersField(0x38)
    ACDCFactor = Float32(0x3A)          # 1.0 in all samples
    SMMExtPhase = Float32(0x3E)
    TRSSpaceFactor = Float32(0x42)
    # Code n: 0.5 + floor(n / 2) wavelengths for n < 10, else 0.5.
    PMAmplitude = UInt32(0x46)
    # Bit 0x10: digitizer is the 16-bit spectrometer (set) or a Gage board.
    MiscFlags = UInt16(0x4A)
    # Half-width in steps of the window around the expected ZPD where the
    # settling time is multiplied by SettlingFactor.  The UI default is 32;
    # other values come through DDE.  Confirmed by the measurement times of
    # 501 step-scan files.
    SettlingFactorRange = UInt16(0x4C)
    # Follows the sample spacing setting (2.0 in files collected with it),
    # while SpectrumMeta.sample_spacing stays 1.0.
    SampleSpacing = Float32(0x4E)
    # Not the spectral resolution: 0 in 2019/2020 files, 128 / SampleSpacing
    # from 2022 on (520 files), while the spectra have 16-64 cm-1.
    Resolution = Float32(0x52)

    SIZE = 0x56

    # Experiment files of header versions 410 (up to SettlingFactorRange) and
    # 500 (6 bytes more, 0 in both files, so SampleSpacing is uncertain there).
    OLDER_SIZES = (0x4E, 0x54)


class ExperimentAccessoryInfoShort(BinaryStruct):
    """
    INFO_TYPES.EXPERIMENT_AND_ACCESSORY payload, older 663-byte layout:
    ExperimentAccessoryInfo without LongParamSetFileName.  Found in older
    (header version 400) spectra; Version (aux) is 1 there too.
    INFO_PAYLOADS picks the layout by the payload size.

    The full layout, ExperimentAccessoryInfo, is described below.
    """

    # OMNIC lists Version and Status before the file name.  Version is the
    # info header's aux (just before this payload): 1 in all 919 records
    # (samples and OMNIC files).  Status is the outcome of the checks.
    Status = Enum16(0x000, QUALITY_STATUS)
    ParamSetFileName = FixedString(0x002, 80)
    ExperimentTitle = FixedString(0x052, 64)
    ExperimentDesc = FixedString(0x092, 255)
    Window = Enum16(0x191, WINDOW_TYPES)
    SmartAccessoryID = Enum16(0x193, ACCESSORY_TYPE)   # OMNIC "Accessory"
    # 100 bytes makes the four bitmaps and Bench
    # fill the gap up to HiResolution exactly.
    AccessoryName = FixedString(0x195, 100)
    # The checks that warned or failed; always a
    # subset of TestBitmap.
    WarnBitmap = Enum32(0x1F9, QUALITY_TESTS)
    AbortBitmap = Enum32(0x1FD, QUALITY_TESTS)
    WarnBitmap2 = Enum32(0x201, QUALITY_TESTS_2)
    AbortBitmap2 = Enum32(0x205, QUALITY_TESTS_2)
    Bench = UInt16(0x209)
    # Allowed resolution range of the experiment's parameter check (OMNIC
    # lists ParameterCheck, Resolution, HiResolution, LoResolution) and the
    # collect resolution (equal to SpectrumMeta.resolution).  In all ~970
    # records HiResolution <= SpecResolution <= LoResolution.  LoResolution
    # is not the scan count: it is 32.0 (or 8.0) for 1 to 256 scans.
    HiResolution = Float32(0x20B)
    LoResolution = Float32(0x20F)
    SpecResolution = Float32(0x213)
    LowCutOff = UInt32(0x217)
    HighCutOff = UInt32(0x21B)
    LowBenchCutOff = UInt32(0x21F)
    HighBenchCutOff = UInt32(0x223)
    # Background resolution and range, measured by the background checks
    # (BKG_RESOLUTION, BKG_SPECTRAL_RANGE); 1.0/0/0 when they did not run.
    BkgResolution = Float32(0x227)
    BkgLowCutOff = UInt32(0x22B)
    BkgHighCutOff = UInt32(0x22F)
    # Check thresholds (Level) and measured values (Actual): 1.0 unless the
    # check ran; then e.g. Level 27 / Actual 100.1.
    BkgCO2Level = Float32(0x233)
    BkgCO2Actual = Float32(0x237)
    BkgH2OLevel = Float32(0x23B)
    BkgH2OActual = Float32(0x23F)
    # Two flags around a memory pointer (0x245); 0 in all records.
    Contamination = Bool16(0x243)
    Icing = Bool16(0x249)
    PeakValue = Float32(0x24B)
    TargetIfgMin = Float32(0x24F)
    TargetIfgMax = Float32(0x253)
    FringesFreq = Float32(0x257)                       # always 1.0
    SpecCO2Level = Float32(0x25B)
    SpecCO2Actual = Float32(0x25F)
    SpecH2OLevel = Float32(0x263)
    SpecH2OActual = Float32(0x267)
    SpecBaseLevel = Float32(0x26B)
    SpecBaseOffset = Float32(0x26F)
    SpecBaseSlope = Float32(0x273)
    # The checks that ran.
    TestBitmap = Enum32(0x277, QUALITY_TESTS)
    TestBitmap2 = Enum32(0x27B, QUALITY_TESTS_2)
    ContamLevel = Float32(0x27F)
    IcingLevel = Float32(0x283)
    NoPeaksLevel = Float32(0x287)
    FringesLevel = Float32(0x28B)
    DerivativeLevel = Float32(0x28F)
    TotalAbsorbLevel = Float32(0x293)

    @property
    def Version(self):
        """OMNIC's Version: the info header's aux, stored before the payload."""
        return UInt16(0).read(self._file, self._offset - 2)

    SIZE = 0x297


class ExperimentAccessoryInfo(ExperimentAccessoryInfoShort):
    """
    INFO_TYPES.EXPERIMENT_AND_ACCESSORY payload (923 bytes in all samples).

    Field names follow OMNIC's own parameter list for this structure
    ("SpecQualResults"), which has the same order.  The structure is packed
    (no alignment).  Types are inferred from 908 records (844 samples, 64
    OMNIC experiment files): integers where the values are small whole
    numbers that would be denormal floats, float32 elsewhere.

    The SpectroChemPy reference anchors (section-relative) are +10 path,
    +90 title, +154 description and +413 accessory, i.e.
    ParamSetFileName, ExperimentTitle, ExperimentDesc and AccessoryName.
    """

    # Duplicates or prefixes ParamSetFileName; 260 bytes (MAX_PATH),
    # ending exactly at info_length.
    LongParamSetFileName = FixedString(0x297, 260)

    SIZE = 0x39B


class SystemStatusInfo(BinaryStruct):
    """
    INFO_TYPES.SYSTEM_STATUS payload: two length-prefixed strings.

    Layout:

        0x00               UInt16  rtflength
        0x02               bytes   rtfstring (RTF)
        0x02 + rtflength   UInt16  textlength
        0x04 + rtflength   bytes   string
        ...                        reserved remainder: 94 NUL bytes in all
                                   samples (checked: must be NUL)

    The strings are read-only: changing them would resize the section.
    """

    rtflength = UInt16(0x00)

    # The payload ends with 94 NUL bytes in all 829 samples (reserved).
    TRAILING = "zero"

    def _size(self):
        return 4 + self.rtflength + self.textlength

    SIZE = _size

    def _text(self, offset, length):
        raw = self._file.read(self._offset + offset, length)
        return decode_text(raw.rstrip(b"\x00"), self._file.encoding)

    @property
    def rtfstring(self):
        return self._text(0x02, self.rtflength)

    @property
    def textlength(self):
        start = self._offset + 0x02 + self.rtflength
        return int.from_bytes(self._file.read(start, 2), "little")

    @property
    def string(self):
        return self._text(0x04 + self.rtflength, self.textlength)


class LaserFrequencyInfo(BinaryStruct):
    """
    INFO_TYPES.LASERFREQ payload.
    """

    laser_frequency = Float32(0x00)

    SIZE = 0x04


# ============================================================================
# Peak table text
# ============================================================================

@dataclass(frozen=True)
class PeakTable:
    """
    A peak table as written by OMNIC's Find Peaks.

    Only the layout is interpreted, never the wording, which follows the
    language of the OMNIC installation:

        header    lines without a tab (timestamp, title), verbatim
        settings  (label, value) from lines indented with one tab, both
                  verbatim text (e.g. ("Region", "4000.00\t   400.00"))
        peaks     (position, intensity) from lines indented with two tabs
    """

    header: tuple
    settings: tuple
    peaks: tuple


_NUMBER = re.compile(r"^\s*-?\d+(?:[.,]\d+)?\s*$")


def _number(token):
    # Decimal separator follows the locale: "576.51" or "576,51".
    return float(token.strip().replace(",", "."))


def parse_peak_table(text):
    """
    Parse the plain-text peak table (ExperimentInfo.tail_text, aux 1).

    Raises ValueError for a peak line that does not hold exactly two
    numbers, rather than guessing.
    """
    header, settings, peaks = [], [], []

    for line in text.splitlines():
        if not line.strip():
            continue

        if line.startswith("\t\t"):
            numbers = [_number(t) for t in line.split("\t") if _NUMBER.match(t)]

            if len(numbers) != 2:
                raise ValueError(f"unexpected peak line: {line!r}")

            peaks.append(tuple(numbers))

        elif line.startswith("\t"):
            label, _, value = line[1:].partition(":")
            settings.append((label.strip(), value.strip()))

        else:
            header.append(line.strip())

    return PeakTable(tuple(header), tuple(settings), tuple(peaks))


class PeakTableInfo(BinaryStruct):
    """
    INFO_TYPES.PEAK_TABLE payload (524 bytes, i.e. info_length - 2).

    OMNIC's ResultObj: a named analysis result attached to the spectrum.
    The info header's aux is its format (RESULT_FORMATS), and the result
    follows the payload as a length-prefixed block (ExperimentInfo.tail_block,
    tail_text).  OMNIC writes these names:

        "PEAKTABLE"        Find Peaks (all but one sample), parsed by
                           ExperimentInfo.peak_table
        "SEARCHTABLE"      library-search hit list (one sample): settings
                           plus tab-separated columns Index, Match, Compound
                           name, Library; not parsed
        "EXPERTSEARCHTEXT", "QUANTRESULT", "QCHECKTABLE", "QCCOMPARETABLE"
                           search expert, quantification and QC results
        "SEARCHEXPERTBITMAP", "COMPAREBITMAP", "MICROVIEWENHMETAFILE"
                           images, stored as metafiles

    The name says peak table because that is what the samples hold; the
    struct is OMNIC's general result object.  Fields follow OMNIC's
    parameter descriptors for class 0xAB (ids 1-5; id 0, the format, is the
    aux).
    """

    # NUL-padded; the padding is zero in all samples
    # (test_info_string_padding_is_empty).
    name = FixedString(0x000, 512)
    # OMNIC's in-memory pointer to the text and handle of the metafile, saved
    # as-is: the pointers are 8-aligned heap addresses that recur with the
    # text length.  The reader replaces both with the block's contents.
    text_pointer = UInt32(0x200)
    metafile_handle = UInt32(0x204)
    # Of the bitmap drawn into a metafile; 0 for text.
    width = UInt16(0x208)
    height = UInt16(0x20A)

    SIZE = 0x20C
