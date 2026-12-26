from enum import IntEnum, IntFlag


# =============================================================================
# SPA FILE STRUCTURE
# =============================================================================

class FILE_TYPES(IntEnum):
    """
    What a file with the SPA container holds (header file_type).
    """

    SPECTRUM = 1           # .spa
    QUANT_METHOD = 4       # .qnt
    GROUP = 10             # .spg
    SERIES = 11            # .srs; its own signature and key table
    EXPERIMENT = 13        # .exp; also report templates, .rpt
    CONFIGURATION = 15     # .con
    REPORT = 16            # a saved window or report with its spectra


class SECTION_TYPES(IntEnum):
    """
    SPA section/key types.

    Values are the low bytes of the uint16 keys in the key table.  The high
    byte is 0, or 1 for the types in EXTENDED_SECTION_TYPES; section_key
    gives the full key.
    """

    # 16-byte-stride slot grid before the first main block in
    # library/retrieved files; slot semantics unknown.
    LIBRARY_GRID_SLOT = 0x01

    METADATA_SPECTRUM = 0x02
    SPECTRUM = 0x03
    USER_TEXT_COMMENT_BOX = 0x04

    DESCRIPTION_AND_HISTORY = 0x1B

    # Key 0x153.  In the OMNIC demo spectra that have it, a text repeating the
    # end of the history; the name follows SpectroChemPy and may be wrong.
    RETRIEVED_FROM_LIBRARY = 0x53

    METADATA_SAMPLE_INTERFEROGRAM = 0x64
    METADATA_BACKGROUND_INTERFEROGRAM = 0x65
    SAMPLE_INTERFEROGRAM = 0x66
    BACKGROUND_INTERFEROGRAM = 0x67

    BASIC_ANNOTATIONS = 0x68
    PROCESSING_FLAGS = 0x69
    BENCH_SETTINGS_AND_OPTICS = 0x6A
    MEMBER_TITLE = 0x6B   # one per spectrum in group files

    # Child spectra that OMNIC saves with a spectrum: a 24-byte meta section
    # (InterferogramMeta) and a float32 data section (ChildSpectrum).
    # Keys 0x17B-0x18D.  Named from OMNIC's code only; no sample has them.
    # 2 to 5 are "Ratio1" to "Ratio4" to OMNIC: 2/3 the NIR dark correction
    # (dark interferograms, or the dark single beam / reference and the
    # background dark), 4/5 never created.  The split second half ("SubRef1")
    # is the second half of a bidirectional scan, or the reference
    # spectrum of a quantification when RatioState.ratio_mode is 100.
    # 11 ("Minuend1") is the spectrum that was subtracted from.
    METADATA_CHILD_2 = 0x7B
    METADATA_CHILD_3 = 0x7C
    CHILD_2 = 0x7D
    CHILD_3 = 0x7E
    METADATA_CHILD_4 = 0x86
    METADATA_CHILD_5 = 0x87
    METADATA_SPLIT_SECOND_HALF = 0x88      # split 2nd half or TQ reference
    CHILD_4 = 0x89
    CHILD_5 = 0x8A
    SPLIT_SECOND_HALF = 0x8B
    METADATA_CHILD_11 = 0x8C
    CHILD_11 = 0x8D

    # 128 bytes, zero in almost all samples: u32 at 0 the ratio/display
    # mode, at 8 (newer OMNIC versions) a ratio sign marker; see docs/format/overview.md.
    # Its key record carries reserved byte 0x01, which is why it used to be
    # read as 0x180 when the key was decoded as uint16.
    NEWER_LAYOUT_ZEROS = 0x80

    EXPERIMENT_INFORMATION = 0x82

    CUSTOM_INFO_1_2 = 0x92

    ANNOTATIONS = 0xBB


class SERIES_SECTION_TYPES(IntEnum):
    """
    Keys (complete uint16) that only series files have, next to the
    SECTION_TYPES of their header, background and profiles.
    """

    BASIS_VECTOR = 0x6E
    GRAM_SCHMIDT_INTERFEROGRAMS = 0x6F
    PROFILE = 0x70

    SERIES_DESCRIPTOR = 0x12C
    SERIES_DATA = 0x12D
    SERIES_INFO = 0x145

    # Older OMNIC versions, from its reader's code only: two earlier layouts of
    # the series info, and a block per spectrum instead of SERIES_DATA (one
    # with a shorter record header, one with the header only, one complete).
    SERIES_INFO_1 = 0x6D
    SERIES_INFO_2 = 0x97
    SPECTRUM_HEADER_1 = 0x6C
    SPECTRUM_HEADER_2 = 0x94
    SPECTRUM_RECORD = 0xD5


# Section types whose uint16 key has the high byte 0x01, e.g. 0x180.
EXTENDED_SECTION_TYPES = frozenset({
    SECTION_TYPES.RETRIEVED_FROM_LIBRARY,
    SECTION_TYPES.METADATA_CHILD_2,
    SECTION_TYPES.METADATA_CHILD_3,
    SECTION_TYPES.CHILD_2,
    SECTION_TYPES.CHILD_3,
    SECTION_TYPES.NEWER_LAYOUT_ZEROS,
    SECTION_TYPES.METADATA_CHILD_4,
    SECTION_TYPES.METADATA_CHILD_5,
    SECTION_TYPES.METADATA_SPLIT_SECOND_HALF,
    SECTION_TYPES.CHILD_4,
    SECTION_TYPES.CHILD_5,
    SECTION_TYPES.SPLIT_SECOND_HALF,
    SECTION_TYPES.METADATA_CHILD_11,
    SECTION_TYPES.CHILD_11,
})


