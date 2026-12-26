"""
Blocks of quant methods (.qnt, TQ Analyst).

Their keys have their own meaning in these files (docs/format/native-files.md).
The field names of the two headers are OMNIC's.
"""

from .._optional import import_optional_dependency
from ..binary import (
    Array,
    BinaryStruct,
    Bool16,
    CString,
    Enum32,
    Float32,
    Int16,
    Int32,
    SizeMismatchError,
    UInt16,
    UInt32,
    decode_text,
)
from ..enums import APODIZATION_TYPES, BENCH_TYPES, UNIT_TYPES
from .parameter_sets import ParameterSet


class QuantMethodHeader(ParameterSet):
    """
    Key 0x98 of a quant method.  890 bytes, or 374 in the oldest files.
    """

    MethodType = UInt16(0x000)                  # 31: PCR; 68: measurement only
    NumComponents = UInt16(0x002)
    NumStandards = UInt16(0x004)
    NumRegions = UInt16(0x006)
    DataSpacing = Float32(0x008)                # cm-1
    NumPoints = UInt32(0x00C)
    DataFormat = UInt16(0x010)                  # code of the y unit: 1 absorbance, 2 %T, 4 %R, 0 other
    NumClasses = UInt16(0x012)
    RevisionNumber = UInt16(0x014)
    CenterData = UInt16(0x016)
    ScaleData = UInt16(0x018)
    StandardLibName = CString(0x01A, 12)
    StandardLibPath = CString(0x026, 80)
    DeveloperName = CString(0x076, 256)
    LongStandardLibName = CString(0x176, 256)
    LongStandardLibPath = CString(0x276, 260)


