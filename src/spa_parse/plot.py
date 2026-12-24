"""
Overview plot of an SPA file (needs matplotlib: pip install spa-parse[plot]).

    from spa_parse.plot import plot_spa

    plot_spa("sample.SPA", show=True)          # overview + details figures
    plot_spa("sample.SPA", save="sample.pdf")  # multi-page PDF

Page 1 (overview_figure): the spectrum with its annotations and peak-table
peaks, the sample and/or background interferogram on a retardation axis
(with the centreburst enlarged), and the main metadata.  Following pages
(details_figures): every field of the typed structs and all text (comment,
history, custom info, system status, peak table, annotation texts).

The figures are built without pyplot, so saving works without a display;
only show=True uses pyplot.  A panel whose data cannot be read (e.g. a
SizeMismatchError in a damaged file) shows the error instead.
"""

import enum
import os
import textwrap
from pathlib import Path

from ._optional import import_optional_dependency
from .enums import INFO_TYPES, SECTION_TYPES, UNIT_TYPES
from .spa_file import SPAFile
from .srs_file import SRSFile, is_srs
from .structs import ExperimentInfo


PAGE_SIZE = (16.5, 11.7)  # A3 landscape, inches

_UNIT_LABELS = {
    UNIT_TYPES.WAVENUMBERS_CM1: "Wavenumbers (cm$^{-1}$)",
    UNIT_TYPES.RAMAN_SHIFT_CM1: "Raman shift (cm$^{-1}$)",
    UNIT_TYPES.DATAPOINTS_INTERFEROGRAM: "Data points",
    UNIT_TYPES.WAVELENGTH_NM: "Wavelength (nm)",
    UNIT_TYPES.WAVELENGTH_UM: "Wavelength ($\\mu$m)",
    UNIT_TYPES.TRANSMITTANCE_PERCENT: "%Transmittance",
    UNIT_TYPES.REFLECTANCE_PERCENT: "%Reflectance",
    UNIT_TYPES.ABSORBANCE: "Absorbance",
    UNIT_TYPES.LOG_1_R: "log(1/R)",
    UNIT_TYPES.KUBELKA_MUNK: "Kubelka-Munk",
    UNIT_TYPES.SINGLE_BEAM_VOLTS: "Single beam",
    UNIT_TYPES.RAMAN_INTENSITY: "Raman intensity",
}

_TEXT = dict(family="monospace", fontsize=7.5, va="top", ha="left")


def _matplotlib():
    return import_optional_dependency("matplotlib", "Required for spa_parse.plot.")


def _new_figure(pyplot=False, layout="constrained"):
    """A Figure without pyplot (headless), or a pyplot-managed one to show."""
    _matplotlib()

    if pyplot:
        import matplotlib.pyplot as plt

        return plt.figure(figsize=PAGE_SIZE, layout=layout)

    from matplotlib.figure import Figure

    return Figure(figsize=PAGE_SIZE, layout=layout)


def _unit_label(unit):
    if unit in _UNIT_LABELS:
        return _UNIT_LABELS[unit]

    return getattr(unit, "name", str(unit)).replace("_", " ").capitalize()


def _format(value):
    if isinstance(value, enum.Enum):
        return value.name
    if isinstance(value, float):
        return f"{value:.6g}"
    if isinstance(value, bytes):
        return value.hex(" ") if len(value) <= 24 else value[:24].hex(" ") + " ..."
    if isinstance(value, str):
        return repr(value) if len(value) <= 45 else repr(value[:42] + "...")
    return str(value)


def _error_panel(ax, title, exc):
    ax.clear()
    ax.set_axis_off()
    ax.set_title(title, loc="left", fontsize=9)
    ax.text(0, 1, textwrap.fill(f"{type(exc).__name__}: {exc}", 60), transform=ax.transAxes,
            color="tab:red", **_TEXT)


def _text_panel(ax, title, lines):
    ax.set_axis_off()
    ax.set_title(title, loc="left", fontsize=9)
    ax.text(0, 1, "\n".join(lines).expandtabs(8), transform=ax.transAxes, **_TEXT)


def _wrap(text, width):
    lines = []

    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        lines.extend(textwrap.wrap(line.expandtabs(8), width, drop_whitespace=False) or [""])

    return lines


# ============================================================================
# Page 1: overview
# ============================================================================

