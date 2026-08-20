"""Typed, secret-safe runtime configuration for the FEISHU-004 V2 boundary."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Final
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
    model_serializer,
    model_validator,
)

from .business_contract import FEISHU_OPERATIONAL_WRITE_BATCH_SIZE
from .models import (
    DEFAULT_FEISHU_API_BASE_URL,
    DEFAULT_FEISHU_TIMEOUT_SECONDS,
    validate_feishu_api_base_url,
)
from .synchronization import validate_record_write_batch_size

FEISHU_V2_WRITE_BATCH_SIZE_DEFAULT: Final[int] = FEISHU_OPERATIONAL_WRITE_BATCH_SIZE
FEISHU_V2_TABLE_TARGET_FIELDS: Final[tuple[str, ...]] = (
    "decision_table_id",
    "monthly_history_table_id",
    "subgenre_fit_table_id",
    "representative_game_table_id",
    "metric_data_quality_table_id",
)
FEISHU_V2_ROLE_VIEW_KEYS: Final[tuple[str, ...]] = (
    "executive_publishing",
    "market_intelligence",
    "product_rd",
    "operations",
    "analyst",
)


class _FeishuV2Model(BaseModel):
    """Frozen Pydantic base with input-free diagnostics."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        hide_input_in_errors=True,
    )


