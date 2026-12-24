"""
OMNIC's parameter sets: the information blocks of experiments, configurations,
reports and series, and a few that also occur in spectra.

Fields, types and offsets follow OMNIC's definition of each set, and so do the
field names; Field<n> has no known name (docs/format/parameter-sets.md).
Pointers and handles are left out: a file holds leftover values for them.

A set starts right after the block's length (section offset + 6), so there is
no separate ExperimentInfo.aux: it is the low half of the first field.
"""

from ..binary import (
    Array,
    BinaryStruct,
    Bool16,
    CString,
    Enum16,
    Enum32,
    EnumInt16,
    Float32,
    Int16,
    Int32,
    UInt16,
    UInt32,
    Bytes,
)
from ..enums import (
    ACCESSORY_TYPE,
    APODIZATION_TYPES,
    BACKGROUND_HANDLING,
    BEAMPATH_TYPES,
    BENCH_TYPES,
    CORRELATION_TYPES,
    COSMIC_RAY_REJECTIONS,
    DATA_CORRECTIONS,
    DISPLAY_MODES,
    DISPLAY_TOOLS,
    INFO_TYPES,
    PHASE_CORRECTION_TYPES,
    REPORT_FIELD_TYPES,
    SEARCH_TYPES,
    SERIES_TYPES,
    SOURCE_TYPES,
    UNIT_TYPES,
    UPDATE_METHODS,
    WINDOW_TYPES,
    X_AXIS_MODES,
    Y_AXIS_MODES,
)


class ParameterSet(BinaryStruct):
    """
    A parameter set as OMNIC reads it: each field that the block still holds.

    Newer OMNIC versions only add fields at the end, so an older, shorter
    block is the start of the same layout.  Its missing fields are None.
    """

    def _size(self):
        return self.available_size

    SIZE = _size

    @classmethod
    def minimum_size(cls):
        return 0

    @property
    def _partial_size(self):
        return self.available_size


class BenchParameters(ParameterSet):
    """
    INFO_TYPES.BENCH_PARAMETERS (0x06), OMNIC "Bench".

    The bench's own parameter file ends
    with the same SerialNum ... HighCutoff block.  OMNIC also lists Detector and
    SmartAccID/Name/SerNum/PartNum, which are not stored.
    """

    BenchVersion = Float32(0x000)                 # 0.9
    BenchType = Enum16(0x004, BENCH_TYPES)
    DriverVersion = Float32(0x006)                # e.g. 8.03
    BeamPath = Enum16(0x00A, BEAMPATH_TYPES)
    Source = EnumInt16(0x00C, SOURCE_TYPES)
    Beamsplitter = Int16(0x00E)                   # slot number + 1, not a beamsplitter code
    Aperture = Float32(0x010)
    Velocity = Float32(0x014)                     # cm/s, e.g. 0.4747
    SSP = Float32(0x018)                          # sample spacing
    HighPassFilter = Float32(0x01C)               # Hz
    LowPassFilter = Float32(0x020)                # Hz
    ADC = UInt16(0x024)                           # bits: 20 or 24
    Gain = Float32(0x026)
    BidirectionalScan = UInt16(0x02A)
    RapidScanState = UInt16(0x02C)
    SDP = UInt32(0x02E)                           # scan data points
    PeakPosition = Int32(0x032)                   # about SDP / 2
    LaserFreq = Float32(0x036)                    # e.g. 15799
    LaserAdjust = Float32(0x03A)
    PeakRange = UInt32(0x03E)
    ZPDPos = UInt32(0x042)
    RetraceVel = Float32(0x046)                   # cm/s, e.g. 5.0
    SampleShuttle = Bool16(0x04A)
    SerialNum = CString(0x04C, 17)
    ModelNum = UInt16(0x05D)
    MaxResolution = UInt16(0x05F)
    SettleTime = UInt32(0x061)                    # 200 in all records
    # A bench-driver feature bitmap ("Accessories Bitmap"), built by the
    # bench driver from fixed bits, e.g.
    # 4128807 (0x3F0027); BenchOptics.accessory_id takes it in spectra
    # collected without a smart accessory.
    Accessories = UInt32(0x065)
    MaxAptDia = Float32(0x069)
    LowCutoff = Float32(0x06D)                    # cm-1
    HighCutoff = Float32(0x071)                   # cm-1


class DisplayParameters(ParameterSet):
    """
    INFO_TYPES.DISPLAY_PARAMETERS (0x20), OMNIC "Display": a
    spectral window.  The records of version 521 are 162 bytes, without
    PreviewTrans and DFinalFormat.
    """

    ShowAnnotation = Bool16(0x000)
    ShowXAxis = Bool16(0x002)
    ShowYAxis = Bool16(0x004)
    ShowTitleControl = Bool16(0x006)
    ShowToolPalette = Bool16(0x008)
    ShowXViewControl = Bool16(0x00A)
    ShowReadOut = Bool16(0x00C)
    ShowSpectralDisplay = Bool16(0x00E)
    ShowScrollBar = Bool16(0x010)
    ShowGrid = Bool16(0x012)
    Mode = EnumInt16(0x014, DISPLAY_MODES)
    XAxisMode = EnumInt16(0x016, X_AXIS_MODES)
    XStart = Float32(0x018)
    XEnd = Float32(0x01C)
    Panes = UInt16(0x020)
    PaneLocks = UInt32(0x022)
    SamplingInfo = Bool16(0x026)
    SIConfig = UInt16(0x028)
    CurTool = EnumInt16(0x02A, DISPLAY_TOOLS)
    XCrossHairLoc = Float32(0x02C)
    YCrossHairLoc = Float32(0x030)
    PeakLoc = Float32(0x034)
    StartPeakBase = Float32(0x038)
    EndPeakBase = Float32(0x03C)
    PeakHeight = Float32(0x040)
    StartAreaRegion = Float32(0x044)
    EndAreaRegion = Float32(0x048)
    StartAreaBase = Float32(0x04C)
    EndAreaBase = Float32(0x050)
    Area = Float32(0x054)
    XCrossHairVal = Float32(0x058)
    YCrossHairVal = Float32(0x05C)
    SelectedColor = UInt32(0x060)
    YAxisMode = EnumInt16(0x064, Y_AXIS_MODES)
    YStartScale = Float32(0x066)
    YEndScale = Float32(0x06A)
    RegionStart = Float32(0x06E)
    RegionEnd = Float32(0x072)
    BoxTop = Float32(0x076)
    BoxBottom = Float32(0x07A)
    BoxLeft = Float32(0x07E)
    BoxRight = Float32(0x082)
    ConnectAnnotation = Bool16(0x086)
    XandYDefaultAnnotation = Bool16(0x088)
    AllAnnotation = Bool16(0x08A)
    ScaleAll = Bool16(0x08C)
    AutoStack = Bool16(0x08E)
    Field47 = Bool16(0x090)
    XAxisUnits = Enum16(0x092, UNIT_TYPES)
    UncorrectedArea = Float32(0x094)
    UncorrectedPeakHeight = Float32(0x098)
    OverlayTitles = Bool16(0x09C)
    Field52 = UInt16(0x09E)
    Field53 = UInt16(0x0A0)
    PreviewTrans = Bool16(0x0A2)
    DFinalFormat = Enum16(0x0A4, UNIT_TYPES)


