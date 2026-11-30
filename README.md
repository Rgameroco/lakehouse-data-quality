# Calidad de datos para un lakehouse: compuerta declarativa antes de gold

Framework **ligero y declarativo** de calidad y observabilidad de datos para tablas de un
lakehouse en **Parquet**. Las reglas se escriben en **YAML**, se evalúan con **pyarrow** y el
resultado es una decisión clara: **PASS, WARN o BLOCK**, con código de salida 0, 1 o 2 para
detener una tarea de **Airflow** o un paso de **CI** antes de refrescar la capa gold.

Está construido **sin Great Expectations ni Soda**, a propósito, para que el diseño quede a la
vista: dominio puro, **arquitectura hexagonal** y **Domain-Driven Design**. Se aplica a las
tablas silver de mi pipeline de contrataciones públicas del Perú
([`peru-procurement-data-pipeline`](https://github.com/Rgameroco/peru-procurement-data-pipeline)) y está cubierto por **pruebas unitarias y de integración con pytest**, que corren en segundos y
sin necesitar AWS.

> 🚧 **Estado:** v0.1. El framework, la suite de silver, los reportes, las alertas y las pruebas
> están escritos y funcionan en local con datos sintéticos. Todavía no se ejecuta contra la capa
> silver real en AWS (ver [Roadmap](#roadmap)).

---

## 1. El problema de negocio

En una fintech, los datos de gold alimentan decisiones de crédito: a qué proveedor del Estado
financiar y por cuánto. Un dato malo ahí **cuesta dinero**:

- un **contrato sin adjudicación** infla la cartera de oportunidades con procesos que no existen;
- un **monto negativo** distorsiona la exposición y el tamaño del crédito;
- un **RUC duplicado** en un mismo proceso cuenta dos veces al mismo proveedor.

La regla de negocio es simple y vive en el dominio (`QualityReport.decision`):

| Resultado de los checks | Decisión | Código de salida | Qué pasa con gold |
|---|---|---|---|
| Todos pasan | **PASS** | 0 | Se refresca |
| Solo fallan checks `warn` | **WARN** | 1 | Se refresca y se avisa |
| Falla al menos un check `error` | **BLOCK** | 2 | **No se refresca** hasta corregir |

Una suite inválida también devuelve 2: ante la duda, no se publica.

## 2. Arquitectura de datos

```mermaid
flowchart LR
    S[(S3 / disco<br/>silver en Parquet<br/>tabla/year=AAAA/)] --> Q{{data_quality run<br/>suite YAML}}
    Q -->|PASS / WARN| D[dbt run] --> G[(gold)]
    Q -->|BLOCK| X[Se detiene el DAG]
    Q --> R[Reportes<br/>Markdown · JSON · HTML]
    Q --> H[(Historial JSONL<br/>tendencia por check)]
    Q -.WARN / BLOCK.-> N[Alertas<br/>Slack · SNS]
```

Tipos de check disponibles:

| Tipo | Ejemplo en la suite silver | Nivel |
|---|---|---|
| `not_null` | `contracts.contract_id` no es nulo | fila |
| `unique` (simple o compuesto) | `(ocid, party_id)` único en `parties` | fila |
| `accepted_values` | `contracts.status` en `[pending, active, cancelled, terminated]` | fila |
| `numeric_range` | `awards.amount >= 0` | fila |
| `regex` | `supplier_id` cumple `^PE-RUC-\d{11}$` (RUC de 11 dígitos) | fila |
| `referential_integrity` | `contracts(ocid, award_id)` existe en `awards` | fila |
| `freshness` | el último `tenders.date_published` tiene 3 días o menos | tabla |
| `row_count` | `tenders` tiene al menos 5 filas | tabla |

Cada check tiene severidad `warn` o `error` (por defecto `error`) y su resultado guarda las filas
que fallan, el total y una **muestra** de los valores problemáticos.

## 3. Arquitectura del código: hexagonal + DDD

```mermaid
flowchart TB
    subgraph IN[Adaptadores de entrada]
        CLI[CLI · códigos 0/1/2]
        DAG[Tarea de Airflow]
    end
    subgraph APP[Aplicación]
        UC1[RunQualitySuite]
        UC2[GetCheckTrend]
        PORTS{{Puertos<br/>SuiteLoader · TableReader · ReportWriter<br/>Notifier · ResultsHistory}}
    end
    subgraph DOM[Dominio]
        AGG[QualitySuite · Check y sus 8 tipos<br/>Dataset · TableData<br/>CheckResult · QualityReport · Decision]
    end
    subgraph OUT[Adaptadores de salida]
        YAML[YamlSuiteLoader]
        PQ[ParquetTableReader]
        REP[Markdown · JSON · HTML]
        NOT[SlackWebhookNotifier · SnsNotifier]
        HIS[JsonlHistoryStore]
    end
    CLI & DAG --> UC1 & UC2
    UC1 & UC2 --> PORTS
    UC1 --> AGG
    YAML & PQ & REP & NOT & HIS -. implementan .-> PORTS
```

Las dependencias apuntan **siempre hacia adentro**: el dominio no importa nada externo (ni
pyarrow, ni YAML, ni boto3), la aplicación solo conoce el dominio y sus puertos, y los
adaptadores conocen ambos.

| Capa | Carpeta | Responsabilidad |
|---|---|---|
| **Dominio** | `src/data_quality/domain/` | Checks inmutables, evaluación pura sobre columnas y la regla de decisión. `QualitySuite` es la raíz del agregado. No conoce Parquet, YAML ni AWS. |
| **Aplicación** | `src/data_quality/application/` | Casos de uso (`RunQualitySuite`, `GetCheckTrend`) y los **puertos** (`Protocol`) que necesitan. |
| **Adaptadores** | `src/data_quality/adapters/` | YAML, Parquet, reportes, Slack, SNS, historial JSONL, dataset sintético y CLI. |
| **Composición** | `src/data_quality/bootstrap.py` | El único lugar donde se conectan adaptadores con casos de uso. |

### Decisiones de diseño

- **Evaluación independiente del formato:** los checks reciben un `Dataset` de columnas en
  memoria (`TableData`). Mañana el lector puede ser Athena o Spark y el dominio no cambia.
- **Lectura selectiva:** la suite calcula qué columnas usa cada tabla
  (`QualitySuite.required_columns()`) y el lector Parquet lee **solo esas**, aprovechando el
  formato columnar.
- **Claves compuestas:** en OCDS los IDs de adjudicación se repiten entre procesos (`A1`), así
  que la integridad referencial y la unicidad se validan sobre `(ocid, award_id)`.
- **Fallar cerrado:** si falta una tabla o una columna, el check **falla** con un mensaje claro
  en lugar de ignorarse. Una suite mal escrita devuelve BLOCK.
- **Errores de configuración legibles:** el parser rechaza tipos y campos desconocidos e indica
  archivo, posición y nombre del check. Por ejemplo, al escribir `colum` en lugar de `column`:
  `suites/silver_procurement.yml: check #3 ('tenders_ocid_unique'): campos desconocidos: colum. Campos permitidos: column, columns, name, severity, table, type.`
- **Nulos con semántica de SQL:** solo `not_null` evalúa nulos; el resto de reglas los ignora,
  así un mismo problema no se cuenta dos veces.
- **Las alertas no deciden:** si Slack o SNS fallan, se registra el error pero la decisión se
  mantiene. La compuerta depende de los datos, no de la disponibilidad de un canal.
- **Historial de solo agregado:** una línea JSON por check y ejecución; permite ver si un
  problema mejora o empeora (`trend`) y, en AWS, consultarlo con Athena.
- **Funciones pequeñas con un solo propósito** y nombres que explican la intención
  (`required_columns`, `distinct_sample`, `_reject_unknown_keys`, `failing_rows_change`).

## 4. Estructura del repositorio

```
src/data_quality/
├── domain/                 checks, tablas, resultados y regla de decisión
├── application/            casos de uso y puertos
├── adapters/
│   ├── cli/                entrada: línea de comandos (run, trend, sample)
│   ├── config/             suite en YAML + parser con errores claros
│   ├── parquet/            lector Parquet con particiones Hive (pyarrow)
│   ├── reports/            reportes Markdown, JSON y HTML
│   ├── notifications/      alertas a Slack (webhook) y Amazon SNS
│   ├── history/            historial de resultados en JSON Lines
│   └── sample/             dataset silver sintético con defectos deliberados
└── bootstrap.py            raíz de composición
suites/                     suite silver_procurement.yml
examples/                   tarea de Airflow que bloquea dbt run
tests/
├── unit/                   dominio, aplicación y adaptadores (con dobles en memoria)
└── integration/            Parquet, YAML, archivos y CLI de punta a punta en carpetas temporales
```

## 5. Pruebas

```bash
pip install -e ".[dev]"
pytest -q
```

- **Unitarias** (`tests/unit/`): cada tipo de check, la regla de decisión, el parser de YAML,
  el formato de los reportes, las alertas y los casos de uso con **dobles en memoria** (sin
  red, sin disco, sin AWS; Slack y SNS con clientes falsos).
- **Integración** (`tests/integration/`): la suite real del repo sobre el dataset sintético en
  Parquet, el lector con particiones Hive, el historial JSONL y los códigos de salida del CLI.
- **CI** (GitHub Actions): pytest en Python 3.10 y 3.12, y una compuerta de calidad de ejemplo
  sobre datos sintéticos sin defectos, que debe salir con código 0.

## 6. Cómo ejecutarlo

### Local, sin AWS

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 1. Dataset silver sintético con 4 defectos deliberados
python -m data_quality sample --out data/silver_sample

# 2. Evaluar la suite (escribe reports/<suite>_<fecha>.md y .json)
python -m data_quality run --suite suites/silver_procurement.yml --data-dir data/silver_sample
echo $?        # 2 = BLOCK

# 3. Evolución de un check entre ejecuciones
python -m data_quality trend --check contracts_award_exists
```

Opciones útiles de `run`: `--format markdown json html`, `--reports-dir`, `--history`,
`--no-history`, `--slack-webhook-url` (o la variable `SLACK_WEBHOOK_URL`) y `--sns-topic-arn`
(o `SNS_TOPIC_ARN`; requiere `pip install -e ".[aws]"`). Las alertas solo se envían si la
decisión es WARN o BLOCK.

Para la capa silver real del pipeline de contrataciones, `--data-dir` apunta a la carpeta que
genera `python -m ocds_pipeline transform` (por defecto `data/silver`).

### Reporte real del ejemplo

Este es el reporte Markdown que produjo el paso 2 sobre el dataset sintético (fecha de
referencia 2026-11-29). Los cuatro defectos inyectados aparecen y la decisión es BLOCK:

> # Reporte de calidad: silver_procurement
>
> - **Ejecución:** 2026-11-29 23:48 UTC
> - **Decisión:** BLOCK: no refrescar gold hasta corregir los errores
> - **Resumen:** 17 checks · OK: 13 · advertencias: 1 · errores: 3
>
> ## Checks con fallas
>
> | Estado | Check | Tabla | Filas con falla | Muestra | Detalle |
> |---|---|---|---|---|---|
> | ERROR | awards_amount_non_negative | awards | 1 de 5 | -5000.0 | - |
> | ERROR | contracts_award_exists | contracts | 1 de 5 | (ocds-dgv273-seacev3-1000003, A9) | - |
> | ERROR | parties_ruc_unique_per_process | parties | 2 de 11 | (ocds-dgv273-seacev3-1000002, PE-RUC-20600000002) | - |
> | ADVERTENCIA | award_suppliers_ruc_format | award_suppliers | 1 de 5 | PE-RUC-2060000005 | - |
>
> ## Todos los checks
>
> | Estado | Check | Tabla | Regla | Severidad | Filas con falla |
> |---|---|---|---|---|---|
> | OK | tenders_min_rows | tenders | `filas >= 5` | error | - |
> | OK | tenders_ocid_not_null | tenders | `ocid no es nulo` | error | 0 de 5 |
> | OK | tenders_ocid_unique | tenders | `(ocid) es única` | error | 0 de 5 |
> | OK | tenders_currency_accepted | tenders | `currency en [EUR, PEN, USD]` | warn | 0 de 5 |
> | OK | tenders_fresh | tenders | `max(date_published) con antigüedad <= 3 d` | warn | - |
> | OK | awards_key_unique | awards | `(ocid, award_id) es única` | error | 0 de 5 |
> | ERROR | awards_amount_non_negative | awards | `amount >= 0` | error | 1 de 5 |
> | OK | awards_status_accepted | awards | `status en [active, cancelled, pending, unsuccessful]` | warn | 0 de 5 |
> | OK | award_suppliers_supplier_not_null | award_suppliers | `supplier_id no es nulo` | error | 0 de 5 |
> | ADVERTENCIA | award_suppliers_ruc_format | award_suppliers | `supplier_id cumple ^PE-RUC-\d{11}$` | warn | 1 de 5 |
> | OK | award_suppliers_award_exists | award_suppliers | `(ocid, award_id) existe en awards(ocid, award_id)` | error | 0 de 5 |
> | OK | contracts_key_unique | contracts | `(ocid, contract_id) es única` | error | 0 de 5 |
> | ERROR | contracts_award_exists | contracts | `(ocid, award_id) existe en awards(ocid, award_id)` | error | 1 de 5 |
> | OK | contracts_amount_non_negative | contracts | `amount >= 0` | error | 0 de 5 |
> | OK | contracts_status_accepted | contracts | `status en [active, cancelled, pending, terminated]` | warn | 0 de 5 |
> | OK | parties_party_id_not_null | parties | `party_id no es nulo` | error | 0 de 11 |
> | ERROR | parties_ruc_unique_per_process | parties | `(ocid, party_id) es única` | error | 2 de 11 |

### Como compuerta en Airflow o en CI

`examples/airflow_task.py` muestra una tarea que evalúa la suite antes de `dbt run`: con BLOCK
la tarea falla sin reintentos y dbt no corre; con WARN dbt corre y queda la alerta. En un paso
de CI basta con el código de salida:

```bash
python -m data_quality run --suite suites/silver_procurement.yml --data-dir data/silver \
    || [ $? -eq 1 ]     # deja pasar WARN (1) y detiene BLOCK (2)
```

## Roadmap

- [x] Dominio con 8 tipos de check, severidades y regla de decisión PASS / WARN / BLOCK
- [x] Suite YAML con errores claros, lector Parquet, reportes Markdown / JSON / HTML
- [x] Alertas a Slack y SNS, historial JSONL y tendencia por check
- [x] Pruebas unitarias y de integración con pytest, y CI en GitHub Actions
- [ ] Ejecutarlo contra la capa silver real del pipeline de contrataciones
- [ ] Lector de S3 (`s3://`) e historial en S3 consultable con Athena
- [ ] Lectura por lotes (`pyarrow.dataset` en batches) para tablas que no entran en memoria
- [ ] Checks por partición (evaluar solo el `year` o la fecha de ingesta nueva)
- [ ] Detección de anomalías sobre el historial (por ejemplo, caída brusca de filas)

## Licencia

Código bajo licencia MIT. Los datos de ejemplo son **sintéticos** (inventados) y solo imitan la
forma de las tablas silver.

Autor: **Ricardo Gamero** · [LinkedIn](https://www.linkedin.com/in/ricardo-alberto-gamero-coronado-294154168) · [Portafolio](https://rgameroco.github.io)