def section_key(section_type):
    """The uint16 key of a section type; an int is taken to be a key."""
    if section_type in EXTENDED_SECTION_TYPES and isinstance(section_type, SECTION_TYPES):
        return 0x100 | section_type

    return int(section_type)


_TYPES_BY_KEY = {section_key(section_type): section_type for section_type in SECTION_TYPES}


def section_type_of(key):
    """The SECTION_TYPES member with this uint16 key, or the key itself."""
    return _TYPES_BY_KEY.get(key, key)


class INFO_TYPES(IntEnum):
    """
    Subtypes found in Experiment Information / associated information
    structures.

    These are OMNIC object class IDs; each comment gives OMNIC's short class
    name and display name.  Only the subtypes from STEPSCAN on occur in spectra; the
    others appear in OMNIC experiment, configuration and report files.
    """

    # Parameter sets of experiment / configuration files.
    BENCH_PARAMETERS = 0x06          # BENCHPRM, Bench
    DISPLAY_PARAMETERS = 0x20        # DISP, Display
    DATA_COLLECTION_PARAMETERS = 0x23  # CLCTPRM, Collect
    SEARCH_PARAMETERS = 0x26         # SEARCHPRM, Search
    SPECTRUM_HEADER = 0x29           # SH; the profiles of series files
    BENCH_ACCESSORY_PARAMETERS = 0x2F  # APO, Accessory
    SERIES_COLLECT_PARAMETERS = 0x38   # SCPO, Series collect
    OPTIONS_PARAMETERS = 0x3D        # PREF, Options
    SERIES_DISPLAY = 0x6E            # display of a series file
    REPORT_PARAMETERS = 0x73         # PLPO, Report
    REPORT_FIELD_PARAMETERS = 0x74   # FPO, Report field
    SPECTRAL_QUALITY_PARAMETERS = 0x78  # SQ, SpecQual

    STEPSCAN = 0x64
    EXPERIMENT_AND_ACCESSORY = 0x79  # SQR, SpecQualResults
    SSC = 0x9C          # SSC; system suitability tests, OMNIC files only
    DETECTOR_DC = 0x9D  # OFFS, DetectorDC: 14 x 4 bytes (rare)
    SYSTEM_STATUS = 0x9E  # SPV
    LASERFREQ = 0xA6  # INSTSPEC
    PEAK_TABLE = 0xAB  # ResultObj: a named result (RESULT_FORMATS), e.g. "PEAKTABLE"
    EXINFO = 0xB2  # EXINFO; 6 bytes, OMNIC files only
    NIR_DARK = 0xBC  # NIR dark correction; not decoded


class RESULT_FORMATS(IntEnum):
    # The format of a ResultObj (INFO_TYPES.PEAK_TABLE), stored as the info
    # header's aux.  OMNIC's writer checks the metafile handle and stores 3 or
    # 4 for what it really holds, whatever the caller passed.
    TEXT = 0x0001
    RTF = 0x0002
    WMF = 0x0003   # Windows metafile, e.g. a search or microscope image
    EMF = 0x0004   # enhanced metafile


# =============================================================================
# ACQUISITION / EXPERIMENT MODES
# =============================================================================

class STEPMODE_TYPES(IntEnum):
    linearscan = 0x00
    AMSST = 0x01
    PEM = 0x04
    AMSSTDC = 0x05                    # dual-channel amplitude modulation
    PMSSTDCextDemod = 0x07            # dual-channel phase modulation, external demodulation
    PEMSST = 0x0B
    PMAAMSSTB = 0x0F
    AMASYNCdemodB = 0x15
    PMAASYNCdemodB = 0x17             # PM with DC collect (A) + external modulation (B)
    AMSSTextA = 0x21
    parSMM = 0x3F
    serSMM = 0x7F
    TRSS = 0x81
    PEMKinetics = 0x84
    DCPEM = 0x404


class STEPMODE_FLAGS(IntFlag):
    stepcollect = 0x0001
    mirrormod = 0x0002
    inOBCtoB = 0x0004
    demodOBCA = 0x0008
    demodOBCB = 0x0010
    externalOBCA = 0x0020
    serialdemod = 0x0040
    timeresolved = 0x0080

    # An alias: the bit means SYNCStep or PEM_SAVE_A depending on the mode.
    SYNCStep = 0x0100
    PEM_SAVE_A = 0x0100

    PEM_SAVE_B = 0x0200
    PEM_SAVE_RATIO_BdA = 0x0400


class DATA_TYPES(IntEnum):
    INTERFEROGRAM = 0x01
    SINGLE_BEAM = 0x02
    MEASUREMENT_WITH_BG = 0x03


class TRSDCCOLLECT(IntEnum):
    FALSE = 0x00
    TRUE = 0x01


class TRSADDACDC(IntEnum):
    FALSE = 0x00
    TRUE = 0x01


class SURVEYSCAN(IntEnum):
    FALSE = 0x00
    TRUE = 0x01


# =============================================================================
# SPECTRAL AXIS / DATA UNITS
# =============================================================================

