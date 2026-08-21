"""Typed application configuration with optional YAML and environment overrides."""

from __future__ import annotations

import json
import math
import os
from collections.abc import Mapping
from datetime import date as Date
from pathlib import Path
from typing import Annotated, Any, Final

import yaml  # type: ignore[import-untyped]
from dotenv import dotenv_values
from pydantic import Field, SecretStr, field_serializer, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from .feishu.config import FEISHU_V2_WRITE_BATCH_SIZE_DEFAULT, FeishuV2DeliveryConfig
from .feishu.errors import FeishuConfigurationError
from .feishu.models import (
    DEFAULT_FEISHU_API_BASE_URL,
    DEFAULT_FEISHU_TIMEOUT_SECONDS,
    FeishuClientConfig,
    validate_feishu_api_base_url,
)
from .sensor_tower.client import SensorTowerClientConfig
from .sensor_tower.errors import SensorTowerConfigurationError
from .sensor_tower.metadata_request import (
    DEFAULT_SENSOR_TOWER_METADATA_APP_ID_TYPE,
    DEFAULT_SENSOR_TOWER_METADATA_BATCH_DELAY_SECONDS,
    DEFAULT_SENSOR_TOWER_METADATA_BATCH_SIZE,
    DEFAULT_SENSOR_TOWER_METADATA_ENDPOINT_PATH,
    DEFAULT_SENSOR_TOWER_METADATA_FIELDS,
    DEFAULT_SENSOR_TOWER_METADATA_MAX_RETRIES,
    DEFAULT_SENSOR_TOWER_METADATA_RETRY_DELAY_SECONDS,
    SensorTowerMetadataRequestConfig,
)
from .sensor_tower.request import (
    DEFAULT_SENSOR_TOWER_ALLOWED_GENRES,
    DEFAULT_SENSOR_TOWER_API_LIMIT,
    DEFAULT_SENSOR_TOWER_BASE_URL,
    DEFAULT_SENSOR_TOWER_CATEGORY,
    DEFAULT_SENSOR_TOWER_COUNTRY,
    DEFAULT_SENSOR_TOWER_CUSTOM_TAGS_MODE,
    DEFAULT_SENSOR_TOWER_DATA_MODEL,
    DEFAULT_SENSOR_TOWER_DEVICE_TYPE,
    DEFAULT_SENSOR_TOWER_ENDPOINT_PATH,
    DEFAULT_SENSOR_TOWER_EXCLUDE_CHINA_REVENUE_MARKET,
    DEFAULT_SENSOR_TOWER_FILTER_EXCLUDE,
    DEFAULT_SENSOR_TOWER_FILTER_FIELD_NAME,
    DEFAULT_SENSOR_TOWER_FILTER_GLOBAL,
    DEFAULT_SENSOR_TOWER_FINAL_TOP_N,
    DEFAULT_SENSOR_TOWER_SCOPE_NAME,
    DEFAULT_SENSOR_TOWER_TIMEOUT_SECONDS,
    SensorTowerMarketRequest,
    SensorTowerRequestConfig,
    SensorTowerSelectionConfig,
)

DEFAULT_CONFIG_PATH: Final[Path] = Path("configs/app.yaml")
DEFAULT_DATABASE_PATH: Final[Path] = Path("data/casual_theme_trends.duckdb")
DEFAULT_EXPORT_DIRECTORY: Final[Path] = Path("data/exports")
DEFAULT_METADATA_CACHE_MAX_AGE_DAYS: Final[float] = 14.0

