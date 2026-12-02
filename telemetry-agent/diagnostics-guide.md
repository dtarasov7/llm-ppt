# Диагностика инфраструктурных продуктов

Агент может проверить продукт, который сам служит источником телеметрии. Например, при исчезновении рядов сначала проверить, готов ли Prometheus, затем проверить нужный scrape pool и сопоставить снимок с журналом из Loki. Один разбор может вызывать операции нескольких продуктов, если они перечислены в `oss`.

## Экземпляры ПО в разделе oss

`sources` описывает источники телеметрии, `oss` — конкретные экземпляры ПО для диагностики. В `oss` ключ `grafana`, `prometheus` и другие обозначает тип поддерживаемого ПО. `name` — выбранное администратором имя экземпляра, например grafana-1. Имя должно быть уникальным внутри типа. Несколько экземпляров одного типа задаются списком.

```yaml
model:
  url: http://127.0.0.1:8080
  name: local-model

oss:
  grafana:
    - name: grafana-1
      url: https://grafana-1.example.invalid
      token_env: GRAFANA_ONE_TOKEN
      datasources: [prom-main]
      dashboards: [orders]
    - name: grafana-2
      url: https://grafana-2.example.invalid
      token_env: GRAFANA_TWO_TOKEN
  prometheus:
    - name: prom-1
      url: https://prom.example.com
      scrape_pools: [applications]
```

Для диагностики только ПО достаточно `model` и `oss`. В ручном режиме все экземпляры `oss` доступны модели. Она выбирает нужный по имени, URL или найденной связи в телеметрии. Например, запрос «проанализируй состояние прометея prom.example.com» позволяет выбрать prom-1. Наличие экземпляра в конфигурации само по себе не запускает его опрос.

Обязательны `name` и `url` со схемой HTTP(S). Необязательные параметры подключения — `token_env`, `api_key_env` либо `username` с `password_env`, а также `ca_file` и `timeout_seconds`. Секреты берутся из переменных окружения. Проверка TLS остаётся обязательной.

Параметры диагностики задаются в том же объекте экземпляра. У Grafana это `datasources` и `dashboards`, у Prometheus — `scrape_pools`, у OpenSearch — `indices`. У Kafka требуется `cluster_id`, а также доступны `topics` и `groups`. Для Jaeger можно задать `api` и `services`, для vmselect — `tenant` и `probe_metrics`. Параметры и ограничения API сохраняют прежний смысл. Операции, которым нужен разрешённый объект, скрываются, если соответствующий список не задан. Проверки без таких аргументов остаются доступными.

В контексте модели диагностическая цель называется `<тип>.<name>`, например `grafana.grafana-2`. В объекте цели также присутствуют исходное имя и URL. Эти имена используются в аудите, оператору не требуется вводить внутренний идентификатор. Экземпляры из `oss` не участвуют в автоматическом обнаружении источников телеметрии. Для ПО, выполняющего обе роли, настройте соответствующее подключение также в `sources`, при необходимости с другими правами.

Раздел `oss` использует проверенные операции GET и ограничения возвращаемых данных. Он не добавляет SSH, shell или чтение конфигурационных файлов на сервере.

## Операции и Skills

| Продукт и тип подключения | Операции | Общий разбор | Частный случай |
| --- | --- | --- | --- |
| OpenSearch, `opensearch` | `cluster_health`, `node_pressure`, `disk_allocation`, `pending_tasks`, `shards` | [Состояние кластера](skills/builtin/opensearch-health/SKILL.md) | [Шарды и блокировка записи](skills/builtin/opensearch-shards/SKILL.md) |
| Elasticsearch, `elasticsearch` | `cluster_health`, `node_pressure`, `disk_allocation`, `pending_tasks`, `shards` | [Состояние кластера](skills/builtin/elasticsearch-health/SKILL.md) | [Размещение и flood-stage](skills/builtin/elasticsearch-shards/SKILL.md) |
| OpenSearch Dashboards, `opensearch_dashboards` | `status`, `components`, `dashboard` | [Доступность интерфейса](skills/builtin/opensearch-dashboards-health/SKILL.md) | [Saved objects и миграция](skills/builtin/opensearch-dashboards-saved-objects/SKILL.md) |
| Prometheus, `prometheus` | `health`, `ready`, `runtime`, `scrape_targets`, `rule_groups` | [Общее состояние](skills/builtin/prometheus-health/SKILL.md) | [Пропали ряды](skills/builtin/prometheus-scrape/SKILL.md) |
| Consul, `consul` | `leader`, `raft_peers`, `autopilot`, `service_health` | [Raft и здоровье серверов](skills/builtin/consul-health/SKILL.md) | [Регистрация и проверки сервиса](skills/builtin/consul-service-health/SKILL.md) |
| Vault, `vault` | `health`, `seal_status`, `ha_status` | [Роль и доступность узла](skills/builtin/vault-health/SKILL.md) | [Sealed и сбой HA](skills/builtin/vault-sealed-ha/SKILL.md) |
| Grafana, `grafana` | `health`, `datasource`, `datasource_health`, `dashboard` | [Состояние Grafana и её БД](skills/builtin/grafana-health/SKILL.md) | [Пустая панель или отказ datasource](skills/builtin/grafana-datasource/SKILL.md) |
| Jaeger, `jaeger` | `query_services`, `trace_sample` | [Доступность API Query](skills/builtin/jaeger-health/SKILL.md) | [Пропали трассы](skills/builtin/jaeger-missing-traces/SKILL.md) |
| Kafka, `kafka` | `cluster`, `brokers`, `topic_partitions`, `consumer_group`, `group_lag` | [Брокеры и партиции](skills/builtin/kafka-health/SKILL.md) | [Consumer lag](skills/builtin/kafka-consumer-lag/SKILL.md) |

