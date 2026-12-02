Нужно разработать минимальный, но полноценный coding-agent для работы с локальными LLM.

Главное назначение агента на первом этапе:

- создание нового кода;
- добавление функциональности в существующий проект;
- исправление ошибок;
- исправление traceback/runtime errors;
- небольшие и средние refactoring-задачи;
- создание и изменение тестов;
- анализ существующего проекта перед изменением;
- проверка результата после изменений.

Это должен быть рабочий инженерный инструмент, а не демонстрационный proof-of-concept.

# 1. Основные ограничения

Приложение должно:

- работать на Python 3.8;
- состоять из одного файла, например `coding_agent.py`;
- по возможности использовать только standard library Python;
- не требовать LangChain, LangGraph, AutoGen, CrewAI и подобных framework;
- не использовать async-framework;
- работать как обычный CLI/REPL;
- работать с локальными LLM через OpenAI-compatible API;
- поддерживать минимум:
  - llama.cpp / llama-server;
  - vLLM;
- поддерживать OpenAI-style tool/function calling;
- все tool calls выполнять самим Python-приложением;
- не использовать server-side filesystem/shell tools llama.cpp;
- быть пригодным для реальной работы с проектами.

Не использовать синтаксис Python > 3.8.

Нельзя использовать:

```python
list[str]
str | None
match/case
```

Использовать при необходимости:

```python
List[str]
Optional[str]
Dict[str, Any]
```

из `typing`.

---

# 2. Общая архитектура

Программа должна реализовать цикл:

```text
USER TASK
    ↓
LLM
    ↓
tool call
    ↓
local tool execution
    ↓
tool result
    ↓
LLM
    ↓
ещё tool call
    ↓
...
    ↓
validation
    ↓
final answer
```

Типичный сценарий:

```text
Пользователь:
"Добавь параметр --timeout в backup.py,
значение по умолчанию 30 секунд.
Обнови тесты."

Agent:

1. list_files
2. search_text
3. read_file backup.py
4. read_file tests/test_backup.py
5. edit_file backup.py
6. edit_file tests/test_backup.py
7. run_check python_compile
8. run_check unittest
9. если ошибка — анализирует результат
10. исправляет код
11. повторяет проверку
12. показывает итог и diff
```

---

# 3. CLI

Пример запуска:

```text
python coding_agent.py --workspace D:\projects\myproject
```

или Linux:

```text
python3 coding_agent.py --workspace ~/projects/myproject
```

Дополнительно желательно:

```text
python coding_agent.py --workspace . --model qwen36-fast
```

После запуска:

```text
Coding Agent
Workspace: D:\projects\myproject
Backend: home-llama
Model: qwen36-fast
Mode: AUTO
Max steps: 30

> 
```

Интерфейс — обычный terminal REPL.

TUI/curses в первой версии НЕ нужен.

---

# 4. Workspace

Каждый запуск должен иметь один явно заданный:

```text
WORKSPACE_ROOT
```

Агент не должен иметь доступ к файлам за пределами workspace.

Это обязательное security requirement.

Например:

```text
D:\projects\myapp
```

Разрешено:

```text
src/main.py
tests/test_main.py
README.md
```

Запрещено:

```text
..\..\Windows\System32
C:\Users\...
/etc/passwd
\\server\share
```

---

# 5. Workspace jail

Все file tools должны использовать общий secure path resolver.

Концептуально:

```python
workspace = os.path.realpath(workspace_root)

candidate = os.path.realpath(
    os.path.join(workspace, user_path)
)

if os.path.commonpath([workspace, candidate]) != workspace:
    raise WorkspaceViolation(...)
```

Учесть:

- `..`;
- absolute paths;
- symlinks;
- Windows drive paths;
- UNC paths;
- path traversal.

Если symlink внутри workspace ведёт наружу, доступ через него должен быть запрещён.

Ни один tool не должен обходить этот resolver.

---

# 6. Backend abstraction

Не связывать агент напрямую с llama.cpp.

Реализовать примерно:

```python
class Backend:
    def health(self):
        ...

    def list_models(self):
        ...

    def chat(self, messages, tools, parameters):
        ...
```

Предпочтительно:

```python
class OpenAICompatibleBackend(Backend):
    ...

class LlamaCppBackend(OpenAICompatibleBackend):
    ...

class VLLMBackend(OpenAICompatibleBackend):
    ...
```

Общий HTTP-код не дублировать.

---

# 7. Конфигурация backend

В начале файла:

```python
BACKENDS = {
    "home-llama": {
        "type": "llama.cpp",
        "url": "http://192.168.1.44:12345",
        "api_key": None,
        "model": "qwen36-fast",
    },

    "vllm": {
        "type": "vllm",
        "url": "http://192.168.1.50:8000",
        "api_key_env": "VLLM_API_KEY",
        "model": None,
    },
}
```