class QuantOptions(ParameterSet):
    """
    Key 0x9F of a quant method: TQ Analyst's settings (OMNIC's
    parameter names).  Up to 2650 bytes, 2982 in newer OMNIC versions; older
    files hold less.
    """

    UseUniqueMeasRegForEachComp = Bool16(0x000)
    UseAnalysisLimits = Bool16(0x002)
    UseAcceptanceLimits = Bool16(0x004)
    ApplySlopeAndIntercept = Bool16(0x006)
    YAxisRegionStart = Float32(0x008)
    YAxisRegionEnd = Float32(0x00C)
    XAxisRegionStart = Float32(0x010)
    XAxisRegionEnd = Float32(0x014)
    NonLinearPLS = Bool16(0x018)
    AutoUpdateNumFactorsPLS = UInt16(0x01A)
    Pathlength = Float32(0x01C)
    SearchType = UInt16(0x020)
    MatchType = UInt16(0x022)
    PathlengthUnits = CString(0x024, 80)
    RevisionDate = UInt32(0x074)
    FeasibilityState = UInt16(0x078)
    ActiveTab = UInt16(0x07A)
    IgnoreCompCoeff = Bool16(0x07C)
    DataType = UInt16(0x07E)
    NumLibraryStandards = UInt16(0x080)
    PromptForPathlength = UInt16(0x086)
    BenchID = UInt32(0x088)
    DAMethod = UInt16(0x08C)
    Calibrated = Bool16(0x092)
    GSThreshold = Float32(0x094)
    FullCompress = UInt16(0x098)
    RegnCompress = UInt16(0x09A)
    SaveArraysAsSingle = Bool16(0x09C)          # arrays are float32, else float64
    ShowFileName = Bool16(0x09E)
    ShowFileTitle = Bool16(0x0A0)
    CVStandardsRemoved = UInt16(0x0A2)
    AdvancedPathlengthModelling = Bool16(0x0A4)
    SearchToCompare = UInt16(0x0A6)
    NormalizeToConstant = Bool16(0x0A8)
    NormalizeConstant = Float32(0x0AA)
    FitAlgorithm = UInt16(0x0AE)
    DAAsMahalanobis = Bool16(0x0B0)
    FilterTabPresent = Bool16(0x0B4)
    ShowFilterData = Bool16(0x0B6)
    RobustCalibration = UInt16(0x0B8)
    PropertyComponents = UInt16(0x0BA)
    MLRType = UInt16(0x0BC)
    MLRXStart = Float32(0x0BE)
    MLRXEnd = Float32(0x0C2)
    MLRRegionWidth = UInt16(0x0C6)
    MLRRegionGap = UInt16(0x0C8)
    FilterDataType = UInt16(0x0CA)
    DerivativeOrder = UInt16(0x0CC)
    DerivativeOrd2 = UInt16(0x0CE)
    DerivativeFactor = Float32(0x0D0)
    SGSmoothPoints = UInt16(0x0D4)
    SGSmoothPolynomial = UInt16(0x0D6)
    NorrisGap = UInt16(0x0D8)
    NorrisSegment = UInt16(0x0DA)
    PolyBLType = UInt16(0x0DC)
    PolyBLOrder = UInt16(0x0DE)
    WeightedPLSType = UInt16(0x0E0)
    NumComposites = UInt16(0x0E2)
    PCRSpecial = UInt16(0x0E4)                  # 12 in the atmospheric suppression methods
    NoDataCollect = UInt16(0x0E6)
    MLRRegionNoUpdate = UInt16(0x0E8)
    SNVRegionStart = Float32(0x0EA)
    SNVRegionEnd = Float32(0x0EE)
    MLRSpecialFirstRange = UInt16(0x0F2)
    MLRPathTypeCalibrated = UInt16(0x0F4)
    MatchSigmas = Float32(0x0F6)
    SearchSpectrumSource = UInt16(0x0FA)
    MatchByClass = UInt16(0x0FC)
    SMLRblRemoved = UInt16(0x0FE)
    SMLRIsDenom = UInt16(0x100)
    SMLRDistDenom = Float32(0x102)
    PLSFactorUpdate = UInt16(0x106)
    CorrectionsOnly = UInt16(0x108)
    PathRegionPreprocess = UInt16(0x10A)
    DMConstant = UInt16(0x10E)
    DMDevConst = Float32(0x110)
    DMRescale = UInt16(0x114)
    DMScaleBySize = UInt16(0x116)
    PCRSpecPctVar = Float32(0x11A)
    DWordTemp = UInt32(0x11E)
    FloatTemp = Float32(0x122)
    AugmentCLS = UInt16(0x126)
    WeightedCorrect = UInt16(0x128)
    MergeFileNumber = UInt16(0x136)
    FactorStatus = UInt16(0x138)
    MaxFactorArchive = UInt16(0x13A)
    SACLS = UInt16(0x13C)
    MOSpecialSpectrumFormat = UInt16(0x13E)
    CompositeTabPresent = Bool16(0x140)
    SubtractCheckValue = Int32(0x142)
    SubtractOption = UInt16(0x146)
    SubDefaultFactor = Float32(0x148)
    SubRegionStart = Float32(0x14C)
    SubRegionEnd = Float32(0x150)
    CorrectPathlength = UInt16(0x156)
    PreprocessUnknownOnly = UInt16(0x15C)
    UseThresholdLimits = Bool16(0x15E)
    ValidateWithOne = UInt16(0x160)
    MissingValue = Float32(0x162)
    QCCNoResultScaling = UInt16(0x166)
    CutoffForUnknown = Bool16(0x168)
    UseClassDifference = Bool16(0x16A)
    CenterByClass = UInt16(0x16C)
    PostSNV = UInt16(0x16E)
    CLSImprovedError = UInt16(0x170)
    SaveTextReport = UInt16(0x172)
    PeakFitTabPresent = UInt16(0x174)
    NumPeakFits = UInt16(0x176)
    ComposDecimalSep = UInt16(0x178)
    ComposItemSep = UInt16(0x17A)
    UseCrossCorr = Bool16(0x17E)
    Stds_SortColumn = UInt16(0x180)
    DM_UseMaxDeviation = UInt16(0x184)
    CompositeFalse = Float32(0x186)
    CompositeTrue = Float32(0x18A)
    LockDownMethod = UInt16(0x18E)
    TQAnalystVersion = Int32(0x190)
    NumSubCalibrations = UInt16(0x194)
    CalibrationIndex = UInt16(0x196)
    TargetTabPresent = UInt16(0x198)
    TargetDataTransform = UInt16(0x19A)
    Tgt1NumPoints = UInt32(0x19C)
    Tgt2NumPoints = UInt32(0x1A0)
    Tgt3NumPoints = UInt32(0x1A4)
    Tgt4NumPoints = UInt32(0x1A8)
    Field29 = Array(0x1AC, "I", 200)
    Field84 = Array(0x4CC, "f", 200)
    Field176 = Array(0x7EC, "H", 200)
    LibrarySpectralRange = UInt16(0x980)
    MultiSearchOption = UInt16(0x982)
    PCRWgtIntensity = UInt16(0x986)             # nonzero: weighted regression
    MSearchStartX = Float32(0x990)
    MSearchEndX = Float32(0x994)
    MSearchSpacing = Float32(0x998)
    MSearchApplied = Bool16(0x99C)
    MSearchSetup_PerSearch = UInt16(0x99E)
    MSearchSetup_FirstHits = UInt16(0x9A0)
    MSearchSetup_OtherHits = UInt16(0x9A2)
    MSearchSaveComposite = Bool16(0x9A4)
    MSearchUseSpectrumRange = UInt16(0x9A6)
    OnePointShift_Libs = UInt16(0x9A8)
    ShowStdsTable = Bool16(0x9AA)
    LibraryStartX = Float32(0x9AC)
    LibraryEndX = Float32(0x9B0)
    LibraryPoints = Int32(0x9B4)
    MSearchSetup_MinSearch = UInt16(0x9B8)
    MSearchWiggleValues = UInt16(0x9BA)
    MSearchWiggleWidth = Float32(0x9BC)
    MSearchWiggleType = UInt16(0x9C0)
    DASpecResidual = Bool16(0x9C2)
    MSearchSetup_Deresolve = UInt16(0x9C4)
    ValidateAsSame = Float32(0x9C6)
    AutoAbsorbance = Bool16(0x9CA)
    AutoWavenumber = Bool16(0x9CC)
    TruncateResults = Int16(0x9CE)
    Comp_DoCategory = Bool16(0x9D0)
    NumComp_Categories = UInt16(0x9D2)
    MSearchSetup_SignCheck = UInt16(0x9D4)
    UseFRatioLimits = Bool16(0x9D6)
    MSearchSpecStart = Float32(0x9D8)
    MSearchSpecEnd = Float32(0x9DC)
    MSearchSpecSpacing = Float32(0x9E0)
    PreSubtractPath = Bool16(0x9E4)
    UseUnevenXData = Bool16(0x9E6)
    FRatioAsUncertainty = Bool16(0x9E8)
    UseTrueValue = Bool16(0x9EA)
    MO_NewLaser = Float32(0x9EC)
    MethodsIncluded = UInt16(0x9F0)
    UseComposUncertLimits = Bool16(0x9F2)
    Instruments_Allowed = UInt16(0x9F4)
    Instrument_1SerialNum = CString(0x9F6, 18)
    Instrument_2SerialNum = CString(0xA08, 18)
    Instrument_3SerialNum = CString(0xA1A, 18)
    Instrument_4SerialNum = CString(0xA2C, 18)
    Instrument_5SerialNum = CString(0xA3E, 18)
    Instrument_Expired1 = UInt32(0xA50)
    Instrument_Expired2 = UInt32(0xA54)
    DAFStatistic = Bool16(0xA58)
    # From here on: newer OMNIC versions (2982 bytes).
    SubRegionType = UInt16(0xA5A)
    SubAutoType = UInt16(0xA5C)
    SubAutoSmoothPts = UInt16(0xA5E)
    SubAutoStartX = Float32(0xA60)
    SubAutoEndX = Float32(0xA64)
    ReferencePathlength = Float32(0xA68)
    CorrectFromReference = UInt16(0xA6C)
    PathCorrectFromRef = UInt16(0xA6E)
    SetNaNToZero = UInt16(0xA70)
    ProtectedLibEntries = UInt32(0xA72)
    MethodCopyright = CString(0xA76, 256)
    AllowAlwaysPass = UInt16(0xB76)
    IsSimulated = Bool16(0xB78)                  # always written as 0
    IsAltComponents = Bool16(0xB7A)
    IsAltComposites = Bool16(0xB7C)
    LockDownStds = UInt16(0xB7E)
    Amp_DoSpectrumShift = UInt16(0xB80)
    Amp_DoSpectrumCalibShift = UInt16(0xB82)
    Amp_SpectrumShift = Float32(0xB84)
    MONoNormalizeOnPredict = UInt16(0xB88)
    TPCorrBeforeNonlin = Bool16(0xB8A)
    QuantPadConvert = UInt16(0xB8C)
    AutopathlengthOption = UInt16(0xB8E)
    AutopathlengthWavenumber1 = Float32(0xB90)
    AutopathlengthWavenumber2 = Float32(0xB94)
    TPChangedPredict = UInt16(0xB98)              # these three are always written as 0
    TPChangedOldTemp = Float32(0xB9A)
    TPChangedOldPres = Float32(0xB9E)
    Unlock_UserBlock = UInt32(0xBA2)


