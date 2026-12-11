class DomainError(Exception):
    """Base for expected, API-visible errors. Handled by core.handlers.api_exception_handler."""

    code = "error"
    http_status = 400
    message = "Request failed"

    def __init__(self, message: str | None = None, *, details: dict | None = None):
        self.message = message or type(self).message
        self.details = details or {}
        super().__init__(self.message)


class PlayerRequired(DomainError):
    code = "player_required"
    http_status = 401
    message = "Player identity required"


class LoginRequired(DomainError):
    code = "login_required"
    http_status = 403
    message = "Sign in to continue"


class StageLocked(DomainError):
    code = "stage_locked"
    http_status = 403
    message = "Complete the previous stage first"


class InvalidWordFormat(DomainError):
    code = "invalid_word_format"
    http_status = 422
    message = "Enter a single English word"


class WordNotFound(DomainError):
    code = "word_not_found"
    http_status = 422
    message = "Word not found"


class SessionFinished(DomainError):
    code = "session_finished"
    http_status = 409
    message = "This game is already finished"


class SessionNotFinished(DomainError):
    code = "session_not_finished"
    http_status = 409
    message = "This game is not finished yet"


class DailyUnavailable(DomainError):
    code = "daily_unavailable"
    http_status = 404
    message = "No daily challenge available"


class HintUnavailable(DomainError):
    code = "hint_unavailable"
    http_status = 409
    message = "No hint available"


class EmbeddingUnavailable(DomainError):
    code = "embedding_unavailable"
    http_status = 503
    message = "Word service is temporarily unavailable"


class EmbeddingModelMismatch(EmbeddingUnavailable):
    """Embedder, settings and active dictionary disagree
    about the model (vector-space invariant)."""

    message = "Word service is misconfigured"


class IndexStale(DomainError):
    code = "index_stale"
    http_status = 503
    message = "Puzzle data is being updated"


class ResourceNotFound(DomainError):
    code = "not_found"
    http_status = 404
    message = "Not found"


class InvalidRequest(DomainError):
    """A request that is well-formed JSON but not allowed in the current state."""

    code = "validation_error"
    http_status = 400
    message = "Invalid request"
