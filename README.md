# llm_chat

A new Flutter project.

## Getting Started

This project is a starting point for a Flutter application.

A few resources to get you started if this is your first Flutter project:

- [Learn Flutter](https://docs.flutter.dev/get-started/learn-flutter)
- [Write your first Flutter app](https://docs.flutter.dev/get-started/codelab)
- [Flutter learning resources](https://docs.flutter.dev/reference/learning-resources)

For help getting started with Flutter development, view the
[online documentation](https://docs.flutter.dev/), which offers tutorials,
samples, guidance on mobile development, and a full API reference.

## Python LLM Core (py_llm)

Модуль на Python внутри мультистекового репозитория (Flutter + Python).

- **Изоляция CI:** пайплайн запускается только при изменениях в папке py_llm/ (через paths: [ "py_llm/**" ]).
- **Автотесты:** pytest (smoke-тест).
- **Качество кода:** ruff для линтинга.
- **CI/CD:** GitHub Actions, рантайм Ubuntu, Python 3.11.
- **Практичность:** весь цикл (правка → коммит → статус) выполняется с мобильного устройства (Termux).