class QuantCollection(ParameterSet):
    """
    Key 0x185 of a quant method, in newer OMNIC versions: how the standards
    were collected (164 bytes, the last 76 unused).  The field names are those
    of SpectrumHeaderParameters, from which OMNIC copies them.
    """

    State = UInt32(0x00)                        # 0 empty, 1 without velocity and aperture, 2 complete
    NumScans = UInt32(0x04)
    NumBkgScans = UInt32(0x08)
    Resolution = Float32(0x0C)                  # cm-1
    Aperture = Float32(0x10)
    SSP = Float32(0x14)                         # sample spacing
    Gain = Float32(0x18)
    BkgGain = Float32(0x1C)
    Velocity = Float32(0x20)                    # cm/s
    DetectorID = UInt32(0x24)                   # OMNIC's own number, not a DETECTOR_TYPES code
    BenchID = Enum32(0x28, BENCH_TYPES)
    AccessoryID = UInt32(0x2C)
    LaserFreq = Float32(0x30)                   # cm-1
    RamanLaserFreq = Float32(0x34)
    ZeroFill = UInt32(0x38)                     # level
    ApodizationFunction = Enum32(0x3C, APODIZATION_TYPES)
    FirstX = Float32(0x40)
    LastX = Float32(0x44)
    DataSpacing = Float32(0x48)                 # cm-1
    XAxisID = Enum32(0x4C, UNIT_TYPES)
    YAxisID = Enum32(0x50, UNIT_TYPES)
    Field21 = UInt32(0x54)                      # passed in by the caller; 0 in both files