class CollectParameters(ParameterSet):
    """
    INFO_TYPES.DATA_COLLECTION_PARAMETERS (0x23), OMNIC "Collect".

    Older OMNIC versions wrote 336 bytes (up to SingleSided) or 1104-1426
    (newer fields missing at the end).
    """

    Resolution = Float32(0x000)                   # cm-1
    NumScans = UInt32(0x004)
    ScanTime = Float32(0x008)
    NumBatches = UInt32(0x00C)
    Correlation = EnumInt16(0x010, CORRELATION_TYPES)
    CorrError = UInt16(0x012)
    PeakPosition = UInt32(0x014)
    NumTransformPts = UInt32(0x018)
    NumPhaseDataPts = UInt32(0x01C)
    NumPhaseTransformPts = UInt32(0x020)
    ApodizationFunction = EnumInt16(0x024, APODIZATION_TYPES)
    PhaseCor = EnumInt16(0x026, PHASE_CORRECTION_TYPES)
    UpdateMethod = Enum16(0x028, UPDATE_METHODS)
    UpdateRate = UInt16(0x02A)
    TotalCollectTime = UInt32(0x02C)
    Zerofill = Int16(0x030)                       # levels: 0 none, 1 = twice the points, ...
    FinalFormat = EnumInt16(0x032, UNIT_TYPES)
    DataCorrections = EnumInt16(0x034, DATA_CORRECTIONS)
    DataSpacing = Float32(0x036)
    AutoSave = Bool16(0x03A)
    SaveInterferograms = Bool16(0x03C)
    BaseName = CString(0x03E, 20)
    BasePathName = CString(0x052, 80)
    BackgroundHandling = EnumInt16(0x0A2, BACKGROUND_HANDLING)
    CollectDelay = UInt16(0x0A4)
    BackgroundFileName = CString(0x0A6, 80)
    ExternalTrigger = Bool16(0x0F6)
    NumDataPts = UInt32(0x0F8)
    AutoGain = Bool16(0x0FC)
    # 0x0FE  Background: pointer
    TimePerScan = UInt32(0x102)
    SequenceNum = UInt16(0x106)
    MaxBackgroundAge = UInt32(0x108)
    CustomTechnique = CString(0x10C, 34)
    UseSampleShuttle = Bool16(0x12E)
    CosmicRayRejection = EnumInt16(0x130, COSMIC_RAY_REJECTIONS)
    SSRapid = UInt32(0x132)
    UseStoredPhaseArray = Bool16(0x136)
    # 0x138  PhaseArray: pointer
    # 0x13C  H2OReference: pointer
    # 0x140  CO2Reference: pointer
    SurveyScan = Bool16(0x144)
    UnderSample = Bool16(0x146)
    PreScanReset = Bool16(0x148)
    AutoSetSSP = Bool16(0x14A)
    AutoSetFilters = Bool16(0x14C)
    SingleSided = Bool16(0x14E)
    LongBaseName = CString(0x150, 256)            # replaces the 8.3-style BaseName
    LongBasePathName = CString(0x250, 256)
    LongBackgroundFileName = CString(0x350, 256)
    DoAtmosphericCorrect = UInt16(0x450)
    StartBlankRegion1 = Float32(0x452)
    StartBlankRegion2 = Float32(0x456)
    StartBlankRegion3 = Float32(0x45A)
    StartBlankRegion4 = Float32(0x45E)
    EndBlankRegion1 = Float32(0x462)
    EndBlankRegion2 = Float32(0x466)
    EndBlankRegion3 = Float32(0x46A)
    EndBlankRegion4 = Float32(0x46E)
    BlankRegion1 = Bool16(0x472)
    BlankRegion2 = Bool16(0x474)
    BlankRegion3 = Bool16(0x476)
    BlankRegion4 = Bool16(0x478)
    UseNumScansBkg = Bool16(0x47A)
    NumScansBkg = UInt32(0x47C)
    UseFixedScale = Bool16(0x480)
    YStartScale = Float32(0x482)
    YEndScale = Float32(0x486)
    MacroButtonFile = CString(0x48A, 256)
    LaserOffOnExit = Bool16(0x58A)
    LaserOffAfterTime = UInt16(0x58C)
    PreviewTransmit = Bool16(0x58E)
    TurnOffDetectorLinearize = Bool16(0x590)
    QuantMethodFilename = CString(0x592, 256)
    # 0x692  PostCollectCommands: pointer


