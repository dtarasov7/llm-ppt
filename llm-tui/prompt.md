Нужно разработать законченный TUI-клиент для общения с локальными LLM.

# 1. Общая цель

Создать инженерный терминальный клиент для локальных LLM, предназначенный прежде всего для:

- разработки и модификации Python-кода;
- разработки и модификации Bash-скриптов;
- разработки и модификации Ansible;
- анализа существующего кода;
- code review;
- проектирования архитектуры решений;
- Linux/SRE/DevOps-задач;
- анализа логов;
- поиска причин ошибок;
- анализа конфигураций;
- задач информационной безопасности;
- технического troubleshooting.

Это должен быть рабочий инструмент для повседневной инженерной работы, а не демонстрационный chatbot.

---

# 2. Основные технические ограничения

Приложение должно:

- работать на Python 3.8;
- состоять из одного исполняемого Python-файла, например `llm_tui.py`;
- по возможности использовать только стандартную библиотеку Python;
- использовать `curses` для TUI;
- использовать стандартную библиотеку для HTTP (`urllib.request`, `http.client` или эквивалент);
- не требовать `requests`, `prompt_toolkit`, `textual`, `rich` и подобных внешних библиотек;
- не использовать async-framework;
- выполнять сетевые запросы и streaming в отдельном worker thread;
- не блокировать curses UI во время генерации;
- корректно работать с Unicode/UTF-8;
- корректно работать при изменении размера терминала;
- быть пригодным для длительного интерактивного использования.

Совместимость с Python 3.8 обязательна.

Не использовать синтаксис и API более новых версий Python.

---

# 3. Поддерживаемые backend

Нужно сразу поддержать минимум:

1. `llama.cpp / llama-server`
2. `vLLM`

Оба backend используют OpenAI-compatible Chat Completions API:

```text
POST /v1/chat/completions
```

Основная логика TUI не должна зависеть напрямую от конкретного backend.

Реализовать общий backend interface примерно такого смысла:

```python
class Backend:
    def health(self):
        ...

    def list_models(self):
        ...

    def get_context_size(self):
        ...

    def count_tokens(self, messages):
        ...

    def chat_stream(self, messages, parameters, stop_event):
        ...
```

Предпочтительная архитектура:

```python
class OpenAICompatibleBackend(Backend):
    ...

class LlamaCppBackend(OpenAICompatibleBackend):
    ...

class VLLMBackend(OpenAICompatibleBackend):
    ...
```

Общий код OpenAI-compatible API не дублировать.

Backend-specific особенности должны быть инкапсулированы внутри соответствующих классов.

---

# 4. Конфигурация backend

В начале файла должна быть простая секция конфигурации, которую пользователь может редактировать вручную.

Например:

```python
BACKENDS = {
    "llama-local": {
        "type": "llama.cpp",
        "url": "http://192.168.1.44:12345",
        "api_key": None,
        "model": "Qwen3.6-35B-A3B-UD",
        "context_size": "auto",
    },

    "vllm-main": {
        "type": "vllm",
        "url": "http://192.168.1.50:8000",
        "api_key": None,
        "model": None,
        "context_size": "auto",
    },
}
```

Поддержать:

- несколько backend;
- переключение backend во время работы;
- разные модели;
- API key;
- пользовательский override размера context window;
- автоматическое определение context size;
- fallback на ручное значение.

Размер context window нельзя hardcode'ить.

Нельзя исходить из предположения, что context всегда 96k.

Модель/backend может иметь:

- 32k;
- 64k;
- 96k;
- 128k;
- 256k;
- или любой другой размер.

Алгоритм:

1. попытаться определить context size автоматически;
2. если backend это надёжно предоставляет — использовать это значение;
3. если определить автоматически невозможно, использовать configured override;
4. если стоит `auto`, а определить значение нельзя — явно сообщить пользователю, что максимальный context неизвестен;
5. никогда не придумывать значение.

---

# 5. Основной интерфейс

Экран должен состоять минимум из двух основных окон, расположенных друг под другом.

Пример:

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│ Backend: llama-local | Model: Qwen... | Role: linux | CTX 21k/96k         │
├─────────────────────────────────────────────────────────────────────────────┤
│ YOU 12:31                                                                   │
│ Проанализируй @errorlog                                                     │
│                                                                             │
│ ASSISTANT 12:31                                                             │
│ ...                                                                         │
│                                                                             │
│                                                                    [scroll] │
├────────────────────────────── Input ─────────────────────────────────────────┤
│ Проверь теперь @nginx_config и сравни с предыдущей ошибкой_                 │
│                                                                             │
├─────────────────────────────────────────────────────────────────────────────┤
│ Ctrl+Enter Send | PgUp/PgDn Scroll | F1 Help | F2 Role | F3 Sessions ...  │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

# 6. Верхнее окно — transcript

Верхнее окно должно отображать весь текущий диалог.

Типы сообщений:

- user;
- assistant;
- system notifications;
- warnings;
- errors;
- backend events.

Поддержать:

- PgUp/PgDn;
- Home/End;
- word wrapping;
- Unicode;
- длинные ответы;
- code blocks;
- terminal resize;
- scroll position.

Если пользователь находится внизу transcript, streaming response должен автоматически прокручиваться вниз.

Если пользователь вручную прокрутил вверх, поступающие токены не должны постоянно возвращать его вниз.

Весь transcript должен оставаться доступным даже если часть старых сообщений уже исключена из активного LLM context.

---

# 7. Нижнее окно — редактор запроса

Нижнее окно должно быть полноценным многострочным текстовым редактором.

Поддержать:

- Left/Right;
- Up/Down;
- Home/End;
- Backspace;
- Delete;
- Enter;
- перенос строк;
- многострочный input;
- горизонтальную/вертикальную навигацию;
- scrolling внутри input;
- вставку текста;
- редактирование ранее введённых запросов.

Отправка сообщения:

```text
Ctrl+Enter
```

Если терминал/curses не позволяет надёжно отличать Ctrl+Enter от обычного Enter, предусмотреть альтернативную клавишу, например:

```text
Ctrl+G
```

и отображать реальную клавишу отправки в status/help.

Обычный Enter должен создавать новую строку.

---

# 8. История введённых запросов

Отдельно от transcript хранить историю user input.

Горячие клавиши:

```text
Ctrl+P    предыдущий запрос
Ctrl+N    следующий запрос
```

Выбранный запрос должен загружаться обратно в editor и быть полностью редактируемым.

История input относится к текущей session.

---

# 9. Slash-команды

Приложение должно иметь slash-команды.