class QuantStrings(BinaryStruct):
    """A list of strings: UInt16 count, UInt16 length, NUL-terminated strings."""

    count = UInt16(0x00)
    byte_length = UInt16(0x02)

    TRAILING = "any"

    def _size(self):
        return 4 + self.byte_length

    SIZE = _size

    @property
    def values(self):
        raw = self._file.read(self._offset + 4, self.byte_length)
        return [decode_text(text, self._file.encoding) for text in raw.split(b"\x00")[:self.count]]


class QuantArray(BinaryStruct):
    """
    A matrix, row by row: UInt16 rows, UInt16 columns, UInt32 count, values.

    code is the struct format of a value.  rows * columns overflows in the
    header of large matrices, so count is not always their product; and
    count is 0 for an empty array.
    """

    rows = UInt16(0x00)
    columns = UInt16(0x02)
    count = UInt32(0x04)

    TRAILING = "any"
    code = "f"

    def _size(self):
        return 8 + self.count * (8 if self.code == "d" else 2 if self.code == "H" else 4)

    SIZE = _size

    @property
    def values(self):
        """All values as one tuple; to_numpy is faster for the large ones."""
        return Array(8, self.code, self.count).read(self._file, self._offset)

    def to_numpy(self):
        """An array of shape (rows, columns)."""
        np = import_optional_dependency("numpy", "Required for to_numpy().")
        dtype = np.dtype("<" + {"I": "u4", "H": "u2", "f": "f4", "d": "f8"}[self.code])
        values = np.frombuffer(self._file.read(self._offset + 8, self.count * dtype.itemsize), dtype)

        return values.reshape(self.rows, self.columns).copy()