class SearchParameters(ParameterSet):
    """
    INFO_TYPES.SEARCH_PARAMETERS (0x26), OMNIC: library search,
    QCheck, multi-component and Mercury GC search settings.

    Records of 3446, 3474, 4844 and 5197 bytes occur; each ends at a field.
    """

    # 0x0000  Spectrum: pointer
    StartRange = Float32(0x0004)
    EndRange = Float32(0x0008)
    SearchType = Enum16(0x000C, SEARCH_TYPES)
    # 0x000E  SearchFunction: pointer
    SearchStatus = UInt16(0x0012)
    # 0x0014  SearchList: pointer
    NumberToSearch = UInt32(0x0018)
    TotalNumberSearched = UInt32(0x001C)
    CurrentLibrary = UInt32(0x0020)
    NumberSearched = UInt32(0x0024)
    # 0x0028  HitList: pointer
    MaximumNumberOfHits = UInt16(0x002C)
    MinimumMatchValue = Float32(0x002E)
    IgnoreFilters = Bool16(0x0032)
    XDoExtendedSearch = Bool16(0x0034)
    XNumberFilterItems = UInt16(0x0036)
    # 0x0038  XFieldIDXArray: 16 bytes of pointers or handles
    # 0x0048  XCompareTypeArray: 16 bytes of pointers or handles
    # 0x0058  XValue1StrArray: 516 bytes of pointers or handles
    # 0x025C  XValue2StrArray: 516 bytes of pointers or handles
    # 0x0460  XGlobalObject: pointer
    ReuseSearchResultsWin = Bool16(0x0464)
    DisplayPanes = UInt16(0x0466)
    ShowDisplayMatchValues = Bool16(0x0468)
    ShowReportMatchList = Bool16(0x046A)
    ReportMaxHits = UInt16(0x046C)
    ReportComments = Bool16(0x046E)
    # 0x0470  CompareList: pointer
    # 0x0474  CompareHitList: pointer
    SearchIgnoreStd = UInt32(0x0478)
    SearchProperty = UInt16(0x047C)
    DoExpertSearch = Bool16(0x047E)
    ExpertResultCategory = UInt16(0x0480)
    ExpertSearchResult = CString(0x0482, 256)
    DoRegionSearch = Bool16(0x0582)
    NumSearchRegions = UInt16(0x0584)
    # 0x0586  lpStartSearchRegions: pointer
    # 0x058A  lpEndSearchRegions: pointer
    XStartRange = Float32(0x058E)
    XEndRange = Float32(0x0592)
    XSearchType = Enum16(0x0596, SEARCH_TYPES)
    XMaximumNumberOfHits = UInt16(0x0598)
    XMatchThreshold = Float32(0x059A)
    XIgnoreFilters = Bool16(0x059E)
    XAutoBLC = Bool16(0x05A0)
    XNumberDataShifts = Int32(0x05A2)
    Field47 = Array(0x05A6, "f", 8)
    XprtNumberVariables = Int32(0x05C6)
    XprtNumberTests = Int32(0x05CA)
    # 0x05CE  XstVariableLabel: 196 bytes of pointers or handles
    # 0x0692  Field51: 64 bytes of pointers or handles
    # 0x06D2  XstVariable1: 196 bytes of pointers or handles
    # 0x0796  XstVariable2: 196 bytes of pointers or handles
    # 0x085A  XstVariable3: 196 bytes of pointers or handles
    # 0x091E  Field55: 64 bytes of pointers or handles
    # 0x095E  XstTestName: 196 bytes of pointers or handles
    # 0x0A22  XstTestOperation1: 196 bytes of pointers or handles
    # 0x0AE6  Field58: 64 bytes of pointers or handles
    # 0x0B26  XstTestOperation2: 196 bytes of pointers or handles
    # 0x0BEA  XstTestTrue: 196 bytes of pointers or handles
    # 0x0CAE  XstTestFalse: 196 bytes of pointers or handles
    # 0x0D72  lpOMNICWin: pointer
    DoSpectralInterp = Bool16(0x0D76)
    NumRegionSearches = UInt16(0x0D78)
    # 0x0D7A  lpStartInterpRegions: pointer
    # 0x0D7E  lpEndInterpRegions: pointer
    # 0x0D82  lpInterpMatchValues: pointer
    # 0x0D86  lpLibIndex: pointer
    # 0x0D8A  Field69: pointer
    # 0x0D8E  lpInterpHitList: pointer
    OffsetNegativeValues = Bool16(0x0D92)
    SetAMCSRegions = Bool16(0x0D94)
    Version = UInt16(0x0D96)
    QCheckType = UInt16(0x0D98)
    UseExpandedScale = Bool16(0x0D9A)
    QCheckRef = CString(0x0D9C, 261)
    # 0x0EA1  QCheckReferenceSpectrum: pointer
    PromptForReference = Bool16(0x0EA5)
    # 0x0EA7  lpQckDirsPtr: pointer
    Field80 = CString(0x0EAB, 513)
    UseSubDir = Bool16(0x10AC)
    PromptForDirectory = Bool16(0x10AE)
    QCheckMaxHits = UInt16(0x10B0)
    QCheckNumPanes = UInt16(0x10B2)
    QCheckUseThreshold = Bool16(0x10B4)
    QCheckThreshold = Float32(0x10B6)
    QCheckUseRegions = Bool16(0x10BA)
    QCheckNumRegions = UInt16(0x10BC)
    # 0x10BE  lpStartQCheckRegions: pointer
    # 0x10C2  lpEndQCheckRegions: pointer
    QCheckBlankDiamondATR = Bool16(0x10C6)
    QCheckBlankCO2 = Bool16(0x10C8)
    QCheckReportType = UInt16(0x10CA)
    QCheckTemplate = CString(0x10CC, 261)
    QCheckNotebook = CString(0x11D1, 261)
    QCheckShowCorr = Bool16(0x12D6)
    QCheckReportNumHits = UInt16(0x12D8)
    QCheckReportNumPanes = UInt16(0x12DA)
    # 0x12DC  QCheckList: pointer
    # 0x12E0  QCheckHitList: pointer
    # 0x12E4  Field101: pointer
    # 0x12E8  Field102: pointer
    McrMcsNumComponents = UInt16(0x12EC)
    # 0x12EE  McrMcsList: pointer
    # 0x12F2  McrMcsHitList: pointer
    MCRMCSUseRegions = Bool16(0x12F6)
    MCRMCSNumRegions = UInt16(0x12F8)
    # 0x12FA  lpStartMCRMCSRegions: pointer
    # 0x12FE  lpEndMCRMCSRegions: pointer
    # 0x1302  MCRMCSProfileList: pointer
    # 0x1306  MCRMCSProfileList2: pointer
    # 0x130A  MCRMCSComponentList: pointer
    # 0x130E  MCRMCSMatchNumsList: pointer
    MCRMCSTitle = CString(0x1312, 257)
    # 0x1413  Field115: pointer
    # 0x1417  Field116: pointer
    Field117 = Bool16(0x141B)
    Field118 = UInt16(0x141D)
    # 0x141F  MercuryGCLibraryList: pointer
    # 0x1423  MercuryGCHitList: pointer
    MercuryGCTimeRegion = Bool16(0x1427)
    MercuryGCUseTimeRegions = Bool16(0x1429)
    MercuryGCNumTimeRegions = UInt16(0x142B)
    # 0x142D  lpStartMercuryGCTimeRegions: pointer
    # 0x1431  lpEndMercuryGCTimeRegions: pointer
    MercuryGCUseSpectralRegions = Bool16(0x1435)
    MercuryGCNumSpectralRegions = UInt16(0x1437)
    # 0x1439  lpStartMercuryGCSpectralRegions: pointer
    # 0x143D  lpEndMercuryGCSpectralRegions: pointer
    GCRetentionTime = Float32(0x1441)
    # 0x1445  GCSpectrum: pointer
    # 0x1449  GCSerSpectrum: pointer


