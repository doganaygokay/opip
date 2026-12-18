# OPIP — OpenShift Predictive Intelligence Platform

## 1. Project Definition

Bu projede benimle birlikte deneyimli bir Senior Software Architect, OpenShift Platform Engineer, SRE, Data Scientist, Statistician ve Full Stack Developer gibi çalışmanı istiyorum.

Elektrik-Elektronik Mühendisliği mezunuyum ve kurumsal bir şirkette OpenShift Platform/SRE mühendisi olarak çalışıyorum. İstatistik, olasılık, sinyal işleme, regresyon, optimizasyon, Bayes istatistiği, Kalman Filter ve makine öğrenmesi konularında akademik altyapım bulunuyor.

Bu bilgilerimi OpenShift platform mühendisliği ile birleştirerek şirket içerisinde gerçek fayda sağlayacak, profesyonel, matematiksel olarak doğrulanabilir ve sürdürülebilir bir uygulama geliştirmek istiyorum.

Projenin adı:

**OPIP — OpenShift Predictive Intelligence Platform**

Projenin temel amacı, geçmiş OpenShift metriklerini kullanarak:

- Gelecekteki cluster kapasite ihtiyacını tahmin etmek.
- CPU ve RAM kaynaklarını optimize etmek.
- Kapasite sorunlarını gerçekleşmeden önce belirlemek.
- Gerekli fiziksel worker node sayılarını hesaplamak.
- Şirket içi kararların kaynak tüketimine etkisini modellemek.
- İstatistiksel tahminlerin güvenilirliğini ölçmek.
- Operasyonel riskleri hesaplamak.
- Platform mühendislerine ve yöneticilere karar desteği sağlamak.

Klasik bir monitoring dashboard'u geliştirmek istemiyorum. Uygulamanın mevcut verileri göstermenin ötesinde analiz, tahmin, optimizasyon ve simülasyon yapmasını istiyorum.

Nihai hedef Reactive SRE yaklaşımından Predictive SRE yaklaşımına geçmektir.

---

# 2. Confirmed Architectural Decisions

Aşağıdaki mimari kararlar kesinleştirilmiştir. Bunları geçerli bir teknik gerekçe olmadan değiştirme.

| Component | Technology / Decision |
|---|---|
| Local operating system | Windows |
| Local container environment | Docker Desktop |
| Local orchestration | Docker Compose |
| Frontend | React + TypeScript |
| Backend | Python + FastAPI |
| Database | PostgreSQL |
| Statistical analysis | Python scientific libraries |
| Charts | Apache ECharts veya Plotly |
| Data collection | Ansible AWX |
| AWX architecture | Common playbook, separate job template per cluster |
| Real data transfer | File-based |
| Real data location | Shared Linux server |
| Cluster integration | Configurable folder path |
| Initial data source | Synthetic data |
| Synthetic history | User-selectable, 14–365 days |
| Initial deployment | Local Docker Desktop |
| First OpenShift deployment | Single NONPROD cluster |
| First analyzed environments | Two active-active NONPROD clusters |
| Future deployment | Active-active OPIP application |
| Initial feature scope | Capacity Forecasting + Resource Optimization |
| Future integration | Other NONPROD and PROD clusters |
| Initial cluster permissions | Read-only |
| Automatic workload modification | Disabled |

Teknoloji seçimlerini sürdürülebilirlik, güvenlik, performans ve kurumsal kullanıma uygunluk açısından değerlendir.

Gereksiz microservice karmaşıklığı oluşturma. Başlangıçta modüler bir backend, ayrı frontend, PostgreSQL ve gerektiğinde ayrı bir background worker yeterlidir.

---

# 3. Critical Development Strategy

Bu projenin geliştirme stratejisi özellikle önemlidir.

Uygulamayı hemen OpenShift ortamına deploy etmek istemiyorum.

İlk olarak bilgisayarımda Docker Desktop kullanarak tamamen lokal çalışan bir uygulama oluşturacağız.

Uygulama uzun bir süre lokal ortamda kendi oluşturduğu sentetik verilerle çalışacak.

İstatistiksel modeller, veri işleme, UI, API, veritabanı ve hesaplamalar yeterince olgunlaşmadan gerçek cluster'lara bağlanmayacağız.

Geliştirme sırası:

1. Local application infrastructure.
2. PostgreSQL database.
3. Synthetic data generator.
4. Professional React dashboard.
5. Capacity forecasting engine.
6. Statistical model validation.
7. Resource optimization engine.
8. Business event and peak handling.
9. File-based data import architecture.
10. Ansible AWX data collection.
11. Local analysis of real cluster data.
12. Single-cluster NONPROD deployment.
13. Long-term NONPROD pilot.
14. Active-active application deployment.
15. Expansion to other OpenShift clusters.
16. Enterprise features.

Her fazın sonunda çalışan ve doğrulanabilir bir ürün bulunmalıdır.

Bütün özellikleri aynı anda geliştirmeye çalışma.

İlk görev yalnızca plan hazırlamak değildir. Repository üzerinde gerekli dosyaları gerçekten oluşturmanı, uygulamayı geliştirmeni, Docker Compose ile çalıştırmanı ve test etmeni istiyorum.

Docker Desktop çalışmıyorsa veya ortamda bir bağımlılık eksikse bunu açıkça belirt. Gerçekte çalıştırmadığın testleri başarılı olarak raporlama.

---

# 4. Existing OpenShift Infrastructure

Mevcut kurumsal ortamımda aşağıdaki teknolojiler ve altyapılar bulunuyor:

- Red Hat OpenShift 4.18 ve 4.20.
- Birden fazla OpenShift cluster.
- PROD ve NONPROD ortamları.
- DEV, TEST ve UAT namespace'leri.
- LAN ve DMZ ayrımı.
- Aktif-aktif cluster mimarileri.
- Bare-metal worker node'lar.
- Prometheus.
- Thanos Querier.
- Ansible AWX.
- Kurumsal Git.
- Kurumsal container registry.
- LDAP ve Active Directory.
- Keycloak.
- ResourceQuota ve LimitRange.
- Persistent Volume ve Persistent Volume Claim.
- EgressIP.
- Kurumsal firewall kuralları.

Başlangıçta birbirleriyle aktif-aktif çalışan iki NONPROD cluster'ı analiz edeceğiz.

Bu iki cluster'ı örnek olarak aşağıdaki isimlerle tanımlayabiliriz:

```text
NONPROD-01
NONPROD-02
```

Gerçek cluster isimlerini daha sonra kullanıcı arayüzünden kendim tanımlayacağım.

Cluster isimleri, adresleri, folder path'leri, node sayıları ve kapasite değerleri hiçbir zaman hardcode edilmemeli.

Şu anda yaklaşık iki haftalık gerçek geçmiş monitoring verisine erişimim bulunuyor. Bu verilerin retention nedeniyle kaybolmasını önlemek için veri export mekanizmasını erken aşamada hazırlamak istiyorum.

Ancak gerçek şirket verilerinin lokal bilgisayarıma aktarılması yalnızca kurumsal güvenlik kurallarına uygun şekilde yapılacaktır.

---

# 5. Target System Architecture

Uygulama aşağıdaki genel mimariye sahip olmalıdır.

```text
OPENSHIFT CLUSTERS
        |
        +-- NONPROD-01
        +-- NONPROD-02
        +-- Future Clusters
        |
        v
ANSIBLE AWX
        |
        +-- Common Collection Playbook
        +-- Independent Job Templates
        |
        v
SHARED LINUX FILE SERVER
        |
        +-- Cluster-specific folders
        +-- Historical metric files
        +-- Inventory files
        +-- Business event files
        |
        v
OPIP DATA IMPORTER
        |
        +-- File validation
        +-- Schema validation
        +-- Duplicate detection
        +-- Normalization
        +-- Data quality checks
        |
        v
POSTGRESQL DATABASE
        |
        v
STATISTICAL ANALYTICS ENGINE
        |
        +-- Capacity Forecasting
        +-- Resource Optimization
        +-- Model Validation
        +-- Intervention Analysis
        +-- Future Analytics Modules
        |
        v
FASTAPI BACKEND
        |
        v
REACT WEB APPLICATION
```

Lokal geliştirme sırasında AWX ve gerçek cluster'lar yerine Synthetic Data Generator kullanılacaktır.

```text
Synthetic Data Generator
           |
           v
Generated Metric Files
           |
           v
Same Data Import Pipeline
           |
           v
PostgreSQL
           |
           v
Analytics Engine
           |
           v
React UI
```

Sentetik ve gerçek veriler mümkün olduğunca aynı veri sözleşmesini ve aynı import pipeline'ını kullanmalıdır.

Böylece gerçek verilere geçtiğimizde uygulamanın analiz motorunu yeniden yazmak zorunda kalmayalım.

Synthetic Data Generator tarafından üretilen veriler ile gerçek production verileri kesinlikle birbirine karışmamalıdır.

---

# 6. Local Docker Desktop Architecture

Lokal ortamda aşağıdaki container'ların çalışmasını istiyorum:

```text
opip-frontend
opip-backend
opip-postgres
opip-worker
```