def _draw_spectrum(ax, spa, annotations):
    spectrum = spa.spectrum

    if spectrum is None:
        ax.set_axis_off()
        ax.text(0.5, 0.5, "no spectrum", ha="center", transform=ax.transAxes)
        return

    x, y = list(spectrum.x), list(spectrum.values)
    ax.plot(x, y, lw=0.8, color="black")

    if len(x) > 1 and x[0] > x[-1]:
        ax.invert_xaxis()   # OMNIC draws wavenumbers high to low

    custom = spa.custom_info
    meta = spa.spectrum_meta
    ax.set_xlabel((custom and custom.custom_x_axis) or _unit_label(meta.xunit) if meta else "")
    ax.set_ylabel((custom and custom.custom_y_axis) or _unit_label(meta.dataunit) if meta else "")
    title = spa.title
    comment = spa.comment
    if comment is not None and comment.lines and comment.lines[0]:
        title += f"\n{comment.lines[0]}"
    ax.set_title(title, loc="left", fontsize=10)

    if not annotations:
        return

    def y_at(position):
        # The stored axis is linear; nearest sample is enough for markers.
        step = (x[-1] - x[0]) / (len(x) - 1) if len(x) > 1 else 1
        i = min(max(round((position - x[0]) / step), 0), len(y) - 1)
        return y[i]

    # The label is drawn above the annotated point: y_label is not in data
    # units in every file (e.g. about 24 for absorbances below 1).
    def draw_annotations():
        records = spa.annotations

        if records is None or not len(records):
            return

        bottom, top = ax.get_ylim()
        ax.set_ylim(bottom, top + 0.15 * (top - bottom))   # room for the labels

        for record in records:
            ax.annotate(
                record.text, (record.x, y_at(record.x)), xytext=(0, 14), textcoords="offset points",
                fontsize=7, color="tab:blue", ha="center", rotation=90, va="bottom",
                arrowprops=dict(arrowstyle="-", color="tab:blue", lw=0.5),
            )

            if record.area_start is not None and record.area_start != record.area_end:
                ax.axvspan(record.area_start, record.area_end, color="tab:blue", alpha=0.12, lw=0)

            if record.baseline_start is not None:
                b0, b1 = record.baseline_start, record.baseline_end
                ax.plot([b0, b1], [y_at(b0), y_at(b1)], ls="--", lw=0.8, color="tab:orange")

    def draw_peak_tables():
        for section in spa.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION, INFO_TYPES.PEAK_TABLE):
            table = section.payload.peak_table

            if table is not None and table.peaks:
                px, py = zip(*table.peaks)
                ax.plot(px, py, "v", ms=4, color="tab:red", label="peak table")

    # Overlays fail on their own: the spectrum stays visible.
    notes = []
    for label, draw in (("annotations", draw_annotations), ("peak table", draw_peak_tables)):
        try:
            draw()
        except Exception as exc:
            notes.append(f"{label}: {type(exc).__name__}: {exc}")

    if notes:
        ax.text(0.01, 0.01, "\n".join(notes), transform=ax.transAxes, color="tab:red", fontsize=7,
                va="bottom", ha="left")


def _draw_interferogram(ax, spa, section_type, title):
    data = spa.payloads_of(section_type)

    if not data:
        return False

    ifg = data[0]
    retardation = list(ifg.retardation)
    values = list(ifg.values)
    color = "tab:green" if section_type == SECTION_TYPES.BACKGROUND_INTERFEROGRAM else "tab:purple"

    ax.plot(retardation, values, lw=0.5, color=color)
    ax.set_xlabel("Retardation (cm)")
    ax.set_title(f"{title} ({ifg.count} points, peak at {ifg.peak_index})", loc="left", fontsize=9)

    # Inset: the centreburst, +-64 points around the peak.
    peak, half = ifg.peak_index, 64
    lo, hi = max(peak - half, 0), min(peak + half + 1, len(values))
    inset = ax.inset_axes([0.62, 0.55, 0.36, 0.42])
    inset.plot(retardation[lo:hi], values[lo:hi], lw=0.6, color=color)
    inset.axvline(0, color="gray", lw=0.5, ls=":")
    inset.tick_params(labelsize=6)
    return True