class BenchAccessoryParameters(ParameterSet):
    """
    INFO_TYPES.BENCH_ACCESSORY_PARAMETERS (0x2F), OMNIC
    "Accessory": GC interface, microscope and user ports.  54 bytes in all
    records, i.e. without ValWheelPos.
    """

    GCLPRampAmp = Float32(0x000)
    GCLPRampFreq = Float32(0x004)
    GCLPSetTemp = Float32(0x008)
    GCTLRampAmp = Float32(0x00C)
    GCTLRampFreq = Float32(0x010)
    GCTLSetTemp = Float32(0x014)
    GCLPTemp = Float32(0x018)
    GCTLTemp = Float32(0x01C)
    GCFIDInput = Float32(0x020)
    GCRefTemp = Float32(0x024)
    GCCntlStat = UInt16(0x028)
    GCCntlReset = UInt16(0x02A)
    MicViewPort = Bool16(0x02C)
    MicEnaVPort = Bool16(0x02E)
    MicViewType = Bool16(0x030)
    MainUserPort = UInt16(0x032)
    UserPort2 = UInt16(0x034)
    ValWheelPos = UInt16(0x036)
    # 0x038  Field18: pointer


class PreferenceParameters(ParameterSet):
    """
    INFO_TYPES.OPTIONS_PARAMETERS (0x3D), OMNIC "Options": the
    preferences in a configuration file.

    6385, 6389 or 6391 bytes in the configurations seen; the fields from
    RecentTQAnswerConcat on are from newer OMNIC versions.  Colours are 0x02BBGGRR.
    """

    InitialSpecDir = CString(0x0000, 81)
    InitialParamDir = CString(0x0051, 81)
    InitialLogDir = CString(0x00A2, 81)
    InitialOptionsDir = CString(0x00F3, 81)
    InitialAutoSaveDir = CString(0x0144, 81)
    InitialMacroDir = CString(0x0195, 81)
    InitialSearchDir = CString(0x01E6, 81)
    InitialSeriesDir = CString(0x0237, 81)
    InitialQuantDir = CString(0x0288, 81)
    UseDir = UInt16(0x02D9)
    UseExtention = Bool16(0x02DB)
    SaveExtention = Int16(0x02DD)                 # file filter
    NewDataWin = Bool16(0x02DF)
    OverwritePrompt = Bool16(0x02E1)
    LogTxt = Bool16(0x02E3)
    ViewTickMarkThickness = UInt16(0x02E5)
    ShowViewGrid = Bool16(0x02E7)
    ViewSpecLineThickness = UInt16(0x02E9)
    SigDigits = UInt16(0x02EB)
    AnnotOrientation = Int16(0x02ED)              # 0 parallel, 1 perpendicular
    ViewAnnotFont = CString(0x02EF, 64)
    ViewAxisLabelFont = CString(0x032F, 64)
    ViewAxisNumFont = CString(0x036F, 64)
    ViewSIFont = CString(0x03AF, 64)
    ViewSpecHdrFont = CString(0x03EF, 64)
    ReadoutFont = CString(0x042F, 64)
    TitleFont = CString(0x046F, 64)
    HiddenTitleFont = CString(0x04AF, 64)
    GaugeFont = CString(0x04EF, 64)
    ViewLogFont = CString(0x052F, 64)
    SpectrumColor1 = UInt32(0x056F)
    SpectrumColor2 = UInt32(0x0573)
    SpectrumColor3 = UInt32(0x0577)
    SpectrumColor4 = UInt32(0x057B)
    SpectrumColor5 = UInt32(0x057F)
    SpectrumColor6 = UInt32(0x0583)
    SpectrumColor7 = UInt32(0x0587)
    SpectrumColor8 = UInt32(0x058B)
    AnnotationTextColor = UInt32(0x058F)
    AxisColor = UInt32(0x0593)
    AxisLabelColor = UInt32(0x0597)
    TickMarkColor = UInt32(0x059B)
    SamplingInfoColor = UInt32(0x059F)
    SpectrumBkgColor = Int16(0x05A3)              # 0 black, 1 white
    ClipboardHorizResol = UInt32(0x05A5)
    ClipboardVertResol = UInt32(0x05A9)
    PrintAxisThickness = UInt16(0x05AD)
    PrintTickMarkThickness = UInt16(0x05AF)
    ShowPrintGrid = Bool16(0x05B1)
    ShowInfoBox = Bool16(0x05B3)
    ShowOuterBox = Bool16(0x05B5)
    TopMargin = Float32(0x05B7)
    BottomMargin = Float32(0x05BB)
    LeftMargin = Float32(0x05BF)
    RightMargin = Float32(0x05C3)
    PrinterOrientation = Int16(0x05C7)            # 0 landscape, 1 portrait
    PrintSpecLineThickness = UInt16(0x05C9)
    UseLinePatternAsColor = Bool16(0x05CB)
    PrintAnnotFont = CString(0x05CD, 64)
    PrintAxisLabelFont = CString(0x060D, 64)
    PrintAxisNumFont = CString(0x064D, 64)
    PrintSamplingInfoFont = CString(0x068D, 64)
    PrintSpecHdrFont = CString(0x06CD, 64)
    PrintXaxis = Bool16(0x070D)
    PrintYaxis = Bool16(0x070F)
    NewCollectWin = Bool16(0x0711)
    CollectPrompt = Bool16(0x0713)
    CollectTitlePrompt = Int16(0x0715)
    BaseTitleID = UInt16(0x0717)
    DefaultBaseTitleStr = CString(0x0719, 253)
    NumHits = UInt16(0x0816)
    Threshold = UInt16(0x0818)
    LibViewStyle = Int16(0x081A)
    ShortLibPaths = CString(0x081C, 513)
    YProcessChecking = Bool16(0x0A1D)
    CloseWinPrompt = Bool16(0x0A1F)
    PromptSpecTime = UInt16(0x0A21)
    ShowSamplingInfo = Bool16(0x0A23)
    ShowXAxis = Bool16(0x0A25)
    ShowYAxis = Bool16(0x0A27)
    ShowGrid = Bool16(0x0A29)
    OverlayTitles = Bool16(0x0A2B)
    ConnectAnnotation = Bool16(0x0A2D)
    AnnotateXY = Bool16(0x0A2F)
    AnnotateAllSpec = Bool16(0x0A31)
    XAxisMode = Int16(0x0A33)
    DisplayMode = Int16(0x0A35)
    NumPanes = UInt16(0x0A37)
    AutoStack = Bool16(0x0A39)
    SamplingInfoConfig = UInt16(0x0A3B)
    XStart = Float32(0x0A3D)
    XEnd = Float32(0x0A41)
    AutoFullScale = Bool16(0x0A45)
    PromptForWinTitle = Bool16(0x0A47)
    ForceBWCopy = Bool16(0x0A49)
    ForceBWPrint = Bool16(0x0A4B)
    SortPeaksOn = UInt16(0x0A4D)                  # 0 intensity, 1 position
    NormalizeLaserOnCollect = Bool16(0x0A4F)
    H2ORefname = CString(0x0A51, 80)
    CO2Refname = CString(0x0AA1, 80)
    NormalizeLaserOnRead = Int16(0x0AF1)
    InitReportDir = CString(0x0AF3, 81)
    InitMappingDir = CString(0x0B44, 81)
    SelectColor = UInt32(0x0B95)
    ShowApertureWarning = Bool16(0x0B99)
    UseOldPeakSensitivity = Bool16(0x0B9B)
    LongInitialSpecDir = CString(0x0B9D, 261)
    LongInitialParamDir = CString(0x0CA2, 261)
    LongInitialLogDir = CString(0x0DA7, 261)
    LongInitialOptionsDir = CString(0x0EAC, 261)
    LongInitialAutoSaveDir = CString(0x0FB1, 261)
    LongInitialMacroDir = CString(0x10B6, 261)
    LongInitialSearchDir = CString(0x11BB, 261)
    LongInitialSeriesDir = CString(0x12C0, 261)
    LongInitialQuantDir = CString(0x13C5, 261)
    LongInitReportDir = CString(0x14CA, 261)
    LongInitMappingDir = CString(0x15CF, 261)
    # 0x16D4  LibPathsPointer: pointer
    BenchPolling = Bool16(0x16D8)
    LongLibPaths = CString(0x16DA, 513)
    PurgeTime = UInt16(0x18DB)
    PurgeGage = Bool16(0x18DD)
    DialogStyle = UInt16(0x18DF)
    ForceUserLogin = Bool16(0x18E1)
    PreventFileOverwrite = Bool16(0x18E3)
    AlwaysArchiveIfgs = Bool16(0x18E5)
    ForceSigSpectra = Bool16(0x18E7)
    ForceSigExperiment = Bool16(0x18E9)
    ForceSigConfiguration = Bool16(0x18EB)
    ForceSigAddToNotebook = Bool16(0x18ED)
    ShowSecurityTab = Bool16(0x18EF)
    Field131 = UInt16(0x18F1)
    Field132 = UInt16(0x18F3)
    EnableTouchPoints = Bool16(0x18F5)
    EnableTouchPointSetup = Bool16(0x18F7)
    RecentTQAnswerConcat = Bool16(0x18F9)
    # 0x18FB  RecentTQAnswerList: pointer
    # 0x18FF  RecentInstrumentStatusList: pointer
    WriteTQMailbox = UInt16(0x1903)