class UNIT_TYPES(IntEnum):
    # Apparently the instrument's default unit; the original source called it
    # NicoletAnalyticalInstruments.
    ThermoFisherScientific = 0x00

    WAVENUMBERS_CM1 = 0x01
    DATAPOINTS_INTERFEROGRAM = 0x02
    WAVELENGTH_NM = 0x03
    WAVELENGTH_UM = 0x04
    FREQUENCY_HZ = 0x05
    TIME_MINUTES = 0x06
    FILE_NUMBER = 0x07
    ARBITRARY_UNITS = 0x08
    INSTRUMENT_ENERGY_RESPONSE = 0x09
    # OMNIC's unit list labels both 10
    # and 29 "Intensity" (as 31 and 33 are both "Raman intensity").
    INTENSITY_B = 0x0A

    REFLECTANCE_PERCENT = 0x0B
    LOG_1_R = 0x0C
    CONC_PPT = 0x0D
    REAL_IMAGINARY_PAIR = 0x0E
    SINGLE_BEAM_VOLTS = 0x0F
    TRANSMITTANCE_PERCENT = 0x10
    ABSORBANCE = 0x11
    DIGITIZER_OUTPUT = 0x12
    EMITTANCE = 0x13
    KUBELKA_MUNK = 0x14
    REFLECTANCE = 0x15
    VOLTS = 0x16
    TRANSMITTANCE = 0x17
    FREQUENCY_MHZ = 0x18
    FREQUENCY_GHZ = 0x19
    PHOTOACOUSTIC = 0x1A
    RADIANCE = 0x1B
    PHASE_RAD = 0x1C
    INTENSITY = 0x1D
    SPECTRUM_NUMBER = 0x1E
    RAMAN_INTENSITY = 0x1F
    RAMAN_SHIFT_CM1 = 0x20
    RAMAN_INTENSITY_B = 0x21

    # 34, 35 absent / unused.

    THICKNESS = 0x24
    TIME_SEC = 0x25
    PHASE_DEG = 0x26
    ELECTRONVOLTS = 0x27
    EMPTY = 0x28
    COEFFICIENT_VALUES = 0x29
    POSITION = 0x2A
    TEMPERATURE_C = 0x2B
    TIME_HOURS = 0x2C


# =============================================================================
# SPECTRAL PROCESSING
# =============================================================================

class APODIZATION_TYPES(IntEnum):
    # OMNIC's apodization list, older and newer versions alike; newer versions add 8.
    HAPP_GENZEL = 0x00
    TRIANGULAR = 0x01
    BOXCAR = 0x02
    NB_WEAK = 0x03
    NB_MEDIUM = 0x04
    NB_STRONG = 0x05
    COSINE = 0x06
    BLACKMAN_HARRIS_4 = 0x07     # "Blackman-Harris"
    BLACKMAN_HARRIS_3 = 0x08     # "Blackman-Harris (3 term only)", newer OMNIC


class PHASE_CORRECTION_TYPES(IntEnum):
    MERTZ = 0x00
    POWERSPECTRUM = 0x01
    DE_HASETH = 0x02


class SPECTRUM_FLAGS(IntFlag):
    # SpectrumMeta.flags, "Application dependent flags" in Thermo's own header
    # description.
    # Reverse scan (clear: forward).  The OMNIC Series add-on sets it on
    # reverse scans in bidirectional collection; such an interferogram is
    # stored already turned around and may be sign-inverted (the coadd path
    # does it by default, rapid scan never), with no record of it.  newer OMNIC's split also titles the halves
    # by it.  Plain OMNIC collection only clears it.  From code; clear in
    # all samples.
    REVERSE = 0x00000100
    COLLECT_STATE = 0x00000100        # former name
    SAVED_BY_OMNIC = 0x00008000       # added on every write


class ERROR_FLAGS(IntFlag):
    # OMNIC ORs in a bit for every rejected scan, so a map records
    # which checks failed, not how often (that is bad_scans).  Names follow
    # OMNIC's own bit labels.
    INVALID_BUFFER_OWNERSHIP = 0x00000001
    INVALID_DATA_POINTS = 0x00000002

    # Also the first scan's check: peak below 1 mV at the ADC.
    COADD_FAILED = 0x00000004
    NO_CENTERBURST = 0x00000004

    # The peak is not where the reference scans have it.
    CORRELATION_REJECT = 0x00000008
    CENTERBURST_SHIFTED = 0x00000008

    # OMNIC has no check that deliberately sets these three.
    BUFFER_SPACE_EMPTY = 0x00000010
    COSMIC_RAY_REJECTION = 0x00000020
    CHECKSUM_ERROR = 0x00000040

    # A warning, the scan is kept: the peak reaches 99 % of the ADC range.
    ADC_SATURATION = 0x00000080

    TIMEOUT = 0x00000100
    COMMUNICATIONS_FAILED = 0x00000200

    # 0x400 has no Thermo label; only an unsent bench message sets it.

    # OMNIC's default for a map that was never set: calculated spectra, or a
    # background whose header had no map.
    NOT_A_MEASUREMENT = 0xFFFFFFFF


# =============================================================================
# SPECTRAL QUALITY CHECKS
# =============================================================================