[Дополнительные проверки и примеры YAML](extended-diagnostics.md) охватывают VictoriaMetrics Single-node и Cluster, Ceph RADOS Gateway, MinIO с NGINX и HAProxy, Keepalived с IPVS и Alertmanager.

## Как выполняется проверка

1. Адреса и параметры экземпляров задаёт администратор в `oss`. Несколько экземпляров могут иметь один тип, например `vault-a` и `vault-b`. Если ПО также служит источником телеметрии, отдельно опишите это подключение в `sources`.
2. Модель выбирает цель и операцию. Для некоторых операций нужен точный аргумент из YAML. Если список пуст, агент скрывает операцию, которой нужен аргумент. Для `shards` укажите физические имена индексов. Для `group_lag` список `topics` при наличии дополнительно ограничивает выдачу разрешённой группы.
3. Агент обращается по фиксированному маршруту GET и сохраняет только разрешённые поля, ограниченную выборку строк, код HTTP и время `observed_at`. При недоступности HTTP сохраняется признак ошибки подключения. Перенаправления и ссылки из ответа не используются. Для ответа с HTTP 401 или 403 в карточке есть сам код. Например, по нему видно, что API ответил, а для чтения нужны другие права.
4. Проверки состояния показывают текущий снимок, даже когда `--at` указывает на прошлое. `trace_sample` читает записи по разрешённому сервису непосредственно в окне разбора. Для исторических причин используются логи, ряды или приложенная выгрузка. HTTP 429 от Consul Autopilot и характерные коды Vault сохраняются с диагностическими полями ответа. Это наблюдения о состоянии, поэтому сами по себе они не делают корректно оформленную карточку `partial`.