_ENVIRONMENT_VARIABLES: Final[dict[str, str]] = {
    "APP_APP_NAME": "app_name",
    "APP_ENVIRONMENT": "environment",
    "APP_DATABASE_PATH": "database_path",
    "APP_EXPORT_DIRECTORY": "export_directory",
    "APP_METADATA_CACHE_MAX_AGE_DAYS": "metadata_cache_max_age_days",
    "APP_LOG_LEVEL": "log_level",
    "APP_SENSOR_TOWER_API_URL": "sensor_tower_api_url",
    "APP_SENSOR_TOWER_AUTH_TOKEN": "sensor_tower_auth_token",
    "APP_SENSOR_TOWER_ENDPOINT_PATH": "sensor_tower_endpoint_path",
    "APP_SENSOR_TOWER_CATEGORY": "sensor_tower_category",
    "APP_SENSOR_TOWER_COUNTRY": "sensor_tower_country",
    "APP_SENSOR_TOWER_DEVICE_TYPE": "sensor_tower_device_type",
    "APP_SENSOR_TOWER_CUSTOM_TAGS_MODE": "sensor_tower_custom_tags_mode",
    "APP_SENSOR_TOWER_DATA_MODEL": "sensor_tower_data_model",
    "APP_SENSOR_TOWER_FILTER_FIELD_NAME": "sensor_tower_filter_field_name",
    "APP_SENSOR_TOWER_FILTER_GLOBAL": "sensor_tower_filter_global",
    "APP_SENSOR_TOWER_FILTER_EXCLUDE": "sensor_tower_filter_exclude",
    "APP_SENSOR_TOWER_API_LIMIT": "sensor_tower_api_limit",
    "APP_SENSOR_TOWER_FINAL_TOP_N": "sensor_tower_final_top_n",
    "APP_SENSOR_TOWER_ALLOWED_GENRES": "sensor_tower_allowed_genres",
    "APP_SENSOR_TOWER_EXCLUDE_CHINA_REVENUE_MARKET": (
        "sensor_tower_exclude_china_revenue_market"
    ),
    "APP_SENSOR_TOWER_SCOPE_NAME": "sensor_tower_scope_name",
    "APP_SENSOR_TOWER_TIMEOUT_SECONDS": "sensor_tower_timeout_seconds",
    "APP_SENSOR_TOWER_METADATA_ENDPOINT_PATH": "sensor_tower_metadata_endpoint_path",
    "APP_SENSOR_TOWER_METADATA_BATCH_SIZE": "sensor_tower_metadata_batch_size",
    "APP_SENSOR_TOWER_METADATA_APP_ID_TYPE": "sensor_tower_metadata_app_id_type",
    "APP_SENSOR_TOWER_METADATA_FIELDS": "sensor_tower_metadata_fields",
    "APP_SENSOR_TOWER_METADATA_MAX_RETRIES": "sensor_tower_metadata_max_retries",
    "APP_SENSOR_TOWER_METADATA_RETRY_DELAY_SECONDS": (
        "sensor_tower_metadata_retry_delay_seconds"
    ),
    "APP_SENSOR_TOWER_METADATA_BATCH_DELAY_SECONDS": (
        "sensor_tower_metadata_batch_delay_seconds"
    ),
    "APP_FEISHU_API_BASE_URL": "feishu_api_base_url",
    "APP_FEISHU_APP_ID": "feishu_app_id",
    "APP_FEISHU_APP_SECRET": "feishu_app_secret",
    "APP_FEISHU_BITABLE_APP_TOKEN": "feishu_bitable_app_token",
    "APP_FEISHU_BITABLE_TABLE_ID": "feishu_bitable_table_id",
    "APP_FEISHU_BITABLE_VIEW_ID": "feishu_bitable_view_id",
    "APP_FEISHU_TIMEOUT_SECONDS": "feishu_timeout_seconds",
    "APP_FEISHU_V2_DECISION_TABLE_ID": "feishu_v2_decision_table_id",
    "APP_FEISHU_V2_MONTHLY_HISTORY_TABLE_ID": "feishu_v2_monthly_history_table_id",
    "APP_FEISHU_V2_SUBGENRE_FIT_TABLE_ID": "feishu_v2_subgenre_fit_table_id",
    "APP_FEISHU_V2_REPRESENTATIVE_GAME_TABLE_ID": ("feishu_v2_representative_game_table_id"),
    "APP_FEISHU_V2_METRIC_DATA_QUALITY_TABLE_ID": ("feishu_v2_metric_data_quality_table_id"),
    "APP_FEISHU_V2_ROLE_VIEW_IDS": "feishu_v2_role_view_ids",
    "APP_FEISHU_V2_PRESENTATION_URL": "feishu_v2_presentation_url",
    "APP_FEISHU_V2_CHAT_IDS": "feishu_v2_chat_ids",
    "APP_FEISHU_V2_WRITE_BATCH_SIZE": "feishu_v2_write_batch_size",
}