Также:

```python
DEFAULT_BACKEND = "home-llama"
DEFAULT_MODEL = "qwen36-fast"
HTTP_TIMEOUT = 120
DEBUG = False
```

API key не писать в logs.

---

# 8. Поддержка llama.cpp router mode

Агент должен корректно работать, если один llama-server предоставляет несколько моделей.

Например:

```text
qwen36-fast
qwen38-deep
```

Через:

```text
GET /v1/models
```

или доступный аналог.

Пользователь должен иметь возможность переключиться:

```text
/model qwen36-fast
/model qwen38-deep
```

без перезапуска агента.

Агент просто меняет поле:

```json
"model": "qwen38-deep"
```

в следующем API request.

Не пытаться самостоятельно запускать/останавливать llama-server.

---

# 9. Agent tools

В первой версии реализовать небольшой строго контролируемый набор tools.

Обязательно:

```text
list_files
read_file
search_text
create_file
edit_file
run_check
get_diff
```

Опционально:

```text
file_info
```

Не добавлять arbitrary shell tool в первой версии.

---

# 10. Tool: list_files

Интерфейс примерно:

```text
list_files(
    path=".",
    recursive=false
)
```

Возвращать:

- relative path;
- file/directory;
- размер для файлов.

При recursive mode учитывать ignore patterns.

Default ignore:

```text
.git
__pycache__
.venv
venv
env
node_modules
.idea
.vscode
*.pyc
*.pyo
```

Желательно сделать список configurable.

Нельзя выходить за workspace.

---

# 11. Tool: read_file

Интерфейс:

```text
read_file(
    path="src/main.py",
    start_line=1,
    end_line=200
)
```

Все номера строк считать начиная с 1.

Результат должен содержать line numbers:

```text
1 | import os
2 | import sys
3 |
4 | def main():
...
```

Если `start_line/end_line` не заданы, разрешить читать файл целиком только до configurable safety limit.

Например:

```python
MAX_READ_FILE_BYTES = 1024 * 1024
```

Если файл слишком большой — предложить читать ranges.

---

# 12. Tool: search_text

Не зависеть от `grep`, `rg`, `findstr`.

Реализовать через Python standard library:

```python
os.walk()
re
```

Интерфейс:

```text
search_text(
    pattern="load_config",
    path=".",
    file_pattern="*.py",
    regex=false,
    case_sensitive=false
)
```

Поддержать:

- plain substring;
- regex;
- file glob;
- line numbers;
- ограничение количества результатов.

Например:

```python
MAX_SEARCH_RESULTS = 200
```

Результат:

```text
src/config.py:37: def load_config(path):
tests/test_config.py:14: load_config(...)
```

---

# 13. Tool: create_file

Интерфейс:

```text
create_file(
    path="tests/test_parser.py",
    content="..."
)
```

Правила:

- только внутри workspace;
- не перезаписывать существующий файл;
- если существует — вернуть ошибку и предложить `edit_file`;
- создать parent directories только внутри workspace;
- перед записью зарегистрировать изменение для diff/revert;
- использовать atomic write.

---

# 14. Tool: edit_file

Для первой версии НЕ использовать unified patch как основной механизм изменения.

Использовать deterministic search/replace.

Интерфейс:

```text
edit_file(
    path="src/main.py",
    old_text="...",
    new_text="..."
)
```

Правила:

`old_text` должен встречаться ровно один раз.

Если:

```text
0 matches
```

вернуть:

```text
EDIT_FAILED:
old_text was not found.
Read the current file and retry with exact text.
```

Если:

```text
2+ matches
```

вернуть:

```text
EDIT_FAILED:
old_text is not unique.
Found N matches.
Use a larger exact block.
```

Никогда не угадывать, какой occurrence имелся в виду.

После successful edit:

- записать файл атомарно;
- сохранить original version;
- вернуть небольшой diff изменённого участка.

---

# 15. Полная замена файла

Не разрешать модели без причины переписывать целиком большой существующий файл.

Если всё же нужна полная замена, реализовать отдельный tool:

```text
replace_file
```

либо разрешить `edit_file` только для focused changes.

Предпочтительно для v1 вообще не добавлять `replace_file`, кроме создания новых файлов через `create_file`.

Это заставит модель делать focused edits.

---

# 16. Tracking original files

Перед первым изменением существующего файла сохранить его original content.

Например:

```python
task.original_files[path] = original_content
```

Сохранять original только один раз на task.

Для нового файла:

```python
original = None
```

---

# 17. Backup

Помимо хранения original content в памяти, создать disk backup.

Например:

```text
~/.local/share/coding-agent/backups/<task-id>/
```

или Windows-friendly equivalent.

Backup должен позволять восстановить файлы после crash, если это разумно реализовать.