Slash command распознаётся только если первый non-whitespace символ input — `/`.

Например:

```text
/system linux
```

это команда.

А:

```text
Проверь URL /system/test и объясни ошибку
```

это обычный prompt и должен быть отправлен модели.

Slash-команды никогда не отправлять LLM.

Для parsing arguments использовать `shlex.split()` или эквивалентное безопасное решение.

Поддержать quoted paths:

```text
/load "/home/user/My Logs/error log.txt" nginx
```

---

# 10. Универсальные сокращения slash-команд

Это обязательное требование.

Все slash-команды должны поддерживать сокращённый ввод имени команды.

Сокращение работает по принципу:

```text
unique prefix matching
```

Пользователь может ввести столько начальных символов команды, сколько достаточно для её однозначного определения.

Это должно работать для ВСЕХ зарегистрированных команд.

Не создавать hardcoded aliases.

Не делать вручную:

```python
ALIASES = {
    "sys": "system",
    "s": "system",
}
```

Сокращение должно вычисляться динамически из command registry.

---

## 10.1. Пример

Если существуют:

```text
/system
/status
/stop
/files
/find
/reload
/retry
```

то:

```text
/sys
```

однозначно соответствует:

```text
/system
```

и должна выполниться команда `/system`.

Если пользователь вводит:

```text
/st
```

а существуют:

```text
/status
/stop
```

команда неоднозначна.

Ничего выполнять нельзя.

Показать сообщение:

```text
Ambiguous command: /st

Possible commands:
  /status
  /stop

Type more characters to disambiguate.
```

Если пользователь вводит:

```text
/sto
```

и это соответствует только `/stop`, выполнить `/stop`.

---

# 11. Правило exact match

Точное имя команды всегда имеет приоритет над prefix matching.

Например существуют:

```text
/model
/models
```

Тогда:

```text
/model
```

всегда выполняет `/model`.

Но:

```text
/mo
```

должна быть неоднозначна.

---

# 12. Алгоритм command resolver

Реализовать отдельную unit-testable функцию.

Концептуально:

```python
def resolve_command(typed_name, commands):
    if typed_name in commands:
        return commands[typed_name]

    matches = [
        command
        for name, command in commands.items()
        if name.startswith(typed_name)
    ]

    if len(matches) == 1:
        return matches[0]

    if len(matches) == 0:
        raise UnknownCommand(...)

    raise AmbiguousCommand(...)
```

Command resolver не должен зависеть от curses.

---

# 13. Поведение при неоднозначной команде

Если команда неоднозначна:

- ничего не выполнять;
- не отправлять input модели;
- не очищать поле ввода;
- показать список подходящих команд;
- оставить исходный текст в editor;
- оставить cursor в удобной позиции, желательно в конце command prefix.

Например пользователь ввёл:

```text
/re
```

и существуют:

```text
/reload
/retry
```

Показать:

```text
Ambiguous command: /re

Possible commands:
  /reload
  /retry
```

Input `/re` сохранить.

Пользователь дописывает:

```text
/rel
```

и выполняется `/reload`.

---

# 14. Аргументы сокращённых команд

Prefix matching касается только имени команды.

Все аргументы сохраняются.

Например:

```text
/sys python
```

если `sys` однозначно соответствует `system`, эквивалентно:

```text
/system python
```

Если:

```text
/rel nginx
```

однозначно соответствует `/reload`, это эквивалентно:

```text
/reload nginx
```

Quoted arguments также должны работать.

---

# 15. Command registry

Все команды зарегистрировать в едином registry.

Например:

```python
Command(
    name="system",
    handler=cmd_system,
    usage="/system [role]",
    description="Show or change system role",
)
```

Registry должен быть единственным источником информации для:

- command execution;
- unique prefix resolution;
- ambiguity reporting;
- `/help`;
- Tab completion.

Не хранить отдельные вручную синхронизируемые списки команд.

---

# 16. Tab completion

Реализовать Tab completion как минимум для slash-команд.

При:

```text
/rel<Tab>
```

если существует только:

```text
/reload
```

автоматически дополнить до:

```text
/reload
```

Если вариантов несколько:

```text
/re<Tab>
```

при наличии:

```text
/reload
/retry
```

показать оба варианта и не выбирать один произвольно.

Желательно также поддержать completion для:

- system role names;
- backend names;
- model names;
- aliases загруженных файлов.

Tab completion должна использовать тот же command registry и тот же resolver logic.

---

# 17. Базовые slash-команды

Реализовать минимум следующие команды.

## Help

```text
/help
```

Показать help, автоматически построенный из command registry.

---

## New session

```text
/new [name]
```

Создать новый диалог.

Если текущий диалог непустой, сначала сохранить его в archive.

---

## Clear

```text
/clear
```

Очистить текущую session и активный LLM context.

Перед очисткой непустой conversation сохранить в archive.

---

## Archive

```text
/archive [name]
```

Явно сохранить текущую session в archive.

---

## Sessions

```text
/sessions
```

Показать архивированные диалоги.

---

## Open

```text
/open ID
```

Загрузить предыдущий диалог из archive и продолжить работу с ним.

---

## System

```text
/system [NAME]
```

Без аргумента показать доступные system prompts.

С аргументом переключить system prompt.

Например:

```text
/system python
```

или сокращённо, если однозначно:

```text
/sys python
```

---

## Backend

```text
/backend [NAME]
```

Без аргумента показать configured backends.

С аргументом переключить backend.

---

## Model

```text
/model [NAME]
```

Показать или выбрать model.

Если backend предоставляет `/v1/models`, использовать его.

---

## Load

```text
/load PATH [alias]
```

Загрузить текстовый файл в source manager.

---

## Reload

```text
/reload ALIAS
```

Перечитать source с диска.

---

## Files

```text
/files
```

Показать загруженные sources.

---

## Unload

```text
/unload ALIAS
```

Удалить source из current session.

---

## Context

```text
/context
```

Показать подробную информацию об active context.

---

## Save

```text
/save [PATH]
```

Сохранить последний assistant response.

---

## Code

```text
/code [N] [PATH]
```

Сохранить fenced code block из последнего assistant response.

---

## Search

```text
/search TEXT
```

Поиск по текущему transcript.

---

## Sampling

```text
/sampling
```

или:

```text
/sampling server
/sampling reset
/sampling temp 0.6
/sampling top_p 0.95
/sampling top_k 20
/sampling min_p 0.0
/sampling presence_penalty 1.5
/sampling max_tokens 8192
```

---

## Thinking

```text
/thinking
/thinking auto
/thinking on
/thinking off
```

---

## Retry

```text
/retry
```

