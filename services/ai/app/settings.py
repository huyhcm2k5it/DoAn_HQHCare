from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AI_")

    docs_enabled: bool = True
    rules_version: str = ""
    faq_version: str = ""
    faq_preview: bool = False
    encoder_version: str = ""
    intent_version: str = ""
    specialty_research_enabled: bool = False
    specialty_version: str = ""
    specialty_symptoms_enabled: bool = False
    facility_code: str = ""
    facility_name: str = ""
    identity_url: str = ""
    catalog_url: str = ""
    appointment_url: str = ""
