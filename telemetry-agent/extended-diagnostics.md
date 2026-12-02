# Диагностика VictoriaMetrics, S3, Keepalived и Alertmanager

Проверяемые экземпляры перечисляются в [разделе oss](diagnostics-guide.md#экземпляры-по-в-разделе-oss). Чтобы сопоставить результаты в одной карточке, создайте отдельную цель для каждого узла и для входного адреса, которым пользуется клиент. Свойство `observed_at` показывает, когда снят текущий статус. Для причины исторического сбоя дополните его журналами и рядами за нужный интервал.

| ПО и тип YAML | Операции | Инструкции |
| --- | --- | --- |
| VictoriaMetrics Single-node `victoriametrics` | `health`, `query_check`, `query_metrics`, `storage_metrics` | [Общее состояние](skills/builtin/victoriametrics-single/SKILL.md), [Запись и диск](skills/builtin/victoriametrics-single-ingestion/SKILL.md) |
| VictoriaMetrics Cluster `vmselect`, `vminsert`, `vmstorage` | `health` на каждой роли. `query_check` и `query_metrics` для `vmselect`, `ingestion_metrics` для `vminsert`, `storage_metrics` для `vmstorage` | [Общее состояние кластера](skills/builtin/victoriametrics-cluster/SKILL.md), [Частичные ответы и потери записи](skills/builtin/victoriametrics-cluster-partial/SKILL.md) |
| Ceph `ceph_rgw`, `ceph_exporter` | `s3_probe`, `swift_health`, `rgw_metrics`, `rados_metrics` | [Состояние шлюза](skills/builtin/ceph-rgw-health/SKILL.md), [Ошибки и задержка S3](skills/builtin/ceph-rgw-s3-errors/SKILL.md) |
| MinIO `minio`, балансировщики `nginx`, `haproxy` | `live`, `ready`, `read_quorum`, `write_quorum`, `s3_probe`, `api_metrics`, `drive_metrics`, `connections` NGINX и `backend_metrics` HAProxy | [Разбор S3](skills/builtin/minio-s3/SKILL.md), [Проверка MinIO через балансировщик](skills/builtin/minio-load-balancer/SKILL.md) |
| Keepalived `keepalived`, Node Exporter `ipvs` | `vrrp_metrics`, `backends`, `traffic` | [VRRP и VIP](skills/builtin/keepalived-health/SKILL.md), [IPVS, включая DR](skills/builtin/keepalived-ipvs/SKILL.md) |
| Alertmanager `alertmanager` | `health`, `ready`, `status`, `alerts`, `notification_metrics` | [Общее состояние](skills/builtin/alertmanager-health/SKILL.md), [Пропало уведомление](skills/builtin/alertmanager-missing-notification/SKILL.md) |

В `metric_labels` можно указать обязательные точные метки для отбора строк. Агент берёт компактную выборку по фиксированному набору имён метрик и помечает усечение. Пустая выборка может означать, что экспортер не отдаёт эти имена или что фильтр слишком узкий. Если полный ответ экспортера превышает `limits.response_bytes`, можно увеличить лимит или читать нужные ряды через Prometheus. Сравнение счётчиков выполняйте по историческим рядам с учётом сбросов. Для HAProxy нулевые варианты метки `state` в показателях статуса исключаются из снимка, чтобы были видны заявленные состояния.

## VictoriaMetrics

Для Single-node укажите обычный HTTP URL. Для кластера заведите цель на каждый `vmselect`, `vminsert` и `vmstorage`. `query_check` использует конкретное имя из `probe_metrics`. Для `vmselect` укажите `tenant` строкой, допускаются `accountID` и `accountID:projectID`. Агент выполняет запрос с `deny_partial_response=1` и сохраняет код, `status`, `isPartial` и число рядов. Проверка не записывает данные. Используйте сигнал, который ожидаете видеть прямо сейчас. [VictoriaMetrics Cluster](https://docs.victoriametrics.com/cluster-victoriametrics/) · [VictoriaMetrics Single-node](https://docs.victoriametrics.com/victoriametrics/)

```yaml
oss:
  victoriametrics:
  - name: single
    url: http://vm-single:8428
    probe_metrics:
    - up
  vmselect:
  - name: reader-1
    url: http://vmselect-1:8481
    tenant: '42:0'
    probe_metrics:
    - up
  vminsert:
  - name: writer-1
    url: http://vminsert-1:8480
  vmstorage:
  - name: storage-1
    url: http://vmstorage-1:8482
```

Для чтения рядов за время сбоя можно дополнительно указать `type: prometheus` с URL Single-node или с базовым путём tenant на `vmselect`, например `http://vmselect-1:8481/select/42:0/prometheus`. Необязательные метки поиска задаются в `sources.<имя>.search.labels`. Если сама VictoriaMetrics недоступна, полезны журналы в другом хранилище и метрики независимого мониторинга.

## Ceph RGW и MinIO через балансировщик

`s3_probe` делает неподписанный GET к S3-корню, сохраняя HTTP-код и из XML только `Code` и `RequestId`, если они есть. Примеры MinIO ниже используют несколько адресов одной системы. `ready` через прокси сравнивается с `ready` напрямую. Кворум чтения и записи проверяется отдельно. `403 AccessDenied` от S3 подтверждает, что шлюз ответил на неподписанный запрос. Для авторизованной операции нужно подтверждение из клиентских логов или настроенной внешней пробы. `swift_health` полезен при включённом стандартном маршруте Swift на RGW. [Ceph S3 API](https://docs.ceph.com/en/latest/radosgw/s3/serviceops/) · [Маршрут Swift](https://github.com/ceph/ceph/blob/main/src/rgw/rgw_appmain.cc) · [MinIO Health](https://docs.min.io/aistor/reference/aistor-server/http-endpoints/#health-probes)

```yaml
oss:
  ceph_rgw:
  - name: rgw-1
    url: https://rgw-1:7480
  ceph_exporter:
  - name: rgw-counters
    url: http://ceph-exporter:9926/metrics
    metric_labels:
      ceph_daemon: client.rgw.rgw-1
  - name: ceph-storage
    url: http://ceph-mgr:9283/metrics
  minio:
  - name: s3-via-proxy
    url: https://s3.example.invalid
  - name: minio-a
    url: https://minio-a:9000
    token_env: MINIO_METRICS_TOKEN
  - name: minio-b
    url: https://minio-b:9000
  nginx:
  - name: nginx
    url: http://nginx:8080/stub_status
  haproxy:
  - name: haproxy-minio
    url: http://haproxy:8404/metrics
    metric_labels:
      proxy: minio_nodes
```

Оставьте в YAML только реально установленные балансировщики. Для `ceph_exporter`, `nginx` и `haproxy` в `url` укажите полный адрес нужного endpoint. NGINX `stub_status` показывает общие счётчики соединений. Состояние конкретного upstream берите из access/error logs. HAProxy Prometheus exporter даёт метки пула, сервера и состояния проверки. `api_metrics` и `drive_metrics` MinIO используют метрики v3. Если они защищены токеном, настройте `token_env` для URL узла. Для инсталляций с метриками v2 используйте исторические ряды от настроенного мониторинга. [Ceph Monitoring](https://docs.ceph.com/en/latest/monitoring/) · [MinIO Metrics v3](https://docs.min.io/aistor/operations/monitoring/metrics-and-alerts/metrics-v3/) · [NGINX stub_status](https://nginx.org/en/docs/http/ngx_http_stub_status_module.html) · [Поля статистики HAProxy](https://www.haproxy.com/documentation/haproxy-runtime-api/reference/show-stat/)

## Keepalived и Alertmanager

`keepalived` указывает на полный URL экспортера каждого узла. `ipvs` указывает на метрики Node Exporter с коллектором IPVS на director. Можно фильтровать `backends` по VIP и порту. Чтобы `traffic` сохранил глобальные счётчики того же хоста, используйте отдельную цель без фильтра по VIP. VRRP, наличие VIP и прохождение соединения через IPVS дают разные наблюдения. При Direct Routing проверьте отдельно, какой узел владеет VIP, доходит ли запрос до real server и возвращается ли ответ клиенту напрямую. Режим `Route`, `Masq` или `Tunnel` и таблицу виртуальных серверов можно передать в очищенном выводе `ipvsadm -Ln` и `ipvsadm -Ln --stats` через `--file`. [Keepalived](https://keepalived.org/) · [Экспортер Keepalived](https://github.com/mehdy/keepalived-exporter#metrics) · [Коллектор IPVS](https://github.com/prometheus/node_exporter/blob/master/collector/ipvs_linux.go)

```yaml
oss:
  keepalived:
  - name: vrrp-a
    url: http://director-a:9650/metrics
  - name: vrrp-b
    url: http://director-b:9650/metrics
  ipvs:
  - name: ipvs-vip-a
    url: http://director-a:9100/metrics
    metric_labels:
      local_address: 192.0.2.15
      local_port: '443'
  - name: ipvs-total-a
    url: http://director-a:9100/metrics
  alertmanager:
  - name: alertmanager-a
    url: http://alertmanager-a:9093
    alert_names:
    - DiskAlmostFull
    - ServiceDown
```

В Alertmanager `status` возвращает версию, запуск и состояние HA без текста конфигурации. `alerts` читает текущее состояние для разрешённого имени и показывает причины подавления и получателя. `notification_metrics` возвращает показатели доставки и перезагрузки конфигурации. Для алерта, который уже завершился, проверьте историю исходного правила и журналы Alertmanager. [Alertmanager Management API](https://prometheus.io/docs/alerting/latest/management_api/) · [Alertmanager API v2](https://github.com/prometheus/alertmanager/blob/main/api/v2/openapi.yaml)

Начните с [alertmanager-health](skills/builtin/alertmanager-health/SKILL.md), чтобы проверить доступность экземпляров, HA и перезагрузку конфигурации. Для выбранного пропавшего уведомления используйте [alertmanager-missing-notification](skills/builtin/alertmanager-missing-notification/SKILL.md). Текущий `alerts` содержит только часть меток. Полные метки, соответствующий silence, настройки маршрута и интервалы ожидания при необходимости запрашиваются у инженера. Операции чтения полной конфигурации и `/api/v2/silences` в агенте отсутствуют. История счётчиков берётся из настроенного Prometheus. Для `rate` и `increase` требуется выражение в профиле или предоставленный инженером результат. `alertmanager_cluster_messages_queued` читается через Prometheus при наличии этой метрики, в `notification_metrics` она не включена.

## Пример запуска

Добавьте в выбранный фрагмент `model` и `skill_paths: [skills/builtin]` согласно основному руководству. Для диагностики нескольких узлов в одном разборе можно поднять `limits.requests`.

```bash
python3.8 telemetry-agent.py --config telemetry-agent.yml manual \
  --skill minio-load-balancer --at '2026-12-01T10:00:00+03:00' \
  --question 'С чем связаны 503 через балансировщик MinIO? Сравни с прямыми проверками узлов.'
```
