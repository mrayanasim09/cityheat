"""Is a city's heat island bigger than what ordinary countryside shows?"""

__version__ = "0.0.2"


class CityHeatError(Exception):
    """A problem the user must know about. The tool stops instead of guessing."""


class DownloadError(CityHeatError):
    """A file or search failed."""


class DataFault(CityHeatError):
    """The data cannot be right."""