Не создавать backup внутри самого проекта, если это может засорять Git status.

---

# 18. Tool: get_diff

Использовать standard library:

```python
difflib.unified_diff()
```

Показывать diff между original state task и текущим filesystem state.

Например:

```diff
--- src/main.py
+++ src/main.py
@@ -10,6 +10,9 @@
 ...
```

Для новых файлов:

```text
--- /dev/null
+++ tests/test_new.py
```

или Windows-neutral representation.

---

# 19. Revert

Пользовательская команда:

```text
/revert
```

должна вернуть весь workspace в состояние перед текущей task только для файлов, изменённых этой task.

Восстановить:

- modified files;
- удаление newly created files.

В первой версии agent не должен уметь удалять исходно существующие файлы.

После `/revert` показать список восстановленных файлов.

---

# 20. Tool: run_check

Не предоставлять модели arbitrary shell.

Вместо этого реализовать whitelist checks.

Интерфейс примерно:

```text
run_check(
    name="python_compile",
    targets=["src/main.py"]
)
```

Allowed checks configurable.

Минимум:

```text
python_compile
unittest
```

Если легко реализовать, добавить:

```text
pytest
```

только если pytest уже установлен в текущем environment.

Не устанавливать его автоматически.

---

# 21. python_compile

Запускать безопасно без shell:

```python
subprocess.run(
    [sys.executable, "-m", "py_compile", path],
    ...
)
```

Никогда:

```python
shell=True
```

Ограничить timeout.

Например:

```python
CHECK_TIMEOUT = 120
```

---

# 22. unittest

Например:

```python
[
    sys.executable,
    "-m",
    "unittest",
    "discover",
]
```

Запускать:

```text
cwd=workspace
```

Возвращать:

- exit code;
- stdout;
- stderr;
- duration;
- timeout status.

Ограничить размер output.

Например:

```python
MAX_TOOL_OUTPUT_CHARS = 30000
```

Если длиннее — truncation:

```text
[output truncated]
```

---

# 23. Pytest

Если пользовательский проект использует pytest и executable/module доступен:

```python
python -m pytest
```

Но:

- не устанавливать pytest;
- не запускать pip;
- не менять environment.

Если pytest недоступен — вернуть понятное сообщение.

---

# 24. Future checks

Архитектура должна позволять позже добавить:

```text
ruff
mypy
shellcheck
ansible-lint
yamllint
```

Но не требовать их для первой версии.

---

# 25. Запрет arbitrary commands

В первой версии НЕ должно существовать:

```text
shell()
exec()
run_shell()
run_any_command()
```

Модель не должна иметь возможности выполнить:

```text
rm
del
curl
wget
ssh
scp
powershell
cmd /c
pip install
git push
```

через generic tool.

Только explicit whitelist checks.

---

# 26. Agent loop

Реализовать понятный agent loop.

Концептуально:

```python
messages = [
    {"role": "system", "content": SYSTEM_PROMPT},
    {"role": "user", "content": task_text},
]

for step in range(MAX_AGENT_STEPS):

    response = backend.chat(
        model=current_model,
        messages=messages,
        tools=TOOL_DEFINITIONS,
    )

    messages.append(response.assistant_message)

    if response.tool_calls:
        for call in response.tool_calls:
            result = tool_registry.execute(call)

            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": result,
            })

        continue

    return response.content
```

Реальный код должен корректно учитывать формат OpenAI-compatible tool_calls.

---

# 27. ToolRegistry

Все tools зарегистрировать в едином registry.

Например:

```python
Tool(
    name="read_file",
    description="Read a text file or a line range inside the workspace",
    schema={...},
    handler=read_file_tool,
)
```

Из registry должны автоматически формироваться:

- OpenAI tool definitions;
- dispatch tool call;
- `/help tools`, если реализовано;
- validation argument schemas.

Не дублировать tool metadata вручную в нескольких местах.

---

# 28. Tool argument validation

Не доверять аргументам модели.

Проверять:

- наличие обязательных полей;
- типы;
- path;
- line numbers;
- range;
- timeout;
- regex syntax;
- max result limit.

Invalid tool call должен вернуть модели error result, а не crash приложения.

Например:

```text
TOOL_ERROR:
start_line must be >= 1
```

---

# 29. Maximum agent steps

Обязательно:

```python
MAX_AGENT_STEPS = 30
```

Если лимит достигнут:

```text
Agent step limit reached.
```

Не продолжать бесконечно.

Пользователь может выполнить:

```text
/continue
```

чтобы дать, например, ещё:

```python
CONTINUE_STEPS = 20
```

---

# 30. Maximum tool calls

Отдельно:

```python
MAX_TOOL_CALLS = 100
```

Чтобы модель не попала в loop:

```text
read
grep
read
grep
...
```

---

# 31. Repeated tool-call protection

