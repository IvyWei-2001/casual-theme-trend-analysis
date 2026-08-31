"""Sanitized errors for Feishu inspection, provisioning, and synchronization."""

from __future__ import annotations


class FeishuError(Exception):
    """Base class for expected Feishu integration failures."""


class FeishuConfigurationError(FeishuError):
    """Raised when the local Feishu inspection configuration is invalid."""


class FeishuRequestError(FeishuError):
    """Raised when a Feishu request cannot be completed safely."""


class FeishuAuthenticationError(FeishuRequestError):
    """Raised when tenant-token authentication fails."""


class FeishuHTTPError(FeishuRequestError):
    """Raised for a non-successful Feishu HTTP response."""

    def __init__(self, operation: str, status_code: int) -> None:
        self.operation = operation
        self.status_code = status_code
        super().__init__(
            f"Feishu {operation} failed with HTTP status {status_code}"
        )


class FeishuAPIError(FeishuRequestError):
    """Raised when Feishu returns a non-zero response code."""

    def __init__(self, operation: str, code: int) -> None:
        self.operation = operation
        self.code = code
        super().__init__(f"Feishu {operation} failed with response code {code}")


class FeishuTimeoutError(FeishuRequestError):
    """Raised when a Feishu request exceeds its configured timeout."""

    def __init__(self, operation: str) -> None:
        self.operation = operation
        super().__init__(f"Feishu {operation} request timed out")


class FeishuMalformedResponseError(FeishuRequestError):
    """Raised when a Feishu response is not valid JSON or the expected shape."""

    def __init__(self, operation: str) -> None:
        self.operation = operation
        super().__init__(f"Feishu {operation} response was malformed")


class FeishuFieldIntegrityError(FeishuError):
    """Raised when the field-list response violates integrity rules."""


class FeishuRecordIntegrityError(FeishuFieldIntegrityError):
    """Raised when the record-list response violates integrity rules."""


class FeishuSyncIntegrityError(FeishuRecordIntegrityError):
    """Raised when a synchronization source or managed record is unsafe."""


class FeishuSourceValidationError(FeishuSyncIntegrityError):
    """Raised when the authoritative DuckDB score set is invalid."""


class FeishuManagedRecordIntegrityError(FeishuSyncIntegrityError):
    """Raised when a managed Feishu record has an unsupported cell shape."""


class FeishuDuplicateManagedKeyError(FeishuSyncIntegrityError):
    """Raised when multiple Feishu records claim one managed key."""

    def __init__(self, duplicate_count: int) -> None:
        self.duplicate_count = duplicate_count
        super().__init__(
            "Feishu trend synchronization found duplicate managed keys; "
            f"duplicate_count={duplicate_count}"
        )


class FeishuStaleManagedRecordError(FeishuSyncIntegrityError):
    """Raised when an apply would leave managed records outside the source set."""

    def __init__(self, stale_count: int) -> None:
        self.stale_count = stale_count
        super().__init__(
            "Feishu trend synchronization found stale managed records; "
            f"stale_count={stale_count}"
        )


class FeishuReconciliationVerificationError(FeishuSyncIntegrityError):
    """Raised when a post-write reread does not converge to the source set."""


class FeishuPartialSynchronizationError(FeishuRequestError):
    """Raised when one or more writes succeeded before a later write failed."""

    def __init__(self, successful_write_request_count: int) -> None:
        self.successful_write_request_count = successful_write_request_count
        super().__init__(
            "Feishu trend synchronization stopped after partial writes; "
            "reread and rerun safely; "
            f"successful_write_request_count={successful_write_request_count}"
        )


class FeishuSchemaValidationError(FeishuConfigurationError):
    """Raised when the local desired Feishu schema is invalid."""


class FeishuSchemaIntegrityError(FeishuFieldIntegrityError):
    """Raised when the live table cannot safely be used for provisioning."""


class FeishuSchemaCompatibilityError(FeishuSchemaIntegrityError):
    """Raised when an existing desired-name field is incompatible."""

    def __init__(self, field_names: tuple[str, ...], details: str = "") -> None:
        self.field_names = field_names
        names = ", ".join(field_names)
        message = f"Feishu schema has incompatible desired fields: {names}"
        if details:
            message = f"{message}; {details}"
        super().__init__(message)