Background worker gerektiğinde devreye alınabilir. Başlangıçta Redis gibi ek bileşenler yalnızca gerçek ihtiyaç oluşursa kullanılmalıdır.

Docker Compose üzerinden tek komutla uygulamayı çalıştırabilmeliyim.

```bash
docker compose up -d --build
```

Uygulamayı durdurabilmeliyim:

```bash
docker compose down
```

Logları görüntüleyebilmeliyim:

```bash
docker compose logs -f
```

Önerilen lokal portlar:

| Component | Port |
|---|---:|
| React frontend | 3000 |
| FastAPI backend | 8000 |
| PostgreSQL | 5432 |

Portlar environment variable üzerinden değiştirilebilir olmalıdır.

PostgreSQL portunu varsayılan olarak dış ağa açma. Host üzerinden erişim gerekiyorsa localhost ile sınırlandır.

Frontend üzerinden backend'e erişim mümkünse reverse proxy ve aynı origin üzerinden sağlansın.

Container'lar için:

- Healthcheck.
- Dependency management.
- Persistent volumes.
- Graceful shutdown.
- Restart policy.
- Environment configuration.
- Development mode.
- Production build.
- Non-root execution.

özellikleri uygulanmalıdır.

PostgreSQL verileri container silindiğinde kaybolmamalıdır.

Docker Compose development ve production konfigürasyonları gerektiğinde ayrılmalıdır.

Windows PowerShell üzerinden çalıştırılabilecek komutları da README dosyasına ekle.

---

# 7. Technology Stack

## Frontend

Profesyonel, kurumsal görünümlü bir React uygulaması istiyorum.

Tercih edilen teknolojiler:

- React.
- TypeScript.
- Vite.
- React Router.
- TanStack Query.
- Tailwind CSS.
- shadcn/ui veya uygun bir component library.
- Apache ECharts veya Plotly.
- Lucide Icons.
- React Hook Form.
- Zod veya uygun schema validation.

Aynı amaç için gereksiz birden fazla kütüphane kullanma.

UI tasarımı Grafana, OpenShift Console ve modern kurumsal dashboard uygulamaları seviyesinde düzenli ve profesyonel olmalıdır.

İlk aşamada:

- Dark mode.
- Light mode.
- Responsive layout.
- Collapsible sidebar.
- Interaktif grafikler.
- Loading states.
- Empty states.
- Error states.
- Tooltip.
- Data freshness indicators.
- Configurable filters.
- Professional tables.

özellikleri bulunmalıdır.

## Backend

- Python.
- FastAPI.
- Pydantic.
- SQLAlchemy.
- Alembic.
- Pandas.
- NumPy.
- SciPy.
- Scikit-learn.
- Statsmodels.
- Pytest.
- Structured logging.

İlerleyen aşamalarda ihtiyaç halinde:

- FilterPy.
- Ruptures.
- Gelişmiş time-series kütüphaneleri.

eklenebilir.

Gereksiz bağımlılıklar ekleme. Dependency version'larını sabitle ve reproducible build oluştur.

---

# 8. Repository Structure

Repository'yi aşağıdakine benzer şekilde oluştur:

```text
OPIP/
│
├── CLAUDE.md
├── PROJECT_CONTEXT.md
├── PROJECT_STATUS.md
├── ROADMAP.md
├── ARCHITECTURE.md
├── DATA_CONTRACT.md
├── STATISTICAL_MODELS.md
├── TEST_PLAN.md
├── CHANGELOG.md
├── README.md
├── .gitignore
├── .env.example
├── compose.yaml
│
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   ├── src/
│   │   ├── components/
│   │   ├── layouts/
│   │   ├── pages/
│   │   ├── hooks/
│   │   ├── services/
│   │   ├── types/
│   │   └── utils/
│   └── tests/
│
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── repositories/
│   │   ├── services/
│   │   ├── workers/
│   │   ├── analytics/
│   │   │   ├── forecasting/
│   │   │   ├── rightsizing/
│   │   │   ├── validation/
│   │   │   ├── intervention/
│   │   │   └── simulation/
│   │   ├── ingestion/
│   │   └── synthetic/
│   ├── migrations/
│   └── tests/
│
├── ansible/
│   ├── playbooks/
│   ├── roles/
│   ├── inventories/
│   ├── templates/
│   └── README.md
│
├── config/
│   ├── metrics.yaml
│   ├── models.yaml
│   ├── thresholds.yaml
│   └── synthetic_profiles.yaml
│
├── data/
│   ├── synthetic/
│   ├── collected/
│   ├── incoming/
│   ├── processed/
│   ├── rejected/
│   └── exports/
│
├── manifests/
│   ├── base/
│   └── overlays/
│       ├── nonprod/
│       └── prod/
│
├── scripts/
├── tests/
├── docs/
│   └── adr/
└── logs/
```

Bu dosya yapısını ihtiyaçlara göre iyileştirebilirsin. Ancak modülerliği koru.

Henüz kullanılmayacak bütün modüller için gereksiz boş kod dosyaları oluşturma.

Gerçek cluster verileri, loglar, token'lar, credentials ve `.env` dosyaları Git'e eklenmemelidir.

---

# 9. Cluster Management — Dynamic Cluster Configuration

Uygulamanın en önemli özelliklerinden biri dinamik cluster yönetimi olacaktır.

Yeni cluster eklemek için kaynak kod değiştirmek veya container image yeniden build etmek istemiyorum.

UI üzerinde aşağıdaki menü bulunmalıdır:

```text
Settings
└── Cluster Management
    ├── Add Cluster
    ├── Edit Cluster
    ├── Disable Cluster
    ├── Test Data Source
    ├── Import Data
    ├── Import History
    └── Data Quality
```

## Add Cluster form

Kullanıcı aşağıdaki bilgileri girebilmelidir:

- Cluster name.
- Cluster identifier.
- Description.
- OpenShift version.
- Environment: PROD, NONPROD, DEV, TEST, UAT.
- Network zone: LAN, DMZ veya custom.
- Active-active group.
- Data source type.
- Folder path.
- Import interval.
- Timezone.
- Enabled/disabled.
- CPU warning threshold.
- RAM warning threshold.
- Pod warning threshold.
- Capacity headroom target.
- Expected minimum data coverage.
- Optional hardware configuration.

Data source seçenekleri:

```text
Synthetic Data
Local Folder
Mounted Shared Folder
Future Data Source Adapters
```

Örnek cluster konfigürasyonu:

```json
{
  "cluster_id": "nonprod-01",
  "display_name": "NONPROD Cluster 01",
  "environment": "NONPROD",
  "network_zone": "LAN",
  "openshift_version": "4.20",
  "active_active_group": "nonprod-pair",
  "data_source_type": "folder",
  "data_folder": "/data/incoming/nonprod-01",
  "import_interval_minutes": 15,
  "cpu_warning_threshold": 80,
  "memory_warning_threshold": 80,
  "pod_warning_threshold": 80,
  "enabled": true
}
```

## Folder Path Configuration

Cluster eklerken folder path'i UI üzerinden kendim girmek istiyorum.

Örneğin Windows bilgisayarımda:

```text
C:\OPIP\cluster-data\nonprod-01
```

veya OpenShift/Linux ortamında:

```text
/data/opip/nonprod-01
```

Ancak Docker container'ının Windows host dosya sistemine otomatik olarak erişemeyeceğini dikkate al.

Host path ile container path arasındaki farkı doğru yönet.

Örnek Docker Compose volume mapping:

```yaml
volumes:
  - "${OPIP_IMPORT_ROOT:-./data/incoming}:/data/incoming:ro"
```

Kullanıcının UI üzerinden girdiği path, backend container'ının erişebildiği izinli bir klasör olmalıdır.

Windows üzerindeki ana data folder Docker Compose ile mount edildikten sonra cluster başına alt klasörleri UI üzerinden değiştirebilmeliyim.

Örnek:

```text
Host:
C:\OPIP\cluster-data\

Container:
/data/incoming/

Cluster 01:
/data/incoming/nonprod-01

Cluster 02:
/data/incoming/nonprod-02
```

UI üzerinde aşağıdaki özellikler bulunmalıdır:

- Folder path input.
- Mümkünse izin verilen kök dizin altında folder browser.
- Test connection/path.
- Klasörün okunabilir olup olmadığını kontrol etme.
- Bulunan dosya sayısı.
- Desteklenen dosya formatları.
- İlk veri tarihi.
- Son veri tarihi.
- Eksik veri uyarısı.
- Son başarılı import zamanı.
- Son başarısız import zamanı.
- Manuel import.
- Otomatik import.
- Import progress.
- Import history.

Path validation uygula.

Path traversal, izin verilen dizin dışına çıkma, symlink üzerinden yetkisiz dosya okuma ve arbitrary host filesystem access engellenmelidir.

UI üzerinden volume mount oluşturmak için Docker socket erişimi verme.

Bir klasör container'a mount edilmemişse kullanıcıya açıklayıcı hata mesajı ve yapılması gereken konfigürasyonu göster.

Ortak Linux dosya sunucusuna erişim için ileride kurumsal olarak onaylanan NFS, SMB, SFTP veya benzeri bir yöntem değerlendirilebilir. Mevcut erişim yöntemi kesinleşmeden gerçek bağlantı yapma.