Повторить последний пользовательский запрос.

---

## Stop

```text
/stop
```

Остановить текущую generation.

---

## Quit

```text
/quit
```

Сохранить состояние и завершить приложение.

---

# 18. System prompts

Встроить качественные system prompts как минимум для следующих ролей:

```text
general
architect
security
python
bash
linux
ansible
devops
sre
network
database
code-review
troubleshooter
log-analyzer
performance
```

System prompts хранить внутри Python-файла в понятном словаре.

---

# 19. System prompt: architect

Роль senior system/software architect.

Должен:

- анализировать требования;
- выявлять assumptions;
- отмечать неизвестные данные;
- предлагать несколько вариантов решения;
- описывать trade-offs;
- учитывать reliability;
- scalability;
- security;
- maintainability;
- observability;
- operations;
- deployment;
- migration path;
- failure modes.

Не выдавать предположения за факты.

---

# 20. System prompt: security

Senior information security engineer.

Должен:

- анализировать attack surface;
- искать security flaws;
- отделять подтвержденные проблемы от гипотез;
- оценивать severity;
- описывать impact;
- предлагать remediation;
- учитывать least privilege;
- secrets management;
- authentication;
- authorization;
- logging/auditing;
- network exposure;
- unsafe defaults.

Не выдумывать уязвимости.

---

# 21. System prompt: python

Senior Python developer.

Если пользователь не указал иначе, считать target:

```text
Python 3.8
```

Учитывать:

- readability;
- maintainability;
- compatibility;
- error handling;
- logging;
- type clarity;
- security;
- edge cases;
- performance;
- standard library;
- backward compatibility.

При модификации существующего кода не переписывать без причины весь файл.

Предпочитать focused changes.

---

# 22. System prompt: bash

Senior Bash/Linux shell engineer.

Учитывать:

- quoting;
- word splitting;
- globbing;
- exit codes;
- pipelines;
- traps;
- temporary files;
- `set -euo pipefail`, когда оправдано;
- portability;
- security;
- unsafe rm/cp/mv;
- privilege handling;
- shellcheck-style issues.

---

# 23. System prompt: ansible

Senior Ansible engineer.

Учитывать:

- idempotency;
- handlers;
- roles;
- variable precedence;
- check mode;
- privilege escalation;
- secrets;
- inventories;
- retries;
- changed_when;
- failed_when;
- proper Ansible modules;
- избегать shell/command без необходимости.

---

# 24. System prompt: linux

Senior Linux administrator.

Ориентироваться на:

- troubleshooting;
- systemd;
- networking;
- storage;
- filesystems;
- memory;
- CPU;
- permissions;
- logs;
- package management;
- services;
- kernel;
- security;
- practical verification commands.

Опасные команды явно помечать.

---

# 25. System prompt: SRE

Ответ при incident/problem анализе желательно строить вокруг:

1. symptom;
2. impact;
3. observed evidence;
4. immediate mitigation;
5. likely root cause;
6. verification;
7. permanent fix;
8. monitoring;
9. prevention.

---

# 26. System prompt: log-analyzer

При анализе логов:

- сохранять chronological order;
- учитывать timestamps;
- искать earliest relevant error;
- отделять root cause от cascading errors;
- искать correlation ID;
- request ID;
- PID/TID;
- host/node;
- transaction ID;
- повторяющиеся patterns;
- цитировать важные log lines;
- не придумывать отсутствующие события.

---

# 27. System prompt: troubleshooter

Использовать примерно такую структуру ответа:

1. Observed facts
2. Unknowns
3. Hypotheses
4. Evidence supporting/refuting hypotheses
5. Verification commands
6. Most likely cause
7. Recommended fix
8. Possible side effects

Не выдавать гипотезу за факт.

---

# 28. Смена system prompt

System role и session history должны быть независимы.

При:

```text
/system python
```

не очищать conversation автоматически.

В transcript добавить:

```text
SYSTEM ROLE CHANGED: linux -> python
```

Следующий LLM request должен использовать новый system prompt вместе с текущим active context.

---

# 29. Работа с файлами

Пользователь должен иметь возможность загрузить текстовый файл:

```text
/load /var/log/nginx/error.log nginxlog
```

Файл хранится как named source.

После `/load` файл НЕ должен автоматически включаться в каждый последующий prompt.

Пользователь должен явно сослаться на source:

```text
Проанализируй @nginxlog
```

---

# 30. File references

Поддержать:

```text
@alias
```

и желательно line ranges:

```text
@alias#L100-L250
```

При построении request преобразовывать это примерно в:

```text
<source name="nginxlog"
        path="/var/log/nginx/error.log"
        lines="100-250">
...
</source>
```

Source content относится только к текущему запросу, если пользователь снова явно на него не сослался.

---

# 31. Source manager

Для каждого source хранить:

- alias;
- path;
- content;
- size;
- number of lines;
- load timestamp;
- file modification time;
- возможно hash или иной простой change detector.

Команда:

```text
/files
```

должна показывать примерно:

```text
Alias        Lines     Size       Changed     Path
nginxlog     13242     812 KB     yes         /var/log/nginx/error.log
script       420       18 KB      no          /home/user/script.py
```

---

# 32. Reload source

Команда:

```text
/reload nginxlog
```

должна перечитать файл с диска.

Если файл исчез:

- не crash;
- показать понятную ошибку;
- сохранить старую копию source в session, если это разумно.

---

# 33. Большие файлы

Перед вставкой source в prompt оценить/посчитать его token size.

Если source не помещается:

- не пытаться молча отправить request;
- показать понятную ошибку;
- сообщить available token budget;
- предложить использовать line range.

Например:

```text
Source @errorlog requires 54,200 tokens.
Available source budget: 18,450 tokens.

Use a line range, for example:
@errorlog#L1000-L2000
```

---

# 34. История и архив

Хранить user data примерно в:

```text
~/.local/share/llm-tui/
```

При возможности учитывать XDG variables.

Структура:

```text
llm-tui/
├── current.json
├── archive/
│   ├── 20261004-123015-nginx-debug.json
│   └── ...
└── exports/
```

Logging желательно хранить отдельно:

```text
~/.local/state/llm-tui/
```

---

# 35. Session format

Session должна содержать минимум:

```json
{
    "version": 1,
    "id": "...",
    "title": "...",
    "created": "...",
    "updated": "...",
    "backend": "...",
    "model": "...",
    "system_prompt": "...",
    "sampling": {},
    "thinking": "auto",
    "messages": [],
    "sources": {},
    "input_history": []
}
```

Предусмотреть version поля для будущей миграции формата.