def _non_empty_text(value: object, *, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    return value.strip()


def _secret_text(value: object, *, label: str) -> str:
    raw_value = value.get_secret_value() if isinstance(value, SecretStr) else value
    return _non_empty_text(raw_value, label=label)


def _reject_duplicate_json_keys(pairs: list[tuple[object, object]]) -> dict[object, object]:
    result: dict[object, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("role-view JSON contains duplicate keys")
        result[key] = value
    return result


def _parse_role_view_json(value: object) -> dict[str, object]:
    if value is None:
        return {}
    if isinstance(value, Mapping):
        parsed = dict(value)
    elif isinstance(value, str) and not value.strip():
        return {}
    elif isinstance(value, str):
        try:
            parsed = json.loads(value, object_pairs_hook=_reject_duplicate_json_keys)
        except (TypeError, ValueError, json.JSONDecodeError) as error:
            raise ValueError("role-view configuration must be one JSON object") from error
    else:
        raise ValueError("role-view configuration must be one JSON object")
    if not isinstance(parsed, dict):
        raise ValueError("role-view configuration must be one JSON object")
    unknown_keys = set(parsed).difference(FEISHU_V2_ROLE_VIEW_KEYS)
    if unknown_keys:
        raise ValueError("role-view configuration contains an unsupported key")
    return parsed


def _parse_chat_ids(value: object) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        raw_values: Sequence[object] = value.split(",")
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        raw_values = value
    else:
        raise ValueError("chat IDs must be a comma-separated sequence")

    normalized: list[str] = []
    seen: set[str] = set()
    for raw_value in raw_values:
        if not isinstance(raw_value, str):
            raise ValueError("chat IDs must be a comma-separated sequence of strings")
        chat_id = raw_value.strip()
        if not chat_id:
            continue
        if chat_id in seen:
            raise ValueError("chat IDs must not contain duplicates")
        seen.add(chat_id)
        normalized.append(chat_id)
    return tuple(normalized)


def _validate_presentation_url(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("presentation URL must be an absolute https URL")
    if not value.strip():
        return None
    cleaned = value.strip()
    try:
        parsed = urlsplit(cleaned)
        hostname = parsed.hostname
    except ValueError as error:
        raise ValueError("presentation URL must be an absolute https URL") from error
    if (
        parsed.scheme.lower() != "https"
        or not parsed.netloc
        or hostname is None
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise ValueError("presentation URL must be an absolute https URL without userinfo")
    return cleaned


class FeishuV2TableTargets(_FeishuV2Model):
    """The five required, config-aware V2 Bitable table identifiers."""

    decision_table_id: str = Field(repr=False)
    monthly_history_table_id: str = Field(repr=False)
    subgenre_fit_table_id: str = Field(repr=False)
    representative_game_table_id: str = Field(repr=False)
    metric_data_quality_table_id: str = Field(repr=False)

    @field_validator(*FEISHU_V2_TABLE_TARGET_FIELDS, mode="before")
    @classmethod
    def _validate_table_id(cls, value: object) -> str:
        cleaned = _non_empty_text(value, label="Feishu V2 table identifier")
        if not cleaned.startswith("tbl"):
            raise ValueError("Feishu V2 table identifiers must begin with tbl")
        return cleaned

    @model_serializer
    def _serialize_safely(self) -> dict[str, str]:
        return {field_name: "<configured>" for field_name in FEISHU_V2_TABLE_TARGET_FIELDS}

    def __repr__(self) -> str:
        return "FeishuV2TableTargets(configured=True)"


class FeishuV2RoleViewTargets(_FeishuV2Model):
    """Optional exact role-to-view configuration with value-free repr output."""

    executive_publishing: str | None = Field(default=None, repr=False)
    market_intelligence: str | None = Field(default=None, repr=False)
    product_rd: str | None = Field(default=None, repr=False)
    operations: str | None = Field(default=None, repr=False)
    analyst: str | None = Field(default=None, repr=False)

    @field_validator(*FEISHU_V2_ROLE_VIEW_KEYS, mode="before")
    @classmethod
    def _validate_view_id(cls, value: object) -> str | None:
        if value is None:
            return None
        cleaned = _non_empty_text(value, label="Feishu V2 role view identifier")
        if not cleaned.startswith("vew"):
            raise ValueError("Feishu V2 role view identifiers must begin with vew")
        return cleaned

    @classmethod
    def from_json(cls, value: object) -> FeishuV2RoleViewTargets:
        return cls.model_validate(_parse_role_view_json(value))

    @property
    def configured_view_ids(self) -> Mapping[str, str]:
        return MappingProxyType(
            {
                key: value
                for key in FEISHU_V2_ROLE_VIEW_KEYS
                if (value := getattr(self, key)) is not None
            }
        )

    @model_serializer
    def _serialize_safely(self) -> dict[str, str]:
        return {
            key: "<configured>"
            for key in FEISHU_V2_ROLE_VIEW_KEYS
            if getattr(self, key) is not None
        }

    def __repr__(self) -> str:
        return f"FeishuV2RoleViewTargets(configured_count={len(self.configured_view_ids)!r})"


class FeishuV2DeliveryConfig(_FeishuV2Model):
    """Complete config-aware V2 delivery settings built from shared Feishu auth."""

    table_targets: FeishuV2TableTargets = Field(repr=False)
    role_view_targets: FeishuV2RoleViewTargets = Field(
        default_factory=FeishuV2RoleViewTargets,
        repr=False,
    )
    presentation_url: str | None = Field(default=None, repr=False)
    chat_ids: tuple[str, ...] = Field(default=(), repr=False)
    write_batch_size: int = FEISHU_V2_WRITE_BATCH_SIZE_DEFAULT
    app_id: str = Field(repr=False)
    app_secret: SecretStr = Field(repr=False)
    bitable_app_token: SecretStr = Field(repr=False)
    api_base_url: str = DEFAULT_FEISHU_API_BASE_URL
    timeout_seconds: float = DEFAULT_FEISHU_TIMEOUT_SECONDS

    @field_validator("app_id", mode="before")
    @classmethod
    def _validate_app_id(cls, value: object) -> str:
        return _non_empty_text(value, label="APP_FEISHU_APP_ID")

    @field_validator("app_secret", "bitable_app_token", mode="before")
    @classmethod
    def _validate_shared_secret(cls, value: object) -> str:
        return _secret_text(value, label="shared Feishu credential")

    @field_validator("api_base_url")
    @classmethod
    def _validate_api_base_url(cls, value: str) -> str:
        return validate_feishu_api_base_url(value)

    @field_validator("timeout_seconds", mode="before")
    @classmethod
    def _validate_timeout(cls, value: object) -> float:
        if isinstance(value, bool):
            raise ValueError("shared Feishu timeout must be positive and finite")
        try:
            timeout = float(value)  # type: ignore[arg-type]
        except (TypeError, ValueError) as error:
            raise ValueError("shared Feishu timeout must be positive and finite") from error
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("shared Feishu timeout must be positive and finite")
        return timeout

    @field_validator("role_view_targets", mode="before")
    @classmethod
    def _parse_role_view_targets(cls, value: object) -> FeishuV2RoleViewTargets:
        if isinstance(value, FeishuV2RoleViewTargets):
            return value
        return FeishuV2RoleViewTargets.from_json(value)

    @field_validator("chat_ids", mode="before")
    @classmethod
    def _parse_chat_id_sequence(cls, value: object) -> tuple[str, ...]:
        return _parse_chat_ids(value)

    @field_validator("write_batch_size", mode="before")
    @classmethod
    def _validate_batch_size(cls, value: object) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Feishu V2 write batch size must be an integer between 1 and 1000")
        return validate_record_write_batch_size(value)

    @field_validator("presentation_url", mode="before")
    @classmethod
    def _parse_presentation_url(cls, value: object) -> str | None:
        return _validate_presentation_url(value)

    @model_validator(mode="after")
    def _reject_token_in_presentation_url(self) -> FeishuV2DeliveryConfig:
        token = self.bitable_app_token.get_secret_value()
        if self.presentation_url is not None and token in self.presentation_url:
            raise ValueError("presentation URL must not contain the configured Bitable token")
        return self

    @model_serializer
    def _serialize_safely(self) -> dict[str, object]:
        return {
            "table_targets": self.table_targets.model_dump(),
            "role_view_targets": self.role_view_targets.model_dump(),
            "presentation_url": ("<configured>" if self.presentation_url is not None else None),
            "chat_ids": tuple("<configured>" for _ in self.chat_ids),
            "write_batch_size": self.write_batch_size,
            "app_id": "<configured>",
            "app_secret": "<configured>",
            "bitable_app_token": "<configured>",
            "api_base_url": "<configured>",
            "timeout_seconds": self.timeout_seconds,
        }

    @classmethod
    def from_values(
        cls,
        *,
        decision_table_id: object,
        monthly_history_table_id: object,
        subgenre_fit_table_id: object,
        representative_game_table_id: object,
        metric_data_quality_table_id: object,
        role_view_ids: object = None,
        presentation_url: object = None,
        chat_ids: object = None,
        write_batch_size: object = FEISHU_V2_WRITE_BATCH_SIZE_DEFAULT,
        app_id: object = None,
        app_secret: object = None,
        bitable_app_token: object = None,
        api_base_url: object = DEFAULT_FEISHU_API_BASE_URL,
        timeout_seconds: object = DEFAULT_FEISHU_TIMEOUT_SECONDS,
    ) -> FeishuV2DeliveryConfig:
        """Build the complete V2 model from shared settings and nine V2 keys."""

        return cls.model_validate(
            {
                "table_targets": {
                    "decision_table_id": decision_table_id,
                    "monthly_history_table_id": monthly_history_table_id,
                    "subgenre_fit_table_id": subgenre_fit_table_id,
                    "representative_game_table_id": representative_game_table_id,
                    "metric_data_quality_table_id": metric_data_quality_table_id,
                },
                "role_view_targets": role_view_ids,
                "presentation_url": presentation_url,
                "chat_ids": chat_ids,
                "write_batch_size": write_batch_size,
                "app_id": app_id,
                "app_secret": app_secret,
                "bitable_app_token": bitable_app_token,
                "api_base_url": api_base_url,
                "timeout_seconds": timeout_seconds,
            }
        )

    def __repr__(self) -> str:
        return (
            "FeishuV2DeliveryConfig("
            f"role_view_count={len(self.role_view_targets.configured_view_ids)!r}, "
            f"chat_id_count={len(self.chat_ids)!r}, "
            f"write_batch_size={self.write_batch_size!r})"
        )


__all__ = [
    "FEISHU_V2_ROLE_VIEW_KEYS",
    "FEISHU_V2_TABLE_TARGET_FIELDS",
    "FEISHU_V2_WRITE_BATCH_SIZE_DEFAULT",
    "FeishuV2DeliveryConfig",
    "FeishuV2RoleViewTargets",
    "FeishuV2TableTargets",
]