class QUALITY_TESTS(IntFlag):
    # TestBitmap (checks run), WarnBitmap and AbortBitmap.  Bit n is OMNIC's
    # check message n + 2, set by one check of its spectral quality
    # (SQ) class.
    RESOLUTION = 0x00000001
    SPECTRAL_RANGE = 0x00000002
    APODIZATION = 0x00000004
    BKG_RESOLUTION = 0x00000008
    BKG_SPECTRAL_RANGE = 0x00000010
    BKG_ACCESSORY = 0x00000020
    IFG_AMPLITUDE_LOW = 0x00000040
    IFG_SATURATED = 0x00000080        # set during collection
    IFG_TOO_SMALL = 0x00000100

    # Messages 11-17, collection set-up errors: no check method sets them.
    DATA_POINTS_ABOVE_SCAN_POINTS = 0x00000200
    DATA_POINTS_BELOW_TWICE_PEAK = 0x00000400
    DATA_POINTS_BELOW_PHASE_POINTS = 0x00000800
    TRANSFORM_POINTS_BELOW_PHASE_POINTS = 0x00001000
    PHASE_TRANSFORM_POINTS_ABOVE_TRANSFORM_POINTS = 0x00002000
    NOT_ENOUGH_MEMORY = 0x00004000
    COLLECTION_NOT_STARTED = 0x00008000

    NO_PEAKS = 0x00010000
    TOTALLY_ABSORBING_PEAKS = 0x00020000
    PARTIALLY_ABSORBING_PEAKS = 0x00040000
    FRINGES = 0x00080000
    CO2 = 0x00100000
    H2O = 0x00200000
    DERIVATIVE_PEAKS = 0x00400000
    BASELINE_SLOPE = 0x00800000
    BASELINE_OFFSET = 0x01000000
    BKG_CO2 = 0x02000000
    BKG_H2O = 0x04000000
    BKG_ROLL_OFF = 0x08000000

    # Message 30: no check method sets it.
    PURGE_SHUTTERS_BLOCKING = 0x10000000

    BKG_POLYSTYRENE_PEAKS = 0x20000000
    BKG_UNEXPECTED_PEAKS = 0x40000000


class QUALITY_TESTS_2(IntFlag):
    # TestBitmap2, WarnBitmap2, AbortBitmap2: bit n is message n + 33.
    SAMPLE_HEATING = 0x00000001
    FLUORESCENCE = 0x00000002
    IFG_AMPLITUDE_HIGH = 0x00000004

    # Warnings only, messages without text: the signal is below the bench
    # setting ReferenceLevel, and peaks in the ratio against the reference.
    BELOW_REFERENCE_LEVEL = 0x00000008
    REFERENCE_PEAKS = 0x00000010


class QUALITY_STATUS(IntEnum):
    # Raised by the first warning or abort; FAILED is final.
    PASSED = 0
    WARNING = 1
    FAILED = 2


# =============================================================================
# OPTICAL HARDWARE
# =============================================================================

class DETECTOR_TYPES(IntEnum):
    UNKNOWN = 0x00
    MCT_A = 0x01
    MCT_B = 0x02
    INGAAS = 0x03
    PBSE = 0x04
    INSB = 0x05
    SI = 0x06
    PBS = 0x07
    GE = 0x08
    PHOTOACOUSTIC = 0x09
    DTGS_KBR = 0x0A
    DTGS_CSI = 0x0B
    DTGS_TEC = 0x0C
    DTGS_POLYETHYLENE = 0x0D

    HOT_GE = 0x10
    COOL_GE = 0x11
    LITAO3 = 0x12
    XL_ARRAY_DETECTOR = 0x13
    SI_BOLOMETER = 0x14
    TRS_20_MHZ = 0x15
    PEM = 0x16
    IN10_Array = 0x17

    HOT_MCT_HIGH_D = 0x20
    COOL_MCT_HIGH_D = 0x21
    INGAAS_2_6UM = 0x22
    TEC_INGAAS_2_6UM = 0x23
    INGAAS_2_6UM_ENHANCED_GAIN = 0x24
    TRS_50_MHZ = 0x25
    TRS_INSB = 0x26
    INGAAS_1_7UM_ENHANCED_GAIN = 0x27
    MCT_A_CC = 0x28
    XLArray = 0x29
    Custom = 0x2A
    IN10_Array_B = 0x2B
    DTGS_ATR = 0x2C
    TEC_INGAAS_1_9UM = 0x2D


class BEAMSPLITTER_TYPES(IntEnum):
    NONE = 0x00
    GE_KBR = 0x01
    SI_QUARTZ_OLD = 0x02
    SI_CAF2 = 0x03
    QUARTZ = 0x04
    ZNSE = 0x05
    GE_CSI = 0x06
    BAF2 = 0x07
    SOLID_SUBSTRATE_SI = 0x08
    MYLAR_3 = 0x09
    MYLAR_625 = 0x0A
    MYLAR_125 = 0x0B
    MYLAR_25 = 0x0C
    MYLAR_100 = 0x0D
    MYLAR_50 = 0x0E
    XT_KBR = 0x0F

    MYLAR_3_DUP = 0x14
    MYLAR_625_DUP = 0x15
    MYLAR_125_DUP = 0x16
    MYLAR_25_DUP = 0x17
    MYLAR_100_DUP = 0x18
    MYLAR_50_DUP = 0x19

    XT_KBR_DUP = 0x1E


class SOURCE_TYPES(IntEnum):
    DISABLED = 0x00
    EXTERNAL = 0x01
    IR = 0x02
    VIS = 0x03
    VIS_LOW = 0x04
    VIS_MED = 0x05
    VIS_HI = 0x06
    IR_LASER = 0x07
    IR_LASER_VIS_LOW = 0x08
    IR_TURBO = 0x09
    IR_REST = 0x0A
    COLLIMATED_EMISSION = 0x0B
    EXTERNAL_RIGHT = 0x0C


class BENCH_FEATURES(IntFlag):
    # The bench parameter "Accessories" ("Accessories Bitmap"), kept by
    # the bench driver: it starts from 0x3C0021 and sets 0x20 | 0x40000 | 0x100000 | 0x200000 on
    # every query.  0x01, 0x02, 0x04 and 0x80000 are tested nowhere.
    AUTOTUNE = 0x00000020             # OMNIC refuses Auto Tune without it
    STABILITY_TEST = 0x00000100       # the only value during OMNIC's stability test
    RAMAN = 0x00008000                # set by OMNIC for Raman final formats
    # Set unless the bench is a Nicolet 4700 or reports no variable
    # aperture; iS-series benches always have it.
    VARIABLE_APERTURE = 0x00010000    # aperture computed from the bench limits
    VALIDATION_WHEEL = 0x00020000     # I2C device $x062/$x076 found
    BENCH_READY = 0x00040000          # clear: "The optical bench is not ready"
    HPF_SELECTABLE = 0x00100000       # high-pass filter list enabled
    LPF_SELECTABLE = 0x00200000       # low-pass filter list enabled
    MANUAL_LPF = 0x00400000           # the driver keeps the requested low-pass filter


