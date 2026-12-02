# Каталог инструкций для агента телеметрии

Skill описывает, какие признаки искать, в каком порядке читать данные и чем подтверждать вывод. Имена индексов, полей, метрик и меток агент получает из настроек и обнаружения. Если контур использует собственные имена, их можно добавить в локальную копию инструкции. Операции чтения определяются [настройкой агента](../investigation-guide.md).

## Порядок разбора по toolsets HolmesGPT

При подготовке использованы инструкции и описания операций из коммита HolmesGPT [`9b3654e`](https://github.com/HolmesGPT/holmesgpt/tree/9b3654e2c05f10637bf9bb7cee6883762ed59b8d/holmes/plugins/toolsets). Для Docker, Helm и Kubernetes Logs источником служили определения операций. Для RabbitMQ, Cilium, Argo CD и VictoriaLogs также использовались инструкции для модели. У Bash инструкция HolmesGPT описывает выполнение и согласование команд. Наш `bash-job` содержит порядок разбора уже выполненного задания по событиям и stderr.

| Skill | Что ищет | Исходный toolset |
| --- | --- | --- |
| [docker-runtime](builtin/docker-runtime/SKILL.md) | Причину завершения, историю контейнера и сбои на уровне хоста | [Docker](https://github.com/HolmesGPT/holmesgpt/blob/9b3654e2c05f10637bf9bb7cee6883762ed59b8d/holmes/plugins/toolsets/docker.yaml) |
| [kafka-consumer-lag](builtin/kafka-consumer-lag/SKILL.md) | Топик, группу, партиции, движение смещений и сбои брокеров или consumer | [Kafka](https://github.com/HolmesGPT/holmesgpt/blob/9b3654e2c05f10637bf9bb7cee6883762ed59b8d/holmes/plugins/toolsets/kafka.py) |
| [rabbitmq-cluster](builtin/rabbitmq-cluster/SKILL.md) | Разделение кластера, ресурсные тревоги и причины роста очередей | [RabbitMQ](https://github.com/HolmesGPT/holmesgpt/blob/9b3654e2c05f10637bf9bb7cee6883762ed59b8d/holmes/plugins/toolsets/rabbitmq/rabbitmq_instructions.jinja2) |
| [kubernetes-workload](builtin/kubernetes-workload/SKILL.md) | Связь workload с Pod, события планирования и причины срыва rollout | [Kubernetes](https://github.com/HolmesGPT/holmesgpt/blob/9b3654e2c05f10637bf9bb7cee6883762ed59b8d/holmes/plugins/toolsets/kubernetes.yaml) |
| [kubernetes-logs](builtin/kubernetes-logs/SKILL.md) | Логи текущего и предыдущего экземпляров, init-контейнера и sidecar | [Kubernetes Logs](https://github.com/HolmesGPT/holmesgpt/blob/9b3654e2c05f10637bf9bb7cee6883762ed59b8d/holmes/plugins/toolsets/kubernetes_logs.yaml) |
| [helm-release](builtin/helm-release/SKILL.md) | Ревизию, этап установки, ошибку hook и готовность ресурсов | [Helm](https://github.com/HolmesGPT/holmesgpt/blob/9b3654e2c05f10637bf9bb7cee6883762ed59b8d/holmes/plugins/toolsets/helm.yaml) |
| [cilium-network](builtin/cilium-network/SKILL.md) | Состояние агента, потоки Hubble, причину drops, DNS и backend | [Cilium](https://github.com/HolmesGPT/holmesgpt/blob/9b3654e2c05f10637bf9bb7cee6883762ed59b8d/holmes/plugins/toolsets/cilium.yaml) |
| [argocd-sync](builtin/argocd-sync/SKILL.md) | Sync, health, Git-ревизию, ошибку контроллера и расхождение ресурса | [Argo CD](https://github.com/HolmesGPT/holmesgpt/blob/9b3654e2c05f10637bf9bb7cee6883762ed59b8d/holmes/plugins/toolsets/argocd.yaml) |
| [bash-job](builtin/bash-job/SKILL.md) | Запуск задания, первый упавший шаг, stderr и код завершения | [Инструкция для Bash в HolmesGPT](https://github.com/HolmesGPT/holmesgpt/blob/9b3654e2c05f10637bf9bb7cee6883762ed59b8d/holmes/plugins/toolsets/bash/bash_instructions.jinja2) |
| [victorialogs-search](builtin/victorialogs-search/SKILL.md) | Поток, поля, окно и условия небольшой выгрузки записей | [VictoriaLogs](https://github.com/HolmesGPT/holmesgpt/blob/9b3654e2c05f10637bf9bb7cee6883762ed59b8d/holmes/plugins/toolsets/victorialogs/instructions.jinja2), [LogsQL](https://docs.victoriametrics.com/victorialogs/logsql/#stream-filter) |

## Инструкции по документации продуктов

| Skill | Что ищет | Источники |
| --- | --- | --- |
| [redis-latency](builtin/redis-latency/SKILL.md) | `maxclients`, отклонённые соединения, Slow Log и признаки задержки сохранения | [Redis Latency](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/latency/), [Slow Log](https://redis.io/docs/latest/commands/slowlog-get/) |
| [ceph-storage](builtin/ceph-storage/SKILL.md) | OSD и PG, `SLOW_OPS`, доступность, потерю избыточности и заполнение | [Ceph Health Checks](https://docs.ceph.com/en/latest/rados/operations/health-checks/) |
| [minio-s3](builtin/minio-s3/SKILL.md) | S3 request ID, отказ по операции, задержку первого байта и состояние дисков | [MinIO Metrics](https://github.com/minio/minio/blob/master/docs/metrics/prometheus/README.md), [Metrics v3](https://docs.min.io/aistor/operations/monitoring/metrics-and-alerts/metrics-v3/), [HTTP Endpoints](https://docs.min.io/aistor/reference/aistor-server/http-endpoints/) |
| [haproxy-backend](builtin/haproxy-backend/SKILL.md) | Backend, таймеры, очередь и причину завершения попытки | [HAProxy Timing Events](https://www.haproxy.com/documentation/haproxy-configuration-manual/2-6r1/#8.4) |
| [nginx-upstream](builtin/nginx-upstream/SKILL.md) | Статусы и тайминги отдельных попыток через upstream | [NGINX Upstream Variables](https://nginx.org/en/docs/http/ngx_http_upstream_module.html#variables) |
| [deckhouse-module](builtin/deckhouse-module/SKILL.md) | Состояние модуля, ModuleRelease, валидацию и сбой hook | [Deckhouse Module Troubleshooting](https://deckhouse.io/products/kubernetes-platform/documentation/v1/architecture/module-development/run/) |
| [clickhouse-performance](builtin/clickhouse-performance/SKILL.md) | Медленный запрос, размер чтения, parts и ошибки очереди репликации | [system.query_log](https://clickhouse.com/docs/reference/system-tables/query_log), [system.replication_queue](https://clickhouse.com/docs/reference/system-tables/replication_queue) |

Для общего случая, когда по симптомам ещё неизвестен затронутый компонент, есть [api-5xx](builtin/api-5xx/SKILL.md). [kubernetes-troubleshooting](builtin/kubernetes-troubleshooting/SKILL.md) адаптирован из исторической инструкции HolmesGPT для общей диагностики Kubernetes через доступную телеметрию. Он связывает workload, Pod, контейнер, Service и узел. После локализации используются `kubernetes-workload` или `kubernetes-logs`. Ссылка на исходник приведена в самом Skill.

В [руководстве по диагностике продуктов](../diagnostics-guide.md) приведены отдельные общие и частные Skills для OpenSearch, Elasticsearch, OpenSearch Dashboards, Prometheus, Consul, Vault, Grafana, Jaeger и Kafka. Их операции появляются после настройки соответствующей цели в `oss.<тип ПО>`.

[Дополнение по VictoriaMetrics, S3, Keepalived и Alertmanager](../extended-diagnostics.md) содержит новые Skills, операции и варианты подключения. Для MinIO отдельно описан сценарий, когда перед узлами стоит NGINX или HAProxy.

## Порядок диагностики и получение данных

Подготовленные для агента инструкции содержат доступные источники, порядок проверки, условия выбора следующего шага, запрос недостающих данных и этапы локализации сбоя. В общих Skills сначала проверяется состояние продукта. Частные Skills разбирают конкретный симптом.

| Данные | Как получает агент |
| --- | --- |
| Текущее состояние API, ограниченная выборка объектов и метрик | Операцией `diagnose`, если соответствующая цель настроена и показана модели |
| Логи и история метрик | Через доступные `explore` и `read`, в пределах разрешённых источников и интервала |
| Вычисления `rate` и `increase` | Через уже настроенное выражение в профиле. Если его нет, результат запрашивается у инженера |
| Конфигурация продукта, вывод CLI, полные метки или поля, которые операция не возвращает | Из уже приложенных данных либо через конкретный запрос инженеру |

Вызов команды или дополнительного API, упомянутого в инструкции, возможен только при наличии соответствующего инструмента в текущем контексте. В остальных случаях инженер передаёт короткий очищенный экспорт. В разовом CLI запрос записывается в строковое поле `missing` с объектом, интервалом, нужными полями и проверяемой гипотезой; продолжение выполняется новым запуском с `--file`. В `manual --tui` модель также может задать вопрос инженеру: ответ и экспорт через `/attach ПУТЬ` передаются следующей репликой того же диалога с сохранением контекста и оснований. Сам Skill не добавляет инструментов выполнения команд.

Текущий успешный снимок подтверждает состояние на `observed_at`. Для вывода о прошедшем инциденте нужны история или журнал за соответствующее окно. Ошибка доступа, недоступность источника и усечённый результат оставляют проверку незавершённой. В отчёте следует обозначить последний подтверждённый этап и следующую непроверенную границу.

Для Alertmanager начните с [общей диагностики](builtin/alertmanager-health/SKILL.md). Если доступность и вход алерта подтверждены, а конкретное уведомление отсутствует, переходите к [подробному сценарию](builtin/alertmanager-missing-notification/SKILL.md). Он последовательно проверяет подавление, маршрут, ожидание и доставку.

## Версия и совместимость

Во всех инструкциях `builtin` есть начальный раздел проверки версии. Сохраняются полная версия и сборка работающего процесса, экземпляр, роль, редакция, время и источник подтверждения. Первая цифра помогает выбрать ветку, а точный релиз нужен для изменений внутри ветки. Для Collector 0.x, Kubernetes 1.x и календарных релизов MinIO учитывается более подробный номер. Версии продукта, экспортера, клиента, плагина и протокола API фиксируются отдельно.

| Источник | Что можно установить |
| --- | --- |
| Alertmanager `status`, Grafana `health`, Dashboards `status`, Vault `health` или `seal_status` | Версию отвечающего экземпляра, если поле присутствует |
| Vault `ha_status` | Версии возвращённых HA-узлов, если поля доступны и выборка полна |
| Разрешённые логи и метрики сборки | Версию связанного с ними процесса в момент записи |
| Очищенный экспорт инженера | Недостающие версии узлов, сборки, плагины и время обновления |

Новых операций чтения версии не требуется для использования этих инструкций. Там, где текущая операция версию не возвращает, Skill указывает другой источник либо конкретный запрос инженеру. Имя тега, версия Helm chart и ответ через VIP требуют сверки с фактически работающими экземплярами.

При смешанном составе агент выясняет роли и версии узлов, этап обновления, допустимость комбинации и время появления ошибок. Штатное обновление может временно включать разные версии. Причину подтверждают ошибками совместимости, влиянием на затронутый маршрут и сопоставлением с успешными экземплярами. Неизвестная версия записывается в `missing` с указанием зависящей от неё проверки. Общая диагностика продолжается. Для прошлого инцидента нужна история версий на соответствующее время.

Версии и оценка совместимости включаются в существующие `summary` и `cause`, запрос данных — в строковый `missing`, основания — в `evidence` и ссылки на них. Отдельных новых полей карточки нет. Например, запрос может звучать так — «Нужны полные версии и сборки экземпляров am-a и am-b на момент инцидента, время обновления и связанные сообщения gossip, чтобы проверить гипотезу несовместимости».

Номер ветки в инструкции обозначает выбор диагностического подхода. Он не означает, что все релизы этой ветки проверены на стенде. Перечисленные различия опираются на документацию, приведённую в соответствующем Skill. Перенесённый `kubernetes-troubleshooting` адаптирован для использования в `builtin`.

## OpenTelemetry Collector

[opentelemetry-collector-health](builtin/opentelemetry-collector-health/SKILL.md) разбирает приём, обработку, очередь, экспорт и доступность backend. В нём учтены версия и состав дистрибутива, роли Agent и Gateway и различия реплик. Имя метрики выбирается по фактической выдаче, а отказ при обработке сопоставляется с повторными попытками и итогом доставки. Текущие источники агента дают логи и метрики. Вывод Kubernetes, конфигурацию и недоступные агенту диагностические endpoints предоставляет инженер.

## Использование с локальной моделью

Включите весь каталог через `skill_paths: [skills/builtin]`. Пути разрешаются относительно YAML-файла конфигурации, а не текущего рабочего каталога. Один и тот же каталог используется в CLI, TUI, online и при обработке Alertmanager. Если запускаете агент для заранее известной системы, можно подключить только подходящие каталоги. Например, для разбора ошибок прокси и Redis.

```yaml
skill_paths:
  - skills/builtin/api-5xx
  - skills/builtin/haproxy-backend
  - skills/builtin/redis-latency
```

Затем явно укажите `--skill`, если сценарий уже известен. Текст будет доступен модели с первого вызова. Для автоматического выбора модель сначала видит краткие описания, а загрузка выбранного Skill занимает один шаг из `limits.requests`.

```bash
python3.8 telemetry-agent.py --config telemetry-agent.yml skills
python3.8 telemetry-agent.py --config telemetry-agent.yml manual \
  --skill haproxy-backend --at '2026-11-30T14:10:00+03:00' \
  --question 'За счёт какого этапа выросла задержка backend orders?'
```

## Skills в интерактивном TUI

Запустите диалог с тем же YAML и при необходимости заранее выбранным Skill:

```bash
python3.8 telemetry-agent.py --config telemetry-agent.yml manual --tui \
  --at '2026-12-01T14:10:00+03:00' --skill haproxy-backend
```

| Команда TUI | Назначение |
| --- | --- |
| `/skills` | Показать подключённые инструкции и их описания |
| `/skill redis-latency` | Загружать эту инструкцию с первого вызова модели следующей реплики |
| `/skill off` | Убрать явный выбор начального Skill; модель продолжит выбирать инструкции сама |
| `/attach /path/export.txt` | Приложить UTF-8 экспорт к следующему вопросу или ответу инженера |
| `/files`, `/detach` | Посмотреть или удалить ещё не отправленные вложения |
| `/context` | Посмотреть время расследования, выбранный начальный Skill и объём истории |
| `/new` | Очистить историю, основания и вложения, начать расследование на текущее время |
| `/at 2026-12-01T15:00:00+03:00` | Очистить контекст и установить другое время инцидента |

Команды и сообщения отправляются через **Ctrl+G** или **Alt+Enter**; Enter добавляет новую строку. Путь с пробелами в `/attach` заключите в кавычки. Полное управление описано в [README агента](../README.md#диалог-в-tui).

Например, инженер спрашивает о задержке прокси. Модель использует `haproxy-backend`, получает доступные логи и метрики, затем запрашивает недостающую конфигурацию backend. Инженер выполняет `/attach /path/haproxy.txt` и отправляет ответ с именем backend. Следующая реплика учитывает прошлые вопросы, выводы, загруженные инструкции и основания с неизменными ID. Модель может дополнительно загрузить `redis-latency`, если телеметрия указывает на Redis.

Явно выбранный Skill не ограничивает модель только этой инструкцией: остальные подключённые Skills остаются доступны. `/skill off` не удаляет уже загруженные инструкции из контекста. `/new` и `/at` очищают историю и загруженные в ней инструкции, но сохраняют явный начальный выбор `/skill`. Чтобы вернуться к полностью автоматическому выбору в новом расследовании, дополнительно выполните `/skill off`.

Если для продолжения необходим ответ инженера, модель может вернуть уточнение; запуск сохраняется со статусом `needs_input`, если не возникли другие проблемы. Ответьте в том же диалоге. При ограничениях источников или анализа статус может быть `partial`. В CLI недостающие данные указываются в `missing`; online и Alertmanager не ожидают интерактивного ответа инженера.

Лимиты операций и времени действуют на каждую реплику. История, основания и тела загруженных Skills входят в `limits.context_bytes`; автоматическая загрузка инструкции расходует шаг `limits.requests`. При переполнении контекста начните `/new` и передайте краткую сводку и необходимые экспорты заново. История активного диалога находится в памяти, завершённые реплики сохраняются в SQLite с `RUN_ID`; автоматического восстановления TUI после выхода нет.

## Экспорты и границы доступа

Docker, Kubernetes, Helm, Argo CD, Hubble и другие системы разбираются по данным, уже экспортированным в настроенные источники. Если нужное состояние существует только в CLI или недоступном агенту API продукта, передайте короткий очищенный экспорт через `--file` в CLI или `/attach` в TUI. Для VictoriaLogs это может быть результат LogsQL за нужный интервал. Для Bash это вывод конкретного задания. Сама инструкция использует существующие операции чтения агента и не добавляет инструмент выполнения команд или новый API.

Включение Skill не настраивает подключения: источники телеметрии задаются в `sources`, экземпляры ПО для диагностики — в `oss`. Команды из текста инструкции агент не исполняет, доступ к удалённой файловой системе через SSH не появляется. Если операция не предоставлена в текущем контексте, модель должна запросить конкретный экспорт у инженера и обозначить непроверенный этап.
