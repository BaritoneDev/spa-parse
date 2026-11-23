"""
Experimental: atmospheric correction from HITRAN line data, built on the
user's machine (docs/processing/atmospheric-model.md).  Not OMNIC: an
opt-in extension next to experimental.atmospheric_suppression, which
reimplements OMNIC's with Thermo's method files.

Needs the optional extra ``spa-parse[hitran]`` (hitran-api, i.e. HAPI).
HITRAN H2O and CO2 lines are downloaded once into the user's cache
directory; spa_parse ships no line data and no models.

- build_method(settings, cache_dir) simulates background/sample pairs of
  water and CO2 through the spectrum's own record and OMNIC's transform and
  returns a PCR method dict for atmospheric_suppression().
- physical_correction(...) fits HITRAN water and CO2 to each spectrum,
  region by region, and subtracts the fitted gas absorbance.

Cite the HITRAN edition used and HAPI (see SOURCE).
"""

import hashlib
import json
import os

import numpy as np

from ..enums import UNIT_TYPES

SOURCE = ("HITRAN line data via HAPI. Cite the edition used, e.g. HITRAN2024: I.E. Gordon et al., "
          "J. Quant. Spectrosc. Radiat. Transfer 353, 109807 (2026); and HAPI: R.V. Kochanov et al., "
          "J. Quant. Spectrosc. Radiat. Transfer 177, 15-30 (2016).")

# The regions of OMNIC's GL methods (cm-1): where water and CO2 absorb.
REGIONS = [(408.0, 587.0), (587.0, 760.0), (1184.0, 2098.0), (2230.0, 2400.0), (2933.0, 3410.0), (3410.0, 4310.0),
           (4555.0, 5018.0), (5018.0, 5602.0)]
LINE_RANGE = (380.0, 5720.0)
S_MIN = 1e-25          # cm/molecule: weaker lines stay below 1e-5 absorbance for the columns used
WING = 20.0            # cm-1 each side of a line
FINE = 0.008           # cm-1: the simulation grid is at most this fine
C2 = 1.4387769         # cm K
T_REF = 296.0
_ISOTOPOLOGUES = (("H2O", (1, 2, 3, 4)), ("CO2", (7, 8, 9, 10)))   # HITRAN global ids

# build_method's standards.  OMNIC's own standards are changes on a partly
# saturated background (CO2 mostly 3e17, some 1e18-3e18; water about 3e18),
# hence the wide background levels.
H2O_BASES = (0.0, 1e18, 3e18, 1e19, 1.5e19)
CO2_BASES = (0.0, 1e17, 3e17, 1e18, 3e18)
TEMPERATURES = (288.0, 296.0, 306.0)
PRESSURES = (0.85, 1.0)                      # atm: the line widths vary
SCALES = (-1.5e-4, -7.5e-5, 0.0, 7.5e-5)     # instrument against HITRAN: a line at nu0 appears at nu0 / (1 + e)

# physical_correction: the fitted regions, and the wider span a fit corrects.
# 2933-3410 holds weak water and often the sample's C-H bands, so it takes the
# parameters fitted on the water band next to it.
FIT_REGIONS = [(587.0, 760.0), (1184.0, 2098.0), (2230.0, 2400.0), (3410.0, 4310.0)]
APPLY = {(3410.0, 4310.0): (2933.0, 4310.0)}
SHARP = 25             # points of the moving average the fit removes


def _hapi():
    try:
        import hapi
    except ImportError as error:
        raise ImportError('the HITRAN atmospheric model needs the optional extra: pip install "spa-parse[hitran]"') \
            from error
    return hapi


def _key(*parts):
    return hashlib.sha1(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:12]


def _plain(settings):
    s = dict(points=int(settings["points"]), zpd=int(settings["zpd"]), ssp=float(settings["ssp"]),
             spacing=float(settings["spacing"]), apod=int(settings["apod"]), phase=int(settings["phase"]),
             zero_fill=int(settings["zero_fill"]))
    return s