def _overview_lines(spa):
    lines = [f"{'title':18s} {spa.title}", f"{'datetime':18s} {spa.datetime}"]

    def add(label, getter):
        try:
            value = getter()
        except Exception as exc:
            value = f"<{type(exc).__name__}>"

        if value is not None:
            lines.append(f"{label:18s} {_format(value)}")

    bench = spa.bench_optics
    if bench is not None:
        lines.append("")
        for name in ("bench", "detector", "beamsplitter", "source", "gain", "optical_velocity"):
            add(name, lambda name=name: getattr(bench, name))

    meta = spa.spectrum_meta
    if meta is not None:
        lines.append("")
        add("data type", lambda: meta.data_type)
        add("y unit", lambda: meta.dataunit)
        add("x range", lambda: f"{meta.wavenumber_max:.4f} .. {meta.wavenumber_min:.4f}")
        add("points", lambda: meta.spectrum_points)
        add("resolution", lambda: meta.resolution)
        add("scans / bkg", lambda: f"{meta.number_of_scans} / {meta.number_of_background_scans}")
        add("measurement time", lambda: f"{meta.measurement_time:.2f} s")
        add("apodization", lambda: meta.apodization)
        add("phase", lambda: meta.phase)
        add("laser", lambda: meta.laser_frequency)
        add("sample spacing", lambda: meta.sample_spacing)
        add("aperture", lambda: meta.aperture)

    accessory = spa.experiment_accessory
    if accessory is not None:
        lines.append("")
        add("experiment", lambda: accessory.ExperimentTitle)
        add("accessory", lambda: accessory.SmartAccessoryID)
        add("window", lambda: accessory.Window)

    flags = spa.processing_flags
    if flags is not None:
        lines.append("")
        named = [name for name in flags.NAMED if getattr(flags, name)]
        add("flags", lambda: ", ".join(named) or "-")

    lines.append("")
    lines.append(f"{'sections':18s} {len(spa.active_sections)}")
    return lines


def overview_figure(spa, *, interferograms="both", annotations=True, pyplot=False):
    """
    Page 1: spectrum, interferogram(s) and the main metadata.

    interferograms: "both", "sample", "background" or None.  pyplot=True
    creates a pyplot-managed figure (for plt.show()).
    """
    wanted = {
        "both": (SECTION_TYPES.SAMPLE_INTERFEROGRAM, SECTION_TYPES.BACKGROUND_INTERFEROGRAM),
        "sample": (SECTION_TYPES.SAMPLE_INTERFEROGRAM,),
        "background": (SECTION_TYPES.BACKGROUND_INTERFEROGRAM,),
        None: (),
    }[interferograms]
    present = [t for t in wanted if spa.sections_of(t)]

    if present:
        bottom = [t.name for t in present] if len(present) == 2 else [present[0].name] * 2
        mosaic = [["spectrum", "spectrum", "meta"], ["spectrum", "spectrum", "meta"], bottom + ["meta"]]
    else:
        mosaic = [["spectrum", "spectrum", "meta"]]

    fig = _new_figure(pyplot)
    axes = fig.subplot_mosaic(mosaic)

    try:
        _draw_spectrum(axes["spectrum"], spa, annotations)
    except Exception as exc:
        _error_panel(axes["spectrum"], "spectrum", exc)

    titles = {SECTION_TYPES.SAMPLE_INTERFEROGRAM: "Sample interferogram",
              SECTION_TYPES.BACKGROUND_INTERFEROGRAM: "Background interferogram"}
    for section_type in present:
        try:
            _draw_interferogram(axes[section_type.name], spa, section_type, titles[section_type])
        except Exception as exc:
            _error_panel(axes[section_type.name], titles[section_type], exc)

    try:
        _text_panel(axes["meta"], Path(spa.filepath).name, _overview_lines(spa))
    except Exception as exc:
        _error_panel(axes["meta"], "metadata", exc)

    return fig


def group_figure(spa, *, pyplot=False):
    """
    The spectra of a group file in one figure, coloured in file order: one
    panel for each combination of x and y units.
    """
    from matplotlib import colormaps

    members = spa.spectra
    panels = {}

    for member in members:
        meta = member.spectrum_meta
        panels.setdefault((meta.xunit, meta.dataunit), []).append(member)

    fig = _new_figure(pyplot)
    axes = fig.subplots(len(panels) or 1, 1, squeeze=False)[:, 0]
    colors = colormaps["viridis"]

    for ax, ((x_unit, y_unit), group) in zip(axes, panels.items()):
        notes = []

        for member in group:
            try:
                x, y = member.spectrum.x, member.spectrum.values
                ax.plot(x, y, lw=0.7, color=colors(0.9 * member.index / max(len(members) - 1, 1)),
                        label=f"{member.index}: {member.title[:60]}")
            except Exception as exc:
                notes.append(f"{member.index}: {type(exc).__name__}: {exc}")

        if x_unit != UNIT_TYPES.DATAPOINTS_INTERFEROGRAM:
            ax.invert_xaxis()

        ax.set_xlabel(_unit_label(x_unit))
        ax.set_ylabel(_unit_label(y_unit))

        if len(group) <= 20:
            ax.legend(fontsize=6)
        if notes:
            ax.text(0.01, 0.01, "\n".join(notes), transform=ax.transAxes, color="tab:red", fontsize=7)

    fig.suptitle(f"{Path(spa.filepath).name}: {spa.title} ({len(members)} spectra)", x=0.01, ha="left", fontsize=11)
    return fig