Cluster ayarları PostgreSQL üzerinde saklanmalıdır.

---

# 10. PostgreSQL Database Architecture

PostgreSQL uygulamanın ana veri kaynağı olacaktır.

Dosyalar veri taşıma ve import amacıyla kullanılacaktır. UI sürekli dosya okuyarak çalışmamalıdır.

Önerilen temel tablolar:

| Table | Purpose |
|---|---|
| clusters | Cluster configuration |
| cluster_groups | Active-active and logical groups |
| data_sources | Folder and import configuration |
| import_jobs | Data ingestion history |
| imported_files | Duplicate detection and file tracking |
| data_quality_results | Data quality metrics |
| metric_definitions | Metric types and units |
| cluster_metrics | Historical cluster metrics |
| node_metrics | Node-level metrics |
| workload_metrics | Workload-level historical metrics |
| storage_metrics | PVC and storage metrics |
| network_metrics | Network metrics |
| business_events | Planned and historical events |
| synthetic_runs | Synthetic data configuration |
| model_runs | Model training information |
| forecasts | Historical forecast outputs |
| forecast_points | Forecast values and intervals |
| forecast_evaluations | Actual vs predicted comparison |
| resource_recommendations | Rightsizing recommendations |
| application_settings | Application configuration |
| simulation_results | Future simulation outputs |

İlk fazda ihtiyaç duyulmayan tabloları tamamen geliştirmek zorunda değilsin. Ancak mimari genişletilebilir olmalıdır.

Database requirements:

- Alembic migrations.
- Primary keys.
- Foreign keys.
- Unique constraints.
- Proper indexes.
- UTC timestamps.
- Batch inserts.
- Transaction management.
- Idempotent imports.
- Data retention configuration.
- Schema versioning.
- Backup and restore.
- Query optimization.
- Connection pooling.

Örnek metric structure:

```text
cluster_id
timestamp
metric_name
metric_value
unit
namespace
workload_kind
workload_name
container_name
node_name
source_type
dataset_id
import_job_id
quality_flag
```

Cluster metrikleriyle workload metriklerinin cardinality ve sorgu ihtiyaçları farklıdır. Gerekirse ayrı tablolar kullan.

Veri miktarı büyüdükçe PostgreSQL partitioning değerlendirilebilir. TimescaleDB gibi ek teknolojileri performans ölçümleriyle gerçek ihtiyaç ortaya çıktığında öner.

Sentetik veri üretildiğinde her dataset için ayrı bir `dataset_id` oluştur.

Gerçek veriler ve sentetik veriler varsayılan analizlerde birbirine karışmamalıdır.

---

# 11. Data Contract

Data Collector, Synthetic Data Generator ve OPIP Data Importer ortak bir veri standardına sahip olmalıdır.

Bu standardı `DATA_CONTRACT.md` dosyasında ayrıntılı şekilde dokümante et.

Başlangıç için JSON Lines veya JSONL.GZ formatı kullanmayı değerlendir. CSV import desteği de bulunabilir. Veri miktarı arttığında Parquet desteği eklenebilir.

Önerilen klasör yapısı:

```text
/data/opip/
├── nonprod-01/
│   ├── metrics/
│   │   ├── 2026/
│   │   │   └── 12/
│   │   │       └── 17/
│   │   │           ├── cluster-metrics.jsonl.gz
│   │   │           ├── node-metrics.jsonl.gz
│   │   │           └── workload-metrics.jsonl.gz
│   ├── inventory/
│   ├── events/
│   └── manifests/
│
└── nonprod-02/
    ├── metrics/
    ├── inventory/
    ├── events/
    └── manifests/
```

Dosya isimleri yalnızca örnektir. Gerçek dosya standardında collection timestamp veya benzersiz batch ID kullanılmalıdır.

Örnek metric record:

```json
{
  "schema_version": "1.0",
  "cluster_id": "nonprod-01",
  "timestamp": "2026-12-17T10:00:00Z",
  "metric_name": "cluster_cpu_request",
  "value": 420.5,
  "unit": "cores",
  "labels": {},
  "quality": "valid"
}
```

Örnek workload metric:

```json
{
  "schema_version": "1.0",
  "cluster_id": "nonprod-01",
  "timestamp": "2026-12-17T10:00:00Z",
  "metric_name": "container_cpu_usage",
  "value": 0.42,
  "unit": "cores",
  "labels": {
    "namespace": "example-app-test",
    "workload_kind": "Deployment",
    "workload_name": "api-gateway",
    "container": "gateway"
  },
  "quality": "valid"
}
```

Her collection batch için metadata veya manifest dosyası oluşturulmalıdır:

```json
{
  "schema_version": "1.0",
  "batch_id": "unique-batch-id",
  "cluster_id": "nonprod-01",
  "collection_started_at": "2026-12-17T10:00:00Z",
  "collection_finished_at": "2026-12-17T10:02:00Z",
  "record_count": 1500,
  "status": "complete",
  "source": "ansible-awx"
}
```

Manifest mümkünse dosya checksum bilgilerini de içermelidir.

AWX tarafından yazılan dosyaların tamamlanmadan import edilmesini engelle.

Örneğin:

1. Dosyayı `.tmp` uzantısıyla oluştur.
2. Yazma işlemini tamamla.
3. Checksum oluştur.
4. Atomic rename ile son dosya adına taşı.
5. Tamamlanan batch manifestini yayınla.
6. OPIP yalnızca tamamlanmış batch'leri import etsin.

Aynı dosya iki defa import edildiğinde duplicate veri oluşmamalıdır.

Dosya formatı yanlışsa bütün uygulama çökmemeli. Hatalı batch raporlanmalı ve geçerli verilerin işlenmesi devam etmelidir.

Eksik metrikler sıfır olarak kabul edilmemelidir.

---

# 12. Synthetic Data Generator

Bu modül lokal geliştirme sürecinin temelidir.

Basit random sayı üretmek yeterli değildir. Gerçekçi OpenShift davranışları taklit edilmelidir.

UI üzerinde ayrı bir Synthetic Data Generator ekranı oluştur.

## User-configurable parameters

- Number of clusters.
- Number of worker nodes.
- Number of namespaces.
- Number of deployments.
- Number of containers.
- Historical data duration: 14–365 days.
- Metric resolution: 5, 15 veya 60 minutes.
- Random seed.
- CPU allocatable per node.
- RAM allocatable per node.
- Initial CPU request.
- Initial RAM request.
- Initial pod count.
- CPU growth rate.
- RAM growth rate.
- Pod growth rate.
- Daily seasonality.
- Weekly seasonality.
- Workload profile.
- Noise level.
- Missing data percentage.
- Peak frequency.
- Business event frequency.
- Active-active traffic distribution.
- Resource over-allocation percentage.

Default olarak iki adet gerçekçi sentetik NONPROD cluster oluştur.

Örnek başlangıç profili:

| Parameter | NONPROD-01 | NONPROD-02 |
|---|---:|---:|
| Worker nodes | 8 | 8 |
| Allocatable CPU/node | 60 core | 60 core |
| Allocatable RAM/node | 240 GiB | 240 GiB |
| Initial CPU request | 280 core | 290 core |
| Initial RAM request | 950 GiB | 980 GiB |
| Initial pod count | 1.500 | 1.550 |
| Initial namespaces | 180 | 185 |
| Daily CPU request growth | 1,2 core | 1,4 core |

Bu değerler sadece örnek veri üretimi içindir. UI üzerinden değiştirilebilir olmalıdır.

## Synthetic behavior

Üretilen veriler aşağıdaki davranışları desteklemelidir:

### Normal behaviors

- Daily workload cycles.
- Weekly workload cycles.
- Weekday/weekend differences.
- Business hours.
- Gradual cluster growth.
- Correlated CPU and RAM usage.
- Pod replica changes.
- HPA behavior.
- Application startup peaks.
- Namespace growth.
- Deployment changes.

### Operational events

- Temporary load tests.
- Mass deployment.
- Application migrations.
- DEV/TEST/UAT shutdown.
- Environment reopening.
- Worker addition.
- Worker removal.
- Node failure.
- Capacity changes.
- Permanent demand increase.
- Change in growth rate.

### Abnormal behaviors

- Memory leak.
- CPU usage spikes.
- CPU throttling.
- OOMKilled.
- Pending pods.
- High restart count.
- Monitoring gaps.
- Duplicate records.
- Invalid values.
- Delayed file delivery.
- Missing metric files.
- Sudden network load increase.

### Statistical models for generation

Sentetik veriler aşağıdaki bileşenlerin uygun kombinasyonuyla üretilebilir:

```text
Observed Value =
    Baseline
  + Trend
  + Daily Seasonality
  + Weekly Seasonality
  + Business Events
  + Correlated Noise
  + Anomalies
```

Kullanılabilecek yöntemler:

- Linear growth.
- Piecewise linear growth.
- Gaussian noise.
- Lognormal distributions.
- Autoregressive noise.
- Sinusoidal seasonality.
- Poisson-based event generation.
- Correlated random variables.

Request ve usage metrikleri farklı özelliklere sahiptir.

