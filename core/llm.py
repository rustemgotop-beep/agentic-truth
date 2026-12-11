"""Клиент модели. При недоступности сети каждый узел явно выбирает локальный режим."""
from functools import lru_cache
from langchain_core.runnables import RunnableLambda
from core.config import config


def _unavailable(_):
    raise RuntimeError("Модель недоступна. Используется локальный режим.")


@lru_cache(maxsize=1)
def _client(credentials, scope, model, base_url, verify, ca_file):
    from langchain_gigachat.chat_models import GigaChat
    return GigaChat(
        credentials=credentials, scope=scope, model=model, base_url=base_url,
        verify_ssl_certs=verify, temperature=0.1, timeout=90.0,
        **({"ca_bundle_file": ca_file} if ca_file else {}),
    )


def get_gigachat_llm(temperature: float = 0.1):
    if config.gigachat_credentials:
        try:
            client = _client(config.gigachat_credentials, config.gigachat_scope or "GIGACHAT_API_PERS",
                             config.gigachat_model, config.gigachat_base_url, config.verify_ssl_certs,
                             getattr(config, "ca_bundle_file", ""))
            # Копия сохраняет уже открытый клиент SDK и не меняет температуру других ролей.
            return client if temperature == 0.1 else client.model_copy(update={"temperature": temperature})
        except Exception as error:
            print(f"Клиент GigaChat недоступен ({type(error).__name__}).")
    return RunnableLambda(_unavailable)


get_llm = get_gigachat_llm