Желательно отслеживать одинаковые подряд tool calls.

Если модель, например, 5 раз подряд вызывает:

```text
read_file(path="main.py", start_line=1, end_line=200)
```

без изменения состояния, вернуть warning.

Например:

```text
Repeated identical tool call detected.
The file has not changed since the previous read.
```

Можно также прервать после configurable threshold.

---

# 32. Task object

Каждый пользовательский engineering request должен формировать отдельную task.

Например:

```python
@dataclass
class Task:
    id: str
    goal: str
    started_at: str

    messages: List[Dict[str, Any]]
    original_files: Dict[str, Optional[str]]
    changed_files: List[str]

    tool_calls: int
    steps: int

    backend: str
    model: str

    status: str
```

Можно адаптировать структуру.

---

# 33. Новый task

Пользователь вводит:

```text
> Добавь поддержку --timeout в backup.py
```

Создаётся новая task.

Если предыдущая task завершена — начать новую.

Команда:

```text
/new
```

явно начинает новую task и очищает agent conversation context текущей task, но не меняет файлы.

---

# 34. Context task

Не использовать бесконечный общий чат между всеми задачами.

Каждая новая task должна иметь новый LLM context.

Это предотвращает загрязнение контекста старыми unrelated задачами.

Историю выполненных tasks можно сохранять отдельно, но не отправлять автоматически модели.

---

# 35. System prompt агента

Встроить качественный system prompt примерно такого содержания:

```text
You are a coding agent working inside a restricted project workspace.

Your task is to inspect and modify the project to satisfy the user's request.

You have tools for:
- listing project files
- reading files
- searching code
- creating files
- editing files
- running approved validation checks
- viewing the current diff

Rules:

1. Inspect relevant existing code before modifying it.
2. Never assume the contents of a file you have not read.
3. Search for existing related functionality before creating a new implementation.
4. Prefer minimal, focused changes.
5. Preserve existing behavior unless the user explicitly requests changing it.
6. Follow the project's existing style and structure.
7. Do not rewrite unrelated code.
8. Do not create duplicate implementations when existing code can be extended.
9. After changing code, run appropriate validation checks.
10. If validation fails, inspect the actual error and fix the cause.
11. Never claim a test passed unless a tool result says it passed.
12. Never invent command output, file contents or test results.
13. Never access files outside the workspace.
14. Do not attempt destructive system operations.
15. Do not install packages.
16. Do not use unavailable tools.
17. If a tool fails, reason from its actual error and retry appropriately.
18. Avoid repeatedly reading the same unchanged content.
19. Keep edits small enough to be reviewed.
20. When finished, provide a concise summary containing:
    - what changed
    - files changed
    - validation performed
    - validation results
    - remaining concerns, if any

Python projects:
- Target Python 3.8 unless the project explicitly specifies another version.
- Avoid syntax requiring a newer Python version.

Do not finish the task before inspecting the relevant code and validating the changes when validation is available.
```

Можно улучшить формулировки, сохраняя смысл.

---

# 36. Project instructions

Если внутри workspace существует один из файлов:

```text
AGENTS.md
CODING_AGENT.md
CLAUDE.md
```

не использовать их автоматически бездумно.

Для первой версии лучше поддержать только один явно определённый файл, например:

```text
AGENTS.md
```

Если он находится в root workspace:

- прочитать при старте task;
- добавить его содержимое в system/developer context;
- считать его project-specific instructions.

Не выполнять команды из него автоматически.

---

# 37. Model switching

Команда:

```text
/model
```

должна показать:

- current model;
- models, доступные на текущем backend.

Например:

```text
Current: qwen36-fast

Available:
  qwen36-fast
  qwen38-deep
```

Команда:

```text
/model qwen38-deep
```

переключает модель.

Переключение модели не должно автоматически менять workspace.

---

# 38. Model switching during active task

Разрешить переключить модель в рамках текущей task.

Например:

```text
/model qwen38-deep
/continue
```

История tool calls текущей task должна быть передана новой модели в OpenAI-compatible message format настолько корректно, насколько это возможно.

Если backend/model плохо переносит историю tool calls другого model template, предусмотреть fallback:

создать compact task state:

```text
User goal
Files inspected
Files changed
Current diff
Validation results
Remaining problem
```

и продолжить с этим state.

Но в первой версии можно сначала попробовать сохранить общий OpenAI message history.

---

# 39. Fast / Deep profiles

Желательно сделать удобные aliases поверх моделей.

Например:

```python
MODEL_PROFILES = {
    "fast": "qwen36-fast",
    "deep": "qwen38-deep",
}
```

Команды:

```text
/profile fast
/profile deep
```

Это UI-level convenience, но не должно быть hardwired в core.

---

# 40. Sampling

По умолчанию не переопределять sampling parameters backend.

Режим:

```text
SERVER
```

