"""Ядро LLM-ассистента."""

import time


class Assistant:
    """Базовый ассистент: пока отвечает заглушкой.

    Позже сюда заводится реальная логика: вызов Ollama API,
    измерение TTFT и обработка контекста диалога.
    """

    def __init__(self, name: str = "py_llm"):
        self.name = name

    def answer(self, question: str) -> dict:
        """Возвращает ответ в виде структуры с метриками.

        Формат ответа:
            {
                "response": str,   # текст ответа
                "ttft": float,     # time to first token, секунды
            }
        """
        start = time.perf_counter()

        # --- ЗАГЛУШКА: реальная логика появится здесь ---
        response = f"Привет! Ты спросил: {question}"

        ttft = time.perf_counter() - start
        return {"response": response, "ttft": ttft}