class SpectralQualityParameters(ParameterSet):
    """
    INFO_TYPES.SPECTRAL_QUALITY_PARAMETERS (0x78), OMNIC
    "SpecQual": the experiment's quality-check settings, counterpart of
    ExperimentAccessoryInfo (0x79, "SpecQualResults").  1053 bytes, or 793
    without LongParamSetTitle.
    """

    Version = UInt16(0x000)                       # 4 or 1
    ParamSetTitle = CString(0x002, 80)
    ExperimentTitle = CString(0x052, 64)
    ExperimentDesc = CString(0x092, 255)
    Window = Enum16(0x191, WINDOW_TYPES)
    Accessory = Enum16(0x193, ACCESSORY_TYPE)
    BenchCheck = Bool16(0x195)
    Power = Bool16(0x197)
    Scanning = Bool16(0x199)
    Source = Bool16(0x19B)
    ParameterCheck = Bool16(0x19D)
    Resolution = Bool16(0x19F)
    HiResolution = Float32(0x1A1)
    LoResolution = Float32(0x1A5)
    SpectralRange = Bool16(0x1A9)
    Apodization = Bool16(0x1AB)
    BackgroundCheck = Bool16(0x1AD)
    BackgroundMatch = Bool16(0x1AF)
    CheckBkgCO2 = Bool16(0x1B1)
    BkgCO2Level = Float32(0x1B3)
    CheckBkgH2O = Bool16(0x1B7)
    BkgH2OLevel = Float32(0x1B9)
    Contamination = Bool16(0x1BD)
    Icing = Bool16(0x1BF)
    InterferogramCheck = Bool16(0x1C1)
    PeakAmplitude = Bool16(0x1C3)
    InterferogramMin = Float32(0x1C5)
    InterferogramMax = Float32(0x1C9)
    SpecCheck = Bool16(0x1CD)
    NoPeaks = Bool16(0x1CF)
    TotalAbsorbPeaks = Bool16(0x1D1)
    Fringes = Bool16(0x1D3)
    CheckSpecCO2 = Bool16(0x1D5)
    SpecCO2Level = Float32(0x1D7)
    CheckSpecH2O = Bool16(0x1DB)
    SpecH2OLevel = Float32(0x1DD)
    Derivative = Bool16(0x1E1)
    Baseline = Bool16(0x1E3)
    SmartAcc = Bool16(0x1E5)
    SamplePhase = UInt16(0x1E7)
    IfgSigmaCheck = Bool16(0x1E9)
    InterferogramSigma = Float32(0x1EB)
    BaselineLevel = Float32(0x1EF)
    SpecQualCheck = Bool16(0x1F3)
    # 0x1F5  RefBackground: pointer
    SmartAccID = CString(0x1F9, 256)
    RamanCheck = Bool16(0x2F9)
    SampleHeating = Bool16(0x2FB)
    Fluorescence = Bool16(0x2FD)
    Secure = Bool16(0x2FF)
    ContamLevel = Float32(0x301)
    IcingLevel = Float32(0x305)
    NoPeaksLevel = Float32(0x309)
    FringesLevel = Float32(0x30D)
    DerivativeLevel = Float32(0x311)
    TotalAbsorbLevel = Float32(0x315)
    LongParamSetTitle = CString(0x319, 260)


