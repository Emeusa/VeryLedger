from pydantic_settings import BaseSettings, DotEnvSettingsSource, EnvSettingsSource, SettingsConfigDict
from pydantic import field_validator, PostgresDsn
from typing import Any, List, Optional
import secrets


class CommaSeparatedListEnvSource(EnvSettingsSource):
    def prepare_field_value(self, field_name: str, field: Any, value: Any, value_is_complex: bool) -> Any:
        if field_name in {
            'allowed_origins',
            'allowed_file_types',
            'practice_test_account_emails',
            'practice_test_account_user_ids',
        } and isinstance(value, str):
            return value
        return super().prepare_field_value(field_name, field, value, value_is_complex)


class CommaSeparatedListDotEnvSource(DotEnvSettingsSource):
    def prepare_field_value(self, field_name: str, field: Any, value: Any, value_is_complex: bool) -> Any:
        if field_name in {
            'allowed_origins',
            'allowed_file_types',
            'practice_test_account_emails',
            'practice_test_account_user_ids',
        } and isinstance(value, str):
            return value
        return super().prepare_field_value(field_name, field, value, value_is_complex)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file='.env',
        env_file_encoding='utf-8',
        case_sensitive=False
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings,
        env_settings,
        dotenv_settings,
        file_secret_settings,
    ):
        return (
            init_settings,
            CommaSeparatedListEnvSource(settings_cls),
            CommaSeparatedListDotEnvSource(settings_cls),
            file_secret_settings,
        )

    # Application
    app_name: str = 'VeryLedger'
    app_env: str = 'development'
    debug: bool = False
    secret_key: str = secrets.token_urlsafe(32)
    allowed_origins: List[str] = ['http://localhost:3000']
    api_v1_prefix: str = '/api/v1'
    practice_test_account_emails: List[str] = ['emediongpet42@gmail.com']
    practice_test_account_user_ids: List[str] = [
        'ef8889be-f7d2-41d1-8190-d9436d9cc121'
    ]

    # Database
    database_url: str
    database_pool_size: int = 10
    database_max_overflow: int = 20

    # Redis
    redis_url: str = 'redis://localhost:6379/0'
    rate_limit_storage_url: Optional[str] = None
    upstash_redis_rest_url: Optional[str] = None
    upstash_redis_rest_token: Optional[str] = None

    # Storage
    storage_provider: str = 'r2'
    storage_bucket_name: str
    storage_access_key: str
    storage_secret_key: str
    storage_endpoint_url: str
    storage_region: str = 'auto'

    # Supabase
    supabase_url: str
    supabase_anon_key: str
    supabase_service_key: str

    # Paystack
    paystack_secret_key: str
    paystack_public_key: str
    paystack_business_plan_code: str = ''
    paystack_practice_plan_code: str = ''
    paystack_webhook_secret: str = ''
    frontend_url: str = 'http://localhost:3000'

    # File handling
    max_file_size_mb: int = 10
    statement_file_ttl_hours: int = 24
    allowed_file_types: List[str] = [
        'application/pdf',
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    ]

    # Celery
    celery_broker_url: str = 'redis://localhost:6379/1'
    celery_result_backend: str = 'redis://localhost:6379/2'

    # Monitoring
    sentry_dsn: Optional[str] = None
    security_log_salt: Optional[str] = None

    # Bot protection
    turnstile_secret_key: Optional[str] = None

    # Email
    resend_api_key: Optional[str] = None
    from_email: str = 'noreply@veryledger.com'

    @field_validator('allowed_origins', mode='before')
    @classmethod
    def parse_origins(cls, v):
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(',')]
        return v

    @field_validator('allowed_file_types', mode='before')
    @classmethod
    def parse_file_types(cls, v):
        if isinstance(v, str):
            return [ft.strip() for ft in v.split(',')]
        return v

    @field_validator('practice_test_account_emails', mode='before')
    @classmethod
    def parse_practice_test_account_emails(cls, v):
        if isinstance(v, str):
            return [
                email.strip().lower()
                for email in v.split(',')
                if email.strip()
            ]
        return v

    @field_validator('practice_test_account_user_ids', mode='before')
    @classmethod
    def parse_practice_test_account_user_ids(cls, v):
        if isinstance(v, str):
            return [
                user_id.strip().lower()
                for user_id in v.split(',')
                if user_id.strip()
            ]
        return v

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.app_env == 'production'

    @property
    def is_development(self) -> bool:
        return self.app_env == 'development'


# Single instance used throughout the application
settings = Settings()
