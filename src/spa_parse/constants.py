from datetime import datetime, timezone


__all__ = [
    "SPA_MAGIC",
    "SRS_MAGIC",
    "OMNIC_EPOCH",
    "HEADER_OFFSET",
    "SECTIONS_OFFSET",
    "PHYSICAL_SECTION_COUNT",
]

# =============================================================================
# SPA FILE LAYOUT
# =============================================================================

# Magic string at the start of every SPA file.
SPA_MAGIC = "Spectral Data File\r\n"

# The same for series files.
SRS_MAGIC = "Spectral Exte File\r\n"

# OMNIC timestamps are seconds relative to this epoch.
OMNIC_EPOCH = datetime(
    1899,
    12,
    31,
    tzinfo=timezone.utc,
)

HEADER_OFFSET = 0x000
SECTIONS_OFFSET = 0x130

# Usual number of key-table slots (first block at 0x230).  The real
# capacity is the room before the first block: see SPAFile._table_capacity.
PHYSICAL_SECTION_COUNT = 16
