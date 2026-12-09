class IndexBuildError(Exception):
    """A target index could not be built (no active dictionary, no reference vectors...)."""


class MissingEmbedding(Exception):
    """A similarity was requested for a word that has no vector under the active model."""