class WINDOW_TYPES(IntEnum):
    NONE = 0x00
    NACL = 0x01
    KBR = 0x02
    CSI = 0x03
    CAF2 = 0x04
    BAF2 = 0x05
    AGCL = 0x06
    ZNS = 0x07
    SAPPHIRE = 0x08
    AMTIR = 0x09
    GE = 0x0A
    ZNSE = 0x0B
    SI = 0x0C
    CDTE = 0x0D
    DIAMOND = 0x0E
    KRS_5 = 0x0F
    BAFL = 0x10
    POLYETHYLENE = 0x11


class BEAMPATH_TYPES(IntEnum):
    FrontMain = 0x01
    BackMain = 0x02
    GCAEM = 0x03
    InternalMain = 0x04
    RightMicroscope = 0x05
    LeftAEM = 0x06
    RightAEM = 0x07
    LeftAEMReserved = 0x08
    LeftMicroscope = 0x09
    LeftAEMSample = 0x0A
    RightAEMSample = 0x0B
    RightAEMReserved = 0x0C
    Reference = 0x0D
    CustomMain = 0x0E
    CustomRight = 0x0F
    CustomLeft = 0x10
    FrontAEMSabIR = 0x11
    FrontAEMEmission = 0x12
    FrontAEMExternal = 0x13

    RightMicroscopeBack = 0x14
    RightMicroscopeFront = 0x15

    LeftMicroscopeBack = 0x16
    LeftMicroscopeFront = 0x17

    GCAEMLEFT = 0x18

    FrontRaman = 0x19
    BackRaman = 0x1A

    LeftTOM = 0x1B
    RightTOM = 0x1C
    NIRMain = 0x1D
    NIRFiberOptic = 0x1E
    NIRIntegratingSphere = 0x1F
    NIRTablet = 0x20
    NIRRightAEM = 0x21
    PEMModule = 0x22
    TGAAEMRight = 0x23
    TGAAEMLeft = 0x24

    IN10Front = 0x27
    IN10Back = 0x28
    IN10Array = 0x29
    is50ATR = 0x2A

    TopMain = 0x2B
    MainRaman = 0x2C
    ExternalMain = 0x2D
    LeftAEMTop = 0x2E
    RightAEMTop = 0x2F


class ACCESSORY_TYPE(IntEnum):
    NoneType = 0x000
    Transmission_ESP = 0x001
    Single_Bounce_ATR_ESP = 0x002
    ARK_ESP_Trough = 0x003
    ARK_ESP_Flat = 0x004
    ARK_ESP_Combo = 0x005
    Custom_ESP = 0x006
    Smart_Single_Bounce_HATR = 0x007
    Smart_Multi_Bounce_Flat_HATR = 0x008
    Smart_Multi_Bounce_Trough_HATR = 0x009
    Smart_Multi_Bounce_Combo_HATR = 0x00A
    Smart_Diffuse_Reflectance = 0x00B
    OMNI_Sampler = 0x00C
    Thunderdome_ESP = 0x00D
    Smart_MIRacle = 0x00E
    Smart_DuraSamplIR = 0x00F
    OMNI_Transmission = 0x010

    # IDs 17-44 follow the accessory names OMNIC stores with them in its
    # experiment settings and the smart-accessory programming table.
    PAC_300_ESP = 0x011
    NIR_UpDRIFT = 0x012
    NIR_FiberPort = 0x013
    Smart_Golden_Gate_ZnSe = 0x014
    Smart_DuraScope_1_Bounce = 0x015
    Smart_DuraScope_3_Bounce = 0x016
    Smart_Golden_Gate_KRS5 = 0x017
    Smart_Collector = 0x018  # "Smart Collector" (Collector II DRIFT), RepOD 0D2C0O samples
    Smart_ARK = 0x019
    Mid_IR_FiberPort = 0x01A
    NIR_Heated_Cuvette_Holder = 0x01C
    SpeculATR = 0x01D
    Nexus_SAGA = 0x01E
    Smart_Refractor = 0x01F
    Smart_SplitPea = 0x020
    Smart_Endurance = 0x021
    Smart_Performer = 0x022
    Smart_Orbit = 0x023
    Smart_Thermal_Orbit = 0x024
    Smart_Integrating_Sphere = 0x025
    Smart_ITR = 0x026
    Smart_OMNI_Transmission = 0x027
    iD1_Transmission = 0x028
    iD3_ATR = 0x029
    iD5_ATR = 0x02A
    iD_Base = 0x02B
    iD_Foundation = 0x02C
    iD7_ATR = 0x02D
    Smart_iTX = 0x02E

    Test_Shuttle_ESP = 0x063  # programming table only
    # Unconfirmed: only in the 0x79 records of two Golden Gate experiment
    # files, whose other settings say 20 and 23; no spectrum has it.
    Smart_Golden_Gate = 0x099

    Transmittance = 0x1F5
    ATR = 0x1F6
    DRIFTS_Diffuse_Reflectance = 0x1F7
    Specular_Reflectance = 0x1F8
    PyroProbe = 0x1F9
    SABIR = 0x1FA
    Photo_Acoustic_Cell = 0x1FB
    Sample_Shuttle = 0x1FC


