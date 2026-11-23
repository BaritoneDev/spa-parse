"""
Check decoded fields against the setting a sample was named after.

Many local samples (test_files/spa_files, from spa_files.zip) were collected
while varying one setting, and are named after it.  Some also record their
acquisition parameters in the file name or in the comment box, e.g.
"..._Det=MCT_res=32_x1_..._StT=100ms_dT=100ms_StF=5_..._g=8_Spc=1_AP=100_BS=KBr".
Files that are not present are skipped.
"""
import re

import pytest

from conftest import SPA_PATHS, TEST_FILES, spa_id
from spa_parse import (
    ACCESSORY_TYPE,
    DATA_TYPES,
    DETECTOR_TYPES,
    INFO_TYPES,
    SECTION_TYPES,
    UNIT_TYPES,
    WINDOW_TYPES,
    SPAFile,
)
from spa_parse.binary import decode_text


def payload(spa, where):
    """meta / bench / flags / ea / step -> the matching payload, or None."""
    section_type, info_type = {
        "meta": (SECTION_TYPES.METADATA_SPECTRUM, None),
        "bench": (SECTION_TYPES.BENCH_SETTINGS_AND_OPTICS, None),
        "flags": (SECTION_TYPES.PROCESSING_FLAGS, None),
        "ea": (SECTION_TYPES.EXPERIMENT_INFORMATION, INFO_TYPES.EXPERIMENT_AND_ACCESSORY),
        "step": (SECTION_TYPES.EXPERIMENT_INFORMATION, INFO_TYPES.STEPSCAN),
    }[where]
    payloads = spa.payloads_of(section_type, info_type)
    return payloads[0] if payloads else None


def value(spa, path):
    where, name = path.split(".")
    return getattr(payload(spa, where), name)


# ----------------------------------------------------------------------------
# Samples named after the one setting that was varied
# ----------------------------------------------------------------------------

FORMAT = "spa_files/testing omnic/PEM/FORMAT/"

NAMED_AFTER = {
    FORMAT + "34BGScans.SPA": {"meta.number_of_background_scans": 34},
    FORMAT + "absorbance.SPA": {"meta.dataunit": UNIT_TYPES.ABSORBANCE, "flags.absorbance_or_log": True},
    FORMAT + "Log1R.SPA": {"meta.dataunit": UNIT_TYPES.LOG_1_R, "flags.absorbance_or_log": True},
    FORMAT + "Reflectance.SPA": {"meta.dataunit": UNIT_TYPES.REFLECTANCE_PERCENT, "flags.absorbance_or_log": False},
    FORMAT + "KB.SPA": {"meta.dataunit": UNIT_TYPES.KUBELKA_MUNK, "flags.kubelka_munk": True},
    FORMAT + "PA.SPA": {"meta.dataunit": UNIT_TYPES.PHOTOACOUSTIC, "flags.photoacoustic": True},
    FORMAT + "Transmittance.SPA": {
        "meta.dataunit": UNIT_TYPES.TRANSMITTANCE_PERCENT,
        "meta.data_type": DATA_TYPES.MEASUREMENT_WITH_BG,
        "flags.has_background": True,
        "flags.absorbance_or_log": False,
        "flags.kubelka_munk": False,
        "flags.photoacoustic": False,
    },
    FORMAT + "IFG.SPA": {
        "meta.data_type": DATA_TYPES.INTERFEROGRAM,
        "meta.xunit": UNIT_TYPES.DATAPOINTS_INTERFEROGRAM,
        "meta.dataunit": UNIT_TYPES.VOLTS,
    },
    FORMAT + "SingleBeam.SPA": {
        "meta.data_type": DATA_TYPES.SINGLE_BEAM,
        "meta.dataunit": UNIT_TYPES.SINGLE_BEAM_VOLTS,
        "flags.has_background": False,
    },
    FORMAT + "SingleSided.SPA": {"meta.points_before_zpd": 128},
    FORMAT + "WindowGe.SPA": {"ea.Window": WINDOW_TYPES.GE},
    FORMAT + "NoAccKBR.SPA": {"ea.Window": WINDOW_TYPES.KBR, "ea.AccessoryName": "", "ea.SmartAccessoryID": ACCESSORY_TYPE.NoneType},
    FORMAT + "ATR_acc.SPA": {"ea.AccessoryName": "ATR", "ea.SmartAccessoryID": ACCESSORY_TYPE.ATR},
    FORMAT + "transmittance_acc.SPA": {"ea.AccessoryName": "Transmittance", "ea.SmartAccessoryID": ACCESSORY_TYPE.Transmittance},
    "spa_files/Beampath/DTGS.SPA": {"bench.detector": DETECTOR_TYPES.DTGS_KBR},
    "spa_files/Beampath/InGaAs.SPA": {"bench.detector": DETECTOR_TYPES.TEC_INGAAS_2_6UM},
    "spa_files/Beampath/MCTA.SPA": {"bench.detector": DETECTOR_TYPES.MCT_A},
    "spa_files/testing omnic/PEM/NORMAL/normal.SPA": {"meta.bad_scans": 0},
    "spa_files/testing omnic/PEM/NORMAL/extA_badscans.SPA": {"meta.bad_scans": 2},
    "spa_files/testing omnic/PEM/NORMAL/Sample_and_BG_Badscan.SPA": {"meta.bad_scans": 16, "meta.background_bad_scans": 5},
}