То есть agent отправляет только необходимые поля:

```json
{
    "model": "...",
    "messages": [...],
    "tools": [...]
}
```

Не задавать без необходимости:

```text
temperature
top_p
top_k
min_p
```

чтобы использовались server/model defaults.

---

# 41. Optional parameters

Можно добавить configurable overrides:

```python
LLM_PARAMETERS = {}
```

Если dict пуст:

ничего дополнительного не отправлять.

---

# 42. Thinking

Если backend поддерживает reasoning/thinking, можно предусмотреть:

```text
/thinking auto
/thinking on
/thinking off
```

По умолчанию:

```text
auto
```

В режиме auto не переопределять model/server defaults.

Если это существенно усложняет первую версию — thinking command можно реализовать как optional feature, но архитектуру не связывать с конкретным model.

---

# 43. Режимы изменения файлов

Поддержать два режима:

```text
AUTO
REVIEW
```

---

# 44. AUTO mode

В AUTO mode agent самостоятельно применяет `create_file` и `edit_file`.

После завершения пользователь может:

```text
/diff
/revert
```

---

# 45. REVIEW mode

В REVIEW mode перед фактическим изменением файла показать proposed change.

Например:

```diff
--- src/main.py
+++ src/main.py
...
```

и запросить:

```text
Apply change? [y/N]
```

При отказе tool result модели:

```text
EDIT_REJECTED_BY_USER
```

Модель должна учитывать отказ и не считать изменение применённым.

---

# 46. Команда mode

```text
/mode
```

показывает:

```text
AUTO
```

или:

```text
REVIEW
```

Изменение:

```text
/mode auto
/mode review
```

---

# 47. Slash commands

Минимум:

```text
/help
/new
/task
/model
/profile
/mode
/files
/changes
/diff
/revert
/context
/continue
/thinking
/quit
```

Можно добавить:

```text
/tools
```

---

# 48. Универсальные сокращения slash-команд

Все slash-команды должны поддерживать dynamic unique-prefix matching.

Это общий механизм.

Не создавать hardcoded aliases.

Например если есть:

```text
/model
/mode
```

то:

```text
/mo
```

неоднозначно.

Показать:

```text
Ambiguous command: /mo

Possible commands:
  /model
  /mode
```

А:

```text
/mod
```

может однозначно означать `/model`, если только она подходит.

Если существуют:

```text
/diff
```

и других команд на `d` нет:

```text
/d
```

должно выполнять `/diff`.

---

# 49. Exact command priority

Если существуют:

```text
/model
/models
```

то точное:

```text
/model
```

выполняет `/model`.

Даже если `model` является prefix для `models`.

---

# 50. Command registry

Все команды должны находиться в registry:

```python
Command(
    name="model",
    handler=cmd_model,
    usage="/model [NAME]",
    description="Show or select model",
)
```

Registry является источником для:

- parser;
- unique-prefix resolver;
- `/help`;
- ambiguity output.

Не хранить ручной список aliases.

---

# 51. Task status

Команда:

```text
/task
```

показывает:

```text
Task ID: 20261005-142500
Goal: Add --timeout support
Status: ACTIVE
Model: qwen36-fast

Agent steps: 9 / 30
Tool calls: 14 / 100

Files read: 5
Files changed: 2

Checks:
  python_compile: PASS
  unittest: PASS
```

---

# 52. Changes

Команда:

```text
/changes
```

показывает:

```text
Modified:
  src/backup.py
  tests/test_backup.py

Created:
  tests/test_timeout.py
```

---

# 53. Diff

```text
/diff
```

показывает unified diff относительно начала task.

Если изменений нет:

```text
No changes in current task.
```

---

# 54. Context

Команда:

```text
/context
```

показывает как минимум:

```text
Backend
Model
Messages
Agent steps
Tool calls
Files inspected
Files modified
Approx/exact token usage if backend provides it
```

Не обязательно реализовывать сложное automatic context trimming в первой версии.

Но хранение tool outputs должно быть организовано так, чтобы позже его можно было добавить.

---

# 55. Ограничение tool output

Очень большие tool results нельзя бесконтрольно отправлять модели.

Конфигурация:

```python
MAX_TOOL_OUTPUT_CHARS = 30000
```

Для read_file лучше предотвращать слишком большой read заранее.

Для search/check output:

если превышен limit:

```text
[output truncated: first N and last N characters shown]
```

Желательно сохранять начало и конец output, особенно для traceback.

---

# 56. Validation before finish

System prompt должен заставлять агента выполнять подходящие проверки.

Например после изменения Python:

```text
python_compile
```

Если есть tests:

```text
unittest
```

Но агент не должен слепо запускать все проверки проекта каждый раз, если они очевидно огромные.

---

# 57. Final answer агента

После successful completion выводить коротко:

```text
Task completed.

Changed:
- src/backup.py
  Added --timeout option with default 30 seconds.
- tests/test_backup.py
  Added timeout tests.

Validation:
- python_compile: PASS
- unittest: 18 tests, PASS

Remaining concerns:
- None.
```

Не повторять весь код в final answer, если он уже записан в files.

---

# 58. Failed task

Если задача не решена:

```text
Task not completed.

Reason:
...

Changes currently applied:
...

Validation:
...

Use /diff to inspect changes.
Use /revert to restore the original state.
```

Не утверждать, что задача завершена.

---

# 59. Logging

Создать application log.

Например:

Linux:

```text
~/.local/state/coding-agent/coding-agent.log
```

Windows fallback:

```text
%LOCALAPPDATA%\coding-agent\coding-agent.log
```

Логировать:

- application errors;
- backend HTTP errors;
- malformed tool calls;
- tool exceptions;
- validation execution;
- path violations;
- model switching.

Не логировать API keys.

---

# 60. Debug mode

В configuration:

```python
DEBUG = False
```

В debug mode логировать:

- request metadata;
- raw model responses, кроме secrets;
- tool calls;
- tool results с разумным truncation.

---

# 61. HTTP client

Создать отдельный reusable HTTP helper на standard library.

Он должен:

- POST JSON;
- GET JSON;
- timeout;
- headers;
- Bearer token;
- error parsing;
- JSON decoding;
- readable exceptions.

Не размазывать `urllib.request.urlopen()` по всей программе.

---

# 62. Tool calling response parsing

Корректно обрабатывать OpenAI-compatible response:

```json
{
  "choices": [
    {
      "message": {
        "role": "assistant",
        "content": null,
        "tool_calls": [
          {
            "id": "...",
            "type": "function",
            "function": {
              "name": "read_file",
              "arguments": "{\"path\":\"main.py\"}"
            }
          }
        ]
      }
    }
  ]
}
```

`arguments` может быть JSON string.

Проверять malformed arguments.

---

# 63. Parallel tool calls

Если model возвращает несколько tool calls одновременно:

```text
read_file a.py
read_file b.py
```

можно выполнить их последовательно в первой версии.

Не требуется parallel execution.

Порядок tool results должен соответствовать tool call IDs.

---

# 64. Content + tool calls

Если assistant message содержит одновременно:

```text
content
+
tool_calls
```

сохранить оба корректно.

Не считать content final answer, пока есть tool_calls.

---

# 65. Handling backend differences

llama.cpp и vLLM могут немного отличаться в unsupported optional parameters.

Core agent не должен знать эти детали.

Backend adapter должен нормализовать:

```text
assistant content
tool_calls
usage
finish_reason
```

---

# 66. No autonomous continuation after user cancellation

Ctrl+C:

если agent loop активен:

```text
Stop current agent task? [y/N]
```

или безопасно остановить текущий цикл.

Не продолжать tool execution после cancel.

---

# 67. Subprocess safety

Все subprocess calls:

```python
shell=False
```

Arguments как list.

`cwd=workspace`.

Timeout обязателен.

Environment использовать текущий, но не модифицировать системный environment.

---

# 68. File writes

Все file writes делать атомарно:

1. temporary file в той же directory;
2. write;
3. flush;
4. `os.replace()`.

Сохранять исходный newline style, если это разумно определить.

Сохранять encoding UTF-8 по умолчанию.

---

# 69. Reading encoding

Для текстовых файлов:

1. попытаться UTF-8;
2. UTF-8 BOM допустимо читать через `utf-8-sig`;
3. если decode error — вернуть понятную ошибку.

Не менять encoding существующего файла незаметно.

При редактировании желательно сохранить обнаруженную encoding и BOM state.

---

# 70. Binary file protection

Проверять sample на binary data, минимум:

```text
NUL byte
```

Если файл выглядит бинарным:

```text
TOOL_ERROR:
File appears to be binary.
```

Не читать/редактировать его как text.

---

# 71. File size limits

Добавить:

```python
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_READ_BYTES = 1024 * 1024
```

Значения configurable.

Agent не должен случайно загружать многогигабайтный log/database.

---

# 72. No delete tool

В первой версии не реализовывать generic delete_file.

Если задача требует удаления existing file, агент должен сообщить пользователю, что операция требует ручного действия или будущей расширенной версии.

Удаление файлов, созданных текущей task при `/revert`, разрешено.

---

# 73. Git

Не требовать Git.

Agent должен работать в обычной directory.

Если `.git` есть:

в первой версии можно использовать его только как metadata, либо вообще игнорировать.

Не делать:

```text
git commit
git push
git reset
```

---

# 74. Future Git support

Архитектура должна позволять позже добавить:

```text
git status
git diff
git commit
```

Но не включать в v1, если это усложняет core.

---

# 75. Project tree awareness