# =============================================================================
# INSTRUMENT / BENCH TYPES
# =============================================================================


class RAMAN_ACCESSORY_TYPES(IntEnum):
    """
    The accessory ID of Raman (DXR) spectra, a numbering of its own: the
    DXR samples store 1 with the name "Microscope" in the field that
    ACCESSORY_TYPE describes for FT-IR benches.  From OMNIC's Raman
    accessory list.  SPAFile.accessory applies it on
    the DISPERSIVE_RAMAN_BENCHES; the field itself does not say which
    numbering it uses.
    """

    MICROSCOPE = 1
    ACCESSORY_180_DEGREE = 2
    SAMPLE_CAROUSEL = 3
    UPS_PLATE_HOLDER = 11           # universal platform sampling (UPS) +
    UPS_UNIVERSAL_INSERT = 12
    UPS_TABLET_HOLDER = 13
    UPS_BOTTLE_HOLDER = 14
    VIAL_TUBE_HOLDER = 15
    SAMPLE_SPINNER = 16
    FIBER_PROBE = 50
    CALIBRATION_ALIGNMENT_TOOL = 100

class BENCH_TYPES(IntEnum):
    UNKNOWN = 0x00

    S_5A_EARLY_5DXSX = 0x01                 # Prototype? FLEX_PIVOT_MODULATOR
    S_10_MXDX_ECO = 0x02                    # 3600 bench / Air Bearing modulator
    S_20_DXSXDBXSBX = 0x03                  # Air Bearing modulator
    S_5B_5DXSX = 0x04
    S_60SX = 0x05
    S_20F = 0x06
    S_170SX = 0x07
    S_200SX = 0x08
    CONVERTED_FROM_SX_UNKNOWN = 0x09
    VARIAN_UV = 0x0A                      # "Varian UV", OMNIC bench list
    VALERIAN_UV = 0x0A                    # old misspelling, kept as an alias
    PERKIN_ELMER_320_UV = 0x0B
    PERKIN_ELMER_330_UV = 0x0C
    PERKIN_ELMER_580A_IR = 0x0D
    PERKIN_ELMER_580B_IR = 0x0E
    ACCULAB_IR = 0x0F
    S_8210 = 0x10
    S_8220 = 0x11
    S_205 = 0x12
    S_800M = 0x13                         # 800-SX
    S_510M = 0x14
    RETRIEVED_FROM_LIBRARY = 0x15
    S_5PC = 0x16
    S_IR44 = 0x17
    S_20PC = 0x18
    S_520M = 0x19
    S_740M = 0x1A                         # "740M", OMNIC bench list
    S_240M = 0x1A                         # old name, kept as an alias
    S_5020 = 0x1B
    S_5040 = 0x1C
    MAGNA_IR_550 = 0x1D
    MAGNA_IR_750 = 0x1E
    IMPACT_400 = 0x1F
    S_5DX = 0x20
    S_5SX = 0x21
    S_20SX = 0x22
    S_510 = 0x23
    S_520 = 0x24
    S_710 = 0x25
    S_730 = 0x26
    RAMAN_SYSTEM_950 = 0x27
    IMPACT_400D = 0x28
    MAGNA_IR_850 = 0x29
    IMPACT_410 = 0x2A
    IMPACT_420 = 0x2B
    PROTEGE_SYSTEM_460 = 0x2C
    MAGNA_SYSTEM_560 = 0x2D
    MAGNA_SYSTEM_760 = 0x2E
    MAGNA_SYSTEM_860 = 0x2F
    AVATAR_360 = 0x30
    RAMAN_960 = 0x31
    ECO = 0x32
    AVATAR_SYSTEMS_320 = 0x33
    REV_7_MATTSON = 0x34
    REV_8_MATTSON = 0x35
    GALAXY = 0x36
    DUAL_BEAM = 0x37
    MAGNA_SYSTEM_660 = 0x38
    AVATAR_SYSTEM_360N = 0x39
    NEXUS_470 = 0x3A
    NEXUS_670 = 0x3B
    NEXUS_670_DUAL_CHANNEL = 0x3C
    NEXUS_870 = 0x3D
    NEXUS = 0x3E
    NEXUS_DUAL_CHANNEL = 0x3F
    ANTARIS = 0x40
    GENESIS = 0x41
    GENESIS_NIR = 0x42
    GENESIS_II = 0x43
    GENESIS_II_NIR = 0x44
    DETERMINATOR = 0x45                   # "Determinator", OMNIC bench list
    DETERMINATIR = 0x45                   # old misspelling, kept as an alias
    SATELLITE = 0x46
    SATELLITE_1000 = 0x47
    GALAXY_2020 = 0x48
    GALAXY_3020 = 0x49
    GALAXY_4020 = 0x4A  # OMNIC bench list
    GALAXY_5020 = 0x4B
    GALAXY_6020 = 0x4C  # OMNIC bench list
    GALAXY_7020 = 0x4D
    POLARIS_4326_UPGRADE = 0x4E
    RESEARCH_SERIES = 0x4F
    INFINITY_60AR = 0x50
    INFINITY_GOLD_MI = 0x51
    INFINITY_GOLD_MI_PLUS = 0x52
    INFINITY_GOLD_HR = 0x53
    INFINITY_60MI = 0x54
    INFINITY_60MI_PLUS = 0x55
    INFINITY_GOLD_AR = 0x56
    INFINITY_GOLD_AR_PLUS = 0x57
    S_IR100 = 0x58
    TRANSPORT = 0x59
    S_IR200 = 0x5A
    S_IR300 = 0x5B
    S_ECO3000 = 0x5C
    AVATAR_SYSTEM_370 = 0x5D
    AVATAR_SYSTEM_370N = 0x5E
    AVATAR_SYSTEM_370CSI = 0x5F
    AVATAR_SYSTEM_370MCT = 0x60
    AVATAR_SYSTEM_330 = 0x61
    MIRIA_SYSTMEM = 0x62
    ANTARIS_MULTIPLEXER = 0x63

    NICOLET_6700 = 0x64
    NICOLET_4700 = 0x65
    NICOLET_8700 = 0x66
    NICOLET_5700 = 0x67
    NICOLET_6700_B = 0x68
    NICOLET_5700_B = 0x69
    COMPOUND_ID = 0x6A
    NICOLET_380 = 0x6B
    RAMAN_SYSTEM_9600 = 0x6C
    NICOLET_8700_B = 0x6D
    ANTARIS_II = 0x6E
    ANTARIS_MXEX = 0x6F
    NICOLET_6700_C = 0x70
    NICOLET_5700_C = 0x71
    ANTARIS_TARGET_BLEND_ANALYZER = 0x72
    NICOLET_IS10 = 0x73

    NICOLET_IN10 = 0x74
    NICOLET_8700_C = 0x75
    NICOLET_IN10_MX = 0x76
    NICOLET_IS5 = 0x77
    ANTARIS_IGS_USB = 0x78

    # 121 is not in OMNIC's bench list, but the bench driver treats it
    # like NICOLET_IS5; possibly an iS5 variant.  No sample.
    NICOLET_IS50 = 0x7A
    NICOLET_IS50R = 0x7B
    NICOLET_IS50_B = 0x7C
    NICOLET_IS50_C = 0x7D
    AVATAR_SYSTEM_370U = 0x7E
    AVATAR_SYSTEM_370NU = 0x7F
    AVATAR_SYSTEM_370CSIU = 0x80
    AVATAR_SYSTEM_370MCTU = 0x81
    AVATAR_SYSTEM_330U = 0x82
    NICOLET_IS5_LS = 0x83
    NICOLET_IG50 = 0x84
    NICOLET_IS5N = 0x85
    NICOLET_IG50D = 0x86
    ANTARIS_IIDR = 0x87

    NICOLET_IS20 = 0x88

    NICOLET_SUMMIT = 0x89
    NICOLET_SUMMIT_PRO = 0x8A
    NICOLET_RDE = 0x8B
    NICOLET_SUMMIT_LITE = 0x8C
    NICOLET_SUMMIT_OA = 0x8D

    IXR_RAMAN = 0x3E2
    DXRRxi_RAMAN_MICROSCOPE = 0x3E3
    DXR_SMARTRAMAN = 0x3E4
    DXR_RAMAN_MICROSCOPE = 0x3E5
    ALMEGA = 0x3E7