def series_figure(srs, *, pyplot=False):
    """
    A series file in one figure: all spectra as an image over time, OMNIC's
    profiles beside it, and the spectra at five times below.
    """
    import numpy as np
    from matplotlib import colormaps

    x, times, values = srs.to_numpy()
    fig = _new_figure(pyplot)
    grid = fig.add_gridspec(2, 2, width_ratios=(3, 1), height_ratios=(3, 2))
    image, side, below = fig.add_subplot(grid[0, 0]), fig.add_subplot(grid[0, 1]), fig.add_subplot(grid[1, :])
    x_label = _unit_label(srs.x_unit)

    # A few saturated points must not set the colour scale.
    finite = values[np.isfinite(values)]
    low, high = np.percentile(finite, (0.5, 99.5)) if finite.size else (0, 1)
    mesh = image.pcolormesh(x, times, values, vmin=low, vmax=high, cmap="viridis", shading="nearest", rasterized=True)
    fig.colorbar(mesh, ax=image, label=_unit_label(srs.y_unit), pad=0.01)
    image.set_xlabel(x_label)
    image.set_ylabel("Time (min)")

    for profile in srs.profiles:
        profile_values = np.asarray(profile.values)
        peak = np.nanmax(np.abs(profile_values), initial=0) or 1
        side.plot(profile_values / peak, times, lw=0.8, label=f"{profile.title} (/ {peak:.3g})")

    side.set_ylim(image.get_ylim())
    side.set_xlabel("Profiles, scaled to 1")

    if srs.profiles:
        side.legend(fontsize=7)

    for i in sorted({round(fraction * (len(times) - 1)) for fraction in (0, 0.25, 0.5, 0.75, 1)}):
        below.plot(x, values[i], lw=0.7, color=colormaps["viridis"](0.9 * i / max(len(times) - 1, 1)),
                   label=f"{times[i]:.3f} min")

    margin = 0.05 * (high - low) or 1
    below.set_ylim(min(low, 0) - 4 * margin, high + 10 * margin)
    below.set_xlabel(x_label)
    below.set_ylabel(_unit_label(srs.y_unit))
    below.legend(fontsize=7)

    if not srs.is_interferogram:
        image.invert_xaxis()
        below.invert_xaxis()

    fig.suptitle(f"{Path(srs.filepath).name}: {srs.title} ({len(times)} spectra)", x=0.01, ha="left", fontsize=11)
    return fig


# ============================================================================
# Page 2: details
# ============================================================================

def _struct_lines(title, struct):
    lines = [title]

    for name, _ in type(struct).fields():
        try:
            value = _format(getattr(struct, name))
        except Exception as exc:
            value = f"<{type(exc).__name__}: {exc}>"

        lines.append(f"  {name:26s} {value}")

    return lines + [""]


def _guarded(title, build):
    """build() -> lines; an unreadable part becomes an error line."""
    try:
        return build()
    except Exception as exc:
        return [title, f"  <{type(exc).__name__}: {exc}>", ""]


def _comment_lines(spa):
    comment = spa.comment
    return [] if comment is None else ["COMMENT"] + _wrap(comment.text, 80) + [""]


def _history_lines(spa):
    history = spa.description_history
    return [] if history is None else ["DESCRIPTION AND HISTORY"] + _wrap(history.text, 80) + [""]


def _system_lines(spa):
    system = spa.system
    return [] if system is None else ["SYSTEM STATUS"] + _wrap(system.string, 80) + [""]


def _peak_table_lines(spa):
    lines = []

    for section in spa.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION, INFO_TYPES.PEAK_TABLE):
        info = section.payload
        table = info.peak_table

        if table is not None:
            lines += [f"PEAK TABLE ({info.payload.name})"] + list(table.header)
            lines += [f"  {label}: {value}" for label, value in table.settings]
            lines += [f"  {x:12.4f} {y:12.6g}" for x, y in table.peaks] + [""]
        elif info.aux == 1 and info.tail_text:
            lines += [f"{info.payload.name}"] + _wrap(info.tail_text, 80) + [""]

    return lines


def _annotation_lines(spa):
    records = spa.annotations

    if records is None or not len(records):
        return []

    lines = [f"ANNOTATIONS ({len(records)})"]
    lines += [f"  {getattr(r.type, 'name', r.type)!s:12s} x={r.x:10.3f}  {r.text}" for r in records]
    return lines + [""]


