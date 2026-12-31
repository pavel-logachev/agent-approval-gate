# agent-approval-gate

*English version: [README.en.md](README.en.md)*

67-строчный модуль проверки согласования исходящих черновиков на Python / FastAPI (`agent_approval_gate/approvals.py`) для систем, в которых с одной базой работают ИИ-агенты, фоновые скрипты и человек.

Модуль вынесен из боевой AI-Native CRM (FastAPI + PostgreSQL 16 + React 19) как чистый переиспользуемый паттерн без привязки к конкретной ORM.

## Какие четыре проблемы закрывает

1. **Подделка согласования агентом.** Поля фиксации `SEAL` (`approvedBy`, `approvedSha256`, `approvedAt`) вырезаются из входящего payload до вызова `seal()`, а `actor == "crm-ui"` сервер выставляет только по cookie-сессии браузера. Даже если агент передаст `status="APPROVED"`, поля фиксации останутся `None`, и отправщик не возьмет черновик в работу.
2. **Подмена текста после одобрения.** При нажатии «Согласовать» вычисляется `SHA-256` от тройки `(channel, recipient, body)`. Любая правка любого поля из `SIGNED` (`channel`, `recipient`, `body`, `leadId`, `filePath`) сбрасывает отпечаток и возвращает черновик в `PENDING`.
3. **Протухшая вкладка браузера.** `check_version()` и `check_move()` отдают `409 Conflict`, если старая вкладка пытается вернуть к жизни отклоненный/отправленный черновик или перезаписать уже обновленный и одобренный текст.
4. **Двойной клик.** Повторный клик в пределах `DOUBLE_CLICK` (10 минут) по тому же отпечатку не создает ложное второе событие согласования.

## Как встроить в свой эндпоинт

```python
from agent_approval_gate import SEAL, check_version, seal

# 1. Вырезать поля печати из входящего JSON (или запретить их в Pydantic/MCP inputSchema)
clean_payload = {k: v for k, v in raw_payload.items() if k not in SEAL}

# 2. Проверить оптимистичную блокировку старой вкладки
if expected_updated_at is not None:
    check_version(old_row, expected_updated_at)

# 3. Применить правила согласования: actor определяет сервер (cookie браузера vs bearer-токен агента)
merged = {**old_row, **clean_payload}
seal(actor=current_actor, old=old_row, payload=clean_payload, data=merged)
```

Перед реальной отправкой воркер сверяет два условия: `row["status"] == "APPROVED"` и `row["approvedSha256"] == fingerprint(row)`.

## Запуск тестов

```bash
pip install -e ".[dev]"
pytest -v
```

В `tests/test_approvals.py` 11 тестов на все пограничные сценарии (попытка агента подделать одобрение, правка текста/адресата после согласования, даблклик, старая вкладка, необратимость `SENT`, сохранение отпечатка при переходе `APPROVED -> SENT`).

## Контекст и автор

Этот модуль взят из архитектуры [AI-Native CRM с агентами](https://logachev.net/journal/ai-native-crm-s-agentami/). Другие проекты, открытый код и живые демо – на [logachev.net/projects/](https://logachev.net/projects/).

Лицензия: MIT.