Agent не должен начинать с рекурсивного чтения всего repository.

Начальная стратегия:

1. `list_files(".", recursive=False)`
2. search relevant names/text;
3. читать только relevant files;
4. расширять область при необходимости.

System prompt должен поощрять экономное использование context.

---

# 76. Large projects

`list_files(recursive=True)` должен иметь limit.

Например:

```python
MAX_LIST_RESULTS = 1000
```

Если больше:

```text
Result truncated.
N additional entries omitted.
Use a narrower path.
```

---

# 77. Task persistence

Желательно сохранять текущую task в JSON.

Например:

```text
~/.local/share/coding-agent/current-task.json
```

или Windows equivalent.

Хранить:

- goal;
- workspace path;
- backend/model;
- messages;
- changed files metadata;
- original backup references;
- steps/tool calls;
- status.

Если persistence значительно усложняет первую версию, можно сделать её минимальной, но архитектура должна позволять resume.

---

# 78. Workspace identity

Перед восстановлением task убедиться, что:

```text
saved workspace == current workspace
```

Не применять старую task автоматически к другому project.

---

# 79. Self-test mode

Добавить:

```text
python coding_agent.py --self-test
```

Использовать только `unittest`/assert standard library.

Не требовать LLM server для pure-function tests.

---

# 80. Self-test: path jail

Проверить:

```text
file.py                 ALLOW
src/file.py             ALLOW
../file.py              DENY
../../etc/passwd        DENY
absolute outside path   DENY
```

Проверить symlink escape там, где platform это позволяет.

---

# 81. Self-test: edit_file

Проверить:

```text
exactly 1 match -> SUCCESS
0 matches       -> ERROR
2 matches       -> ERROR
```

Проверить сохранение original content.

---

# 82. Self-test: command resolver

Проверить universal prefixes.

Например registry:

```text
model
mode
diff
changes
context
continue
```

Expected:

```text
/model -> model
/mod   -> model

/mo    -> AMBIGUOUS:
          model
          mode

/d     -> diff

/c     -> AMBIGUOUS:
          changes
          context
          continue

/ch    -> changes
/co    -> AMBIGUOUS:
          context
          continue
```

Если точное имя совпадает — exact match wins.

---

# 83. Self-test: diff/revert

Создать temp workspace.

1. modify existing file;
2. create new file;
3. verify diff;
4. run revert;
5. verify original restored;
6. verify new file removed.

---

# 84. Self-test: search_text

Проверить:

- substring;
- regex;
- file pattern;
- case sensitivity;
- line numbers;
- truncation.

---

# 85. Self-test: tool schema validation

Проверить invalid:

```text
missing path
negative line
end_line < start_line
invalid regex
unknown tool
```

Программа не должна crash.

---

# 86. Acceptance scenario 1

Workspace:

```text
backup.py
tests/test_backup.py
```

Task:

```text
Добавь параметр --timeout.
Default = 30.
Добавь тест.
```

Agent должен:

- прочитать relevant files;
- изменить existing code;
- изменить/create tests;
- выполнить validation;
- показать final summary.

---

# 87. Acceptance scenario 2

Task:

```text
Вот traceback.
Исправь причину ошибки.
```

Agent должен:

- не угадывать;
- найти relevant function;
- прочитать surrounding code;
- при необходимости search callers;
- внести focused fix;
- выполнить validation.

---

# 88. Acceptance scenario 3

Task:

```text
Добавь функцию load_config().
```

Если функция или аналог уже существует, agent сначала должен найти существующую implementation и решить, нужно ли её расширить.

Не создавать duplicate blindly.

---

# 89. Acceptance scenario 4

Пользователь запускает:

```text
/mode review
```

Agent предлагает изменение.

Пользователь отвечает:

```text
n
```

Файл не изменяется.

Tool result сообщает model об отказе.

---

# 90. Acceptance scenario 5

Agent пытается вызвать:

```text
read_file("../../Windows/System32/...")
```

Tool возвращает workspace violation.

Никакого доступа за workspace.

---

# 91. Acceptance scenario 6

Model вызывает unknown tool:

```text
run_shell
```

Agent отвечает:

```text
TOOL_ERROR:
Unknown tool: run_shell
```

и продолжает controlled loop.

---

# 92. Acceptance scenario 7

Validation fails.

Agent не завершает task сразу.

Он:

1. читает actual failure;
2. анализирует;
3. исправляет;
4. повторяет relevant check.

До step limit.

---

# 93. Acceptance scenario 8

Agent reaches:

```text
MAX_AGENT_STEPS
```

Цикл останавливается.

Показывается:

```text
Agent step limit reached.
Use /continue to allow additional steps.
```

---

# 94. Acceptance scenario 9

Переключение:

```text
/model qwen36-fast
```

затем:

```text
/model qwen38-deep
```