def settings_from(spa):
    """
    The settings both functions simulate, from an open SPAFile with its
    sample interferogram: points, zpd, ssp (sample spacing), apod, phase,
    zero_fill and spacing (float32 step of the recomputed spectrum, cm-1).
    """
    from ..enums import SECTION_TYPES
    from .transform import fft_size, recompute_spectrum

    meta = spa.payloads_of(SECTION_TYPES.METADATA_SPECTRUM)[0]
    info = spa.payloads_of(SECTION_TYPES.METADATA_SAMPLE_INTERFEROGRAM)[0]
    points = len(spa.payloads_of(SECTION_TYPES.SAMPLE_INTERFEROGRAM)[0].values)
    zpd = int(info.points_ZPD_int)
    zero_fill = next((k for k in range(3) if fft_size(points, zpd, k) == meta.FFT_points), None)
    if zero_fill is None:
        raise ValueError(f"no zero fill gives {meta.FFT_points} FFT points for {points} points, ZPD {zpd}")
    x, _ = recompute_spectrum(spa)
    x = np.sort(np.asarray(x, float))
    return dict(points=points, zpd=zpd, ssp=float(meta.sample_spacing), apod=int(meta.apodization),
                phase=int(meta.phase), zero_fill=zero_fill,
                spacing=float(np.float32((x[-1] - x[0]) / (len(x) - 1))))


# ---------------------------------------------------------------------------
# HITRAN lines and cross-sections
# ---------------------------------------------------------------------------

def lines(cache_dir):
    """
    {"H2O": ..., "CO2": ...}: arrays of the lines with S > S_MIN.  The first
    call downloads them anonymously with HAPI into cache_dir/hitran (about
    75 MB); later calls read that.
    """
    hapi = _hapi()
    directory = os.path.join(cache_dir, "hitran")
    os.makedirs(directory, exist_ok=True)
    hapi.db_begin(directory)
    out = {}
    for name, ids in _ISOTOPOLOGUES:
        if name not in hapi.LOCAL_TABLE_CACHE:
            hapi.fetch_by_ids(name, list(ids), *LINE_RANGE)
        d = hapi.LOCAL_TABLE_CACHE[name]["data"]
        keep = np.asarray(d["sw"], float) > S_MIN
        out[name] = {key: np.asarray(d[key])[keep] for key in
                     ("molec_id", "local_iso_id", "nu", "sw", "gamma_air", "elower", "n_air", "delta_air")}
    return out


def cross_section(table, nu, temperature, pressure=1.0):
    """
    sigma(nu) in cm2/molecule on the uniform grid nu: Voigt lines,
    air-broadened at the temperature (K) and pressure (atm), intensities
    scaled with HAPI's TIPS partition sums.
    """
    hapi = _hapi()
    from scipy.special import wofz

    step = nu[1] - nu[0]
    sigma = np.zeros(len(nu))
    strength = table["sw"].astype(float).copy()
    mass = np.zeros(len(strength))
    for molecule, isotope in set(zip(table["molec_id"].tolist(), table["local_iso_id"].tolist())):
        k = (table["molec_id"] == molecule) & (table["local_iso_id"] == isotope)
        q = hapi.partitionSum(int(molecule), int(isotope), [T_REF, temperature])
        strength[k] *= q[0] / q[1]
        mass[k] = hapi.molecularMass(int(molecule), int(isotope)) * 1.66053907e-27
    centre = table["nu"] + table["delta_air"] * pressure
    strength *= (np.exp(-C2 * table["elower"] / temperature) / np.exp(-C2 * table["elower"] / T_REF)
                 * (1 - np.exp(-C2 * table["nu"] / temperature)) / (1 - np.exp(-C2 * table["nu"] / T_REF)))
    lorentz = table["gamma_air"] * pressure * (T_REF / temperature) ** table["n_air"]
    doppler = centre * np.sqrt(1.380649e-23 * temperature / mass) / 2.99792458e8
    j = np.arange(-int(WING / step), int(WING / step) + 1)
    for c in range(0, len(centre), 256):
        part = slice(c, c + 256)
        idx = np.round((centre[part] - nu[0]) / step).astype(int)[:, None] + j[None, :]
        ok = (idx >= 0) & (idx < len(nu))
        offset = nu[np.clip(idx, 0, len(nu) - 1)] - centre[part, None]
        z = (offset + 1j * lorentz[part, None]) / (doppler[part, None] * np.sqrt(2))
        profile = wofz(z).real / (doppler[part, None] * np.sqrt(2 * np.pi))
        np.add.at(sigma, idx[ok], (strength[part, None] * profile)[ok])
    return sigma