class QuantNumbers(BinaryStruct):
    """
    One UInt16 per component, class or composite, without a header: count
    comes from the method, and leftover memory may follow.
    """

    TRAILING = "any"
    count = 0

    def _size(self):
        return 2 * self.count

    SIZE = _size

    @property
    def values(self):
        return Array(0, "H", self.count).read(self._file, self._offset)

    def to_numpy(self):
        np = import_optional_dependency("numpy", "Required for to_numpy().")
        return np.array(self.values, dtype="u2")


class QuantRegion:
    """
    A spectral region of a method: one row of the "regions" array.

    measurement  what is measured there (101-137: height, area, mean, ...);
                 109 in full-spectrum methods
    baseline     type of its baseline, 6 for none
    start, end   in cm-1; only start for a measurement at one point
    component    number of the component it belongs to, from 1
    """

    def __init__(self, values):
        self.values = tuple(values)

        if len(values) >= 13:
            (self.measurement, self.baseline, self.baseline_points) = (int(v) for v in values[:3])
            self.constant, self.start, self.end = values[3], values[4], values[6]
            self.component = int(values[8])
            self.baseline_region_1 = values[7], values[9]
            self.baseline_region_2 = values[10], values[12]
            self.minimum_height = values[11]
        else:
            # The five columns of the oldest files.
            self.measurement = int(values[0])
            self.start, self.end = values[1:3]

    def __repr__(self):
        return f"<QuantRegion {self.start:g} - {self.end:g}, measurement {self.measurement}>"


class QuantPathlength(BinaryStruct):
    """Key 0x22: how the pathlength is found, and its value for every standard."""

    PathType = UInt16(0x00)                           # 0 constant ... 4 peak ratio
    count = UInt16(0x02)
    # A region like those of the method, for the peak that measures it.
    region = Array(0x04, "f", 13)

    TRAILING = "any"

    def _size(self):
        return 0x38 + 4 * self.count

    SIZE = _size

    @property
    def values(self):
        return Array(0x38, "f", self.count).read(self._file, self._offset)


class QuantFactors(BinaryStruct):
    """Key 0x99: the numbers of factors, per component."""

    count = UInt16(0x00)

    TRAILING = "any"

    def _size(self):
        return 2 + 4 * self.count

    SIZE = _size

    @property
    def used(self):
        return Array(2, "H", self.count).read(self._file, self._offset)

    @property
    def maximum(self):
        return Array(2 + 2 * self.count, "H", self.count).read(self._file, self._offset)