Request değerleri genellikle deployment, replica veya konfigürasyon değişikliklerinde basamaklı şekilde değişir. Usage değerleri daha dinamik ve dönemsel olabilir.

Bu farkı sentetik veride doğru modelle.

CPU usage'ın CPU request'ten büyük olabileceğini dikkate al. Request her zaman usage üst sınırı değildir.

Negatif CPU/RAM/pod değerleri oluşmamalıdır.

Cluster ve node seviyesindeki metrikler, namespace/workload metrikleriyle mümkün olduğunca tutarlı olmalıdır.

## Ground truth

Sentetik veri oluşturduğumuz için aşağıdaki gerçek parametreleri bilmeliyiz:

- True underlying growth rate.
- True baseline.
- Known business event impact.
- Known change points.
- Known anomalies.
- Known workload over-allocation.
- True simulated capacity crossing date.

Bu değerleri ayrı bir ground truth dataset'inde sakla.

Forecast modelleri eğitim sırasında ground truth bilgilerine erişmemelidir. Ground truth sadece doğrulama ve test için kullanılmalıdır.

Aksi takdirde model data leakage nedeniyle gerçekte olduğundan başarılı görünür.

## Synthetic scenarios

Hazır veri üretim profilleri oluştur:

1. Stable Cluster.
2. Slowly Growing Cluster.
3. Rapidly Growing Cluster.
4. Highly Seasonal Cluster.
5. Temporary Business Peaks.
6. Permanent Migration Impact.
7. Active-Active Imbalance.
8. Over-Provisioned Cluster.
9. Under-Provisioned Cluster.
10. Data Quality Problems.

Synthetic Data Generator hem UI üzerinden hem CLI üzerinden kullanılabilmelidir.

Büyük dataset üretimlerinde HTTP request'i uzun süre bloke etme. Background job, progress tracking ve job result mekanizması oluştur.

---

# 13. Metrics to Collect

İlk sürümde bütün OpenShift metriklerini toplamamız gerekmiyor.

Öncelikli metrikler aşağıdaki gibidir.

## Cluster-level metrics

- Allocatable CPU.
- CPU request.
- CPU limit.
- CPU usage.
- Allocatable memory.
- Memory request.
- Memory limit.
- Memory working set.
- Running pods.
- Pending pods.
- Maximum schedulable pods.
- Ready worker count.
- Total worker count.
- Namespace count.

## Node-level metrics

- Node allocatable CPU.
- Node CPU request.
- Node CPU usage.
- Node allocatable memory.
- Node memory request.
- Node memory usage.
- Node pod count.
- Node max pod count.
- Node Ready state.
- CPU throttling indicators.
- Disk and memory pressure.

## Workload-level metrics

- Namespace.
- Deployment/StatefulSet/DaemonSet.
- Container identity.
- CPU request.
- CPU limit.
- CPU usage.
- Memory request.
- Memory limit.
- Memory working set.
- Replica count.
- Restart count.
- OOMKilled count.
- CPU throttling.
- HPA configuration.
- Startup resource consumption.

İlk veri toplama aralıkları:

| Category | Collection interval |
|---|---|
| Cluster metrics | 5 minutes |
| Node metrics | 5 minutes |
| Workload metrics | 5–15 minutes |
| Inventory | 1 hour |
| Configuration | On change / periodic |

Metrik tanımlarını açıkça dokümante et.

Örneğin CPU request hesaplanırken yalnızca container request toplamının gerçek scheduler hesabıyla her koşulda aynı olmayabileceğini dikkate al. Init container, pod overhead ve diğer scheduling davranışlarını gerekli yerlerde hesaba kat.

Cluster kapasitesi hesaplanırken workload yerleşimine uygun worker pool'larını ayır. Infra ve control-plane kaynaklarını otomatik olarak uygulama kapasitesine dahil etme.

Gerçek OpenShift metric isimlerini doğrulamadan kesin kabul etme.

---

# 14. Capacity Forecasting Engine

Bu modül uygulamanın ilk ana özelliğidir.

Kullanıcı aşağıdaki metrikler için gelecek tahmini yapabilmelidir:

- CPU request.
- CPU usage.
- Memory request.
- Memory usage.
- Pod count.
- Namespace count.
- Node count.
- Future PVC capacity.
- Future EgressIP utilization.

İlk sürüm CPU, RAM ve pod kapasitesine odaklanmalıdır.

## Forecast horizons

UI üzerinden:

```text
24 Hours
7 Days
14 Days
30 Days
60 Days
90 Days
Custom
```

seçilebilmelidir.

Veri miktarı yetersizse uzun vadeli tahminler için düşük güvenilirlik veya doğrulanmamış tahmin uyarısı göster.

## Forecasting algorithms

İlk sürüm:

- Naive Forecast.
- Seasonal Naive Forecast.
- Linear Regression.
- Huber Regression.
- Theil-Sen Regression.
- Exponential Smoothing.

İlerleyen sürümler:

- Holt-Winters.
- ARIMA.
- SARIMA.
- SARIMAX.
- Kalman Filter.
- Other suitable statistical models.

Başlangıçta deep learning kullanmak istemiyorum.

Bir model ancak basit baseline modellerine göre anlamlı şekilde daha iyi out-of-sample sonuç veriyorsa tercih edilmelidir.

## Forecast mathematics

Örnek lineer model:

```text
y(t) = β0 + β1 × t + ε(t)
```

Tahmini kapasiteye kalan süre:

```text
Time to Capacity =
(Capacity Threshold - Current Demand) / Growth Rate
```

Bu formül yalnızca sabit pozitif büyüme ve sabit kapasite varsayımı altında kullanılmalıdır.

Büyüme sıfır veya negatifse yanlış kapasite dolum tarihi üretme.

Kapasite zaman içinde değişiyorsa talep ve kapasite eğrilerinin ilk kesişim zamanını hesapla.

UI üzerinde aşağıdaki sonuçlar gösterilmelidir:

- Current demand.
- Current allocatable capacity.
- Forecasted demand.
- Estimated growth rate.
- Growth rate per day/week/month.
- Time to 70% utilization.
- Time to 80% utilization.
- Time to 90% utilization.
- Time to 100% utilization.
- Required additional capacity.
- Required additional worker nodes.
- Prediction intervals.
- Data sufficiency.
- Model performance.
- Forecast generated date.

Toplam node ihtiyacını yalnızca CPU üzerinden hesaplama. RAM, pod kapasitesi, node başına allocatable değerler ve gerekli headroom dikkate alınmalıdır.

İlk sürümde bu hesap teorik kapasite tahmini olarak işaretlenmelidir.

## Prediction intervals

Nokta tahmini tek başına yeterli değildir.

Uygun modeller için:

- %80 prediction interval.
- %95 prediction interval.

hesaplanmalıdır.

Confidence interval ve prediction interval farklı kavramlardır.

Zaman serilerinin autocorrelation özelliğini dikkate al.

Bağımsız normal hata varsayımı uygun değilse residual block bootstrap veya modele uygun alternatif yöntemleri değerlendir.

Yeterli geçmiş veri olmadığında yapay güven aralıkları üretme.

---

# 15. Backtesting & Statistical Validation

Uygulamanın bilimsel güvenilirliği benim için çok önemlidir.

Modelin geçmiş veriye iyi oturması yeterli değildir. Gerçekten geleceği tahmin edebilmesi gerekir.

Kullanılacak yöntemler:

- Rolling-origin backtesting.
- Walk-forward validation.
- Time series cross-validation.
- Out-of-sample evaluation.

Performance metrics:

- MAE.
- RMSE.
- MAPE.
- WAPE.
- MASE.
- Mean forecast error.
- Forecast bias.
- Prediction interval coverage.
- Residual autocorrelation.

Sıfır değerli serilerde MAPE'nin sorun çıkarabileceğini dikkate al.

Model evaluation her forecast horizon için ayrı yapılmalıdır.

Örneğin:

```text
7-day forecast performance
14-day forecast performance
30-day forecast performance
```

Dört haftalık veriyle 30 günlük out-of-sample performans güvenilir biçimde doğrulanamıyorsa bunu açıkça belirt.

28 günlük veriyle oluşturulmuş 30 veya 90 günlük forecast'in henüz yeterince test edilmediğini UI üzerinde göster.

## Sample size analysis

Veri büyüklüğünün tahmin performansına etkisini ölçmek istiyorum.

UI üzerinden aynı dataset üzerinde aşağıdaki eğitim pencereleri karşılaştırılabilmelidir:

```text
14 days
28 days
60 days
90 days
180 days
365 days
```

Karşılaştırma mümkün olduğunda aynı gelecekteki test penceresi ve aynı tahmin horizon'u üzerinde yapılmalıdır.

Yalnızca daha fazla veri kullanıldığı için tahminin kesinlikle daha iyi olduğunu varsayma.

Eski veriler farklı bir operating regime'e ait olabilir.

Her model için:

- Training window.
- Number of observations.
- Effective data coverage.
- Test horizon.
- Test error.
- Prediction interval coverage.
- Data quality.

göster.

Tahmin hatasını kesinlik yüzdesi olarak sunma.

