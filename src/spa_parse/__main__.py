import argparse
import sys
from pathlib import Path

from .spa_file import inspect_spa
from .srs_file import inspect_srs, is_srs


def _parser():
    parser = argparse.ArgumentParser(
        prog="python -m spa_parse",
        description="Print the header and sections of OMNIC files (.SPA, .SPG, .SRS, ...).",
    )
    parser.add_argument("paths", nargs="*", metavar="FILE")
    parser.add_argument("--plot", action="store_true", help="show the overview plot (needs matplotlib)")
    parser.add_argument("--save", metavar="DIR", help="save the plots as DIR/<name>.pdf (needs matplotlib)")
    parser.add_argument("--hdf5", metavar="DIR", help="write DIR/<name>.h5 (needs h5py)")
    parser.add_argument("--compression", default="gzip", choices=["gzip", "zstd", "blosc2", "lz4", "none"],
                        help="HDF5 compression (zstd/blosc2/lz4 need hdf5plugin; default gzip)")
    return parser


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    if not args.paths:
        print(parser.format_usage(), end="")
        return 2

    for path in args.paths:
        (inspect_srs if is_srs(path) else inspect_spa)(path)

        if args.plot or args.save:
            from .plot import plot_spa

            save = Path(args.save) / f"{Path(path).stem}.pdf" if args.save else None
            plot_spa(path, save=save, show=args.plot)

            if save is not None:
                print(f"saved {save}")

        if args.hdf5:
            from .hdf5 import to_hdf5

            compression = None if args.compression == "none" else args.compression
            target = to_hdf5(path, Path(args.hdf5) / f"{Path(path).stem}.h5",
                             compression=compression, overwrite=True)
            print(f"wrote {target} ({target.stat().st_size} bytes)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