# (key, first index number) -> (name, kind).  Kinds: "text" a QuantStrings;
# "float" a QuantArray of float32 or float64 (QuantOptions.SaveArraysAsSingle),
# "f32" one that is always float32, "u16", "u32" and "flag" (32-bit BOOL) the
# other arrays; "per ..." a QuantNumbers.
QUANT_BLOCKS = {
    (0x0D, 0): ("components", "text"),
    (0x74, 0): ("abbreviations", "text"),
    (0x23, 0): ("units", "text"),
    (0x0E, 0): ("concentrations", "float"),             # standards x components
    (0x0F, 0): ("regions", "float"),
    (0x10, 0): ("standards", "float"),                  # spectra, standards x points
    (0x7A, 0): ("component_in_region", "u16"),
    (0x73, 0): ("significant_digits", "u16"),
    (0xC3, 0): ("component_types", "per component"),
    (0xD2, 0): ("regions_per_component", "per component"),
    (0xD3, 0): ("calibration_per_class", "per class"),
    (0x156, 0): ("component_to_text_file", "per component"),
    (0x72, 0): ("slope_and_intercept", "float"),
    (0x7B, 0): ("expected_range", "float"),
    (0x7C, 0): ("control_limits", "float"),
    (0x132, 0): ("threshold_limits", "float"),
    (0xBD, 0): ("uncertainty_limits", "float"),
    (0xBD, 1): ("critical_rmse", "float"),
    (0x133, 0): ("class_uncertainty", "float"),
    (0x181, 0): ("true_values", "float"),
    (0x15F, 0): ("f_ratio_limits", "float"),
    (0x9B, 0): ("correction", "float"),
    (0xE0, 0): ("correct_pathlength", "float"),
    (0x142, 0): ("cross_correction", "float"),
    (0x143, 0): ("standard_addition", "float"),
    # Composites: results computed from the components.
    (0xC5, 0): ("composites", "text"),
    (0x12E, 0): ("composite_abbreviations", "text"),
    (0x12F, 0): ("composite_units", "text"),
    (0x130, 0): ("composite_formulas", "text"),
    (0x131, 0): ("composite_significant_digits", "u16"),
    (0x134, 0): ("composite_types", "per composite"),
    (0x157, 0): ("composite_to_text_file", "per composite"),
    (0x72, 1): ("composite_slope_and_intercept", "float"),
    (0x7B, 1): ("composite_expected_range", "float"),
    (0x7C, 1): ("composite_control_limits", "float"),
    (0x132, 1): ("composite_threshold_limits", "float"),
    (0x183, 0): ("composite_uncertainty_limits", "float"),
    # The standards.
    (0x7F, 0): ("standard_usage", "u16"),
    (0x7F, 1): ("feasibility_standard_usage", "u16"),
    (0x9C, 0): ("displayed_standards", "u16"),
    (0x9D, 0): ("correction_usage", "flag"),
    (0x15C, 0): ("standard_variation_group", "u16"),
    (0x81, 0): ("temperature_and_pressure", "float"),   # standards x 2
    (0xA0, 0): ("standard_index", "u32"),
    (0xA0, 1): ("feasibility_standard_index", "u32"),
    (0xA0, 2): ("deleted_standard_index", "u32"),
    (0xD8, 0): ("baseline_id", "u32"),
    (0xAC, 0): ("points_per_region", "u32"),
    (0x193, 0): ("standard_laser_frequency", "float"),
    (0x194, 0): ("standard_x_shift", "float"),
    # The calibration.
    (0x12, 0): ("concentration_center", "float"),
    (0x13, 0): ("concentration_scale", "float"),
    (0x14, 0): ("spectrum_center", "float"),
    (0x15, 0): ("spectrum_scale", "float"),
    (0x16, 0): ("loadings", "float"),                   # points x factors
    (0x17, 0): ("regression", "float"),                 # factors x 1
    (0x18, 0): ("scores", "float"),                     # standards x factors
    (0x87, 0): ("cumulative_variance", "float"),        # percent, from 0 factors on
    (0x19, 0): ("calibration_error", "float"),
    (0xA4, 0): ("calibration_results", "float"),
    (0xA5, 0): ("cross_validation_results", "float"),
    (0xA8, 0): ("full_fit_calibration", "float"),
    (0xA8, 1): ("region_fit_calibration", "float"),
    (0xB2, 0): ("standard_residuals", "float"),
    (0xB3, 0): ("standard_deviation", "float"),
    (0xB4, 0): ("component_correlation", "float"),
    (0xC6, 0): ("cross_component_correlation", "float"),
    (0xD9, 0): ("bias", "float"),
    (0xB1, 0): ("x_residual_variance", "float"),
    (0xB1, 1): ("y_residual_variance", "float"),
    (0xB1, 2): ("calibration_x_residual_variance", "float"),
    (0xB1, 3): ("f_result", "float"),
    (0xA6, 0): ("feasibility_anova", "float"),
    (0x80, 0): ("old_performance_index", "float"),
    (0x80, 1): ("new_performance_index", "float"),
    (0x192, 0): ("pure_spectrum_contribution", "f32"),
    (0x195, 0): ("detection_factors", "f32"),
    (0x149, 0): ("target_smoothing_coefficients", "float"),
}

_CODES = {"f32": "f", "u16": "H", "u32": "I", "flag": "I"}


