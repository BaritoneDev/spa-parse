from ..binary import BinaryStruct, Enum8, Enum32, Float32, UInt32
from ..enums import (
    APODIZATION_TYPES,
    DATA_TYPES,
    ERROR_FLAGS,
    PHASE_CORRECTION_TYPES,
    SPECTRUM_FLAGS,
    UNIT_TYPES,
)


def next_power_of_two(n):
    """Return the smallest power of 2 that is greater than or equal to n."""
    return 1 << (n-1).bit_length()


class SpectrumMeta(BinaryStruct):
    """
    SECTION_TYPES.METADATA_SPECTRUM

    Construct:
        Aligned(4, Struct(...))

    All scalar values are little-endian.
    """

    # Field comments give OMNIC's name where ours differs.  OMNIC does not copy
    # data_type, old_y_units and old_type into its spectrum header.
    data_type = Enum32(0x00, DATA_TYPES)
    spectrum_points = UInt32(0x04)

    # One-byte unit codes; bytes 0x09-0x0B and 0x0D-0x0F are zero in all
    # inspected files.
    xunit = Enum8(0x08, UNIT_TYPES)
    dataunit = Enum8(0x0C, UNIT_TYPES)

    # Payload element 0 corresponds to 0x10 and the final element to 0x14;
    # build an x axis from 0x10 -> 0x14, not from min/max.  For IR spectra
    # 0x10 is the highest wavenumber.  OMNIC calls 0x10 "Last X" and 0x14
    # "First X", except for interferograms (data_type 1), where it is the
    # other way round.

    wavenumber_max = Float32(0x10)
    wavenumber_min = Float32(0x14)
    # noise and burst_peak_height are measured values: they are the only
    # metadata that differ between repeated measurements with different
    # settings that are not stored (bidirectional, background order, ...).
    # Exception: step-scan files with a centreburst <= 0 store exactly
    # 0.6 / resolution instead of a measured noise (376 of 520 files).
    noise = Float32(0x18)

    # Step-scan: steps collected, = interferogram points + 32 (or 64, 288).
    scan_points = UInt32(0x1C)                        # SDP
    # Step-scan: the measured centreburst position (246-257 where 256 was
    # requested); resolution_points is then floor(2 * laser_frequency /
    # (sample_spacing * resolution)), e.g. 987, and the rest is unused.
    points_before_zpd = UInt32(0x20)                  # PhyPeakPosition
    number_of_scans = UInt32(0x24)

    interpolated_peak = Float32(0x28)                 # PeakPosition

    FFT_points = UInt32(0x2C)                         # NumTransformPts
    # OMNIC "ResolutionPts": the nominal points after the centreburst, which
    # set the resolution (a power of two in rapid scan).
    resolution_points = UInt32(0x30)

    number_of_background_scans = UInt32(0x34)
    background_gain = Float32(0x38)

    apodization = Enum32(0x3C, APODIZATION_TYPES)
    apodization_data = Float32(0x40)

    measurement_time_cs = UInt32(0x44)                # Duration
    burst_peak_height = Float32(0x48)                 # PeakHeight

    phase = Enum32(0x4C, PHASE_CORRECTION_TYPES)

    laser_frequency = Float32(0x50)
    # 1.0 in all step-scan samples, also when the step-scan block records
    # SampleSpacing 2 (StepscanInfo.SampleSpacing).
    sample_spacing = Float32(0x54)
    max_aperture = Float32(0x58)
    aperture = Float32(0x5C)
    raman_frequency = Float32(0x60)

    stage_x = Float32(0x64)
    stage_y = Float32(0x68)
    stage_z = Float32(0x6C)

    flags = Enum32(0x70, SPECTRUM_FLAGS)

    # Thermo: the Y unit and data type before the transform.
    old_y_units = Enum32(0x74, UNIT_TYPES)
    old_type = UInt32(0x78)

    bad_scans = UInt32(0x7C)
    background_bad_scans = UInt32(0x80)

    collect_error_map = Enum32(0x84, ERROR_FLAGS)
    background_collect_error_map = Enum32(0x88, ERROR_FLAGS)

    SIZE = 0x8C

    @property
    def measurement_time(self):
        return self.measurement_time_cs / 100.0

    @property
    def laser_wavelength_um(self):
        if self.laser_frequency > 0.0:
            return 1e4 / self.laser_frequency
        return 0.0

    @property
    def opd_step(self):
        """
        Optical path difference between interferogram samples, in cm.

        sample_spacing / (2 * laser_frequency), with laser_frequency the
        reference (HeNe) frequency in cm-1.  Sample i of an interferogram
        lies at (i - points_before_zpd) * opd_step.
        """
        if self.laser_frequency > 0.0:
            return self.sample_spacing / (2 * self.laser_frequency)
        return 0.0

    @property
    def resolution(self):
        """
        Nominal resolution in cm-1, as displayed by OMNIC.

        Equal to resolution_physical with the reference frequency replaced
        by 2**14, which gives round values (4.0, 2.0, ...).
        resolution_points is rounded up to a power of two first: one step-scan
        sample has 493 points, and OMNIC's history reports 64.000 for it
        (32768 / 512), not 66.47.  So do 22 files of zenodo 10839570 with
        987 or 1974 points (32.000, 16.000); one from 2020 states
        resolution_physical instead (32.012).
        """
        if self.sample_spacing <= 0 or self.resolution_points == 0:
            return 0.0

        return 32768 / (
            self.sample_spacing * next_power_of_two(self.resolution_points)
        )

    @property
    def resolution_physical(self):
        """
        1 / maximum optical path difference, in cm-1.
        """
        if self.opd_step <= 0 or self.resolution_points == 0:
            return 0.0

        return 1 / (self.resolution_points * self.opd_step)

    @property
    def level_of_zeropadding(self):
        """
        Zero-filling level: FFT_points = 2 * resolution_points * 2**level.
        """
        base = 2 * self.resolution_points

        if base == 0 or self.FFT_points < base:
            return 0

        return (self.FFT_points // base).bit_length() - 1