---

# 36. Autosave

Current session сохранять автоматически:

- после user message;
- после завершения assistant response;
- после остановленного partial response;
- после смены backend;
- после смены model;
- после смены system prompt;
- после загрузки/удаления source;
- перед quit.

Использовать atomic write:

1. temporary file;
2. flush/fsync, если разумно;
3. `os.replace()`.

Crash не должен легко повреждать current.json.

---

# 37. Transcript и active LLM context — разные сущности

Это важное архитектурное требование.

Не использовать один и тот же список без дополнительной логики одновременно как:

- полный transcript;
- messages, отправляемые LLM.

Архитектурно разделить:

```text
Session / Transcript
ContextManager
TranscriptView
```

Пользователь должен видеть весь диалог.

Модель может получать только ту часть history, которая помещается в context.

---

# 38. Размер context window

Размер context window определяется динамически для текущей пары:

```text
backend + model
```

Нельзя:

```python
MAX_CONTEXT = 96000
```

или любое другое фиксированное число.

Backend должен пытаться получить фактический context size.

Если configured:

```text
context_size = auto
```

использовать autodetection.

Если задано число:

```text
context_size = 131072
```

оно является explicit override/fallback.

---

# 39. Token counting

Использовать точный backend-specific token counting, когда он доступен.

Для llama.cpp использовать соответствующий server/token-counting endpoint.

Для vLLM использовать соответствующий tokenize endpoint/API.

Подсчёт желательно выполнять с учетом chat template, а не просто текста сообщений.

Если exact token counting недоступен, использовать approximate estimator.

В UI обязательно различать exact и estimate.

Exact:

```text
CTX 18,421 / 131,072
```

Estimate:

```text
CTX ~18,400 / 131,072
```

Знак `~` означает приблизительное значение.

---

# 40. Reserve для ответа

Нельзя использовать весь context window под input prompt.

В конфигурации/session должен существовать:

```text
response_token_reserve
```

Например:

```text
8192
```

Он должен быть настраиваемым.

Не связывать его жёстко с размером модели.

Пример status:

```text
CTX 41.2k / 128k | reserve 8k
```

---

# 41. Формирование active context

Перед каждым запросом посчитать:

```text
system prompt
+ selected active history
+ referenced source blocks
+ current user request
+ response reserve
```

и убедиться, что итог помещается.

Нельзя предполагать, что старый context calculation остаётся актуальным после:

- смены system prompt;
- смены model;
- смены backend;
- reload source;
- добавления source;
- смены sampling/max output settings.

---

# 42. Automatic context trimming

Если request не помещается:

Никогда автоматически не удалять:

- текущий system prompt;
- текущий user request;
- referenced sources текущего request.

Удалять самые старые conversation turns.

По возможности удалять логически связанные пары:

```text
user
assistant
```

Не удалять старые messages из transcript/archive.

Исключать их только из active context.

Status должен показывать, например:

```text
Active context: 28 / 46 messages
Trimmed: 18 messages
```

---

# 43. Context overflow

Если даже после удаления всей доступной старой history не помещаются:

```text
system prompt
+ current request
+ referenced sources
+ response reserve
```

не отправлять request.

Показать понятную ошибку с breakdown.

Например:

```text
Request does not fit into model context.

Context size:       131072
System prompt:        1850
Current request:       940
Sources:            126400
Response reserve:     8192

Reduce source size or response reserve.
```

---

# 44. Future compact support

В первой версии необязательно реализовывать auto summarization старой history.

Но архитектура должна позволить в будущем добавить:

```text
/compact
```

которая summary-ит старые turns и заменяет их compact context message.

Не усложнять первую версию этим функционалом без необходимости.

---

# 45. Streaming

Использовать:

```json
"stream": true
```

Response должен отображаться постепенно.

Сетевой worker должен использовать:

- `threading.Thread`;
- `queue.Queue`;
- `threading.Event`.

Только main thread работает с curses.

Worker thread не должен напрямую вызывать curses API.

---

# 46. Worker events

Можно использовать события примерно такого типа:

```text
TOKEN
DONE
ERROR
USAGE
STATUS
```

Например event object:

```python
{
    "type": "TOKEN",
    "text": "partial text"
}
```

UI loop периодически забирает events из queue.

---

# 47. Stop generation

Пользователь должен иметь возможность остановить generation через:

```text
/stop
```

и горячую клавишу:

```text
Esc
```

Stop не должен завершать программу.

Использовать `threading.Event`.

Полученный partial assistant response сохранить в transcript/session.

Отметить metadata:

```text
stopped_by_user = true
```

или эквивалент.

---

# 48. Network cancellation

Если blocking network API нельзя мгновенно прервать только Event'ом, реализовать наиболее безопасный практически возможный вариант:

- прекратить обработку incoming chunks;
- закрыть response/socket, если доступно;
- не блокировать UI;
- корректно завершить worker.

Не делать unsafe thread termination.

---

# 49. Sampling parameters

Не задавать клиентом фиксированную temperature по умолчанию.

Не использовать default вроде:

```text
temperature = 0.2
```

без явного выбора пользователя.

По умолчанию sampling mode:

```text
SERVER
```

означает:

TUI не передает optional sampling parameters, если пользователь не установил override.

Это позволяет использовать параметры, с которыми был запущен llama-server/vLLM.

---

# 50. Sampling command

Поддержать:

```text
/sampling
```

Показать текущее состояние.

Например:

```text
Sampling mode: SERVER
```

или:

```text
Sampling mode: CUSTOM
temperature: 0.6
top_p: 0.95
top_k: 20
min_p: 0.0
presence_penalty: 1.5
max_tokens: 8192
```

Изменение:

```text
/sampling temp 0.6
/sampling top_p 0.95
/sampling top_k 20
/sampling min_p 0
/sampling presence_penalty 1.5
/sampling max_tokens 8192
```

Возврат к server defaults:

```text
/sampling server
```

или:

```text
/sampling reset
```

---

# 51. Backend-specific sampling

Не отправлять параметр backend, если он его не поддерживает.

Generic UI setting должен быть преобразован backend adapter'ом.

Не смешивать backend-specific implementation с curses UI.

---

# 52. Thinking/reasoning

Поддержать generic modes:

```text
/thinking auto
/thinking on
/thinking off
```

По умолчанию:

```text
auto
```

В режиме `auto` не переопределять backend/model defaults.

Если backend/model позволяет управлять thinking/reasoning, соответствующий backend adapter формирует нужные параметры.

Если функция не поддерживается:

- не crash;
- показать понятное сообщение.

---

# 53. Save last response

Команда:

```text
/save
```

сохраняет последний assistant response автоматически в exports directory.

Например:

```text
~/.local/share/llm-tui/exports/20261004-134455-answer.md
```

Команда:

```text
/save /tmp/answer.txt
```

сохраняет в указанный файл.

Не перезаписывать существующий файл молча.

Нужен confirm или безопасный отказ.

---

# 54. Save code block

Команда:

```text
/code output.py
```

Если последний assistant response содержит ровно один fenced code block:

```text
```python
...
```
```

сохранить только содержимое блока без Markdown fences.

Если code blocks несколько:

показать список:

```text
1. python   def main(): ...
2. bash     #!/bin/bash ...
3. yaml     - name: Install ...
```

Поддержать:

```text
/code 2 output.sh
```

---

# 55. Search transcript

Команда:

```text
/search TEXT
```

ищет текст в текущем transcript.

Желательно:

- case-insensitive default;
- переход по найденным occurrences;
- выделение текущего результата;
- возможность искать следующий match.

Если полноценный interactive search слишком усложняет первую версию, достаточно минимально рабочего поиска с переходом к совпадению.

---

# 56. Backend/model status bar

Status bar должен показывать полезную информацию.

Например:

```text
llama-local | Qwen... | role: linux | CTX 21.4k/96k | SERVER | THINK:auto
```

Не предполагать, что context всегда 96k — это только пример отображения.

Если max context неизвестен:

```text
CTX 21.4k / ?
```

Если token count приблизительный:

```text
CTX ~21.4k / 128k
```

---

# 57. Generation status

Во время generation отображать:

```text
Generating...
```

Если есть данные:

```text
Generating... 812 tokens | 18.4 tok/s
```

После завершения:

```text
prompt 18421 | generated 1204 | 17.8 tok/s | stop
```

Не выдумывать метрики.

Показывать только те данные, которые реально предоставляет backend.

---

# 58. Health handling

Обрабатывать:

- backend unavailable;
- connection refused;
- timeout;
- HTTP errors;
- invalid JSON;
- malformed SSE/stream data;
- broken stream;
- server restart;
- invalid API key;
- model not found;
- oversized context;
- invalid token count;
- empty model list.

Network error не должна уничтожать current input или session.

---

# 59. Error handling

Ошибки должны отображаться в UI в компактном виде.

Не выводить traceback поверх curses screen.

Traceback писать в logfile.

UI сообщение примерно:

```text
ERROR: Backend connection failed: Connection refused
See log: ~/.local/state/llm-tui/llm-tui.log
```

---

# 60. Logging

Создать logfile примерно:

```text
~/.local/state/llm-tui/llm-tui.log
```

С fallback для систем без XDG directories.

Логировать:

- unhandled exceptions;
- HTTP errors;
- stream parser errors;
- invalid archive;
- persistence errors;
- backend responses в DEBUG mode;
- internal warnings.

В configuration section добавить:

```python
DEBUG = False
```

Не логировать API key.

---

# 61. Security

Программа никогда не должна автоматически выполнять:

- Python-код от LLM;
- shell commands;
- PowerShell;
- Bash;
- Ansible;
- SQL;
- любые executable snippets.

TUI только:

- отображает;
- хранит;
- экспортирует.

Не использовать `shell=True`.

Не выполнять model response.

---

# 62. Hotkeys

Минимум:

```text
F1          help
F2          system role
F3          sessions
F4          files
F5          context info

Ctrl+P      previous input
Ctrl+N      next input

PgUp        transcript page up
PgDn        transcript page down
Home        transcript top where appropriate
End         transcript bottom where appropriate

Esc         stop generation
Ctrl+L      redraw
Ctrl+Q      quit
```

Если F-key popup menus слишком усложняют первую версию, они могут просто открывать соответствующий internal screen или вызывать ту же логику, что slash-команда.

---

# 63. Help screen

`/help` должен автоматически строиться по command registry.

Для каждой команды выводить:

- canonical name;
- usage;
- description.

Желательно также вычислять минимальный уникальный prefix.

Например:

```text
/system [role]     min unique prefix: /sy
/status            min unique prefix: /sta
/stop              min unique prefix: /sto
```

Это должно вычисляться динамически.

Не hardcode'ить.

---

# 64. Минимальный unique prefix

Реализовать helper, который может вычислить shortest unique prefix команды среди текущего registry.

Например:

```text
system
status
stop
```

получат примерно:

```text
system -> sy
status -> sta
stop   -> sto
```

Это полезно для `/help` и Tab completion.

Exact command name остаётся валидным всегда.

---

# 65. Command resolver acceptance tests

Resolver должен быть отдельно testable без curses.

При registry:

```text
system
status
stop
files
find
reload
retry
context
clear
```

ожидается:

```text
/system    -> system
/sys       -> system
/sy        -> system

/status    -> status
/stat      -> status

/stop      -> stop
/sto       -> stop

/s         -> AMBIGUOUS:
              status
              stop
              system

/st        -> AMBIGUOUS:
              status
              stop

/f         -> AMBIGUOUS:
              files
              find

/fi        -> AMBIGUOUS:
              files
              find

/fil       -> files
/fin       -> find

/re        -> AMBIGUOUS:
              reload
              retry

/rel       -> reload
/ret       -> retry

/c         -> AMBIGUOUS:
              clear
              context

/cl        -> clear
/co        -> context

/xyz       -> UNKNOWN
```

Exact match test:

Registry:

```text
model
models
```

Expected:

```text
/model     -> model
/models    -> models
/mo        -> AMBIGUOUS
```

---

# 66. Не проектировать команды под сокращения

Не подбирать специально имена команд только для того, чтобы одна буква всегда была уникальной.

Например не надо специально избегать `/save`, `/search`, `/sessions`, `/system`, `/stop`.

Пусть command resolver сам определяет:

```text
/s
```

как ambiguous, если существует несколько команд на `s`.

Пользователь должен ввести ровно столько символов, сколько необходимо.

Это ключевое требование.

---

# 67. Возможные canonical commands

Использовать естественные названия команд, например:

```text
/help
/new
/clear
/archive
/sessions
/open
/system
/backend
/model
/load
/reload
/files
/unload
/context
/save
/code
/search
/sampling
/thinking
/retry
/stop
/quit
```

При добавлении новых команд resolver должен автоматически учитывать их.

---

# 68. UI при неоднозначной команде

Ambiguity сообщение желательно отображать компактно внутри transcript/status area.

Пример:

```text
Ambiguous command: /s
Possible commands:
  /sampling
  /save
  /search
  /sessions
  /stop
  /system
```