def _struct_blocks(spa):
    lines = []
    skip = ("SPECTRUM", "SAMPLE_INTERFEROGRAM", "BACKGROUND_INTERFEROGRAM", "USER_TEXT_COMMENT_BOX",
            "DESCRIPTION_AND_HISTORY", "BASIC_ANNOTATIONS", "ANNOTATIONS")

    for section in spa.active_sections:
        name = getattr(section.type, "name", hex(int(section.type)))

        def block(section=section, name=name):
            payload = section.payload

            if payload is None or name in skip:
                return []

            if name != "EXPERIMENT_INFORMATION":
                return _struct_lines(name, payload)

            if not isinstance(payload, ExperimentInfo):
                return _struct_lines(type(payload).__name__, payload)

            info = getattr(payload.info_type, "name", payload.info_type)
            inner = payload.payload

            if inner is None or info in ("SYSTEM_STATUS", "PEAK_TABLE"):
                return []

            return _struct_lines(f"{info} (aux {payload.aux})", inner)

        lines += _guarded(name, block)

    return lines


def _detail_blocks(spa):
    """Text for the details pages: (struct fields, text, other text)."""
    structs = _struct_blocks(spa)
    text = _guarded("COMMENT", lambda: _comment_lines(spa))
    text += _guarded("DESCRIPTION AND HISTORY", lambda: _history_lines(spa))
    other = _guarded("SYSTEM STATUS", lambda: _system_lines(spa))
    other += _guarded("PEAK TABLE", lambda: _peak_table_lines(spa))
    other += _guarded("ANNOTATIONS", lambda: _annotation_lines(spa))
    return structs, text, other


LINES_PER_COLUMN = 80
COLUMNS_PER_PAGE = 3


def details_figures(spa, *, pyplot=False):
    """
    The pages after the overview: every struct field and all text of the
    file, in fixed columns of LINES_PER_COLUMN lines, COLUMNS_PER_PAGE per
    page; long blocks continue in the next column and page.
    """
    structs, text, other = _detail_blocks(spa)

    columns = []
    for block in (structs, text + other):
        columns += [block[i:i + LINES_PER_COLUMN] for i in range(0, len(block), LINES_PER_COLUMN)]

    columns = columns or [[]]
    figures = []
    name = Path(spa.filepath).name

    for page, start in enumerate(range(0, len(columns), COLUMNS_PER_PAGE), 1):
        fig = _new_figure(pyplot, layout=None)
        fig.suptitle(f"{name}: details ({page})", x=0.01, y=0.99, ha="left", fontsize=11)

        for j, lines in enumerate(columns[start:start + COLUMNS_PER_PAGE]):
            fig.text(0.01 + j / COLUMNS_PER_PAGE, 0.96, "\n".join(lines).expandtabs(8), **_TEXT)

        figures.append(fig)

    return figures


# ============================================================================
# Both pages
# ============================================================================

def plot_spa(spa, *, interferograms="both", annotations=True, save=None, show=False):
    """
    Build the overview and details figures for an SPAFile or a path.

    save: a .pdf path gets all pages; other suffixes (.png, ...) get the
    overview only.  show: display the figures with pyplot.
    Returns [overview, details page, ...].

    A group file gives [group_figure, overview of each spectrum, ...]; for
    the details of one of them, pass it: plot_spa(spa.spectra[3]).  A series
    file gives [series_figure, overview of each background, ...].
    """
    if isinstance(spa, (str, os.PathLike)):
        with SRSFile(spa) if is_srs(spa) else SPAFile(spa, mode="rb") as opened:
            return plot_spa(opened, interferograms=interferograms, annotations=annotations,
                            save=save, show=show)

    options = dict(interferograms=interferograms, annotations=annotations, pyplot=show)

    if isinstance(spa, SRSFile):
        figures = [series_figure(spa, pyplot=show)]
        figures += [overview_figure(background, **options) for background in spa.backgrounds]
    elif len(getattr(spa, "spectra", ())) > 1:
        figures = [group_figure(spa, pyplot=show)]
        figures += [overview_figure(member, **options) for member in spa.spectra]
    else:
        figures = [overview_figure(spa, **options)]
        figures += details_figures(spa, pyplot=show)

    if save is not None:
        save = Path(save)
        save.parent.mkdir(parents=True, exist_ok=True)

        if save.suffix.lower() == ".pdf":
            from matplotlib.backends.backend_pdf import PdfPages

            with PdfPages(save) as pdf:
                for figure in figures:
                    pdf.savefig(figure)
        else:
            figures[0].savefig(save)

    if show:
        import matplotlib.pyplot as plt

        plt.show()

    return figures