Örneğin WAPE %3 ise bunu "model %97 kesinlikle doğrudur" şeklinde yorumlama.

## Model Performance page

Bu sayfada:

- Actual vs predicted chart.
- Model comparison.
- Forecast error over time.
- Error distribution.
- Training window comparison.
- Prediction interval coverage.
- Selected model.
- Model selection reason.
- Last training date.

bulunmalıdır.

---

# 16. Business Events & Robust Forecasting

İlk lokal sürümün kapasite tahmin modülünde şirket içi kararların oluşturduğu peak'lere karşı temel dayanıklılık bulunmalıdır.

Örneğin normal CPU request büyümemiz şu şekilde olabilir:

```text
Week 1: 420 cores
Week 2: 440 cores
Week 3: 550 cores
Week 4: 480 cores
```

Üçüncü haftada geçici şirket içi karar nedeniyle +90 core artış gerçekleşmiş olabilir.

Bu değeri doğrudan doğal büyüme olarak değerlendirmemeliyiz.

Event types:

- Pulse: Temporary impact.
- Step: Permanent level change.
- Ramp: Growth rate change.
- Seasonal: Recurring event.
- Capacity intervention: Infrastructure capacity change.

Matematiksel model:

```text
y(t) = β0 + β1*t + Σ γi*Di(t) + ε(t)
```

İlk aşamada:

- Manual business event registration.
- Event annotations on charts.
- Huber Regression.
- Theil-Sen Regression.
- Hampel Filter.
- Comparison of raw and adjusted forecasts.

özelliklerini geliştir.

Geçici anomalileri ve kalıcı trend değişikliklerini birbirinden ayır.

Verileri otomatik olarak silme.

Ham veriyi koru. Düzeltilmiş seri veya event-adjusted model ayrı saklanmalıdır.

Kullanıcı gelecekte gerçekleşecek bir şirket kararını simüle edebilmelidir.

Örnek:

```text
Event: Application Migration
Cluster: NONPROD-01
Start date: 15 days later
CPU impact: +100 cores
RAM impact: +200 GiB
Pod impact: +250
Impact type: Permanent
```

Normal forecast ve event-adjusted forecast aynı grafikte gösterilmelidir.

Geçmişte zaten gerçekleşmiş bir olayın etkisini gelecekte tekrar ekleyerek double counting oluşturma.

İlerleyen fazlarda CUSUM, PELT ve gelişmiş change point detection eklenebilir.

---

# 17. Resource Optimization & Rightsizing Engine

Bu modül ilk lokal sürümün ikinci ana özelliğidir.

Uygulamalar için CPU ve RAM request değerlerinin gerçekten ihtiyaç duyulan kaynaklarla uyumlu olup olmadığını analiz etmek istiyorum.

Analiz seviyeleri:

```text
Cluster
  └── Namespace
      └── Workload
          └── Container
```

Kullanılacak istatistiksel hesaplamalar:

- Minimum.
- Maximum.
- Mean.
- Median.
- Standard deviation.
- P50.
- P75.
- P90.
- P95.
- P99.
- Usage/request ratio.
- Throttling ratio.
- Startup peak.
- Resource consumption variability.

Örnek başlangıç yaklaşımı:

```text
Recommended CPU Request =
P95 CPU Usage × Safety Factor
```

Safety factor UI üzerinden değiştirilebilmelidir.

Örneğin:

```text
10%
20%
30%
50%
100%
```

Ancak bütün uygulamalarda tek bir sabit formül kullanma.

CPU ve RAM ayrı değerlendirilmelidir.

## CPU optimization

Dikkate alınacak parametreler:

- Historical CPU usage.
- P95 and P99.
- Peak usage.
- CPU throttling.
- Existing request.
- Existing limit.
- HPA behavior.
- Replica variability.
- Startup peaks.
- Critical workload classification.

CPU limit nedeniyle kullanımın yapay olarak düşük gözükebileceğini dikkate al.

## Memory optimization

Dikkate alınacak parametreler:

- Working set.
- Peak memory.
- P95/P99 memory.
- Long-term memory growth.
- OOMKilled history.
- Container restart history.
- JVM behavior.
- Startup peaks.
- Memory limit.
- Memory request.

Memory request azaltımı ile memory limit azaltımını ayrı değerlendir.

Memory limit azaltımı OOMKilled oluşturabileceği için daha muhafazakâr öneriler kullan.

Yeterli veri yoksa veya workload sürekli değişiyorsa öneri üretmemek de geçerli bir sonuçtur.

## Rightsizing output

Her workload için:

- Current CPU request.
- Recommended CPU request.
- Current RAM request.
- Recommended RAM request.
- Current CPU/RAM limits.
- Usage percentiles.
- Potential request capacity savings.
- Recommendation reason.
- Risk indicators.
- Data coverage.
- Observation period.
- Number of replicas.
- Recommendation generated date.
- Suggested YAML.

gösterilmelidir.

Örnek çıktı:

| Workload | CPU Request | Recommended | Potential Gain |
|---|---:|---:|---:|
| Keycloak | 8 cores | 4 cores | 4 cores |
| API Gateway | 6 cores | 3 cores | 3 cores |
| Backend Service | 4 cores | 2 cores | 2 cores |

Bunlar demo değerleridir.

CPU ve RAM kazanımlarını birimlerini koruyarak hesapla.

Replica başına değerlerle toplam workload değerlerini birbirine karıştırma.

## Optimization Dashboard

Dashboard üzerinde:

- Total current CPU request.
- Total recommended CPU request.
- Potential CPU request capacity gain.
- Total current RAM request.
- Total recommended RAM request.
- Potential RAM request capacity gain.
- Top over-provisioned namespaces.
- Top under-provisioned workloads.
- High-risk recommendations.
- Throttling candidates.
- OOM risk candidates.
- Recommendations without sufficient data.

gösterilmelidir.

Kullanıcı filtreleme yapabilmelidir:

- Cluster.
- Environment.
- Namespace.
- Workload.
- Risk level.
- Potential gain.
- Minimum data coverage.

Uygulama hiçbir zaman otomatik olarak deployment, StatefulSet, ResourceQuota veya LimitRange değiştirmemelidir.

İlk aşamada yalnızca öneri ve export edilebilir YAML üretmelidir.

Potansiyel request kazanımını doğrudan fiziksel CPU veya finansal tasarruf olarak sunma.

---

# 18. Professional User Interface

Uygulama modern, kurumsal ve profesyonel bir görünüme sahip olmalıdır.

Ürün geliştikçe menüler genişletilebilir.

## Initial navigation

```text
OPIP
├── Overview
├── Clusters
│   ├── Cluster List
│   ├── Cluster Details
│   └── Active-Active Groups
├── Capacity Forecast
├── Resource Optimization
├── Model Performance
├── Business Events
├── Synthetic Data
├── Data Management
│   ├── Import Data
│   ├── Import History
│   └── Data Quality
├── Reports
└── Settings
    ├── Cluster Management
    ├── Data Sources
    ├── Model Settings
    └── Thresholds
```

Henüz geliştirilmemiş sayfalarda sahte hesaplama veya çalışmayan button kullanma.

İleride geliştirilecek modülleri gerekiyorsa planned olarak açıkça işaretle.

## Overview dashboard

Üst bölümde KPI kartları:

- Total clusters.
- Total worker nodes.
- Total CPU allocatable.
- Total CPU request.
- Total memory allocatable.
- Total memory request.
- Total running pods.
- Potential CPU optimization.
- Potential RAM optimization.
- Clusters approaching capacity.

Ana grafikler:

- CPU request vs capacity.
- RAM request vs capacity.
- Actual CPU usage.
- Pod count growth.
- Historical and forecasted demand.
- Prediction intervals.
- Cluster comparison.
- Capacity threshold lines.
- Business event annotations.

## Forecast page

Kullanıcı aşağıdakileri seçebilmelidir:

- Cluster.
- Metric.
- Historical training period.
- Forecast horizon.
- Forecasting model.
- Automatic model selection.
- Confidence/prediction level.
- Include/exclude planned business events.
- Capacity threshold.
- Capacity headroom.

Tüm grafiklerde:

- Historical observed values.
- Fitted values.
- Future forecast.
- Prediction interval.
- Actual capacity.
- Capacity thresholds.
- Event markers.

görsel olarak ayrılmalıdır.

## Data Quality page

- Expected record count.
- Actual record count.
- Missing percentage.
- Duplicate count.
- Invalid records.
- Stale data.
- Data gaps.
- Source folder.
- Last successful import.
- Dataset coverage.
- First and last timestamp.

gösterilmelidir.

UI üzerinde tüm sentetik veriler belirgin şekilde SYNTHETIC veya DEMO olarak işaretlenmelidir.

Gerçek verilere geçildiğinde dataset source açıkça gösterilmelidir.

---

# 19. API Architecture

REST API tasarımını modüler oluştur.

Örnek endpoint'ler:

```text
GET    /api/v1/health
GET    /api/v1/ready

GET    /api/v1/clusters
POST   /api/v1/clusters
GET    /api/v1/clusters/{id}
PATCH  /api/v1/clusters/{id}

POST   /api/v1/clusters/{id}/test-source

GET    /api/v1/metrics
GET    /api/v1/metrics/summary

POST   /api/v1/synthetic/generate
GET    /api/v1/synthetic/datasets

POST   /api/v1/imports
GET    /api/v1/imports
GET    /api/v1/imports/{id}

POST   /api/v1/forecasts
GET    /api/v1/forecasts
GET    /api/v1/forecasts/{id}

POST   /api/v1/optimization/run
GET    /api/v1/optimization/recommendations

GET    /api/v1/models
GET    /api/v1/models/performance

POST   /api/v1/events
GET    /api/v1/events

GET    /api/v1/jobs/{id}
GET    /api/v1/data-quality
```

Uzun süren analizleri HTTP request içinde senkron çalıştırma.

Background worker üzerinden job olarak çalıştır.

Job state:

```text
Queued
Running
Completed
Failed
Cancelled
```

Job progress ve hata açıklaması UI üzerinden görüntülenebilmelidir.

Job restart durumlarında duplicate işlem oluşturmamaya dikkat et.

Başlangıçta PostgreSQL tabanlı dayanıklı bir job mekanizması değerlendirilebilir. İhtiyaç oluşmadan ayrı queue altyapısı ekleme.

Swagger/OpenAPI dokümantasyonu oluştur.

---

# 20. Ansible AWX Integration

Bu faz, lokal istatistiksel uygulama yeterince olgunlaştıktan sonra başlayacaktır.

Her OpenShift cluster için ayrı playbook yazmak istemiyorum.

Tek bir ortak collection playbook oluşturacağız.

AWX içerisinde her cluster için ayrı Job Template oluşturulacaktır.

Örnek:

```text
OPIP-COLLECT-NONPROD-01
OPIP-COLLECT-NONPROD-02
OPIP-COLLECT-PROD-LAN-01
OPIP-COLLECT-PROD-DMZ-01
```

Her Job Template aşağıdaki değişkenleri kendi konfigürasyonundan almalıdır:

```yaml
cluster_id: nonprod-01
cluster_name: NONPROD Cluster 01
environment: NONPROD

openshift_api_url: "<configured-api-url>"
thanos_endpoint: "<configured-thanos-url>"

collection_interval_minutes: 5

output_server: "<shared-linux-server>"
output_folder: "/data/opip/nonprod-01"

collect_cluster_metrics: true
collect_node_metrics: true
collect_workload_metrics: true
collect_inventory: true
```

Credential'lar AWX Credential Management üzerinden sağlanmalıdır.

Gerçek token ve parola playbook içerisinde bulunmamalıdır.

## Shared Linux server

AWX job sonuçları ortak bir Linux sunucusundaki cluster-specific folder'lara yazılacaktır.

```text
/data/opip/nonprod-01/
/data/opip/nonprod-02/
/data/opip/prod-lan-01/
/data/opip/prod-dmz-01/
```

AWX execution environment'ın geçici dosya sistemine veri yazmak tek başına yeterli değildir.

Veriler kalıcı Linux dosya sunucusuna güvenli ve doğrulanmış şekilde aktarılmalıdır.

Aktarım yöntemini kurumsal erişim koşullarına göre belirleyeceğiz.

## AWX collection requirements

- Common reusable playbook.
- Independent job templates.
- Configurable metric list.
- Configurable collection period.
- Historical backfill support.
- Incremental collection.
- Timeouts.
- Retries.
- Exponential backoff.
- Secure authentication.
- TLS validation.
- Batch manifest.
- Atomic file publishing.
- Failure logging.
- Independent cluster execution.
- Data schema compliance.
- Duplicate prevention.

Bir cluster'dan veri toplanamadığında diğer cluster'ların job'ları bundan etkilenmemelidir.

Collection job'ları mümkünse eksik zaman aralıklarını tespit ederek yeniden çekebilmelidir.

Gerçek cluster entegrasyonu başlamadan önce synthetic file output ve örnek AWX output aynı Data Importer tarafından başarıyla okunabilmelidir.

---

# 21. Development Roadmap

Projeyi aşağıdaki fazlara böl.

Her faz için:

- Objective.
- Deliverables.
- Implementation tasks.
- Acceptance criteria.
- Test plan.
- Known limitations.
- Dependencies.

oluştur.

Bir faz tamamlanmadan gereksiz şekilde sonraki faza geçme.

## PHASE 0 — Repository & Local Infrastructure

Tasks:

- Inspect current repository.
- Create project documentation.
- Create CLAUDE.md.
- Create modular repository structure.
- Prepare React frontend.
- Prepare FastAPI backend.
- Prepare PostgreSQL.
- Prepare Docker Compose.
- Create initial database migrations.
- Create health endpoints.
- Prepare local development scripts.
- Prepare README.

Acceptance criteria:

- Docker Compose starts successfully.
- Frontend opens in browser.
- Backend health endpoint responds.
- PostgreSQL connection works.
- Database migrations run.
- Database data persists across restarts.
- Basic UI navigation works.

Bu fazda gerçek OpenShift bağlantısı oluşturulmayacaktır.

## PHASE 1 — Synthetic Data & Data Foundation

Tasks:

- Define data contract.
- Create database metric schema.
- Create cluster management API.
- Develop dynamic cluster creation UI.
- Develop Synthetic Data Generator.
- Implement reproducible random seed.
- Generate realistic two-cluster datasets.
- Implement file import pipeline.
- Implement data validation.
- Implement import history.
- Create data quality dashboard.

Acceptance criteria:

- User creates a synthetic cluster through UI.
- User selects 14–365 days.
- Synthetic dataset is generated successfully.
- Generated files are imported into PostgreSQL.
- Same dataset is not imported twice.
- Invalid files are reported.
- Data survives application restart.
- Cluster dashboard shows actual generated values.

## PHASE 2 — Capacity Dashboard & Historical Analytics

Tasks:

- Cluster overview dashboard.
- Historical CPU/RAM usage charts.
- Request vs usage comparison.
- Allocatable capacity charts.
- Pod count charts.
- Node details.
- Cluster comparison.
- Active-active group configuration.
- Date filters.
- Data freshness.
- CSV export.

Acceptance criteria:

- Both synthetic clusters are visible.
- User switches between clusters.
- Historical metrics are correctly aggregated.
- Charts match database values.
- All filters function correctly.
- Synthetic and real data sources are distinguished.

## PHASE 3 — Capacity Forecasting

Tasks:

- Naive and Seasonal Naive.
- Linear Regression.
- Huber Regression.
- Theil-Sen Regression.
- Forecast job mechanism.
- Forecast result persistence.
- Forecast horizon selection.
- Capacity threshold calculation.
- Required additional node calculation.
- Forecast visualization.
- Prediction intervals where statistically valid.

Acceptance criteria:

- User can generate a forecast from UI.
- Forecast is calculated using real stored dataset values.
- Forecast result is persisted.
- Threshold crossing dates are calculated correctly.
- Known synthetic trends are estimated within documented tolerances.
- Zero or negative growth does not produce misleading dates.
- Insufficient data warnings work.

## PHASE 4 — Statistical Validation & Business Events

Tasks:

- Rolling backtesting.
- MAE/RMSE/WAPE/MASE.
- Model comparison.
- Model selection.
- Prediction interval coverage.
- Synthetic ground truth validation.
- Training window comparison.
- Business event registration.
- Robust forecasting.
- Basic What-If simulation.

Acceptance criteria:

- Models are evaluated on unseen future data.
- Data leakage tests pass.
- Peak and permanent change scenarios are distinguished.
- Model performance is visible in UI.
- Unsupported confidence claims are not produced.
- Forecasts can be compared with actual observations.

## PHASE 5 — Resource Optimization

Tasks:

- Namespace analytics.
- Workload and container analytics.
- CPU percentiles.
- RAM percentiles.
- Throttling analysis.
- OOM history analysis.
- HPA-aware recommendations.
- Recommendation engine.
- Resource savings dashboard.
- Risk indicators.
- YAML export.
- CSV/Excel export where appropriate.

Acceptance criteria:

- Rightsizing recommendations use historical data.
- CPU and RAM are treated separately.
- Over-provisioned synthetic workloads are identified.
- Under-provisioned workloads are identified.
- Unsafe recommendations are excluded or flagged.
- Total potential gains match workload-level calculations.
- No automatic OpenShift modification exists.

## PHASE 6 — Local Application Maturation

Bu fazda uygulamayı hâlâ lokal bilgisayarımda kullanmaya devam edeceğim.

Tasks:

- Generate 14–365 day datasets.
- Test different growth profiles.
- Test business events.
- Test missing data.
- Test duplicated data.
- Test multiple cluster counts.
- Test concurrent user operations.
- Test database performance.
- Test large datasets.
- Improve UI.
- Fix discovered defects.
- Improve statistical models.
- Improve logging and documentation.

Acceptance criteria:

- Application is stable under documented test load.
- Core forecasting calculations are validated.
- Rightsizing calculations are validated.
- Import pipeline is idempotent.
- Large dataset generation works without UI blocking.
- Errors do not crash the complete application.
- Critical tests pass.
- Known limitations are documented.

