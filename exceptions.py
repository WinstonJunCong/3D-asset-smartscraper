# ─── Custom Exceptions ────────────────────────────────────────────────────────


class IrrelevantQueryError(ValueError):
    """Raised when the query is not relevant to 3D asset scavenging."""


class NoResultsError(RuntimeError):
    """Raised when the pipeline produces no usable results at some stage."""


class AgentError(RuntimeError):
    """Raised for unexpected failures during agent execution."""