# Dispersive Raman instruments, whose accessory ID follows
# RAMAN_ACCESSORY_TYPES.  Only DXR_RAMAN_MICROSCOPE is in the samples; the
# others are the same instrument family.  FT-Raman modules (RAMAN_SYSTEM_950,
# RAMAN_960, RAMAN_SYSTEM_9600) sit on FT-IR benches and are not included.
DISPERSIVE_RAMAN_BENCHES = frozenset({
    BENCH_TYPES.IXR_RAMAN,
    BENCH_TYPES.DXRRxi_RAMAN_MICROSCOPE,
    BENCH_TYPES.DXR_SMARTRAMAN,
    BENCH_TYPES.DXR_RAMAN_MICROSCOPE,
    BENCH_TYPES.ALMEGA,
})

# =============================================================================
# OBC FILTERS
# =============================================================================
#
# The 2-bit selector values used by the packed OBC filter word.  The packing
# itself lives in spa_parse.structs.obc_filters.OBCFILTERS.
#


class OBC_LPF_TYPES(IntEnum):
    KHZ_11 = 0x00
    KHZ_20 = 0x01
    KHZ_50 = 0x02
    KHZ_90 = 0x03


class OBC_HPF_TYPES(IntEnum):
    HZ_1 = 0x00
    HZ_10 = 0x01
    HZ_20 = 0x02
    HZ_200 = 0x03


# =============================================================================
# ANNOTATIONS
# =============================================================================

class ANNOTATION_FLAGS(IntFlag):
    """
    Annotation flags.

    Values are bit flags, unlike OBCFILTERS.
    """

    # Skipped when OMNIC deletes labels by type mask.  Our name: OMNIC has none.
    KEEP_ON_CLEAR = 0x0004
    ALWAYS = 0x0008
    BASELINE = 0x0040
    AREA = 0x0080
    CURSOR = 0x0100
    # Added by OMNIC to every label it reads from a file or copies from
    # another spectrum; labels made since the last load lack it.
    ANNOTATION = 0x1000


class ANNOTATION_TYPES(IntEnum):
    REGION = 0x0008
    CURSOR = 0x1008
    AREA = 0x0088
    AREACORR = 0x00C8
    HEIGHT = 0x0108
    HEIGHTCORR = 0x0148

    # Stored as the bytes 48 11.  In the samples it is HEIGHTCORR plus ANNOTATION_FLAGS.ANNOTATION: the
    # corrected-height layout, text "Corrected Ht=..." (2 records).
    REGION_00 = 0x1148


# =============================================================================
# PARAMETER SETS
# =============================================================================
#
# Values of enumerated fields in the parameter sets.