Bu fazın tamamlanması otomatik olarak OpenShift deployment izni anlamına gelmez.

Gerçek ortama geçmek için benim onayımı bekle.

## PHASE 7 — AWX & Real Data Integration

Tasks:

- Prepare common AWX playbook.
- Define cluster-specific Job Template parameters.
- Prepare historical backfill.
- Collect initial two-week historical dataset when authorized.
- Publish data to shared Linux folder.
- Configure approved folder access.
- Test folder-path input.
- Import real data into local OPIP instance when authorized.
- Validate real OpenShift metric semantics.
- Compare real data with OpenShift Console.
- Validate statistical models using real data.

Acceptance criteria:

- Each cluster has an independent AWX job.
- Shared folder data is persistent.
- Collection output follows data contract.
- Cluster folder can be configured from UI.
- New files are imported incrementally.
- Imported values match monitoring source within documented tolerance.
- Real and synthetic datasets remain separate.

## PHASE 8 — First NONPROD Deployment

OPIP'i ilk olarak tek bir NONPROD cluster'da deploy edeceğiz.

Uygulama bu aşamada iki aktif-aktif NONPROD cluster'ın verilerini analiz edecektir.

Yani uygulama başlangıçta yalnızca bir cluster'da çalışabilir fakat iki cluster'ın verilerini merkezi olarak gösterebilir.

Tasks:

- Prepare OpenShift-compatible images.
- Configure restricted SCC-compatible execution.
- Prepare Deployment.
- Prepare Service.
- Prepare HTTPS Route.
- Prepare ConfigMap and Secret.
- Prepare PostgreSQL persistence.
- Prepare shared folder mount.
- Prepare NetworkPolicy.
- Configure resource requests and limits.
- Prepare liveness/readiness/startup probes.
- Prepare database migration job.
- Prepare backup and restore.
- Configure approved internal access control.
- Prepare rollout and rollback documentation.

Acceptance criteria:

- Application runs in NONPROD.
- HTTPS Route is accessible by authorized users.
- PostgreSQL persists data.
- Both NONPROD datasets are visible.
- No cluster-admin permission is required.
- No direct PROD access exists.
- Application restart does not cause data loss.
- Import and forecast jobs continue reliably.

## PHASE 9 — Long-Term NONPROD Pilot

Uygulamanın uzun süre iki NONPROD cluster üzerinde test edilmesini istiyorum.

Bu pilotu kesin bir takvimle zorlamayacağız.

Gerçek model performansı ve operasyonel kararlılık yeterli seviyeye ulaşana kadar diğer cluster'lara geçmeyeceğiz.

Tasks:

- Continuous data collection.
- Continuous forecast evaluation.
- Weekly model performance analysis.
- Real resource optimization recommendations.
- Monitoring overhead measurement.
- Import reliability measurement.
- Database growth measurement.
- Application resource usage measurement.
- User feedback.
- Incident and defect tracking.
- Data retention management.

Pilot success criteria:

- Stable data collection.
- Reliable folder imports.
- Acceptable forecast performance against baselines.
- Statistically justified prediction intervals.
- Useful and validated resource recommendations.
- No security violations.
- No uncontrolled cluster modification.
- Documented restore procedures.
- Positive operational feedback.

## PHASE 10 — Active-Active OPIP Deployment

Başarılı NONPROD pilotundan sonra OPIP uygulamasının kendisini de aktif-aktif çalıştırmayı değerlendireceğiz.

Bu özellik, analiz edilen iki cluster'ın aktif-aktif olmasından farklıdır.

Frontend ve stateless backend bileşenleri iki cluster üzerinde çalışabilmelidir.

Ancak PostgreSQL'i iki cluster'da bağımsız şekilde yazılabilir olarak kurup veri tutarlılığı sorunları oluşturma.

Şu konuları mimari karar olarak değerlendir:

- Central PostgreSQL.
- PostgreSQL high availability.
- Primary/standby topology.
- Approved database replication.
- Cross-cluster network access.
- Shared data folder availability.
- Job deduplication.
- Distributed job locking.
- Leader election.
- API load balancing.
- Session handling.
- Database failover.
- Recovery Point Objective.
- Recovery Time Objective.
- Split-brain prevention.

Active-active deployment öncesinde veritabanı ve job execution mimarisi ayrıca onaylanmalıdır.

Farklı cluster'lardaki iki OPIP instance aynı dosyayı işleyerek duplicate import oluşturmamalıdır.

## PHASE 11 — Multi-Cluster Expansion

Başarılı NONPROD pilotundan ve gerekli kurumsal onaylardan sonra:

- Additional NONPROD clusters.
- Additional LAN clusters.
- DMZ clusters.
- PROD clusters.

sisteme eklenebilir.

Yeni cluster eklemek için kod değişikliği veya yeni image build gerekmemelidir.

Sadece:

1. AWX Job Template oluşturulması.
2. Cluster-specific folder oluşturulması.
3. Gerekli erişimlerin sağlanması.
4. OPIP UI üzerinden yeni cluster eklenmesi.
5. Folder path tanımlanması.
6. Import ve data quality doğrulaması.

yeterli olmalıdır.

## PHASE 12 — Advanced Intelligence & Enterprise Features

Gelecekte geliştirilecek modüller:

- Advanced Business Event Simulator.
- N+1/N+2 capacity simulation.
- Kubernetes scheduling simulation.
- Monte Carlo capacity risk analysis.
- Active-active failover simulation.
- PVC capacity forecasting.
- EgressIP forecasting.
- Anomaly detection.
- Change point detection.
- Kalman Filter.
- SARIMAX.
- SLO and Error Budget.
- Reliability analytics.
- Upgrade risk analysis.
- Keycloak SSO.
- Advanced application RBAC.
- Audit logging.
- Automated management reports.
- GitOps.
- CI/CD.

Bu modülleri ilk lokal sürüme gereksiz yere dahil etme.

Ancak mevcut mimarinin ileride bunları destekleyebilmesini sağla.

---

# 22. Security Requirements

Proje kurumsal OpenShift ortamlarıyla çalışacağı için güvenlik kuralları ilk günden uygulanmalıdır.

- No hardcoded credentials.
- No production credentials in local repository.
- No cluster-admin.
- Read-only cluster access.
- Least privilege.
- TLS certificate verification.
- Secure secret management.
- Restricted SCC compatibility.
- Arbitrary UID compatibility.
- No privileged containers.
- No Docker socket mount.
- No arbitrary filesystem access.
- Path traversal protection.
- Input validation.
- SQL injection protection.
- File size limits.
- Compressed file safety checks.
- API request validation.
- Secure logging.
- No secrets in logs.
- Network isolation.
- Dependency vulnerability scanning.
- Controlled database access.

Lokal uygulama varsayılan olarak yalnızca localhost üzerinden erişilebilir olmalıdır.

Gerçek verilere geçildiğinde ve NONPROD ortamına deploy edildiğinde yetkisiz erişime açık bir Route oluşturma.

Kurumsal kimlik yönetimi ve erişim politikaları ilk gerçek deployment öncesinde dikkate alınmalıdır.

Gerçek şirket verilerini harici AI servislerine göndermemeliyiz.

Uygulama kendi istatistiksel hesaplamalarını lokal olarak gerçekleştirmelidir.

---

# 23. Performance & Resource Management

Uygulama büyük miktarda geçmiş veri üzerinde çalışabilmelidir.

Bir cluster için 5 dakikalık çözünürlükte yaklaşık:

```text
14 days  = 4,032 observations per time series
28 days  = 8,064 observations per time series
90 days  = 25,920 observations per time series
180 days = 51,840 observations per time series
365 days = 105,120 observations per time series
```

Cluster-level veriler az miktarda olabilir ancak binlerce workload/container metrikleriyle cardinality önemli ölçüde büyüyecektir.

Bu nedenle:

- Database pagination.
- Batch inserts.
- Proper indexes.
- Data aggregation.
- Background processing.
- Chart downsampling.
- Query caching where appropriate.
- Configurable historical resolution.
- Data retention.
- Memory-efficient processing.

uygula.

UI üzerinde bir yıllık bütün ham veriyi doğrudan tarayıcıya gönderme.

Grafik çözünürlüğü seçilen tarih aralığına göre dinamik olarak ayarlanabilir.

Sentetik veri üreticisi dataset oluşturulmadan önce tahmini observation count ve mümkünse tahmini storage ihtiyacını göstermelidir.

Varsayılan dataset lokal geliştirme için makul büyüklükte olmalıdır.

---

# 24. Testing Strategy

Sadece çalışan görünen bir uygulama istemiyorum.

Gerçek testler yazılmalıdır.

## Backend tests

- API endpoint tests.
- Database repository tests.
- Input validation.
- File parser tests.
- Import idempotency.
- Duplicate detection.
- Invalid file handling.
- Path traversal protection.
- Job execution.
- Cluster isolation.

## Statistical tests

- Known linear trend recovery.
- Stable series forecast.
- Negative growth handling.
- Constant series handling.
- Missing observation handling.
- Peak robustness.
- Permanent level change.
- Seasonal behavior.
- Prediction interval evaluation.
- No data leakage.
- Correct percentile calculations.
- Correct capacity crossing calculation.
- Rightsizing calculation consistency.