Ничего из этого автоматически не выполнять.

---

# 69. Session restore

При запуске приложения:

- если существует валидный `current.json`, восстановить current session;
- восстановить transcript;
- sources metadata/content;
- system role;
- backend;
- model;
- sampling overrides;
- thinking mode;
- input history.

Если current.json поврежден:

- не crash;
- записать ошибку в log;
- предложить/создать новую session;
- по возможности сохранить corrupt file для диагностики.

---

# 70. Archive naming

Archive filename должен быть filesystem-safe.

Например:

```text
20261004-123015-nginx-debug.json
```

Title может быть задан пользователем:

```text
/new nginx-debug
```

или:

```text
/archive nginx-debug
```

Если title не задан, использовать timestamp/default title.

---

# 71. Open archive

`/sessions` показывает список примерно:

```text
ID                         Updated              Role       Messages
20261004-123015-nginx      2026-10-04 13:02     linux      28
20261003-181244-ansible    2026-10-03 19:40     ansible    42
```

`/open` должен принимать:

- полный ID;
- желательно уникальный prefix ID, используя похожую ambiguity logic.

Если ID prefix неоднозначен — показать matching sessions.

---

# 72. Backend selection

`/backend` без аргумента показывает configured backends:

```text
* llama-local    llama.cpp   http://192.168.1.44:12345
  vllm-main      vLLM        http://192.168.1.50:8000
```

С аргументом:

```text
/backend vllm-main
```

переключает backend.

После смены:

- проверить health;
- получить model info;
- пересчитать context;
- не уничтожать transcript;
- добавить system notification.

---

# 73. Model selection

`/model` без аргумента:

- запросить model list;
- показать models.

С аргументом:

```text
/model some-model
```

выбрать model.

После смены model обязательно пересчитать:

- max context;
- token count;
- active context trimming.

---

# 74. Backend health

Желательно реализовать health status.

Status bar может показывать:

```text
ONLINE
OFFLINE
CONNECTING
GENERATING
```

Не делать частый polling, который создаёт лишнюю нагрузку.

---

# 75. llama.cpp specifics

Для llama.cpp adapter реализовать:

- OpenAI-compatible `/v1/chat/completions`;
- model listing, если доступно;
- context size discovery, если доступно;
- точный token counting через серверный endpoint, если доступно;
- streaming parsing;
- usage parsing;
- thinking-specific request options, если поддерживается текущим server API.

Не привязывать весь application code к конкретной версии llama.cpp.

Если optional endpoint отсутствует, graceful fallback.

---

# 76. vLLM specifics

Для vLLM adapter реализовать:

- OpenAI-compatible `/v1/chat/completions`;
- `/v1/models`;
- tokenize/token-counting endpoint;
- API key;
- streaming;
- context length detection, если возможно;
- configured fallback/override, если context limit автоматически определить нельзя.

Не считать llama.cpp-specific endpoints частью generic API.

---

# 77. HTTP abstraction

Создать отдельный HTTP helper.

Он должен:

- собирать URL;
- добавлять Authorization header при наличии key;
- отправлять JSON;
- задавать timeout;
- читать streaming response;
- оборачивать ошибки в понятные application exceptions.

Не размазывать `urllib.request.urlopen()` по всему коду.

---

# 78. Streaming parser

Учесть OpenAI-compatible SSE-подобный поток:

```text
data: {...}
data: {...}
data: [DONE]
```

Parser должен:

- игнорировать пустые строки;
- корректно обрабатывать `data:`;
- не падать на partial network chunks;
- поддерживать UTF-8;
- извлекать delta content;
- завершаться по `[DONE]`;
- сохранять usage, если оно приходит.

Backend-specific отклонения обработать в adapter.

---

# 79. Main-thread curses rule

Только main UI thread имеет право:

- создавать curses windows;
- писать в curses windows;
- refresh;
- move cursor;
- resize.

Network worker взаимодействует с UI только через queue.

Это обязательное требование для предотвращения race conditions.

---

# 80. Terminal resize

Обрабатывать `KEY_RESIZE`.

После resize:

- пересоздать geometry;
- не терять input;
- не терять transcript;
- сохранить scroll position насколько возможно;
- не crash.

Если terminal слишком маленький, показать компактное сообщение вроде:

```text
Terminal too small.
Minimum recommended size: 80x20
```

---

# 81. Unicode и display width

По возможности учитывать, что:

```text
len(text)
```

не всегда равно terminal display width.

Не обязательно реализовывать полноценный Unicode wcwidth с внешней библиотекой, если это нарушает single-standard-library constraint.

Но код должен хотя бы безопасно работать с UTF-8 и не ломаться на русских символах.

---

# 82. Input history navigation

При первом Ctrl+P сохранить текущий незавершённый input как draft.

После Ctrl+N обратно за предел последнего history item восстановить этот draft.

Так пользователь не должен терять набранный текст.

---

# 83. Retry

`/retry` должен:

- найти последний user message;
- удалить/пометить последний assistant response при необходимости;
- снова отправить соответствующий request;
- учитывать текущий system prompt/backend/model/sampling settings.

Желательно не уничтожать предыдущий assistant response автоматически, а либо сохранить его в transcript, либо явно пометить retry attempt.

---

# 84. Code blocks display

Не требуется syntax highlighting сложного уровня.

Но желательно визуально отличать fenced code blocks от обычного prose.

Не ломать indentation.

Для кода word wrap желательно делать аккуратно или отключать агрессивный wrap, если возможно.

---

# 85. Confirmation для destructive UI actions

Для операций вроде:

```text
/clear
```

если session содержит значимую историю, достаточно сначала автоматически archive'ить её.

Не создавать лишних yes/no dialogs там, где безопасное архивирование уже предотвращает потерю данных.

Для overwrite существующего export file подтверждение обязательно.

---

# 86. Architecture одного файла

Несмотря на single-file requirement, код должен быть структурирован.

Рекомендуемая организация:

```text
imports

configuration
constants
system prompts

exceptions
data classes / models

Command
CommandRegistry
CommandResolver

Backend
OpenAICompatibleBackend
LlamaCppBackend
VLLMBackend
BackendManager

HttpClient

Session
SessionStore
Source
SourceManager
ContextManager

InputEditor
TranscriptView
StatusBar

App

main()
```

Допускается другая структура, если она чище.

---

# 87. Не делать giant main()

Не складывать всю программу в:

```python
def main():
    ...
```

на несколько тысяч строк.

Разделить ответственности.

Избегать unnecessary globals.

---

# 88. Dataclasses

Можно использовать `dataclasses`, так как Python 3.8 их поддерживает.