Поля диагностик собраны по API продуктов. Из HolmesGPT использован подход диагностировать поисковый кластер, узлы и шарды, смотреть состояние сборщиков и правил Prometheus, связывать панели Grafana с источниками, а для Kafka переходить от кластера к топику и группе. [OpenSearch в HolmesGPT](https://holmesgpt.dev/latest/data-sources/builtin-toolsets/elasticsearch/#tools) · [Prometheus](https://holmesgpt.dev/latest/data-sources/builtin-toolsets/prometheus/#capabilities) · [Grafana](https://holmesgpt.dev/latest/data-sources/builtin-toolsets/grafanadashboards/) · [Kafka](https://holmesgpt.dev/latest/data-sources/builtin-toolsets/kafka/)

## Конфигурация

Ниже пример диагностики без готового профиля приложения. Оставьте только экземпляры ПО своего контура. Настройте учётные записи чтения, включая права мониторинга поискового кластера, доступ к выбранным объектам Grafana и `operator:read` для Consul Autopilot. Если продукт расположен за прокси, включите базовый путь в `url`. Для Consul и Vault `token_env` использует `X-Consul-Token` и `X-Vault-Token` соответственно. Для Vault доступны только три endpoint состояния `sys`.

```yaml
model:
  url: http://127.0.0.1:8080
  name: qwen3.8-flash-next-iq3_xxs
  reasoning_effort: none
skill_paths:
- skills/builtin
limits:
  requests: 8
oss:
  opensearch:
  - name: opensearch-prod
    url: https://opensearch.example.invalid
    token_env: OPENSEARCH_TOKEN
    indices:
    - logs-app-2026.12.01
  elasticsearch:
  - name: elasticsearch-prod
    url: https://elastic.example.invalid
    api_key_env: ELASTIC_API_KEY
    indices:
    - monitored-app-2026.12.01
  opensearch_dashboards:
  - name: dashboards-prod
    url: https://console.example.invalid/_dashboards
    token_env: DASHBOARDS_TOKEN
    dashboards:
    - orders-view
  prometheus:
  - name: prometheus-prod
    url: https://prometheus.example.invalid
    scrape_pools:
    - kubelet
    - orders
  consul:
  - name: consul-prod
    url: https://consul.example.invalid
    token_env: CONSUL_TOKEN
    services:
    - orders-api
  vault:
  - name: vault-a
    url: https://vault-a.example.invalid:8200
    token_env: VAULT_DIAGNOSTICS_TOKEN
  grafana:
  - name: grafana-prod
    url: https://grafana.example.invalid
    token_env: GRAFANA_SERVICE_ACCOUNT_TOKEN
    dashboards:
    - orders
    datasources:
    - prod-prom
  jaeger:
  - name: jaeger-prod
    url: https://jaeger.example.invalid
    api: v3
    services:
    - orders-api
  kafka:
  - name: kafka-prod
    url: https://kafka-rest.example.invalid
    token_env: KAFKA_REST_TOKEN
    cluster_id: cluster-id
    topics:
    - orders
    groups:
    - order-workers
```

Тип `kafka` ожидает совместимый Kafka REST Proxy v3. `url` указывает на основание перед `/v3`. Например, если маршруты начинаются с `/kafka/v3`, в `url` включите `/kafka`. Снимок `group_lag` содержит выборку партиций и порядок по убыванию lag среди полученных записей. Ссылки на следующие страницы не запрашиваются, поэтому при пагинации результат помечен как усечённый. При наличии только брокера используйте метрики экспортера и логи. [Kafka REST Proxy API](https://docs.confluent.io/platform/current/kafka-rest/api.html)

Для Grafana используются маршруты `/api`, пока они доступны в вашей версии. Панели первого уровня возвращаются в сокращённом виде, без выражений и настроек авторизации. У `datasource_health` результат зависит от поддержки проверки плагином. Для OpenSearch Dashboards `components` читает список `status.statuses` из формата по умолчанию. Доступ зависит от настройки `/api/status`. [Grafana Data Source API](https://grafana.com/docs/grafana/latest/developer-resources/api-reference/http-api/api-legacy/data_source/) · [Маршрут статуса Dashboards](https://github.com/opensearch-project/OpenSearch-Dashboards/blob/main/src/core/server/status/routes/status.ts) · [Dashboards Saved Objects API](https://docs.opensearch.org/latest/dashboards/management/saved-objects-api/)

## Запуск

```bash
python3.8 telemetry-agent.py --config telemetry-agent.yml manual \
  --skill prometheus-scrape --at '2026-12-01T10:00:00+03:00' \
  --question 'Почему пропали ряды сервиса orders в production?'

python3.8 telemetry-agent.py --config telemetry-agent.yml manual \
  --skill kafka-consumer-lag --at '2026-12-01T10:00:00+03:00' \
  --question 'Почему у order-workers вырос lag в топике orders?'
```

Для чтения истории добавьте независимые подключения в `sources` согласно [руководству по поиску](investigation-guide.md). Для `online` используйте готовый профиль `services`. Если нужны исторические данные о здоровье Prometheus, собирайте его метрики в другой экземпляр или источник. Это позволит разбирать период, когда проверяемый Prometheus был недоступен.

В `queries` и `evidence` сохраняется цель, её операция и параметры запроса. Для чтения серверных статусов см. первичные справочники. [OpenSearch](https://docs.opensearch.org/latest/api-reference/) · [Elasticsearch](https://www.elastic.co/docs/api/elasticsearch/operation/operation-cluster-health) · [Prometheus](https://prometheus.io/docs/prometheus/latest/querying/api/) · [Consul Autopilot](https://developer.hashicorp.com/consul/api-docs/operator/autopilot) · [Vault Health](https://developer.hashicorp.com/vault/api-docs/system/health) · [Vault HA Status](https://developer.hashicorp.com/vault/api-docs/system/ha-status) · [Jaeger](https://www.jaegertracing.io/docs/2.dev/architecture/apis/)

Проверки формата ответов и ограничений на запросы запускаются из корня проекта через `python3.8 -B telemetry-agent/lab/test-diagnostics.py`.