class FeishuSchemaVerificationError(FeishuSchemaIntegrityError):
    """Raised when the post-creation live schema is not complete and compatible."""


class FeishuPartialProvisioningError(FeishuRequestError):
    """Raised when field creation stops after one or more successful creates."""

    def __init__(self, created_field_names: tuple[str, ...]) -> None:
        self.created_field_names = created_field_names
        super().__init__(
            "Feishu field provisioning stopped after partial creation; rerun safely"
        )


class FeishuV2PartialFieldProvisioningError(FeishuRequestError):
    """Raised after a sanitized partial FEISHU-004 V2 field apply."""

    _CANONICAL_TABLE_KEYS = (
        "theme_decision_overview",
        "theme_monthly_history",
        "theme_subgenre_fit",
        "representative_game_evidence",
        "metric_definitions_data_quality",
    )
    _INVALID_STATE = "<invalid>"

    def __init__(
        self,
        *,
        successful_create_request_count: object,
        completed_table_count: object,
        current_table_key: object,
        post_write_verification_started: object,
    ) -> None:
        safe_current_table_key = self._INVALID_STATE
        if type(current_table_key) is str and current_table_key in self._CANONICAL_TABLE_KEYS:
            safe_current_table_key = current_table_key

        maximum_completed_table_count = (
            self._CANONICAL_TABLE_KEYS.index(safe_current_table_key) + 1
            if safe_current_table_key != self._INVALID_STATE
            else None
        )
        safe_successful_create_request_count = _safe_partial_count(
            successful_create_request_count
        )
        safe_completed_table_count = _safe_partial_count(
            completed_table_count,
            maximum=maximum_completed_table_count,
        )
        safe_post_write_verification_started: bool | str = self._INVALID_STATE
        if type(post_write_verification_started) is bool:
            safe_post_write_verification_started = post_write_verification_started

        self.successful_create_request_count = safe_successful_create_request_count
        self.completed_table_count = safe_completed_table_count
        self.current_table_key = safe_current_table_key
        self.post_write_verification_started = safe_post_write_verification_started
        super().__init__(
            "FEISHU-004 D3A1 field provisioning stopped after partial creation; "
            "rerun dry-run before any later apply; "
            "successful_create_request_count="
            f"{safe_successful_create_request_count}; "
            "completed_table_count="
            f"{safe_completed_table_count}; "
            f"current_table_key={safe_current_table_key}; "
            "post_write_verification_started="
            f"{_safe_bool_or_invalid(safe_post_write_verification_started)}"
        )


class FeishuV2FieldProvisioningVerificationError(FeishuSchemaVerificationError):
    """Raised when a D3A1 create response or final reread is not safe."""

    _ALLOWED_STAGES = frozenset({"create_response", "final_reread", "final_schema"})

    def __init__(
        self,
        *,
        stage: str,
        final_missing_field_count: int | None = None,
        final_incompatible_field_count: int | None = None,
    ) -> None:
        safe_stage = stage if stage in self._ALLOWED_STAGES else "final_reread"
        self.stage = safe_stage
        self.final_missing_field_count = _safe_error_count(final_missing_field_count)
        self.final_incompatible_field_count = _safe_error_count(
            final_incompatible_field_count
        )
        details = ""
        if (
            self.final_missing_field_count is not None
            and self.final_incompatible_field_count is not None
        ):
            details = (
                f"; final_missing_field_count={self.final_missing_field_count}; "
                "final_incompatible_field_count="
                f"{self.final_incompatible_field_count}"
            )
        super().__init__(
            "FEISHU-004 D3A1 field provisioning verification failed; "
            f"stage={safe_stage}{details}"
        )


def _safe_error_count(value: int | None) -> int | str | None:
    if value is None:
        return None
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return "<invalid>"


def _safe_partial_count(value: object, *, maximum: int | None = None) -> int | str:
    if type(value) is int and value >= 0 and (maximum is None or value <= maximum):
        return value
    return "<invalid>"


def _safe_bool_or_invalid(value: bool | str) -> str:
    if type(value) is bool:
        return str(value).lower()
    return "<invalid>"
