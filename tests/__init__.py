"""Изолируем тесты пакета от локальной базы и ключей разработчика."""
import os

os.environ.update(QDRANT_PATH=":memory:", GIGACHAT_CREDENTIALS="", TAVILY_API_KEY="",
                  LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false")