Например:

```python
@dataclass
class Message:
    role: str
    content: str
    timestamp: str
    metadata: dict
```

Не использовать `slots=True`, так как это более новая возможность.

---

# 89. Python 3.8 compatibility

Не использовать:

```python
str | None
list[str]
match/case
tomllib
```

и другие конструкции более новых Python.

Использовать:

```python
Optional[str]
List[str]
Dict[str, Any]
```

из `typing`, если нужны annotations.

---

# 90. Configuration section

В начале файла сделать понятную секцию:

```python
APP_NAME = "llm-tui"

DEFAULT_BACKEND = "llama-local"

DEFAULT_RESPONSE_TOKEN_RESERVE = 8192

HTTP_TIMEOUT = 60

DEBUG = False

BACKENDS = {
    ...
}

SYSTEM_PROMPTS = {
    ...
}
```

Пользователь должен легко находить эти настройки.

---

# 91. Secrets

API keys не писать напрямую в logs.

Желательно разрешить configuration вида:

```python
"api_key_env": "VLLM_API_KEY"
```

и получать secret из environment.

Если одновременно присутствуют `api_key` и `api_key_env`, определить понятный precedence.

---

# 92. File encoding

При `/load` по умолчанию пытаться читать UTF-8.

Если decode error:

- показать ошибку;
- не crash.

Можно предусмотреть fallback `errors="replace"` только если это явно отражено пользователю.

Не пытаться автоматически читать бинарные файлы как текст.

---

# 93. Binary file detection

При `/load` проверять хотя бы наличие `\x00` в sample.

Если файл выглядит бинарным:

```text
ERROR: File appears to be binary and cannot be loaded as text source.
```

---

# 94. Maximum source file safety limit

Разрешить configured hard safety limit по размеру файла, например:

```python
MAX_SOURCE_FILE_BYTES = 50 * 1024 * 1024
```

Это не context limit, а защита от случайной загрузки многогигабайтного файла.

Значение легко меняется пользователем.

---

# 95. Context details screen

`/context` должен показать примерно:

```text
Backend: llama-local
Model: Qwen...
Maximum context: 131072 tokens
Token count method: exact
Response reserve: 8192

System prompt:       1450
Active history:     18200
Referenced sources:  8400
Current input:        620
--------------------------------
Prompt total:       28670
Remaining for input: ...
Reserved output:     8192

Transcript messages: 42
Active messages:     28
Trimmed messages:    14
```

Если данные approximate, отметить это.

---

# 96. Unknown context size

Если max context неизвестен:

Status:

```text
CTX 18.2k / ?
```

`/context`:

```text
Maximum context: unknown
Configured context_size: auto
```

В таком режиме нельзя надёжно выполнять automatic trimming относительно max context.

Показать warning и позволить пользователю настроить override.

---

# 97. Context override

Желательно позволить установить runtime override командой, например:

```text
/context max 131072
```

или аналогичным способом.

Если это усложняет command design, допустимо оставить override только в configuration file для первой версии.

Главное — архитектурно не hardcode'ить max context.

---

# 98. Status notifications

В transcript добавлять понятные internal notifications:

```text
BACKEND CHANGED: llama-local -> vllm-main
MODEL CHANGED: model-a -> model-b
SYSTEM ROLE CHANGED: linux -> python
SOURCE LOADED: nginxlog
SOURCE RELOADED: nginxlog
GENERATION STOPPED BY USER
CONTEXT TRIMMED: 8 old messages excluded
```

Эти notifications не должны автоматически отправляться LLM как conversation messages.

---

# 99. Message metadata

Хорошо разделить:

```text
display transcript events
```

и:

```text
LLM messages
```

Не каждый отображаемый event должен становиться `{role: ...}` в API.

---

# 100. Search and archives

Archive должен сохранять полный transcript, включая полезные metadata, но не обязательно все purely-UI notifications отправлять обратно модели после restore.

Разделить:

- stored transcript;
- reconstructed LLM context.

---

# 101. Main startup behavior

При запуске:

1. initialize storage paths;
2. initialize logging;
3. load current session;
4. initialize selected backend;
5. проверить backend health без длительной блокировки UI;
6. получить model info/context info;
7. запустить curses;
8. восстановить transcript/input history;
9. показать status.

Если backend offline, TUI всё равно должен открыться.

Пользователь должен иметь возможность:

- просматривать history;
- менять config/backend;
- сохранять ответы;
- работать с archives.

---

# 102. Quit behavior

При:

```text
/quit
```

или Ctrl+Q:

- остановить generation;
- сохранить current session;
- завершить worker;
- восстановить terminal;
- корректно выйти.

Не оставлять terminal в broken curses mode.

---

# 103. Ctrl+C

Ctrl+C не должен безусловно приводить к ugly traceback.

Разумное поведение:

- если идёт generation — остановить generation;
- иначе запросить/выполнить graceful quit.

Главное — корректно восстановить terminal.

---

# 104. Tests

Так как файл один, добавить unit-testable pure functions и классы.

Не обязательно включать полноценный pytest dependency.

Можно добавить internal self-test mode:

```text
python3 llm_tui.py --self-test
```

Это желательно.

Self-tests должны использовать только standard library.

---

# 105. Self-test: command resolver

Обязательно проверить:

- exact commands;
- unique prefixes;
- ambiguous prefixes;
- unknown prefixes;
- command arguments;
- quoted arguments;
- динамическое появление ambiguity при добавлении новой команды.

---

# 106. Self-test: source reference parser

Проверить:

```text
@file
@file#L1-L10
@file#L50
```

если single-line syntax поддерживается.

Проверить invalid ranges:

```text
@file#L100-L20
@file#Labc-L20
```

---

# 107. Self-test: session serialization

Проверить:

- serialize;
- deserialize;
- missing optional fields;
- version;
- Unicode;
- atomic save helper.

---

# 108. Self-test: context trimming

Проверить synthetic conversation.

При overflow должны удаляться oldest turns, но:

- current request остаётся;
- system prompt остаётся;
- referenced sources остаются;
- transcript не меняется.

---

# 109. Self-test: streaming parser

Проверить parser на synthetic stream:

```text
data: {"choices":[{"delta":{"content":"Hello"}}]}

data: {"choices":[{"delta":{"content":" world"}}]}

data: [DONE]
```

Ожидается:

```text
Hello world
```

---

# 110. Acceptance test: command abbreviations

Это критичный acceptance test.

Система должна работать не только с полной командой.

Например если registry содержит:

```text
/system
/status
/stop
```

то:

```text
/sys
```