class SuitabilityParameters(ParameterSet):
    """
    INFO_TYPES.SSC (0x9C): the system suitability tests of an experiment, up to
    three bands per test.

    The names of these fields are ours; ShowPrompts,
    ReferenceFile and AccessoryValue are less certain.  980 or 982 bytes.
    """

    Version = UInt16(0x000)
    NoiseTest = Bool16(0x002)
    NoiseStart = Float32(0x004)
    NoiseEnd = Float32(0x008)                     # cm-1
    NoiseRMSLimit = Float32(0x00C)
    NoisePeakToPeakLimit = Float32(0x010)
    NoiseTrendLimit = Float32(0x014)
    ShowPrompts = Bool16(0x018)
    ClearSamplePrompt = CString(0x01A, 255)
    InsertSamplePrompt = CString(0x119, 255)
    ThroughputTest = Bool16(0x218)
    Throughput1 = Bool16(0x21A)
    ThroughputPosition1 = Float32(0x21C)
    ThroughputLimit1 = Float32(0x220)
    Throughput2 = Bool16(0x224)
    ThroughputPosition2 = Float32(0x226)
    ThroughputLimit2 = Float32(0x22A)
    Throughput3 = Bool16(0x22E)
    ThroughputPosition3 = Float32(0x230)
    ThroughputLimit3 = Float32(0x234)
    ReferenceFile = CString(0x238, 260)
    ContaminationTest = Bool16(0x33C)
    Contamination1 = Bool16(0x33E)
    ContaminationStart1 = Float32(0x340)
    ContaminationEnd1 = Float32(0x344)
    ContaminationLimit1 = Float32(0x348)
    Contamination2 = Bool16(0x34C)
    ContaminationStart2 = Float32(0x34E)
    ContaminationEnd2 = Float32(0x352)
    ContaminationLimit2 = Float32(0x356)
    Contamination3 = Bool16(0x35A)
    ContaminationStart3 = Float32(0x35C)
    ContaminationEnd3 = Float32(0x360)
    ContaminationLimit3 = Float32(0x364)
    XAccuracyTest = Bool16(0x368)
    XAccuracy1 = Bool16(0x36A)
    XAccuracyPosition1 = Float32(0x36C)
    XAccuracyTolerance1 = Float32(0x370)
    XAccuracy2 = Bool16(0x374)
    XAccuracyPosition2 = Float32(0x376)
    XAccuracyTolerance2 = Float32(0x37A)
    XAccuracy3 = Bool16(0x37E)
    XAccuracyPosition3 = Float32(0x380)
    XAccuracyTolerance3 = Float32(0x384)
    YAccuracyTest = Bool16(0x388)
    YAccuracy1 = Bool16(0x38A)
    YAccuracyPosition1 = Float32(0x38C)
    YAccuracyHeight1 = Float32(0x390)
    YAccuracyTolerance1 = Float32(0x394)
    YAccuracy2 = Bool16(0x398)
    YAccuracyPosition2 = Float32(0x39A)
    YAccuracyHeight2 = Float32(0x39E)
    YAccuracyTolerance2 = Float32(0x3A2)
    YAccuracy3 = Bool16(0x3A6)
    YAccuracyPosition3 = Float32(0x3A8)
    YAccuracyHeight3 = Float32(0x3AC)
    YAccuracyTolerance3 = Float32(0x3B0)
    # The bench settings the reference was measured with; OMNIC warns when the
    # bench differs.
    Source = UInt16(0x3B4)
    Beamsplitter = UInt16(0x3B6)
    Detector = UInt16(0x3B8)
    Accessory = UInt16(0x3BA)                     # as SpectralQualityParameters.Accessory
    Window = UInt16(0x3BC)                        # as SpectralQualityParameters.Window
    LowCutoff = Float32(0x3BE)
    HighCutoff = Float32(0x3C2)
    Resolution = Float32(0x3C6)
    Velocity = Float32(0x3CA)
    Aperture = Float32(0x3CE)
    AccessoryValue = Int16(0x3D2)
    Field68 = Bool16(0x3D4)


class DetectorDCParameters(ParameterSet):
    """
    INFO_TYPES.DETECTOR_DC (0x9D), OMNIC "DetectorDC".  Nicolet 6700
    files hold only the first 32 bytes.

    -DCOffset / DCCount is within about 10 % of the stored interferogram's mean
    (correlation 0.90, 18 DTGS files), so DCOffset looks like the per-scan mean
    summed over DCCount scans, with the opposite sign.  DCOffsetBackground is the
    same in every file that used the same background, so it identifies the
    background.  The fields from Parameter0 on are 0 in all samples.
    """

    DCOffsetSample = Float32(0x000)               # e.g. -0.0002
    DCCountSample = Float32(0x004)                # 10.0, 16.0 or 200.0
    DCOffsetBackground = Float32(0x008)
    DCCountBackground = Float32(0x00C)
    Parameter0 = Float32(0x010)
    Parameter1 = Float32(0x014)
    Parameter2 = Float32(0x018)
    Parameter3 = Float32(0x01C)
    Parameter4 = Float32(0x020)
    Parameter5 = Float32(0x024)
    Float1 = Float32(0x028)
    Float2 = Float32(0x02C)
    Float3 = Float32(0x030)
    UnApplied = Float32(0x034)                    # 1 before linearizing, 0 after


class ExtraInfo(ParameterSet):
    """
    INFO_TYPES.EXINFO (0xB2): three numbers whose names OMNIC does not list.
    """

    Field0 = UInt16(0x000)
    Field1 = UInt16(0x002)
    Field2 = UInt16(0x004)


class ReportPageParameters(ParameterSet):
    """
    INFO_TYPES.REPORT_PARAMETERS (0x73), OMNIC: the page of a report
    template.  450 or 454 bytes; OMNIC describes only the first 422.
    """

    Landscape = Bool16(0x000)
    Modified = Bool16(0x002)
    SavedName = CString(0x004, 256)
    # 0x104  Field3: 24 bytes of pointers or handles
    MaxFieldID = Int16(0x11C)
    # 0x11E  Field5: pointer
    hWnd = UInt16(0x122)
    NumPages = UInt16(0x124)
    # 0x126  ActiveWin: pointer
    LeftMargin = Float32(0x12A)                   # mm
    TopMargin = Float32(0x12E)
    RightMargin = Float32(0x132)
    BottomMargin = Float32(0x136)
    GridValue = UInt16(0x13A)
    Field14 = UInt16(0x13C)
    Field15 = Bytes(0x13E, 32)
    Description = CString(0x15E, 64)
    Field17 = UInt32(0x19E)
    # 0x1A2  hWnd2: pointer


class ReportFieldParameters(ParameterSet):
    """
    INFO_TYPES.REPORT_FIELD_PARAMETERS (0x74), OMNIC: one field of a
    report.  Its contents are in the block that follows (text or a metafile;
    SPAFile.report_fields).  200 or 204 bytes, without FloatFontSize.
    """

    FieldID = Int16(0x000)
    FieldType = Enum16(0x002, REPORT_FIELD_TYPES)
    PageNumber = UInt16(0x004)
    Left = Float32(0x006)
    Top = Float32(0x00A)
    Width = Float32(0x00E)
    Height = Float32(0x012)
    FontSize = UInt16(0x016)
    FontBold = Bool16(0x018)
    FontItalic = Bool16(0x01A)
    Prompt = Bool16(0x01C)
    Selected = Bool16(0x01E)
    Autosize = UInt16(0x020)
    SpecXstart = Float32(0x022)
    SpecXend = Float32(0x026)
    FieldName = CString(0x02A, 32)
    FontName = CString(0x04A, 32)
    hWnd = UInt16(0x06A)
    # 0x06C  Text: pointer
    WinTitle = CString(0x070, 80)
    # 0x0C0  Field20: pointer
    XExt = Int16(0x0C4)
    YExt = Int16(0x0C6)
    # 0x0C8  hWnd2: pointer
    FloatFontSize = Float32(0x0CC)