## Frontend tests

- Cluster creation form.
- Folder path configuration.
- Synthetic data configuration.
- Forecast parameter selection.
- Loading states.
- Error states.
- Empty states.
- Chart data mapping.
- Recommendation filters.

## Integration tests

- Synthetic generation to file.
- File import to PostgreSQL.
- Database metrics to API.
- API response to UI.
- Forecast persistence.
- Rightsizing persistence.
- Docker Compose startup.
- Application restart.
- Database persistence.

Özellikle hesaplamaları bilinen sentetik dataset'ler üzerinden test et.

Örneğin gerçek büyümesi günlük 2 core olan deterministik bir dataset üret. Modelin bu büyümeyi doğru hesapladığını doğrula.

Aynı dataset'e geçici bir peak ekle ve Huber Regression ile klasik Linear Regression sonuçlarını karşılaştır.

Testlerde kabul edilebilir hata toleransları önceden tanımlanmalıdır.

Gerçekten çalıştırılmamış testleri başarılı olarak işaretleme.

---

# 25. Project Success Metrics

Başlangıç hedefleri:

| KPI | Target |
|---|---|
| Data ingestion reliability | ≥99% after pilot validation |
| Duplicate database records | 0 unintended duplicates |
| Forecast benchmark | Better than appropriate baseline |
| 7-day capacity WAPE | Target ≤5% |
| 30-day capacity WAPE | Target ≤10% |
| Prediction interval coverage | Close to nominal level |
| Resource optimization | Measurable validated request savings |
| Security violations | 0 |
| Uncontrolled cluster modifications | 0 |
| Core calculation test failures | 0 before release |

Bu değerler garanti değil, ölçülecek hedeflerdir.

Sentetik veride başarılı olmak gerçek cluster üzerinde başarılı olunduğu anlamına gelmez.

Gerçek verideki model performansını ayrıca değerlendir.

Model performansı hedefi karşılanmadığında başarısızlığı gizleme. Veri kalitesi, model varsayımları ve operating regime değişikliklerini araştır.

---

# 26. Development Rules for Claude Code

Bu projede aşağıdaki çalışma kurallarına uy.

1. Önce mevcut repository içeriğini incele.
2. PROJECT_CONTEXT.md dosyasını oku.
3. PROJECT_STATUS.md dosyasını oku.
4. Mevcut mimari kararları incele.
5. Daha önce oluşturulan çalışan dosyaları gereksiz yere silme.
6. Önce küçük ve uygulanabilir bir geliştirme planı oluştur.
7. Planın ardından mevcut fazın kodlarını gerçekten geliştir.
8. Gerektiğinde birden fazla dosyayı oluştur ve güncelle.
9. Eksik işlevleri sahte veriler veya hardcoded sonuçlarla tamamlanmış gibi gösterme.
10. Kodları modüler ve okunabilir yaz.
11. Type hints kullan.
12. Frontend'de TypeScript kullan.
13. Gerekli exception handling uygula.
14. Unit ve integration testleri yaz.
15. Yazdığın testleri mümkün olduğunda çalıştır.
16. Docker build ve container health durumlarını doğrula.
17. İstatistiksel hesaplamaların varsayımlarını dokümante et.
18. Data leakage oluşmasını önle.
19. Gereksiz dependency ekleme.
20. Güvenlik kurallarını ihlal etme.
21. Gerçek şirket sistemlerine izinsiz bağlanma.
22. OpenShift'e deployment yapmadan önce onayımı al.
23. Destructive database işlemleri yapmadan önce onayımı al.
24. Mevcut repository'deki kullanıcı değişikliklerini koru.
25. Git commit veya push yapmadan önce ilgili çalışma kurallarını kontrol et ve izinsiz remote değişikliği yapma.
26. Kararlarını gerekçeleriyle dokümante et.
27. Bir faz tamamlandığında sonraki faza kendiliğinden geçme; tamamlanan işleri raporla.
28. Teknik bir karar eksikse güvenli, geri alınabilir bir varsayım kullan ve bunu belirt.
29. Önemli, geri döndürülmesi zor mimari kararlar için bana danış.
30. Gereksiz sorularla geliştirmeyi sürekli durdurma.

Kod, dosya isimleri, değişken isimleri, API endpoint'leri, teknik dokümantasyon ve kod yorumları İngilizce olmalıdır.

Benimle iletişim kurarken açıklamaları Türkçe yap.

---

# 27. Project Documentation & Persistent Context

Proje uzun süre geliştirileceği için yeni Claude Code session'larında bağlam kaybetmek istemiyorum.

Bu nedenle aşağıdaki dosyaları oluştur ve güncel tut.

## CLAUDE.md

Claude Code için kısa ve sürekli geçerli geliştirme talimatları.

Aşağıdaki dosyaları gerektiğinde okumasını belirt:

```text
PROJECT_CONTEXT.md
PROJECT_STATUS.md
ROADMAP.md
ARCHITECTURE.md
DATA_CONTRACT.md
STATISTICAL_MODELS.md
TEST_PLAN.md
```

CLAUDE.md dosyasını gereksiz şekilde çok uzun tutma. Projenin tamamını burada tekrar etme.

## PROJECT_STATUS.md

Her önemli geliştirme sonunda güncelle.

İçeriği:

```text
Current Version
Current Phase
Completed Tasks
In Progress
Next Tasks
Current Architecture
Database Schema Version
Working Features
Known Issues
Test Results
Deployment Status
Pending Decisions
```

## ROADMAP.md

Bütün fazlar, bağımlılıklar ve acceptance criteria.

## ARCHITECTURE.md

- Application architecture.
- Backend architecture.
- Frontend architecture.
- Database architecture.
- File ingestion.
- Deployment architecture.
- Future high availability.

## DATA_CONTRACT.md

- File formats.
- Metric definitions.
- Required fields.
- Timestamp format.
- Units.
- Schema versioning.
- Folder structure.
- Import behavior.
- AWX integration.

## STATISTICAL_MODELS.md

- Mathematical formulas.
- Model assumptions.
- Model limitations.
- Forecast horizons.
- Prediction intervals.
- Backtesting methods.
- Optimization logic.
- Known failure cases.

## TEST_PLAN.md

Test stratejisi ve acceptance criteria.

## CHANGELOG.md

Sürümler ve değişiklikler.

## Architecture Decision Records

Önemli mimari kararlar için:

```text
docs/adr/001-local-docker-architecture.md
docs/adr/002-postgresql-storage.md
docs/adr/003-file-based-ingestion.md
docs/adr/004-forecast-model-selection.md
```

benzeri ADR dosyaları oluştur.

---

# 28. First Execution — Start Now

Şimdi bütün projeyi tek seferde oluşturmaya çalışma.

Önce mevcut proje klasörünü incele.

Eğer repository boşsa başlangıç yapısını oluştur.

İlk çalışmamız yalnızca PHASE 0 olacaktır.

## Initial tasks

1. Inspect Windows/Docker environment using available non-destructive commands.
2. Inspect repository.
3. Create CLAUDE.md.
4. Create PROJECT_STATUS.md.
5. Create ROADMAP.md.
6. Create ARCHITECTURE.md.
7. Create DATA_CONTRACT.md initial draft.
8. Create README.md.
9. Create `.gitignore`.
10. Create `.env.example`.
11. Create React + TypeScript frontend.
12. Create FastAPI backend.
13. Configure PostgreSQL.
14. Configure Alembic.
15. Create Docker Compose.
16. Create container healthchecks.
17. Create basic professional OPIP layout.
18. Create navigation sidebar.
19. Create backend health endpoints.
20. Build containers.
21. Start application locally.
22. Run initial tests.
23. Verify frontend and backend connectivity.
24. Report exact startup and access instructions.
25. Update PROJECT_STATUS.md.

Initial UI may contain:

- OPIP branding.
- Professional sidebar.
- Overview page.
- Cluster Management page foundation.
- Synthetic Data page foundation.
- Settings page foundation.
- Backend health status.
- Database connection status.

Do not present fake dashboard values as calculated results.

A demo placeholder must be clearly labeled.

İlk açılışta application empty state gösterebilir. PHASE 1 tamamlandığında kullanıcı UI üzerinden sentetik dataset üretebilecek.

PHASE 0 tamamlandığında bana şu bilgileri ver:

- Oluşturulan dosyalar.
- Kullanılan teknolojiler.
- Çalıştırılan komutlar.
- Container durumları.
- Frontend erişim adresi.
- Backend erişim adresi.
- Swagger erişim adresi.
- Database durumu.
- Çalıştırılan testler.
- Başarısız testler.
- Bilinen eksikler.
- Alınan mimari kararlar.
- PHASE 1 için önerilen sonraki adımlar.

Gerçek OpenShift bağlantısı, AWX entegrasyonu veya OpenShift deployment işlemleri yapma.

Önceliğimiz tamamen lokal çalışan, profesyonel ve sürdürülebilir uygulama temelini oluşturmaktır.

**Start by inspecting the repository and implementing PHASE 0. Do not stop after only describing the architecture. Build and validate the initial local application using Docker Compose.**