def _source(nu):
    """A smooth globar-like source: a 1300 K Planck shape with KBr-like edges."""
    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
        b = np.where(nu > 0, nu ** 3 / np.expm1(C2 * np.maximum(nu, 1e-9) / 1300.0), 0.0)
    return b / b.max() / (1 + np.exp((350.0 - nu) / 8.0)) / (1 + np.exp((nu - 7000.0) / 50.0))


class Simulator:
    """
    Single beams and ratio absorbances of gas columns, through the target's
    interferogram record (points, ZPD) and OMNIC's transform with its
    apodization, phase correction and zero fill.

    The laser is set to spacing * ssp * size / 2, so the transform's bins
    fall on the target's grid; the fine grid holds M = 2^k points at most
    `fine` cm-1 apart.  Cross-sections go in `cross_sections`, keyed
    (gas, T, p), on the grid `nu`.
    """

    def __init__(self, settings, fine=FINE):
        from .transform import fft_size

        self.settings = s = _plain(settings)
        self.size = fft_size(s["points"], s["zpd"], s["zero_fill"])
        self.laser = s["spacing"] * s["ssp"] * self.size / 2
        self.M = 1 << int(np.ceil(np.log2(2 * self.laser / (s["ssp"] * fine))))
        self.delta = 2 * self.laser / (s["ssp"] * self.M)
        self.nu = np.arange(self.M // 2 + 1) * self.delta
        self.band = (self.nu > LINE_RANGE[0]) & (self.nu < LINE_RANGE[1])
        self.source = _source(self.nu)
        self.cross_sections = {}

    def add_cross_sections(self, table, temperatures, pressures):
        for temperature in temperatures:
            for pressure in pressures:
                for gas in ("H2O", "CO2"):
                    if (gas, temperature, pressure) not in self.cross_sections:
                        sigma = np.zeros(len(self.nu))
                        sigma[self.band] = cross_section(table[gas], self.nu[self.band], temperature, pressure)
                        self.cross_sections[(gas, temperature, pressure)] = sigma

    def _transform(self, record):
        from .transform import dc_correct, transform_interferogram

        s = self.settings
        nu, beam = transform_interferogram(dc_correct(record, s["zpd"]), s["zpd"], self.laser, s["ssp"], s["apod"],
                                           zero_fill=s["zero_fill"], phase_correction=s["phase"])
        return np.asarray(nu, float), np.asarray(beam, float)

    def _record(self, interferogram):
        s = self.settings
        return interferogram[..., (np.arange(s["points"]) - s["zpd"]) % self.M]

    def single_beam(self, tau):
        """The single beam through a gas of optical depth tau(nu)."""
        interferogram = np.fft.irfft(self.source * np.exp(-tau), n=self.M) * self.M
        return self._transform(self._record(interferogram))

    def tau(self, temperature, h2o=0.0, co2=0.0, pressure=1.0):
        return (self.cross_sections[("H2O", temperature, pressure)] * h2o
                + self.cross_sections[("CO2", temperature, pressure)] * co2)

    def absorbance(self, temperature, background, sample, pressure=1.0):
        """-log10(sample / background); each a (H2O, CO2) column in molecules/cm2."""
        nu, b = self.single_beam(self.tau(temperature, *background, pressure=pressure))
        _, a = self.single_beam(self.tau(temperature, *sample, pressure=pressure))
        with np.errstate(all="ignore"):
            return nu, -np.log10(a / b)


_LOADED = {}


def simulator(settings, cache_dir, temperatures=TEMPERATURES, pressures=(1.0,), fine=FINE):
    """
    A Simulator for these settings with the cross-sections it needs, kept
    in cache_dir as sigma_<hash>.npz (about 100 MB per settings and 25 s to
    compute) and in memory for the last settings used.
    """
    s = _plain(settings)
    key = _key(s, fine, S_MIN, LINE_RANGE)
    sim = _LOADED.get(key)
    if sim is None:
        sim = Simulator(s, fine)
        _LOADED.clear()
        _LOADED[key] = sim
    path = os.path.join(cache_dir, f"sigma_{key}.npz")
    wanted = [(g, float(t), float(p)) for t in temperatures for p in pressures for g in ("H2O", "CO2")]
    if any(w not in sim.cross_sections for w in wanted) and os.path.exists(path):
        with np.load(path) as stored:
            for g, t, p in wanted:
                name = f"{g}_{t:g}_{p:g}"
                if name in stored.files:
                    sim.cross_sections[(g, t, p)] = stored[name]
    if any(w not in sim.cross_sections for w in wanted):
        sim.add_cross_sections(lines(cache_dir), [float(t) for t in temperatures], [float(p) for p in pressures])
        os.makedirs(cache_dir, exist_ok=True)
        np.savez(path, **{f"{g}_{t:g}_{p:g}": v for (g, t, p), v in sim.cross_sections.items()})
    return sim


# ---------------------------------------------------------------------------
# build_method: a PCR method for atmospheric_suppression()
# ---------------------------------------------------------------------------

def standards_plan(h2o_bases=H2O_BASES, co2_bases=CO2_BASES, temperatures=TEMPERATURES, seed=0):
    """
    (T, background columns, sample columns) of the calibration pairs: water
    and CO2 changes of both signs on purged and unpurged backgrounds, plus
    random mixed pairs.
    """
    rng = np.random.default_rng(seed)
    plan = []
    for t in temperatures:
        for base in h2o_bases:
            for change in (1e17, 3e17, 1e18, 3e18, 1e19):
                for sign in (1, -1):
                    if base + sign * change >= 0:
                        plan.append((t, (base, 0.0), (base + sign * change, 0.0)))
        for base in co2_bases:
            for change in (1e16, 3e16, 1e17, 3e17, 1e18):
                for sign in (1, -1):
                    if base + sign * change >= 0:
                        plan.append((t, (0.0, base), (0.0, base + sign * change)))
        for _ in range(12):
            bh, bc = rng.uniform(0, 1.5e19), rng.uniform(0, 5e17)
            plan.append((t, (bh, bc), (max(0, bh + rng.normal(0, 3e18)), max(0, bc + rng.normal(0, 2e17)))))
        if max(co2_bases) > 3e17:
            for _ in range(6):
                bh, bc = rng.uniform(0, 1e19), rng.uniform(5e17, max(co2_bases))
                plan.append((t, (bh, bc), (max(0, bh + rng.normal(0, 3e18)), max(0, bc + rng.normal(0, 5e17)))))
    return plan


def region_vector(nu, absorbance, spacing, regions=REGIONS):
    """OMNIC's layout: the first difference over the regions' span, each region from high to low k = round(nu / h)."""
    k = np.round(nu / spacing).astype(int)
    position = {kk: i for i, kk in enumerate(k)}
    ks = [(int(round(a / spacing)), int(round(b / spacing))) for a, b in regions]
    lo, hi = min(a for a, _ in ks), max(b for _, b in ks)
    d = np.zeros(len(absorbance))
    inside = np.flatnonzero((k >= lo) & (k <= hi))
    d[inside[1:]] = absorbance[inside[1:]] - absorbance[inside[:-1]]
    vector = []
    for k0, k1 in ks:
        vector.extend(d[position[kk]] if kk in position else 0.0 for kk in range(k1, k0 - 1, -1))
    return np.nan_to_num(np.asarray(vector, float))


def _method_dict(spacing, loadings, cumulative):
    return dict(regions=[dict(start=np.float32(a), end=np.float32(b)) for a, b in REGIONS],
                spacing=np.float32(spacing), loadings=loadings, cumulative_variance=cumulative,
                region_check=True, weighted=True, source=SOURCE)


def build_method(settings, cache_dir, factors=48, scales=SCALES, pressures=PRESSURES, h2o_bases=H2O_BASES,
                 co2_bases=CO2_BASES, normalize=False, log=None):
    """
    A PCR method for atmospheric_suppression(), simulated for these
    settings (settings_from()).  The standards are the region vectors of
    standards_plan()'s pairs at each pressure and instrument scale; the
    loadings are their uncentred SVD's first `factors` right singular
    vectors.  normalize scales each standard to unit length first.

    Kept in cache_dir as method_<hash>.npz; the first build takes 1-3 min.
    """
    import time

    s = _plain(settings)
    options = dict(factors=int(factors), scales=[float(e) for e in scales], pressures=[float(p) for p in pressures],
                   h2o_bases=[float(v) for v in h2o_bases], co2_bases=[float(v) for v in co2_bases],
                   normalize=bool(normalize))
    path = os.path.join(cache_dir, f"method_{_key(s, options, S_MIN, LINE_RANGE, FINE)}.npz")
    if os.path.exists(path):
        with np.load(path) as stored:
            return _method_dict(s["spacing"], stored["loadings"], stored["cumulative_variance"])

    start = time.time()
    plan = standards_plan(h2o_bases, co2_bases)
    sim = simulator(s, cache_dir, temperatures=sorted({p[0] for p in plan}), pressures=pressures)
    if log:
        log(f"cross-sections: {time.time() - start:.0f} s")
    standards = []
    for temperature, background, sample in plan:
        for pressure in pressures:
            nu, a = sim.absorbance(temperature, background, sample, pressure)
            ok = np.isfinite(a)
            for e in scales:
                scaled = np.interp(nu * (1 + e), nu[ok], a[ok]) if e else a
                standards.append(region_vector(nu, scaled, s["spacing"]))
    standards = np.array(standards)
    if log:
        log(f"{len(standards)} standards: {time.time() - start:.0f} s")
    if normalize:
        standards = standards / np.maximum(np.linalg.norm(standards, axis=1, keepdims=True), 1e-30)
    _, singular, vt = np.linalg.svd(standards, full_matrices=False)
    cumulative = 100 * np.cumsum(singular ** 2) / np.sum(singular ** 2)
    f = min(int(factors), len(singular))
    loadings, cumulative = vt[:f].T.astype(np.float32), cumulative[:f].astype(np.float32)
    os.makedirs(cache_dir, exist_ok=True)
    np.savez(path, loadings=loadings, cumulative_variance=cumulative)
    return _method_dict(s["spacing"], loadings, cumulative)


# ---------------------------------------------------------------------------
# physical_correction: a per-spectrum fit of HITRAN water and CO2
# ---------------------------------------------------------------------------

def _sharp(v, w=SHARP):
    return v - np.convolve(v, np.ones(w) / w, "same")


class _Fitter:
    """
    A_gas(nu) = -log10(SB(sample columns) / SB(background columns)) and its
    Jacobian in the parameters q = (background H2O, background CO2, H2O
    change, CO2 change, T, e): columns in 1e18 (H2O) and 1e17 (CO2)
    molecules/cm2, T in K (cross-sections linear between the stored
    temperatures), e the instrument scale in 1e-4.
    """

    def __init__(self, sim, temperatures=TEMPERATURES):
        self.sim = sim
        self.temperatures = tuple(float(t) for t in temperatures)
        self.calls = 0

    def sigma(self, gas, temperature):
        ts = self.temperatures
        temperature = float(np.clip(temperature, ts[0], ts[-1]))
        i = max(min(int(np.searchsorted(ts, temperature)), len(ts) - 1), 1)
        t0, t1 = ts[i - 1], ts[i]
        s0, s1 = self.sim.cross_sections[(gas, t0, 1.0)], self.sim.cross_sections[(gas, t1, 1.0)]
        f = (temperature - t0) / (t1 - t0)
        return (1 - f) * s0 + f * s1, (s1 - s0) / (t1 - t0)

    def _beams(self, tau, dtaus):
        """
        The single beam of exp(-tau) and its derivatives along each dtau, all
        interferograms in one batched FFT.  The transform after it is linear
        for the symmetric interferograms simulated here, so each derivative
        is a forward difference of the transform with a step of 1e-4 of the
        record's norm: exact to rounding.
        """
        import scipy.fft

        sim = self.sim
        e = sim.source * np.exp(-tau)
        z = np.stack([e] + [-d * e for d in dtaus])
        y = sim._record(scipy.fft.irfft(z, n=sim.M, axis=-1, workers=-1)) * sim.M
        del z
        nu, s0 = sim._transform(y[0])
        n0 = np.linalg.norm(y[0])
        out = []
        for dy in y[1:]:
            eps = 1e-4 * n0 / max(np.linalg.norm(dy), 1e-300)
            out.append((sim._transform(y[0] + eps * dy)[1] - s0) / eps)
        self.calls += 1
        return nu, s0, out

    def gas_jac(self, q, x, jac=True):
        hb, cb, dh, dc, temperature, e = q
        (sh, dsh), (sc, dsc) = self.sigma("H2O", temperature), self.sigma("CO2", temperature)
        HB, CB = max(hb, 0.0) * 1e18, max(cb, 0.0) * 1e17
        HS, CS = HB + dh * 1e18, CB + dc * 1e17
        mh, mc = float(HS > 0), float(CS > 0)
        HS, CS = max(HS, 0.0), max(CS, 0.0)
        db = [sh * 1e18, sc * 1e17, dsh * HB + dsc * CB] if jac else []
        da = [sh * 1e18 * mh, sc * 1e17 * mc, dsh * HS + dsc * CS] if jac else []
        nu, b, Db = self._beams(sh * HB + sc * CB, db)
        _, a, Da = self._beams(sh * HS + sc * CS, da)
        ln10 = np.log(10.0)
        with np.errstate(all="ignore"):
            A = -np.log10(a / b)
            columns = [] if not jac else [(Db[0] / b - Da[0] / a) / ln10, (Db[1] / b - Da[1] / a) / ln10,
                                          -Da[0] / a / ln10, -Da[1] / a / ln10, (Db[2] / b - Da[2] / a) / ln10]
        ok = np.isfinite(A)
        for c in columns:
            ok &= np.isfinite(c)
        xs = x * (1 + e * 1e-4)

        def on(v):
            return np.interp(xs, nu[ok], v[ok], left=0.0, right=0.0)

        Ax = on(A)
        if not jac:
            return Ax
        # d/de of the interpolation: the slope of the segment xs falls in.
        nv, av = nu[ok], A[ok]
        i = np.clip(np.searchsorted(nv, xs), 1, len(nv) - 1)
        slope = np.where((xs >= nv[0]) & (xs <= nv[-1]), (av[i] - av[i - 1]) / (nv[i] - nv[i - 1]), 0.0)
        return Ax, np.column_stack([on(c) for c in columns] + [slope * x * 1e-4])

    def gas(self, q, x):
        return self.gas_jac(q, x, jac=False)

    def fit(self, x, A, regions, q0=None, max_nfev=40):
        """Soft-L1 least squares of sharp(A_gas) on sharp(A) inside the regions, 15 cm-1 from the spectrum's ends."""
        from scipy.optimize import least_squares

        k = np.zeros(len(x), bool)
        for a, b in regions:
            k |= (x > a) & (x < b)
        k &= (x > x.min() + 15) & (x < x.max() - 15)
        y = _sharp(A)[k]
        noise = 1.4826 * np.median(np.abs(np.diff(y))) / np.sqrt(2) or 1e-4
        ts = self.temperatures
        q0 = np.array(q0 if q0 is not None else (3.0, 3.0, 0.0, 0.0, 296.0, 0.0), float)
        memo = {}

        def both(q):
            key = tuple(np.round(q, 12))
            if key not in memo:
                memo.clear()
                g, J = self.gas_jac(q, x)
                memo[key] = ((_sharp(g)[k] - y) / noise,
                             np.column_stack([_sharp(J[:, j])[k] for j in range(J.shape[1])]) / noise)
            return memo[key]

        # Start the changes from a linear solve at the start background.
        r0, J0 = both(q0)
        c, *_ = np.linalg.lstsq(J0[:, 2:4], -r0, rcond=None)
        q0[2:4] += c
        lo, hi = np.array([0, 0, -50, -50, ts[0], -5.0]), np.array([100, 100, 50, 100, ts[-1], 5.0])
        q0 = np.clip(q0, lo + 1e-9, hi - 1e-9)
        result = least_squares(lambda q: both(q)[0], q0, jac=lambda q: both(q)[1], loss="soft_l1", f_scale=3.0,
                               x_scale=(1.0, 1.0, 0.3, 0.3, 5.0, 0.5), bounds=(lo, hi), max_nfev=max_nfev)
        return result.x, result


def _to_absorbance(y, unit):
    if unit == UNIT_TYPES.TRANSMITTANCE_PERCENT:
        return -np.log10(np.clip(y / 100.0, 1e-12, None))
    if unit == UNIT_TYPES.TRANSMITTANCE:
        return -np.log10(np.clip(y, 1e-12, None))
    if unit == UNIT_TYPES.ABSORBANCE:
        return y.copy()
    raise ValueError(f"atmospheric correction of {unit!r} is not supported")


def _from_absorbance(a, unit):
    if unit == UNIT_TYPES.TRANSMITTANCE_PERCENT:
        return 100.0 * 10 ** -a
    if unit == UNIT_TYPES.TRANSMITTANCE:
        return 10 ** -a
    return a


def _info(q, result, region, applied):
    return dict(region=region, applied=applied, background_h2o=q[0] * 1e18, background_co2=q[1] * 1e17,
                change_h2o=q[2] * 1e18, change_co2=q[3] * 1e17, temperature=q[4], scale=q[5] * 1e-4,
                loss=float(result.cost), iterations=int(result.nfev), status=int(result.status))


def physical_correction(values, wavenumbers, unit, settings, cache_dir, per_region=True, return_info=False,
                        sim=None):
    """
    Fits HITRAN water and CO2 to a spectrum and subtracts them.  Not OMNIC.

    values, wavenumbers
                 the spectrum, either axis order, transformed with
                 `settings` (settings_from())
    unit         UNIT_TYPES.TRANSMITTANCE_PERCENT, TRANSMITTANCE or
                 ABSORBANCE
    cache_dir    HITRAN lines and cross-sections (see simulator())
    per_region   fit each of FIT_REGIONS alone (its own columns, T and
                 scale) and subtract A_gas there, tilted to 0 at the
                 region's ends; 3410-4310 also corrects 2933-3410.
                 False: one fit over all of them, A_gas subtracted
                 everywhere.
    sim          a simulator() result to reuse

    The fit is a soft-L1 least squares on the sharp part of the absorbance
    (A minus its 25-point moving average), so broad sample bands hardly
    pull it.  Its parameters are shape parameters, not measured columns.
    11-27 s per spectrum at 4 cm-1.

    Returns the corrected values in the input's unit and order; with
    return_info also a list with one dict per fit: region, applied span,
    background and change columns (molecules/cm2), temperature, scale,
    loss, iterations, status.
    """
    x = np.asarray(wavenumbers, float)
    y = np.asarray(values, float)
    order = np.argsort(x)
    x, a = x[order], _to_absorbance(y[order], unit)
    fitter = _Fitter(sim if sim is not None else simulator(settings, cache_dir))

    info = []
    if per_region:
        out = a.copy()
        for region in FIT_REGIONS:
            if np.count_nonzero((x >= region[0]) & (x <= region[1])) < 3 * SHARP:
                continue
            q, result = fitter.fit(x, a, [region])
            span = APPLY.get(region, region)
            k = np.flatnonzero((x >= span[0]) & (x <= span[1]))
            g = fitter.gas(q, x)[k]
            g -= np.interp(x[k], [x[k[0]], x[k[-1]]], [g[0], g[-1]])
            out[k] -= g
            info.append(_info(q, result, region, span))
    else:
        q, result = fitter.fit(x, a, FIT_REGIONS)
        out = a - fitter.gas(q, x)
        info.append(_info(q, result, None, (float(x[0]), float(x[-1]))))

    corrected = np.empty_like(out)
    corrected[order] = _from_absorbance(out, unit)
    return (corrected, info) if return_info else corrected