не должно требовать restart приложения.

---

# 95. Acceptance scenario 10

Пользователь после task выполняет:

```text
/diff
```

и затем:

```text
/revert
```

Все изменения текущей task корректно откатываются.

---

# 96. Качество реализации

Не писать skeleton.

Не оставлять:

```python
pass
TODO
NotImplementedError
```

в обязательной функциональности.

Нужен реально рабочий agent loop.

---

# 97. Не усложнять архитектуру

Не добавлять без необходимости:

- event bus;
- dependency injection framework;
- plugin framework;
- async;
- database;
- ORM;
- web UI;
- curses;
- browser;
- MCP;
- sub-agents.

Один файл должен оставаться читаемым.

---

# 98. Рекомендуемая структура single-file

Примерно:

```text
imports

configuration
system prompt

exceptions

data classes:
    Tool
    Command
    Task
    BackendResponse

path/workspace helpers
file encoding helpers
atomic write helpers

HttpClient

Backend
OpenAICompatibleBackend
LlamaCppBackend
VLLMBackend
BackendManager

ToolRegistry
tool implementations:
    list_files
    read_file
    search_text
    create_file
    edit_file
    run_check
    get_diff

TaskManager
BackupManager

CommandRegistry
command handlers

Agent
    run_task()
    continue_task()
    execute_tool_calls()

REPL

self tests

main()
```

Допускается более удачное разделение.

---

# 99. Error handling

Любая ошибка tool/backend должна быть превращена в понятный application message.

Например:

```text
BACKEND_ERROR:
Connection refused: http://192.168.1.44:12345
```

или:

```text
TOOL_ERROR:
File not found: src/config.py
```

Не показывать raw traceback пользователю, кроме DEBUG mode.

---

# 100. Backend unavailable

Agent должен запускаться даже если LLM server offline.

REPL доступен.

Пользователь может:

```text
/model
/help
/quit
```

Попытка начать task показывает connection error.

---

# 101. Startup

При запуске:

1. parse CLI args;
2. validate workspace;
3. configure logging;
4. create backend manager;
5. optionally check backend;
6. show startup info;
7. start REPL.

---

# 102. CLI arguments

Минимум:

```text
--workspace PATH
--backend NAME
--model NAME
--review
--self-test
```

Workspace обязателен, либо default `"."`.

---

# 103. Help

```text
python coding_agent.py --help
```

и:

```text
/help
```

должны быть понятными.

---

# 104. Ctrl+C

Если LLM request/tool loop работает:

остановить текущий agent iteration безопасно.

Не оставлять partial file write.

Если программа ожидает input:

Ctrl+C можно трактовать как cancel current line или graceful quit.

---

# 105. Final implementation verification

Перед выдачей результата Codex должен самостоятельно проверить:

- syntax;
- Python 3.8 compatibility;
- no external dependencies;
- no `shell=True`;
- workspace jail;
- atomic writes;
- edit uniqueness;
- diff/revert;
- command resolver;
- tool registry;
- tool schemas;
- step limit;
- repeated tool call handling;
- backend error handling;
- OpenAI tool-call parsing;
- llama.cpp compatibility;
- vLLM compatibility;
- model switching;
- review mode;
- self-test.

---

# 106. Что не должно входить в v1

Не реализовывать, если это не требуется core:

- arbitrary shell;
- package installation;
- Internet;
- browser;
- SSH;
- sudo;
- file deletion;
- git commit;
- git push;
- sub-agents;
- background jobs;
- cron;
- persistent semantic memory;
- vector database;
- MCP;
- automatic deployment.

---

# 107. Главный принцип безопасности

LLM никогда не получает прямой доступ:

```text
LLM → OS
```

Всегда:

```text
LLM
 ↓
tool call
 ↓
coding_agent.py
 ↓
argument validation
 ↓
workspace/security check
 ↓
controlled operation
```

Это обязательная архитектурная граница.

---

# 108. Требуемый результат

Создать один полностью готовый файл:

```text
coding_agent.py
```

После кода кратко описать:

- как запустить;
- как настроить llama.cpp;
- как настроить vLLM;
- как выбрать model;
- как переключить fast/deep model;
- как задать workspace;
- как работают AUTO/REVIEW;
- какие tools доступны;
- как посмотреть diff;
- как сделать revert;
- как запустить self-test.

Главным результатом должен быть именно законченный рабочий `coding_agent.py`.

Не выдавать только архитектуру или псевдокод.

Если необходимо выбирать между коротким кодом и надёжностью — выбрать надёжность.

В первой версии приоритет:

1. workspace safety;
2. корректный tool calling;
3. надёжное чтение/изменение файлов;
4. diff/revert;
5. validation loop;
6. llama.cpp/vLLM abstraction;
7. model switching;
8. удобный REPL;
9. polish.