class SeriesCollectParameters(ParameterSet):
    """
    INFO_TYPES.SERIES_COLLECT_PARAMETERS (0x38), OMNIC: settings of a
    series collection (GC-IR, TGA-IR, kinetics, rapid scan).

    OMNIC keeps the arrays behind pointers but writes them out in place:

        0x000  fixed fields up to SaveCSV
        0x0FE  the settings of 5 profiles ("Recon...")
        0x1E4  fixed fields up to NumActions      (486-byte records end
                                                   after TimeUnit)
        0x2F0  quant method: UInt16 5, UInt16 length, path
        ...    actions (SeriesActions)            (1041 or 2337 bytes)
        ...    304 bytes in newer versions        (1345 or 2641 bytes)
    """

    Type = Enum16(0x000, SERIES_TYPES)
    SampleID = CString(0x002, 64)
    ExternalTrigger = Bool16(0x042)
    TotalTime = Float32(0x044)
    StepSize = Float32(0x048)
    NumBkgScans = UInt32(0x04C)
    ShowSCDisplay = Bool16(0x050)
    ShowSCSpectrum = Bool16(0x052)
    ZShortLabel = CString(0x054, 30)
    ZLongLabel = CString(0x072, 30)
    ZShortLabel2 = CString(0x090, 30)
    ZLongLabel2 = CString(0x0AE, 30)
    ShowWaterfall = Bool16(0x0CC)
    NumGSVectors = UInt16(0x0CE)
    NumGSPoints = UInt16(0x0D0)
    GSOffset = UInt16(0x0D2)
    Bidirectional = UInt16(0x0D4)
    MinimizeScanLen = Bool16(0x0D6)
    SCNumPanes = UInt16(0x0D8)
    MinRange = Float32(0x0DA)
    MaxRange = Float32(0x0DE)
    MinRange2 = Float32(0x0E2)
    MaxRange2 = Float32(0x0E6)
    StepSize2 = Float32(0x0EA)
    ZUnits = UInt16(0x0EE)
    ZUnits2 = UInt16(0x0F0)
    NumRecons = UInt16(0x0F2)
    RepeatTime = Float32(0x0F4)
    UseRepeat = Bool16(0x0F8)
    Undersample = Bool16(0x0FA)
    SaveCSV = Bool16(0x0FC)

    # One value per profile; the first NumRecons count.
    Recontype = Array(0x0FE, "H", 5)
    ReconSelect = Array(0x108, "H", 5)
    ReconComp = Array(0x112, "H", 5)
    Start1 = Array(0x11C, "f", 5)
    End1 = Array(0x130, "f", 5)
    StartBase1 = Array(0x144, "f", 5)
    EndBase1 = Array(0x158, "f", 5)
    Start2 = Array(0x16C, "f", 5)
    End2 = Array(0x180, "f", 5)
    StartBase2 = Array(0x194, "f", 5)
    EndBase2 = Array(0x1A8, "f", 5)
    ReconMinY = Array(0x1BC, "f", 5)
    ReconMaxY = Array(0x1D0, "f", 5)

    TimeUnit = UInt16(0x1E4)
    SaveIfg = Bool16(0x1E6)
    UseDiskBV = Bool16(0x1E8)
    BVFileName = CString(0x1EA, 260)
    NumActions = UInt16(0x2EE)

    _QUANT = 0x2F0

    def _after_quant(self):
        """Offset of the actions, or None in the 486-byte records."""
        if self.available_size < self._QUANT + 4:
            return None

        length = UInt16(self._QUANT + 2).read(self._file, self._offset)
        return self._QUANT + 4 + length

    @property
    def QuantMethod(self):
        """Path of the quant method, or None if not stored."""
        end = self._after_quant()

        if end is None:
            return None

        return CString(self._QUANT + 4, end - self._QUANT - 4).read(self._file, self._offset)

    def _part(self, cls, start):
        if start is None or start >= self.available_size:
            return None

        return cls(self._file, self._offset + start, self.available_size - start)

    @property
    def actions(self):
        """The SeriesActions, or None if not stored."""
        return self._part(SeriesActions, self._after_quant())

    @property
    def gas_settings(self):
        """The SeriesGasSettings, or None in older versions."""
        start = self._after_quant()
        return self._part(SeriesGasSettings, start and start + 0x118)


class SeriesActions(ParameterSet):
    """
    The timed actions of a series collection; the first
    SeriesCollectParameters.NumActions of the 20 entries count.
    """

    ActionCodes = Array(0x000, "H", 20)
    ActionTimes = Array(0x028, "I", 20)           # ms (60000 by default)
    ActionThresholds = Array(0x078, "f", 20)
    ActionLogic = Array(0x0C8, "H", 20)
    ActionProfiles = Array(0x0F0, "H", 20)


class SeriesGasSettings(ParameterSet):
    """What newer OMNIC versions added to SeriesCollectParameters."""

    UseReverseQuant = Bool16(0x000)
    RQFileName = CString(0x002, 260)
    Temperature = Float32(0x106)
    Pressure = Float32(0x10A)
    Pathlength = Float32(0x10E)
    UseGasParam = Bool16(0x112)
    UseTemperatureValue = Bool16(0x114)
    UsePressureValue = Bool16(0x116)
    LiveAutoScaleSpectrum = Bool16(0x118)
    StartY = Float32(0x11A)
    EndY = Float32(0x11E)
    AutoClose = Bool16(0x122)
    useBVForBKG = Bool16(0x124)
    LiveAutoScaleProfile = Bool16(0x126)
    AutoSynchronize = Bool16(0x128)
    AutoLoopCount = UInt16(0x12A)
    # 0x12C  LPLoopParm: pointer