def local_file(relative):
    path = TEST_FILES / relative
    if not path.exists():
        pytest.skip(f"{relative} not present (run scripts/fetch_test_files.py with spa_files.zip)")
    return path


@pytest.mark.parametrize("relative", sorted(NAMED_AFTER))
def test_named_setting(relative):
    with SPAFile(local_file(relative), mode="rb") as spa:
        assert {path: value(spa, path) for path in NAMED_AFTER[relative]} == NAMED_AFTER[relative]


def test_custom_info_box():
    # Same measurement saved without and with custom info boxes.
    plain = local_file(FORMAT + "SampleSpacing2.SPA")
    boxed = local_file(FORMAT + "SampleSpacing2_box.SPA")

    with SPAFile(plain, mode="rb") as a, SPAFile(boxed, mode="rb") as b:
        assert not a.sections_of(SECTION_TYPES.CUSTOM_INFO_1_2)

        box = b.payloads_of(SECTION_TYPES.CUSTOM_INFO_1_2)[0]
        # Both 64-byte fields filled to the brim: 63 characters + NUL.
        assert box.custom_info_1 == "a" * 63
        assert box.custom_info_2 == "b" * 63

        # Apart from the box, only the history changes: one line is added.
        history = SECTION_TYPES.DESCRIPTION_AND_HISTORY
        others = lambda spa: [
            s.raw for s in spa.active_sections
            if s.type not in (SECTION_TYPES.CUSTOM_INFO_1_2, history)
        ]
        assert others(a) == others(b)

        before = a.payloads_of(history)[0].text
        after = b.payloads_of(history)[0].text
        assert after.startswith(before)
        assert after[len(before):].startswith("Custom info 1 added on ")


# ----------------------------------------------------------------------------
# Acquisition parameters in file names and comment boxes
# ----------------------------------------------------------------------------

DETECTORS = {"MCT": "MCT_A", "extInGaAs": "TEC_INGAAS_2_6UM", "TEC InGaAs 2.6um": "TEC_INGAAS_2_6UM"}
BEAMSPLITTERS = {"KBr": "GE_KBR", "CaF2": "SI_CAF2"}

# Names and comments are written by hand: a label can be wrong, so they are
# only checked in aggregate, per dataset (test_acquisition_parameters).
#
# (file, source, parameter) -> what the file records instead: disagreements
# that were checked against the file itself.
KNOWN_MISMATCHES = {
    # OMNIC's own history in these files says "Resolution: 16.000".
    ("spa_files/PL_H07592B_T=4.0K_Det=MCT_res=32_x1_P=0.5mW_LW=976nm_LIT=60_LIO=4_LIS=1.0x124358.70_LIF=38.0kHz_StT=60ms_dT=600ms_StF=10_IFG=256_Srng=128_Spc=1_g=8_AP=100_Fel=Ge_BS=KBr_loc=pos5a.SPA", "name", "res"): 16.0,
    ("spa_files/PL_H07592B_T=4.0K_Det=MCT_res=32_x1_P=120mW_LW=1495nm_LIT=5_LIO=4_LIS=1.0x8137.16_LIF=38.0kHz_StT=5ms_dT=50ms_StF=10_IFG=256_Srng=128_Spc=1_g=8_AP=100_Fel=Ge_BS=KBr_loc=pos5a.SPA", "name", "res"): 16.0,
    # Sample spacing 2 was requested but not applied (step-scan block: 1).
    (FORMAT + "SampleSpacing2.SPA", "comment", "Spc"): 1.0,
    (FORMAT + "SampleSpacing2_box.SPA", "comment", "Spc"): 1.0,
    # Comment says aperture 50; the file records 10.
    ("spa_files/testing omnic/PEM/STARSat Mar 29 10-13-15 2025 (GMT+01-00).SPA", "comment", "AP"): 10.0,
}