class AppConfig(BaseSettings):
    """Application settings required by the local bootstrap foundation.

    Integration credentials are optional by design. They are not validated while
    loading the local configuration because no integration is used by the
    bootstrap entrypoint.
    """

    model_config = SettingsConfigDict(
        case_sensitive=False,
        env_prefix="APP_",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_name: str = "casual-theme-trend-analysis"
    environment: str = "development"
    database_path: Path = DEFAULT_DATABASE_PATH
    export_directory: Path = DEFAULT_EXPORT_DIRECTORY
    metadata_cache_max_age_days: float = DEFAULT_METADATA_CACHE_MAX_AGE_DAYS
    log_level: str = "INFO"
    sensor_tower_api_url: str | None = None
    sensor_tower_auth_token: SecretStr | None = None
    sensor_tower_endpoint_path: str = DEFAULT_SENSOR_TOWER_ENDPOINT_PATH
    sensor_tower_category: int = DEFAULT_SENSOR_TOWER_CATEGORY
    sensor_tower_country: str = DEFAULT_SENSOR_TOWER_COUNTRY
    sensor_tower_device_type: str = DEFAULT_SENSOR_TOWER_DEVICE_TYPE
    sensor_tower_custom_tags_mode: str = DEFAULT_SENSOR_TOWER_CUSTOM_TAGS_MODE
    sensor_tower_data_model: str = DEFAULT_SENSOR_TOWER_DATA_MODEL
    sensor_tower_filter_field_name: str = DEFAULT_SENSOR_TOWER_FILTER_FIELD_NAME
    sensor_tower_filter_global: bool = DEFAULT_SENSOR_TOWER_FILTER_GLOBAL
    sensor_tower_filter_exclude: bool = DEFAULT_SENSOR_TOWER_FILTER_EXCLUDE
    sensor_tower_api_limit: int = DEFAULT_SENSOR_TOWER_API_LIMIT
    sensor_tower_final_top_n: int = DEFAULT_SENSOR_TOWER_FINAL_TOP_N
    sensor_tower_allowed_genres: tuple[str, ...] = DEFAULT_SENSOR_TOWER_ALLOWED_GENRES
    sensor_tower_exclude_china_revenue_market: bool = (
        DEFAULT_SENSOR_TOWER_EXCLUDE_CHINA_REVENUE_MARKET
    )
    sensor_tower_scope_name: str = DEFAULT_SENSOR_TOWER_SCOPE_NAME
    sensor_tower_timeout_seconds: float = DEFAULT_SENSOR_TOWER_TIMEOUT_SECONDS
    sensor_tower_metadata_endpoint_path: str = DEFAULT_SENSOR_TOWER_METADATA_ENDPOINT_PATH
    sensor_tower_metadata_batch_size: int = DEFAULT_SENSOR_TOWER_METADATA_BATCH_SIZE
    sensor_tower_metadata_app_id_type: str = DEFAULT_SENSOR_TOWER_METADATA_APP_ID_TYPE
    sensor_tower_metadata_fields: Annotated[tuple[str, ...], NoDecode] = (
        DEFAULT_SENSOR_TOWER_METADATA_FIELDS
    )
    sensor_tower_metadata_max_retries: int = DEFAULT_SENSOR_TOWER_METADATA_MAX_RETRIES
    sensor_tower_metadata_retry_delay_seconds: float = (
        DEFAULT_SENSOR_TOWER_METADATA_RETRY_DELAY_SECONDS
    )
    sensor_tower_metadata_batch_delay_seconds: float = (
        DEFAULT_SENSOR_TOWER_METADATA_BATCH_DELAY_SECONDS
    )
    feishu_api_base_url: str = DEFAULT_FEISHU_API_BASE_URL
    feishu_app_id: str | None = None
    feishu_app_secret: SecretStr | None = None
    feishu_bitable_app_token: SecretStr | None = None
    feishu_bitable_table_id: str | None = None
    feishu_bitable_view_id: str | None = None
    feishu_timeout_seconds: float = DEFAULT_FEISHU_TIMEOUT_SECONDS
    # Keep all V2 inputs raw at ordinary bootstrap; the dedicated builder owns
    # their semantic validation and normalization.
    feishu_v2_decision_table_id: Any = Field(default=None, repr=False)
    feishu_v2_monthly_history_table_id: Any = Field(default=None, repr=False)
    feishu_v2_subgenre_fit_table_id: Any = Field(default=None, repr=False)
    feishu_v2_representative_game_table_id: Any = Field(default=None, repr=False)
    feishu_v2_metric_data_quality_table_id: Any = Field(default=None, repr=False)
    feishu_v2_role_view_ids: Any = Field(default=None, repr=False)
    feishu_v2_presentation_url: Any = Field(default=None, repr=False)
    feishu_v2_chat_ids: Any = Field(default=None, repr=False)
    feishu_v2_write_batch_size: Any = Field(
        default=FEISHU_V2_WRITE_BATCH_SIZE_DEFAULT,
        repr=False,
    )

    @field_validator("export_directory", mode="before")
    @classmethod
    def _validate_export_directory(cls, value: object) -> object:
        if isinstance(value, Path):
            if not str(value).strip():
                raise ValueError("export_directory must be a non-empty path")
            return value
        if not isinstance(value, str) or not value.strip():
            raise ValueError("export_directory must be a non-empty path")
        return value.strip()

    @field_validator("metadata_cache_max_age_days", mode="before")
    @classmethod
    def _validate_metadata_cache_max_age_days(cls, value: object) -> object:
        if isinstance(value, bool):
            raise ValueError(
                "metadata_cache_max_age_days must be a non-negative finite number"
            )
        if isinstance(value, str):
            try:
                numeric_value = float(value.strip())
            except ValueError as error:
                raise ValueError(
                    "metadata_cache_max_age_days must be a non-negative finite number"
                ) from error
        elif isinstance(value, (int, float)):
            numeric_value = float(value)
        else:
            raise ValueError(
                "metadata_cache_max_age_days must be a non-negative finite number"
            )
        if not math.isfinite(numeric_value) or numeric_value < 0:
            raise ValueError(
                "metadata_cache_max_age_days must be a non-negative finite number"
            )
        return numeric_value

    @model_validator(mode="after")
    def _validate_sensor_tower_settings(self) -> AppConfig:
        _ = self.sensor_tower_request_config
        _ = self.sensor_tower_metadata_config
        selection_config = self.sensor_tower_selection_config
        if selection_config.allowed_genres != DEFAULT_SENSOR_TOWER_ALLOWED_GENRES:
            raise ValueError(
                "Sensor Tower MVP supports allowed_genres=['Puzzle', 'Tabletop'] only"
            )
        if self.sensor_tower_api_url is not None and not self.sensor_tower_api_url.strip():
            raise ValueError("Sensor Tower API base URL is not configured")
        if self.sensor_tower_timeout_seconds <= 0:
            raise ValueError("sensor_tower_timeout_seconds must be positive")
        return self

    @field_validator("sensor_tower_metadata_fields", mode="before")
    @classmethod
    def _parse_metadata_fields(cls, value: object) -> object:
        if isinstance(value, str):
            return _parse_metadata_fields_environment_value(value)
        return value

    @field_validator("feishu_api_base_url")
    @classmethod
    def _validate_feishu_api_base_url(cls, value: str) -> str:
        return validate_feishu_api_base_url(value)

    @field_validator("feishu_app_id", "feishu_bitable_table_id", "feishu_bitable_view_id")
    @classmethod
    def _validate_optional_feishu_text(cls, value: object) -> object:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("configured Feishu text settings must be strings")
        cleaned = value.strip()
        return cleaned or None

    @field_validator("feishu_app_secret", "feishu_bitable_app_token", mode="before")
    @classmethod
    def _validate_optional_feishu_secret(cls, value: object) -> object:
        if value is None:
            return None
        raw_value = value.get_secret_value() if isinstance(value, SecretStr) else value
        if not isinstance(raw_value, str):
            raise ValueError("configured Feishu secret settings must be strings")
        cleaned = raw_value.strip()
        return cleaned or None

    @field_validator("feishu_timeout_seconds", mode="before")
    @classmethod
    def _validate_feishu_timeout(cls, value: object) -> float:
        if isinstance(value, bool):
            raise ValueError("feishu_timeout_seconds must be positive and finite")
        try:
            numeric_value = float(value)  # type: ignore[arg-type]
        except (TypeError, ValueError) as error:
            raise ValueError("feishu_timeout_seconds must be positive and finite") from error
        if not math.isfinite(numeric_value) or numeric_value <= 0:
            raise ValueError("feishu_timeout_seconds must be positive and finite")
        return numeric_value

    @model_validator(mode="after")
    def _validate_feishu_target_ids(self) -> AppConfig:
        if self.feishu_bitable_table_id is not None and not self.feishu_bitable_table_id.startswith(
            "tbl"
        ):
            raise ValueError("Feishu Bitable table_id must begin with tbl")
        if self.feishu_bitable_view_id is not None and not self.feishu_bitable_view_id.startswith(
            "vew"
        ):
            raise ValueError("Feishu Bitable view_id must begin with vew")
        return self

    @field_serializer(
        "feishu_v2_decision_table_id",
        "feishu_v2_monthly_history_table_id",
        "feishu_v2_subgenre_fit_table_id",
        "feishu_v2_representative_game_table_id",
        "feishu_v2_metric_data_quality_table_id",
        "feishu_v2_role_view_ids",
        "feishu_v2_presentation_url",
        "feishu_v2_chat_ids",
    )
    def _serialize_v2_sensitive_value(self, value: object) -> str | None:
        return "<configured>" if value is not None else None

    @property
    def sensor_tower_request_config(self) -> SensorTowerRequestConfig:
        """Return validated request-boundary settings."""

        return SensorTowerRequestConfig(
            endpoint_path=self.sensor_tower_endpoint_path,
            category=self.sensor_tower_category,
            country=self.sensor_tower_country,
            device_type=self.sensor_tower_device_type,
            custom_tags_mode=self.sensor_tower_custom_tags_mode,
            data_model=self.sensor_tower_data_model,
            filter_field_name=self.sensor_tower_filter_field_name,
            filter_global=self.sensor_tower_filter_global,
            filter_exclude=self.sensor_tower_filter_exclude,
        )

    @property
    def sensor_tower_selection_config(self) -> SensorTowerSelectionConfig:
        """Return validated local market selection settings."""

        return SensorTowerSelectionConfig(
            api_limit=self.sensor_tower_api_limit,
            final_top_n=self.sensor_tower_final_top_n,
            allowed_genres=self.sensor_tower_allowed_genres,
            exclude_china_revenue_market=self.sensor_tower_exclude_china_revenue_market,
            scope_name=self.sensor_tower_scope_name,
        )

    @property
    def sensor_tower_metadata_config(self) -> SensorTowerMetadataRequestConfig:
        """Return validated metadata endpoint, batching, retry, and pacing settings."""

        return SensorTowerMetadataRequestConfig(
            endpoint_path=self.sensor_tower_metadata_endpoint_path,
            batch_size=self.sensor_tower_metadata_batch_size,
            app_id_type=self.sensor_tower_metadata_app_id_type,
            fields=self.sensor_tower_metadata_fields,
            max_retries=self.sensor_tower_metadata_max_retries,
            retry_delay_seconds=self.sensor_tower_metadata_retry_delay_seconds,
            batch_delay_seconds=self.sensor_tower_metadata_batch_delay_seconds,
        )

    @property
    def sensor_tower_client_config(self) -> SensorTowerClientConfig:
        """Return the validated client settings, including the configured token."""

        if self.sensor_tower_auth_token is None:
            raise SensorTowerConfigurationError("APP_SENSOR_TOWER_AUTH_TOKEN is not configured")
        return SensorTowerClientConfig(
            base_url=self.sensor_tower_api_url or DEFAULT_SENSOR_TOWER_BASE_URL,
            endpoint_path=self.sensor_tower_endpoint_path,
            metadata_endpoint_path=self.sensor_tower_metadata_endpoint_path,
            auth_token=self.sensor_tower_auth_token,
            timeout=self.sensor_tower_timeout_seconds,
        )

    @property
    def feishu_client_config(self) -> FeishuClientConfig:
        """Return required settings for a real Feishu field inspection."""

        if self.feishu_app_id is None:
            raise FeishuConfigurationError("APP_FEISHU_APP_ID is not configured")
        if self.feishu_app_secret is None:
            raise FeishuConfigurationError("APP_FEISHU_APP_SECRET is not configured")
        if self.feishu_bitable_app_token is None:
            raise FeishuConfigurationError("APP_FEISHU_BITABLE_APP_TOKEN is not configured")
        if self.feishu_bitable_table_id is None:
            raise FeishuConfigurationError("APP_FEISHU_BITABLE_TABLE_ID is not configured")
        try:
            return FeishuClientConfig(
                base_url=self.feishu_api_base_url,
                app_id=self.feishu_app_id,
                app_secret=self.feishu_app_secret,
                bitable_app_token=self.feishu_bitable_app_token,
                bitable_table_id=self.feishu_bitable_table_id,
                bitable_view_id=self.feishu_bitable_view_id,
                timeout_seconds=self.feishu_timeout_seconds,
            )
        except ValueError:
            raise FeishuConfigurationError("Feishu inspection configuration is invalid") from None

    def build_feishu_v2_delivery_config(self) -> FeishuV2DeliveryConfig:
        """Build complete V2 settings only for a config-aware delivery operation."""

        try:
            return FeishuV2DeliveryConfig.from_values(
                decision_table_id=self.feishu_v2_decision_table_id,
                monthly_history_table_id=self.feishu_v2_monthly_history_table_id,
                subgenre_fit_table_id=self.feishu_v2_subgenre_fit_table_id,
                representative_game_table_id=self.feishu_v2_representative_game_table_id,
                metric_data_quality_table_id=self.feishu_v2_metric_data_quality_table_id,
                role_view_ids=self.feishu_v2_role_view_ids,
                presentation_url=self.feishu_v2_presentation_url,
                chat_ids=self.feishu_v2_chat_ids,
                write_batch_size=(
                    FEISHU_V2_WRITE_BATCH_SIZE_DEFAULT
                    if self.feishu_v2_write_batch_size is None
                    else self.feishu_v2_write_batch_size
                ),
                app_id=self.feishu_app_id,
                app_secret=self.feishu_app_secret,
                bitable_app_token=self.feishu_bitable_app_token,
                api_base_url=self.feishu_api_base_url,
                timeout_seconds=self.feishu_timeout_seconds,
            )
        except (FeishuConfigurationError, TypeError, ValueError):
            raise FeishuConfigurationError("Feishu V2 delivery configuration is invalid") from None

    @property
    def feishu_v2_delivery_config(self) -> FeishuV2DeliveryConfig:
        """Return the complete V2 configuration for a live/dry-run operation."""

        return self.build_feishu_v2_delivery_config()

    def build_sensor_tower_market_request(
        self,
        observation_date: Date,
        *,
        end_date: Date | None = None,
    ) -> SensorTowerMarketRequest:
        """Build request and selection settings from this AppConfig once."""

        return SensorTowerMarketRequest.from_config(
            observation_date,
            end_date=end_date,
            request_config=self.sensor_tower_request_config,
            selection_config=self.sensor_tower_selection_config,
        )


def _resolve_config_path(
    config_path: str | Path | None,
    environ: Mapping[str, str],
) -> Path | None:
    if config_path is not None:
        return Path(config_path)

    environment_path = environ.get("APP_CONFIG_FILE")
    if environment_path:
        return Path(environment_path)

    if DEFAULT_CONFIG_PATH.is_file():
        return DEFAULT_CONFIG_PATH
    return None


def _load_yaml_values(config_path: Path | None) -> dict[str, Any]:
    if config_path is None:
        return {}

    with config_path.open("r", encoding="utf-8") as config_file:
        values: Any = yaml.safe_load(config_file)

    if values is None:
        return {}
    if not isinstance(values, dict):
        raise ValueError("YAML configuration must contain a top-level mapping")
    return {str(key): value for key, value in values.items()}


def _environment_values(environ: Mapping[str, str]) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for environment_name, field_name in _ENVIRONMENT_VARIABLES.items():
        if environment_name not in environ:
            continue
        value = environ[environment_name]
        if field_name == "sensor_tower_allowed_genres":
            values[field_name] = _parse_allowed_genres_environment_value(value)
        elif field_name == "sensor_tower_metadata_fields":
            values[field_name] = _parse_metadata_fields_environment_value(value)
        else:
            values[field_name] = value
    return values


def _dotenv_values() -> dict[str, Any]:
    """Read only supported ``APP_*`` settings from the local .env file."""

    raw_values = {
        key: value
        for key, value in dotenv_values(".env").items()
        if key in _ENVIRONMENT_VARIABLES and value is not None
    }
    return _environment_values(raw_values)


def _parse_allowed_genres_environment_value(value: str) -> list[str]:
    """Normalize JSON or comma-separated genre values for Pydantic."""

    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        parsed = [item.strip() for item in value.split(",")]

    if not isinstance(parsed, list):
        raise ValueError("APP_SENSOR_TOWER_ALLOWED_GENRES must be a JSON array or CSV list")
    return [item for item in parsed if isinstance(item, str)]


def _parse_metadata_fields_environment_value(value: str) -> list[str]:
    """Normalize JSON or comma-separated metadata fields for Pydantic."""

    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        parsed = [item.strip() for item in value.split(",")]

    if not isinstance(parsed, list):
        raise ValueError("APP_SENSOR_TOWER_METADATA_FIELDS must be a JSON array or CSV list")
    return [item for item in parsed if isinstance(item, str)]


def load_config(
    config_path: str | Path | None = None,
    *,
    environ: Mapping[str, str] | None = None,
) -> AppConfig:
    """Load optional YAML settings and apply environment overrides.

    Explicit function arguments select the YAML file. Otherwise
    ``APP_CONFIG_FILE`` is used when set, followed by the optional
    ``configs/app.yaml`` file. Environment variables have precedence over YAML.
    """

    environment = os.environ if environ is None else environ
    resolved_path = _resolve_config_path(config_path, environment)
    values = _load_yaml_values(resolved_path)
    values.update(_dotenv_values())
    values.update(_environment_values(environment))
    return AppConfig.model_validate(values)