class SeriesDisplayParameters(ParameterSet):
    """
    INFO_TYPES.SERIES_DISPLAY (0x6E), OMNIC: how a series file is
    shown (profile, contour and waterfall settings).
    """

    DispMinValue = Float32(0x000)
    DispMaxValue = Float32(0x004)
    DispValueScale = UInt16(0x008)
    TypeProfileFunc = UInt16(0x00A)
    QuantComponentIndex = UInt16(0x00C)
    ProfileMinFreq = Float32(0x00E)
    ProfileMaxFreq = Float32(0x012)
    ProfileMinFreq2 = Float32(0x016)
    ProfileMaxFreq2 = Float32(0x01A)
    ProfileMinBaseFreq = Float32(0x01E)
    ProfileMaxBaseFreq = Float32(0x022)
    ProfileMinBaseFreq2 = Float32(0x026)
    ProfileMaxBaseFreq2 = Float32(0x02A)
    DisplayType = UInt16(0x02E)
    WFallMinValue = Float32(0x030)
    WFallMaxValue = Float32(0x034)
    ContourChanged = UInt16(0x038)
    Color0 = UInt32(0x03A)
    Color1 = UInt32(0x03E)
    Color2 = UInt32(0x042)
    Color3 = UInt32(0x046)
    Color4 = UInt32(0x04A)
    Color5 = UInt32(0x04E)
    Color6 = UInt32(0x052)
    Color7 = UInt32(0x056)
    Color8 = UInt32(0x05A)
    Color9 = UInt32(0x05E)
    Color10 = UInt32(0x062)
    Color11 = UInt32(0x066)
    Color12 = UInt32(0x06A)
    Color13 = UInt32(0x06E)
    Color14 = UInt32(0x072)
    Color15 = UInt32(0x076)
    Color16 = UInt32(0x07A)
    Color17 = UInt32(0x07E)
    Color18 = UInt32(0x082)
    Color19 = UInt32(0x086)
    WFallDispDir = UInt16(0x08A)
    XRepCnt = UInt16(0x08C)
    YRepCnt = UInt16(0x08E)
    DisplayBitmap = Bool16(0x090)
    CollectAutoscale = Bool16(0x092)
    BitmapAnnotation = Bool16(0x094)
    DisplayTitle = CString(0x096, 510)
    OverridePalette = Bool16(0x294)
    UseGrayScale = Bool16(0x296)
    FillLevel = UInt16(0x298)
    Display3D = Bool16(0x29A)


class SpectrumHeaderParameters(ParameterSet):
    """
    INFO_TYPES.SPECTRUM_HEADER (0x29), OMNIC: OMNIC's in-memory
    spectrum header.  Series files store one per profile, with the profile's
    name as Title and its time axis in FirstX, LastX and NumDataPts.

    DetectorID and BeamSPLID are OMNIC's own IDs, not the codes BenchOptics
    stores.
    """

    FileID = Bytes(0x000, 4)
    HeaderSize = UInt32(0x004)
    CollectTime = UInt32(0x008)                   # seconds since OMNIC_EPOCH
    NumDataPts = UInt32(0x00C)
    XAxisID = Enum32(0x010, UNIT_TYPES)
    YAxisID = Enum32(0x014, UNIT_TYPES)
    FirstX = Float32(0x018)
    LastX = Float32(0x01C)
    Title = CString(0x020, 256)
    BenchID = Enum32(0x120, BENCH_TYPES)
    DetectorID = UInt32(0x124)
    BeamSPLID = UInt32(0x128)
    SSP = Float32(0x12C)
    ADC = UInt32(0x130)
    HighPassFilter = Float32(0x134)
    LowPassFilter = Float32(0x138)
    SGH = UInt32(0x13C)
    SGL = UInt32(0x140)
    SGP1 = UInt32(0x144)
    SGP2 = UInt32(0x148)
    GAIN = Float32(0x14C)
    SDP = UInt32(0x150)
    PhyPeakPosition = UInt32(0x154)
    NumScans = UInt32(0x158)
    Velocity = Float32(0x15C)
    APERTURE = Float32(0x160)
    XPos = UInt32(0x164)
    YPos = UInt32(0x168)
    ZPos = UInt32(0x16C)
    LaserFreq = Float32(0x170)
    PeakPosition = Float32(0x174)
    NumTransformPts = UInt32(0x178)
    NumBkgScans = UInt32(0x17C)
    BkgGain = Float32(0x180)
    ApodizationFunction = Enum32(0x184, APODIZATION_TYPES)
    ApodizationData = Float32(0x188)
    History = Bytes(0x18C, 8)                     # the processing flags
    Duration = UInt32(0x194)                      # 1/100 s
    PeakHeight = Float32(0x198)
    Noise = Float32(0x19C)
    AccessoryID = UInt32(0x1A0)
    MaxAperture = Float32(0x1A4)
    HeaderVersion = UInt16(0x1A8)
    PhaseCor = Enum32(0x1AA, PHASE_CORRECTION_TYPES)
    RamanLaserFreq = Float32(0x1AE)
    Source = UInt32(0x1B2)
    Flags = UInt32(0x1B6)
    ResolutionPts = UInt32(0x1BA)
    ExtendedTime = UInt32(0x1BE)
    CustomInfo1 = CString(0x1C2, 64)
    CustomInfo2 = CString(0x202, 64)
    CustomXAxis = CString(0x242, 150)
    CustomYAxis = CString(0x2D8, 150)
    CustomXAxisAbbrev = CString(0x36E, 150)
    CustomYAxisAbbrev = CString(0x404, 150)
    BadScans = UInt32(0x49A)
    CollectErrorMap = UInt32(0x49E)
    BkgBadScans = UInt32(0x4A2)
    BkgCollectErrorMap = UInt32(0x4A6)


PARAMETER_SETS = {
    INFO_TYPES.BENCH_PARAMETERS: BenchParameters,
    INFO_TYPES.DISPLAY_PARAMETERS: DisplayParameters,
    INFO_TYPES.DATA_COLLECTION_PARAMETERS: CollectParameters,
    INFO_TYPES.SEARCH_PARAMETERS: SearchParameters,
    INFO_TYPES.SPECTRUM_HEADER: SpectrumHeaderParameters,
    INFO_TYPES.BENCH_ACCESSORY_PARAMETERS: BenchAccessoryParameters,
    INFO_TYPES.SERIES_COLLECT_PARAMETERS: SeriesCollectParameters,
    INFO_TYPES.OPTIONS_PARAMETERS: PreferenceParameters,
    INFO_TYPES.SERIES_DISPLAY: SeriesDisplayParameters,
    INFO_TYPES.REPORT_PARAMETERS: ReportPageParameters,
    INFO_TYPES.REPORT_FIELD_PARAMETERS: ReportFieldParameters,
    INFO_TYPES.SPECTRAL_QUALITY_PARAMETERS: SpectralQualityParameters,
    INFO_TYPES.SSC: SuitabilityParameters,
    INFO_TYPES.DETECTOR_DC: DetectorDCParameters,
    INFO_TYPES.EXINFO: ExtraInfo,
}