def parameters(text):
    params = dict(re.findall(r"(?:^|_)([A-Za-z]+)=([^_]*)", text))
    scans = re.search(r"_x(\d+)_", text)
    if scans:
        params["x"] = scans.group(1)
    return params


def number(text):
    return float(re.match(r"[\d.]+", text).group())


def recorded(spa, key):
    """What the file records for a name/comment parameter, or None if unknown."""
    step = payload(spa, "step")
    return {
        "Det": lambda: value(spa, "bench.detector").name,
        "BS": lambda: value(spa, "bench.beamsplitter").name,
        "res": lambda: value(spa, "meta.resolution"),
        "x": lambda: value(spa, "meta.number_of_scans"),
        "g": lambda: value(spa, "bench.gain"),
        "AP": lambda: value(spa, "meta.aperture"),
        "OptVel": lambda: value(spa, "bench.optical_velocity"),
        "Spc": lambda: step.SampleSpacing if step else value(spa, "meta.sample_spacing"),
        "StT": lambda: step.SettlingTime,
        "dT": lambda: step.IntegrationTime,
        "StF": lambda: step.SettlingFactor,
        "Srng": lambda: step.SettlingFactorRange,
    }.get(key, lambda: None)()


def stated(key, text):
    if key == "Det":
        return DETECTORS[text]
    if key == "BS":
        return BEAMSPLITTERS[text]
    return number(text)


def agrees(actual, expected):
    if isinstance(expected, float):
        return actual == pytest.approx(expected, rel=1e-4)
    return actual == expected


def checks(spa_path, spa):
    """(source, key, text, recorded, stated) for each parameter in the name or comment."""
    sources = {"name": parameters(spa_path.stem)}
    for section in spa.sections_of(SECTION_TYPES.USER_TEXT_COMMENT_BOX):
        sources["comment"] = parameters(section.payload.text)

    for source, params in sources.items():
        for key, text in params.items():
            actual = recorded(spa, key)
            if actual is not None:
                expected = KNOWN_MISMATCHES.get((spa_id(spa_path), source, key), stated(key, text))
                yield source, key, text, actual, expected


def dataset(path):
    """The folder a sample belongs to: the first two levels below test_files."""
    parts = spa_id(path).split("/")
    return "/".join(parts[:2]) if len(parts) > 2 else parts[0]


DATASETS = sorted({dataset(p) for p in SPA_PATHS})

# Fraction of the labels per dataset and parameter that must agree with the
# file.  Lower means a parameter is decoded wrongly or the labels are
# unreliable, which needs looking at either way.
LABEL_AGREEMENT = 0.9


@pytest.mark.parametrize("folder", DATASETS)
def test_acquisition_parameters(folder):
    tally = {}
    history_checked = 0

    for path in (p for p in SPA_PATHS if dataset(p) == folder):
        with SPAFile(path, mode="rb") as spa:
            found = list(checks(path, spa))
            if not found:
                continue

            history = history_resolution(spa)

            # OMNIC's own history is the reference where it states the value.
            # One 2020 file states the physical resolution (32.012 for 987
            # points); later ones the nominal one (32.000).
            if history is not None:
                meta = spa.spectrum_meta
                assert history in (pytest.approx(meta.resolution, abs=1e-3),
                                   pytest.approx(meta.resolution_physical, abs=1e-3)), path.name  # printed truncated
                history_checked += 1

            for _, key, _, actual, expected in found:
                good = agrees(actual, expected) or (key == "res" and history is not None)
                total, count = tally.get(key, (0, 0))
                tally[key] = (total + 1, count + good)

    if not tally:
        pytest.skip("no acquisition parameters in the names or comments")

    low = {key: f"{good}/{total}" for key, (total, good) in tally.items() if good < LABEL_AGREEMENT * total}
    assert not low, low


def history_resolution(spa):
    """The last "Resolution: 32.000" in the file's history, or None."""
    if spa.description_history is None:
        return None
    found = re.findall(r"Resolution:\s*([\d.]+)", spa.description_history.text)
    return float(found[-1]) if found else None