class QuantMethod:
    """
    The contents of a quant method, from SPAFile.quant_method:

        method = spa.quant_method
        method.components                    names of the components
        method.header.MethodType             fixed fields (QuantMethodHeader)
        method.options.PCRSpecial            settings (QuantOptions)
        method.regions                       list of QuantRegion
        method["loadings"].to_numpy()        any array by its name
        method.names                         the names in this file

    OMNIC's transfer data and a few settings are only available as raw
    sections.
    """

    def __init__(self, spa):
        self._spa = spa
        self._sections = {}

        for section in spa.active_sections:
            if not section.is_free:
                self._sections.setdefault((section.key, section.key_index), section)

    def section(self, block):
        """The Section of a named block, or of a key."""
        if isinstance(block, int):
            return self._sections.get((block, 0))

        for number, (name, _) in QUANT_BLOCKS.items():
            if name == block and number in self._sections:
                return self._sections[number]

        return None

    def _struct(self, cls, key):
        section = self._sections.get((key, 0))

        if section is None:
            return None

        struct = cls(section.file, section.offset, section.available_length)
        struct.check_size()
        return struct

    @property
    def header(self):
        return self._struct(QuantMethodHeader, 0x98)

    @property
    def options(self):
        """None in the oldest files."""
        return self._struct(QuantOptions, 0x9F)

    @property
    def collection(self):
        """How the standards were collected; None in older files."""
        return self._struct(QuantCollection, 0x185)

    @property
    def pathlength(self):
        # The oldest files have float64 here.
        return self._struct(QuantPathlength, 0x22) if self.is_single else None

    @property
    def factors(self):
        return self._struct(QuantFactors, 0x99)

    @property
    def description(self):
        section = self._sections.get((0x83, 0))

        if section is None:
            return ""

        return decode_text(section.raw[4:].split(b"\x00")[0], section.file.encoding)

    @property
    def is_single(self):
        """Whether the arrays are float32 rather than float64."""
        options = self.options
        return bool(options.SaveArraysAsSingle) if options is not None else False

    @property
    def names(self):
        """The names of the blocks in this file, for method[name]."""
        return [name for block, (name, _) in QUANT_BLOCKS.items() if block in self._sections]

    def __contains__(self, name):
        return name in self.names

    def __getitem__(self, name):
        section = self.section(name)

        if section is None:
            raise KeyError(name)

        kind = QUANT_BLOCKS[section.key, section.key_index][1]

        if kind.startswith("per "):
            return self._numbers(section, kind[4:])

        cls = QuantStrings if kind == "text" else QuantArray

        if section.available_length < cls.minimum_size():
            raise SizeMismatchError(f"{name}: {section.available_length}-byte block")

        struct = cls(section.file, section.offset, section.available_length)

        if kind == "float":
            # A few blocks of the oldest files are float32 all the same.
            fits = struct.count * 8 <= section.available_length - 8
            struct.code = "d" if fits and not self.is_single else "f"
        elif kind != "text":
            struct.code = _CODES[kind]

        struct.check_size()
        return struct

    def _numbers(self, section, item):
        numbers = QuantNumbers(section.file, section.offset, section.available_length)

        if item == "composite":
            numbers.count = len(self.composites)
        else:
            header = self.header
            numbers.count = header.NumComponents if item == "component" else header.NumClasses

        numbers.check_size()
        return numbers

    def _texts(self, name):
        return self[name].values if name in self else []

    @property
    def components(self):
        return self._texts("components")

    @property
    def abbreviations(self):
        return self._texts("abbreviations")

    @property
    def units(self):
        return self._texts("units")

    @property
    def composites(self):
        return self._texts("composites")

    @property
    def regions(self):
        if "regions" not in self:
            return []

        block = self["regions"]
        values, columns = block.values, block.columns
        return [QuantRegion(values[i:i + columns]) for i in range(0, len(values), columns)] if columns else []

    def check_sizes(self):
        """Every named block against the counts it states."""
        for name in self.names:
            self[name]

        self.header, self.options, self.collection, self.pathlength, self.factors

    def __repr__(self):
        return f"<QuantMethod components={self.components!r}>"