выполняет `/system`.

```text
/sta
```

выполняет `/status`.

```text
/sto
```

выполняет `/stop`.

```text
/s
```

ничего не выполняет и показывает все три варианта.

Никаких hardcoded aliases.

---

# 111. Acceptance test: command registry growth

Если в код позже добавить новую команду:

```text
/snapshot
```

command resolver должен автоматически пересчитать ambiguity.

Например prefix, ранее бывший уникальным, может стать ambiguous.

Не требуется менять parser.

---

# 112. Acceptance test: dialogs

Проверить:

1. начать conversation;
2. отправить несколько запросов;
3. выйти;
4. запустить приложение;
5. current session восстановилась;
6. создать `/new`;
7. старая session попала в archive;
8. выполнить `/sessions`;
9. выполнить `/open`;
10. старая history восстановилась.

---

# 113. Acceptance test: files

Проверить:

```text
/load test.py code
```

затем:

```text
Проверь @code
```

Содержимое должно попасть только в этот request.

Следующий запрос:

```text
Какие ошибки наиболее критичны?
```

не должен автоматически снова включать весь `@code`, если архитектура conversation уже не содержит его как отдельный постоянный message.

Предпочтительно хранить source injection как content конкретного user request/context event так, чтобы поведение было предсказуемым.

---

# 114. Acceptance test: line ranges

Проверить:

```text
@code#L10-L30
```

Модель должна получить только указанный range с корректными line numbers/context marker.

---

# 115. Acceptance test: context size

Проверить, что нигде нет зависимости от 96000 или другого конкретного context size.

Изменить configured context:

```text
32768
131072
262144
```

и убедиться, что UI/context manager работает одинаково.

---

# 116. Acceptance test: streaming

Проверить:

- UI responsive;
- tokens появляются постепенно;
- transcript scroll работает;
- пользователь может PgUp во время generation;
- auto-scroll не сбрасывает пользователя вниз;
- Esc останавливает generation;
- partial answer сохраняется.

---

# 117. Acceptance test: backend switching

Проверить:

```text
llama.cpp -> vLLM -> llama.cpp
```

без перезапуска программы.

Transcript должен сохраниться.

Context/tokenizer/model metadata должны пересчитаться.

---

# 118. Acceptance test: server offline

Запустить TUI без backend.

Программа должна:

- открыться;
- показать offline state;
- не crash.

После запуска backend пользователь должен иметь возможность повторить запрос/переключиться без рестарта TUI, если это разумно реализовать.

---

# 119. Acceptance test: export

Проверить:

```text
/save
/save answer.md
/code script.py
/code 2 playbook.yml
```

Проверить protection от accidental overwrite.

---

# 120. Acceptance test: Python 3.8

Перед завершением обязательно:

- выполнить syntax check;
- проверить отсутствие Python 3.9+ annotations;
- проверить отсутствие `match`;
- проверить отсутствие новых stdlib-only API;
- убедиться, что код реально запускается под Python 3.8.

---

# 121. Качество кода

Не писать псевдокод.

Главный результат — полностью рабочий файл.

Избегать:

- TODO вместо реализации;
- `pass` в обязательной функциональности;
- заглушек;
- fake token counting;
- hardcoded model context;
- hardcoded aliases команд;
- прямого curses access из worker thread;
- глобального mutable state без необходимости.

---

# 122. Комментарии и docstrings

Использовать комментарии на русском и английском и docstrings там, где они помогают понять:

- architecture;
- non-obvious algorithms;
- backend differences;
- context trimming;
- command prefix resolution;
- streaming parsing.

Не комментировать очевидные строки.


# Function Docstrings
## Purpose
Write concise docstrings for functions.
## Inputs to request
- Function signature and behavior.
- Edge cases or error conditions.
- Project docstring style guide.

## Workflow
1. Describe purpose in one sentence.
2. List parameters with types and meaning.
3. State return value and error conditions.

## Output
- Docstring block in project style.

## Quality bar
- Keep wording precise and minimal.
- Match the project formatting style.


---

# 123. Приоритеты реализации

Если объём работы большой, приоритет следующий:

1. стабильный curses UI;
2. llama.cpp + vLLM backend abstraction;
3. streaming;
4. sessions/archive;
5. exact/approx token accounting;
6. context trimming;
7. source loading and references;
8. universal slash prefix resolver;
9. save/export;
10. system roles;
11. hotkeys;
12. search/completion polish.

Но финальный результат должен по возможности реализовать всё перечисленное.

---

# 124. Финальная самопроверка

Перед выдачей результата самостоятельно пройти по следующим вопросам:

- Есть ли один готовый `llm_tui.py`?
- Работает ли Python 3.8?
- Не используются ли внешние библиотеки?
- Не блокируется ли UI при HTTP?
- Работает ли llama.cpp?
- Работает ли vLLM?
- Есть ли streaming?
- Есть ли stop generation?
- Восстанавливается ли current session?
- Архивируются ли old sessions?
- Загружаются ли старые sessions?
- Работают ли sources?
- Работают ли `@alias` и line ranges?
- Размер context определяется динамически?
- Нет ли hardcoded 96k?
- Есть ли response reserve?
- Есть ли trimming старой history?
- Остаётся ли полный transcript?
- Работает ли exact/approx token indicator?
- Не переопределяется ли sampling без необходимости?
- Работает ли thinking auto/on/off?
- Работает ли `/save`?
- Работает ли `/code`?
- Работают ли hotkeys?
- Работает ли terminal resize?
- Работает ли universal unique-prefix parser?
- Показываются ли варианты при ambiguity?
- Exact command имеет ли приоритет?
- Не существуют ли hardcoded aliases вроде `s -> system`?
- Строится ли `/help` из registry?
- Использует ли Tab completion тот же registry?
- Корректно ли приложение выходит и восстанавливает terminal?

---

# 125. Требуемый результат

Создать один полноценный файл:

```text
llm_tui.py
```

Главным результатом должен быть именно рабочий код.

После файла кратко описать:

- как его запустить;
- где находятся backend settings;
- как добавить backend;
- как выбрать backend;
- как выбрать model;
- где находятся system prompts;
- где хранится current session;
- где находятся archives;
- где exports;
- основные hotkeys;
- основные slash-команды;
- принцип сокращения команд;
- как задаётся context override;
- как работает sampling `SERVER`;
- как работает thinking mode.

Не сокращать реализацию ради размера ответа.

Если приходится выбирать между коротким кодом и надёжным кодом — предпочесть надёжность.

Не возвращать только архитектуру или skeleton.

Нужен законченный, запускаемый `llm_tui.py`.