class CORRELATION_TYPES(IntEnum):
    """How scans are aligned before co-adding."""

    NONE = 0
    SIMPLE = 1
    FACTOR_2 = 2
    FACTOR_8 = 3
    FACTOR_32 = 4
    MATCH_FACTOR_2 = 5
    MATCH_FACTOR_8 = 6
    MATCH_FACTOR_32 = 7
    NO_PEAK_SHIFT = 8
    NO_SHIFT_SIMPLE = 9


class UPDATE_METHODS(IntEnum):
    """When the display is updated during a collection."""

    NONE = 0
    FIXED_RATE = 1
    POWER_OF_4 = 2
    MAX_RATE = 64


class DATA_CORRECTIONS(IntEnum):
    """Correction applied to a collected spectrum."""

    NONE = 0
    KRAMERS_KRONIG = 1
    ATMOSPHERIC_SUPPRESSION = 2
    ATR = 3
    H2O = 4
    CO2 = 5
    H2O_AND_CO2 = 6
    AUTO_BASELINE = 7
    ADVANCED_ATR = 8
    DISPERSION = 9


class BACKGROUND_HANDLING(IntEnum):
    """Which background a collection uses."""

    BEFORE_EVERY_SAMPLE = 0
    AFTER_EVERY_SAMPLE = 1
    AFTER_TIME = 2                   # a new one after MaxBackgroundAge minutes
    USE_FILE = 3


class COSMIC_RAY_REJECTIONS(IntEnum):
    """Threshold for rejecting cosmic rays."""

    NONE = 0
    LOW = 1
    MEDIUM = 2
    HIGH = 3


class SERIES_TYPES(IntEnum):
    """Kind of series."""

    GC_IR = 0
    TGA_IR = 1
    RAPID_SCAN = 2
    KINETICS = 3
    LINE_MAP = 4
    AREA_MAP = 5
    MISCELLANEOUS = 6
    REAL_TIME = 7
    HIGH_SPEED_REAL_TIME = 9
    HIGH_SPEED_REAL_TIME_2 = 10


class DIMENSION_TYPES(IntEnum):
    """
    Dimensions of the data in a series file.
    """

    X = 0                            # the axis of the spectra
    Y = 1                            # their values
    Z = 2                            # time, or position
    XI = 3
    YI = 4
    STAGE_X = 5
    STAGE_Y = 6
    STAGE_Z = 7
    INDEX = 8


class SEARCH_TYPES(IntEnum):
    """Library search algorithm."""

    CORRELATION = 0
    ABSOLUTE_DIFFERENCE = 1
    SQUARED_DIFFERENCE = 2
    ABSOLUTE_DERIVATIVE = 3
    SQUARED_DERIVATIVE = 4
    GALACTIC_CORRELATION = 10
    UNSCALED_CORRELATION = 11
    PERCENT_VARIANCE = 12
    PERCENT_VARIANCE_DERIVATIVE = 13


class DISPLAY_MODES(IntEnum):
    """Spectra on top of each other or stacked."""

    OVERLAY = 0
    STACK = 1


class X_AXIS_MODES(IntEnum):
    """Scale of the x axis."""

    NORMAL = 0
    SPLIT_1 = 1
    SPLIT_2 = 2
    WAVELENGTH_UM = 3
    WAVELENGTH_NM = 4
    ELECTRONVOLTS = 5


class Y_AXIS_MODES(IntEnum):
    """Scaling of the y axis."""

    FULL_SCALE = 0
    MATCH_SCALE = 1
    CUSTOM_SCALE = 2
    COMMON_SCALE = 3
    OFFSET_SCALE = 4
    FIXED_SCALE = 5
    OVER_SCALE_BASELINE = 6
    OVER_SCALE_MIDPOINT = 7
    OVER_SCALE_PEAK_MAX = 8
    EXTENDED_FULL_SCALE = 9          # newer OMNIC versions


class DISPLAY_TOOLS(IntEnum):
    """Active tool of a spectral window."""

    SELECTION = 0
    CROSSHAIR = 2
    ANNOTATION = 5
    BASELINE = 6
    HORIZONTAL_CURSOR = 7
    PEAK_HEIGHT = 8
    AREA = 9
    REGION = 13


class REPORT_FIELD_TYPES(IntEnum):
    """Contents of a report field."""

    SPECTRA = 1
    TEXT = 2
    DATE_TIME = 3
    SEARCH = 4
    PEAKS = 5
    QUANT = 6
    PROMPT = 7
    SPECTRUM_TITLE = 8
    SPECTRUM_TIME = 9
    COLLECT_INFO = 10
    BENCH_CONFIGURATION = 11
    DDE_PARAMETER = 12
    SPECTRUM_COMMENTS = 13
    SPECTRUM_HISTORY = 14
    USER_NAME = 15
    METAFILE = 18
    SPECTRAL_QUALITY = 19
    CLIPBOARD_PICTURE = 20
    CHEMICAL_STRUCTURE = 21
    QC_SEARCH = 22
    CONTOUR = 23
    MAP_VIDEO_IMAGE = 24
    MAP_3D_IMAGE = 25
    SEARCH_BITMAP = 26
    QC_COMPARE_BITMAP = 27
    CUSTOM_INFO_1 = 29
    CUSTOM_INFO_2 = 30
    SIGNED_BY = 31
    SIGNATURE_HISTORY = 32
    NOTEBOOK_INFO = 33
    SYSTEM_STATUS = 34
    QCHECK = 35
    SPECTRUM_SIGNATURE = 36
    AUTO_SEARCH = 37
    AUTO_PEAKS = 38
    AUTO_QUANT = 39
    AUTO_QC_SEARCH = 40
