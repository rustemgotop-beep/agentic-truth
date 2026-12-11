"""Клиент модели. При недоступности сети каждый узел явно выбирает локальный режим."""
from langchain_core.runnables import RunnableLambda
from core.config import config


def _unavailable(_):
    raise RuntimeError("Модель недоступна. Используется локальный режим.")


def get_gigachat_llm(temperature: float = 0.1):
    if config.gigachat_credentials:
        try:
            from langchain_gigachat.chat_models import GigaChat
            return GigaChat(
                credentials=config.gigachat_credentials,
                verify_ssl_certs=config.verify_ssl_certs,
                scope=config.gigachat_scope or "GIGACHAT_API_PERS",
                model=config.gigachat_model,
                base_url=config.gigachat_base_url,
                temperature=temperature,
                timeout=30.0,
                **({"ca_bundle_file": config.ca_bundle_file} if getattr(config, "ca_bundle_file", "") else {}),
            )
        except Exception as error:
            print(f"Клиент GigaChat недоступен ({type(error).__name__}).")
    return RunnableLambda(_unavailable)


get_llm = get_gigachat_llm
