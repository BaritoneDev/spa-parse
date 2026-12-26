from ..binary import BinaryStruct, BitField, Bytes


class _AllBytes(Bytes):
    """The whole block, also when it is shorter."""

    def _missing(self, instance):
        return False

    def __get__(self, instance, owner=None):
        if instance is None:
            return self

        return instance._file.read(instance._offset, min(instance.size, self.size))

    def __set__(self, instance, value):
        size = min(instance.size, self.size)

        if len(value) != size:
            raise ValueError(f"expected {size} bytes, got {len(value)}")

        instance._file.write(instance._offset, value)


class ProcessingFlags(BinaryStruct):
    """
    SECTION_TYPES.PROCESSING_FLAGS: 12 bytes of flags.

    OMNIC's layout: the
    number of masks (u16, 2), then two u32 bit masks, bits 0-31 in bytes 2-5 and bits
    32-63 in bytes 6-9.  OMNIC writes 10 bytes; the samples have 12, the
    last two always 0.  Bits 0-41 are named after the labels OMNIC's
    JCAMP-DX export prints under ##DATA PROCESSING, bits 42-45 after the
    commands that set them, bit n being BitField(2 + n // 8, n % 8) for
    n < 32 and BitField(6 + (n - 32) // 8, (n - 32) % 8) above
    (docs/format/processing-flags.md).

    The old parser's MSB-first BitStruct fields are kept: its bytes and
    nibbles under their old names, its single bits renamed
    (docs/format/processing-flags.md).

    Observed in 1508 samples:
    - bytes 0, 1, 7 and 9-11 are constant (2, 0, 0, 0);
    - has_background and element_multiplied_or_divided are equal;
    - bits 49 and 51 (byte 8 = 10) occur only for Raman, and OMNIC sets
      neither.
    """

    raw = _AllBytes(0x00, 12)

    bitfield_0 = BitField(0x00, 0, 8)                 # number of masks, always 2
    bitfield_1 = BitField(0x01, 0, 8)

    # Coarse nibbles and bytes, overlaid by the named bits below.
    bitfield_2_u = BitField(0x02, 4, 4)
    bitfield_3u_sst = BitField(0x03, 4, 4)
    bitfield_4 = BitField(0x04, 0, 8)
    bitfield_5l = BitField(0x05, 0, 4)
    bitfield_6u_bg = BitField(0x06, 4, 4)
    bitfield_6l = BitField(0x06, 0, 4)
    bitfield_7 = BitField(0x07, 0, 8)
    bitfield_8 = BitField(0x08, 0, 8)                 # 10 for Raman (bits 49, 51)
    bitfield_9 = BitField(0x09, 0, 8)
    bitfield_10 = BitField(0x0A, 0, 8)
    bitfield_11 = BitField(0x0B, 0, 8)

    # Set in all step-scan files and in exactly the rapid-scan files
    # collected at 3.8 cm/s or faster.  Hypothesis: OMNIC rather than the
    # bench did the transform.
    fft = BitField(0x02, 0)
    phase_corrected_or_apodized = BitField(0x02, 1)
    # OMNIC: "Ratio against background".
    has_background = BitField(0x02, 2)
    # OMNIC: "%Transmittance->Absorbance"; also set for log(1/R).
    absorbance_or_log = BitField(0x02, 3)
    absorbance_to_transmittance = BitField(0x02, 4)
    deresolved = BitField(0x02, 5)
    retrieved_from_library = BitField(0x02, 6)
    # Every baseline correction sets it, because it subtracts the baseline.
    subtracted_or_added = BitField(0x02, 7)

    smoothed = BitField(0x03, 0)
    kubelka_munk = BitField(0x03, 1)
    photoacoustic = BitField(0x03, 2)
    atr_corrected = BitField(0x03, 3)
    # Set wherever fft is, and for Raman.
    multiplied_by_scalar = BitField(0x03, 4)
    straight_line_generated = BitField(0x03, 5)
    derivative = BitField(0x03, 6)
    integral = BitField(0x03, 7)

    raised_to_power = BitField(0x04, 0)
    # Only OMNIC's (linear) Baseline Correct command, not the automatic one.
    baseline_corrected = BitField(0x04, 1)
    wavenumber_to_wavelength = BitField(0x04, 2)
    # Set for dispersive Raman.
    wavelength_to_wavenumber = BitField(0x04, 3)
    converted_from_dx = BitField(0x04, 4)
    converted_from_sx = BitField(0x04, 5)
    retrieved_from_nicolet_library = BitField(0x04, 6)
    blanked_region = BitField(0x04, 7)

    # Set only by OMNIC's legacy FFT Kramers-Kronig; no sample has Kramers-Kronig output.
    kramers_kronig = BitField(0x05, 0)
    converted_from_jcamp = BitField(0x05, 1)
    converted_from_pcir = BitField(0x05, 2)
    converted_from_nicir = BitField(0x05, 3)
    # Cut from the transform to the saved range: set for every spectrum,
    # clear for interferograms.
    truncated = BitField(0x05, 4)
    expanded = BitField(0x05, 5)
    filled_with_constant = BitField(0x05, 6)
    constant_added_or_subtracted = BitField(0x05, 7)

    multiplied_by_function = BitField(0x06, 0)
    interpolated = BitField(0x06, 1)
    fourier_self_deconvolved = BitField(0x06, 2)
    convolved = BitField(0x06, 3)
    raman_x_axis_corrected = BitField(0x06, 4)
    raman_x_shift_corrected = BitField(0x06, 5)
    concatenated = BitField(0x06, 6)
    # The background ratio sets it together with has_background.
    element_multiplied_or_divided = BitField(0x06, 7)

    reference_divided = BitField(0x07, 0)
    laser_and_x_axis_adjusted = BitField(0x07, 1)
    # No JCAMP-DX label.  Never set in the samples.
    raman_shift_to_wavenumber = BitField(0x07, 2)
    region_replaced = BitField(0x07, 3)
    # Not set by atmospheric suppression (43 samples).
    co2_corrected = BitField(0x07, 4)
    h2o_corrected = BitField(0x07, 5)

    SIZE = 12

    # OMNIC reads as many masks as the first number says, at most 2.  Another
    # number than 2 is not known from any file.
    @classmethod
    def minimum_size(cls):
        return 6

    def _masks(self):
        return int.from_bytes(self._file.read(self._offset, 2), "little")

    def _older_size(self):
        available = self._available_size
        written = 2 + 4 * self._masks()

        if available in (written, (written + 3) // 4 * 4) and available >= 6:
            return available

        return None

    @property
    def _partial_size(self):
        # What follows a single mask is not a second one.
        return 6 if self._masks() == 1 else self._older_size()

    NAMED = (
        "fft",
        "phase_corrected_or_apodized",
        "has_background",
        "absorbance_or_log",
        "absorbance_to_transmittance",
        "deresolved",
        "retrieved_from_library",
        "subtracted_or_added",
        "smoothed",
        "kubelka_munk",
        "photoacoustic",
        "atr_corrected",
        "multiplied_by_scalar",
        "straight_line_generated",
        "derivative",
        "integral",
        "raised_to_power",
        "baseline_corrected",
        "wavenumber_to_wavelength",
        "wavelength_to_wavenumber",
        "converted_from_dx",
        "converted_from_sx",
        "retrieved_from_nicolet_library",
        "blanked_region",
        "kramers_kronig",
        "converted_from_jcamp",
        "converted_from_pcir",
        "converted_from_nicir",
        "truncated",
        "expanded",
        "filled_with_constant",
        "constant_added_or_subtracted",
        "multiplied_by_function",
        "interpolated",
        "fourier_self_deconvolved",
        "convolved",
        "raman_x_axis_corrected",
        "raman_x_shift_corrected",
        "concatenated",
        "element_multiplied_or_divided",
        "reference_divided",
        "laser_and_x_axis_adjusted",
        "raman_shift_to_wavenumber",
        "region_replaced",
        "co2_corrected",
        "h2o_corrected",
    )

    def __repr__(self):
        named = ", ".join(name for name in self.NAMED if getattr(self, name))
        return f"ProcessingFlags(raw={self.raw.hex(' ')}, set=[{named}])"
