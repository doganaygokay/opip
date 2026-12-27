/** English text of the interface and its Turkish translation. A test checks that none is missing. */
export const TURKISH: Record<string, string> = {
  "CPU request": "CPU request",
  "{value} cores": "{value} çekirdek",
  "Memory request": "Bellek request",
  "Running pods": "Çalışan pod'lar",
  "No data": "Veri yok",
  "{used}, capacity not measured": "{used}, kapasite ölçülmedi",
  "Over capacity": "Kapasite aşıldı",
  "Above {threshold}%": "%{threshold} üzerinde",
  "{name} of {display_name}, warning at {threshold}%":
    "{display_name}, {name}, uyarı eşiği %{threshold}",
  "Warning threshold {threshold}%": "Uyarı eşiği %{threshold}",
  "{used} of {value}": "{used} / {value}",
  Cluster: "Cluster",
  "Latest data": "En yeni veri",
  disabled: "devre dışı",
  Stale: "Güncel değil",
  "Last 24 hours": "Son 24 saat",
  "Last 7 days": "Son 7 gün",
  "Last 30 days": "Son 30 gün",
  "Last 90 days": "Son 90 gün",
  "Last 365 days": "Son 365 gün",
  "All data": "Tüm veri",
  "Between two dates": "İki tarih arası",
  Period: "Dönem",
  "First day": "İlk gün",
  "Last day": "Son gün",
  "Long periods show": "Uzun dönemlerde göster",
  Averages: "Ortalamalar",
  "Highest values": "En yüksek değerler",
  "Lowest values": "En düşük değerler",
  "Export CSV": "CSV indir",
  "Choose a first day and a last day that is not earlier.":
    "İlk günü ve ondan önce olmayan bir son gün seçin.",
  "Counted back from the newest data.": "En yeni veriden geriye doğru sayılır.",
  "Warning at {warning_pct}%": "Uyarı eşiği %{warning_pct}",
  Allocatable: "Ayrılabilir",
  Request: "Request",
  Usage: "Kullanım",
  Memory: "Bellek",
  "Working set": "Working set",
  Pods: "Pod'lar",
  "Pod limit": "Pod sınırı",
  Running: "Çalışan",
  Pending: "Bekleyen",
  "Worker nodes": "Worker node'lar",
  "In total": "Toplam",
  Ready: "Hazır",
  "History of {node}": "{node} geçmişi",
  History: "Geçmiş",
  Show: "Göster",
  "Whole cluster": "Tüm cluster",
  "Node {name}": "Node {name}",
  "Events in this period": "Bu dönemdeki olaylar",
  "Loading history": "Geçmiş yükleniyor",
  Nodes: "Node'lar",
  "Loading nodes": "Node'lar yükleniyor",
  "No node metrics": "Node metriği yok",
  "Nodes appear here when node metrics have been imported.":
    "Node metrikleri içe aktarılınca node'lar burada görünür.",
  Waiting: "Bekliyor",
  Generating: "Üretiliyor",
  Complete: "Tamamlandı",
  "Failed, incomplete": "Başarısız, eksik",
  "Cancelled, incomplete": "İptal edildi, eksik",
  Dataset: "Veri seti",
  Seed: "Seed",
  Status: "Durum",
  Records: "Kayıt",
  "Shown for": "Gösterildiği yer",
  Actions: "İşlemler",
  "Loading datasets": "Veri setleri yükleniyor",
  "No synthetic datasets yet": "Henüz sentetik veri seti yok",
  "Choose a scenario above and generate the first one.":
    "Yukarıdan bir senaryo seçip ilkini üretin.",
  "Synthetic datasets": "Sentetik veri setleri",
  "until {time}": "bitiş {time}",
  "No cluster": "Cluster yok",
  "Use settings of {name}": "{name} ayarlarını kullan",
  "Use settings": "Ayarlarını kullan",
  "Delete {name}": "Sil: {name}",
  Delete: "Sil",
  "Delete {name}?": "{name} silinsin mi?",
  "Delete cluster": "Cluster'ı sil",
  "It has no measurements. Its settings and import history are removed permanently.":
    "Bu cluster'da ölçüm yok. Ayarları ve içe aktarma geçmişi kalıcı olarak silinir.",
  "Delete dataset": "Veri setini sil",
  "Its files and database records are removed permanently. The same settings and seed can generate it again. Real data is not affected.":
    "Dosyaları ve veritabanı kayıtları kalıcı olarak silinir. Aynı ayarlar ve seed ile yeniden üretilebilir. Gerçek veri etkilenmez.",
  "{count} day": "{count} gün",
  "{count} days": "{count} gün",
  Name: "Ad",
  Type: "Tür",
  Note: "Not",
  "Optional.": "İsteğe bağlı.",
  Start: "Başlangıç",
  End: "Bitiş",
  "Leave empty if it stays.": "Kalıcıysa boş bırakın.",
  "Repeats after (days)": "Tekrar aralığı (gün)",
  "Added nodes, or a negative number. They count as large as today's average node.":
    "Eklenen node sayısı ya da negatif bir sayı. Her biri bugünkü ortalama node büyüklüğünde sayılır.",
  "Expected change per day": "Günlük beklenen değişim",
  "Expected change": "Beklenen değişim",
  "Needed for events in the future; a metric without a number stays as it is. The effect of a past event is estimated from the measurements, and the number is used only if that is not possible yet. Negative numbers are decreases.":
    "Gelecekteki olaylar için gereklidir; sayı girilmeyen metrik değişmez. Geçmiş bir olayın etkisi ölçümlerden hesaplanır; bu sayı yalnızca henüz hesaplanamıyorsa kullanılır. Negatif sayılar azalma demektir.",
  "What-if only: not decided, so forecasts use it only when you select it":
    "Yalnızca varsayım: karar verilmedi, tahminler onu ancak siz seçerseniz kullanır",
  "Register event": "Olayı kaydet",
  "Save event": "Değişikliği kaydet",
  Cancel: "Vazgeç",
  "Events in the chart": "Grafikteki olaylar",
  "Browse folders": "Klasörlere göz at",
  "Loading folders": "Klasörler yükleniyor",
  "Parent folder": "Üst klasör",
  "Has batches": "Batch var",
  "No folders in here. On this computer the import root is data\\incoming, unless OPIP_IMPORT_ROOT in .env names another folder.":
    "Burada klasör yok. Bu bilgisayarda içe aktarma kökü data\\incoming klasörüdür; .env içindeki OPIP_IMPORT_ROOT başka bir klasör gösteriyorsa o kullanılır.",
  "Not every folder is listed. Type the path instead.":
    "Tüm klasörler listelenmedi. Yolu elle yazın.",
  Close: "Kapat",
  "Use this folder": "Bu klasörü kullan",
  "Forecast starts": "Tahmin başlangıcı",
  "Loading chart": "Grafik yükleniyor",
  "{name}: measured values and forecast over time. The results follow as text.":
    "{name}: zaman içinde ölçülen değerler ve tahmin. Sonuçlar aşağıda metin olarak verilir.",
  Legend: "Açıklama",
  "Each point is the average of {interval}.":
    "Her nokta {interval} ortalamasıdır.",
  "Peak hours look lower here than in the results.":
    "Yoğun saatler burada sonuçlardakinden daha düşük görünür.",
  "After the newest measurement, capacity is assumed to stay, apart from planned events.":
    "En yeni ölçümden sonra kapasitenin, planlı olaylar dışında değişmediği varsayılır.",
  "Business events": "İş olayları",
  "what-if": "varsayım",
  "Enter whole days from 1 to {max}": "1 ile {max} arasında tam gün girin",
  "Enter a whole number from 0 to {max}": "0 ile {max} arasında tam sayı girin",
  Model: "Model",
  "Headroom (%)": "Boş pay (%)",
  "Share of every node to keep free.": "Her node'da boş tutulacak pay.",
  "{headroom_pct}, as set for the cluster":
    "{headroom_pct}, cluster ayarındaki değer",
  "Forecast horizon": "Tahmin süresi",
  Other: "Diğer",
  "Days ahead": "Kaç gün sonrası",
  "Learn from": "Öğrenilecek geçmiş",
  "All stored history": "Kayıtlı tüm geçmiş",
  "Last {value} days": "Son {value} gün",
  "Start the forecast": "Tahmin başlangıcı",
  "Uses nothing measured after that day, then compares the forecast with it.":
    "O günden sonra ölçülen hiçbir şeyi kullanmaz, sonra tahmini onunla karşılaştırır.",
  "At the newest data": "En yeni veriden",
  "{value} days earlier, as a check": "{value} gün önceden, sınama için",
  "No business events are registered. <a>Register one</a> to separate it from growth, or to see what a decision would change.":
    "Kayıtlı iş olayı yok. Bir değişimi büyümeden ayırmak veya bir kararın neyi değiştireceğini görmek için <a>olay kaydedin</a>.",
  "Calculate forecast": "Tahmini hesapla",
  "The calculation failed.": "Hesaplama başarısız oldu.",
  Warnings: "Uyarılar",
  "within a day": "bir gün içinde",
  "Already reached": "Zaten aşıldı",
  "Not within {horizon_days}": "{horizon_days} içinde beklenmiyor",
  "No growth": "Büyüme yok",
  "No growth assumed": "Büyüme varsayılmıyor",
  "When thresholds are reached": "Eşiklere ne zaman ulaşılır",
  Thresholds: "Eşikler",
  "Share of capacity": "Kapasite payı",
  "At peak hours": "Yoğun saatlerde",
  "On average": "Ortalamada",
  "Upper bound of 80% interval": "%80 aralığının üst sınırı",
  "No date": "Tarih yok",
  Resource: "Kaynak",
  "Highest expected demand": "Beklenen en yüksek talep",
  "One node has": "Bir node'da",
  "Nodes needed": "Gereken node",
  "Missing capacity": "Eksik kapasite",
  "Not calculated": "Hesaplanmadı",
  "CPU request, memory request, pods, their capacity and the number of workers are all needed. Leaving one out could hide the scarcest resource.":
    "CPU request, bellek request, pod'lar, bunların kapasitesi ve worker sayısının tamamı gerekir. Biri eksik kalırsa en kıt kaynak gözden kaçabilir.",
  "Theoretical: it assumes equal nodes and ignores fragmentation, affinity rules and the failure of a node.":
    "Teoriktir: node'ların eşit olduğunu varsayar; parçalanmayı, affinity kurallarını ve bir node'un arızalanmasını hesaba katmaz.",
  "Worker nodes by resource": "Kaynağa göre worker node'lar",
  None: "Yok",
  "Assumed by this model": "Bu modelin varsayımı",
  "{growth} a week, {growth2} in 30 days":
    "haftada {growth}, 30 günde {growth2}",
  "{longer}. 95% interval per day: {low} to {high}":
    "{longer}. Günlük %95 aralığı: {low} ile {high}",
  "Compared with what was measured since": "Sonradan ölçülenle karşılaştırma",
  "Average error": "Ortalama hata",
  "As share of demand (WAPE)": "Talebe oranı (WAPE)",
  "{amount} too high": "{amount} fazla",
  "{amount} too low": "{amount} eksik",
  "Inside 80% interval": "%80 aralığının içinde",
  "No interval": "Aralık yok",
  "Inside 95% interval": "%95 aralığının içinde",
  "Hours compared": "Karşılaştırılan saat",
  "Compared until": "Karşılaştırma sonu",
  "One comparison, not a rule for other periods.":
    "Tek bir karşılaştırmadır, başka dönemler için kural değildir.",
  "With events": "Olaylarla",
  "Without events": "Olaylar olmadan",
  "What the events change": "Olaylar neyi değiştiriyor",
  "Forecast with and without events": "Olaylarla ve olaylar olmadan tahmin",
  Forecast: "Tahmin",
  "Growth per day": "Günlük büyüme",
  "Highest hour": "En yüksek saat",
  "{threshold}% at peak hours": "Yoğun saatlerde %{threshold}",
  "{threshold}% on average": "Ortalamada %{threshold}",
  "No threshold": "Eşik yok",
  "Effects of events": "Olayların etkisi",
  Event: "Olay",
  Effect: "Etki",
  Origin: "Dayanak",
  "{growth} a day": "günde {growth}",
  "{low} to {high}": "{low} ile {high} arası",
  "Estimated from measurements": "Ölçümlerden hesaplandı",
  "As registered": "Kaydedildiği gibi",
  "Measurements are never changed. An event that already happened is separated from growth and is not added a second time.":
    "Ölçümler asla değiştirilmez. Gerçekleşmiş bir olay büyümeden ayrılır ve ikinci kez eklenmez.",
  "{value} of capacity": "kapasitenin {value} kadarı",
  Metric: "Metrik",
  Threshold: "Eşik",
  "Prediction interval": "Tahmin aralığı",
  "Show all the history it learned from": "Öğrendiği tüm geçmişi göster",
  "Latest hour": "Son saat",
  "Capacity today": "Bugünkü kapasite",
  "Highest hour within {horizon}": "{horizon} içindeki en yüksek saat",
  "Why {label}": "Neden {label}",
  "{value}. Each metric can get another model.":
    "{value}. Her metrik için farklı model seçilebilir.",
  "How it was calculated": "Nasıl hesaplandı",
  Chosen: "Seçim",
  "By hand": "Elle",
  "Data source": "Veri kaynağı",
  Calculated: "Hesaplandı",
  "Learned from": "Öğrenilen geçmiş",
  "Learned until": "Öğrenme sonu",
  "Hours measured": "Ölçülen saatler",
  Horizon: "Süre",
  "It continues the pattern of the past. An unregistered migration or another lasting step in the history looks like growth, and the prediction interval covers neither such steps in the future nor errors in the stated size of planned events. How well the models did on past data is shown under <a>model performance</a>.":
    "Tahmin, geçmişteki düzeni sürdürür. Kaydedilmemiş bir taşıma veya geçmişteki başka bir kalıcı sıçrama büyüme gibi görünür; tahmin aralığı gelecekteki bu tür sıçramaları ve planlı olaylar için girilen büyüklüğün hatasını kapsamaz. Modellerin geçmiş verideki başarısı için bkz. <a>model performansı</a>.",
  "Loading forecast": "Tahmin yükleniyor",
  "after {count} day": "{count} gün sonra",
  "after {count} days": "{count} gün sonra",
  "Figures of {title}": "{title} değerleri",
  Average: "Ortalama",
  Lowest: "En düşük",
  Highest: "En yüksek",
  Latest: "Son",
  Line: "Çizgi",
  "Each point is one measurement.": "Her nokta bir ölçümdür.",
  "Each point is the maximum of {interval}.":
    "Her nokta {interval} içindeki en yüksek değerdir.",
  "Each point is the minimum of {interval}.":
    "Her nokta {interval} içindeki en düşük değerdir.",
  "{title}, cores": "{title}, çekirdek",
  "{title} over time. Figures follow in a table.":
    "Zaman içinde {title}. Değerler aşağıdaki tabloda.",
  "Not measured: {names}.": "Ölçülmedi: {names}.",
  "No data in this period": "Bu dönemde veri yok",
  "Choose a longer period, or check under data quality which metrics were imported.":
    "Daha uzun bir dönem seçin veya veri kalitesi sayfasından hangi metriklerin içe aktarıldığına bakın.",
  Import: "İçe aktar",
  Generate: "Üret",
  "Test models": "Model testi",
  Completed: "Tamamlandı",
  Failed: "Başarısız",
  Cancelled: "İptal edildi",
  "{count} batch with {records} records imported":
    "{count} batch, {records} kayıt içe aktarıldı",
  "{count} batches with {records} records imported":
    "{count} batch, {records} kayıt içe aktarıldı",
  "{count} already known": "{count} zaten biliniyordu",
  "{count} rejected": "{count} reddedildi",
  "Waiting for the worker": "Worker bekleniyor",
  Starting: "Başlıyor",
  Stopping: "Durduruluyor",
  "Progress of {name}": "İlerleme: {name}",
  "Progress of the job": "İşin ilerlemesi",
  Jobs: "İşler",
  "Loading jobs": "İşler yükleniyor",
  "No recent jobs": "Yakın zamanda iş yok",
  "{title}. The table of models has the figures.":
    "{title}. Değerler model tablosunda.",
  "Legend of {title}": "{title} açıklaması",
  "Not ready": "Hazır değil",
  Removed: "Kaldırıldı",
  Unknown: "Bilinmiyor",
  Node: "Node",
  "CPU usage": "CPU kullanımı",
  "Memory usage": "Bellek kullanımı",
  "Last seen": "Son görülme",
  "Unknown share": "Pay bilinmiyor",
  "Show history of {node}": "{node} geçmişini göster",
  "Other nodes kept reporting after its last measurement.":
    "Son ölçümünden sonra diğer node'lar veri göndermeye devam etti.",
  "Planned for phase {phase}.": "Faz {phase} için planlandı.",
  "Cluster metrics": "Cluster metrikleri",
  "Node metrics": "Node metrikleri",
  "Workload metrics": "İş yükü metrikleri",
  Level: "Düzey",
  Coverage: "Kapsam",
  Missing: "Eksik",
  Suspect: "Şüpheli",
  Series: "Seri",
  Interval: "Aralık",
  "First and last": "İlk ve son",
  "Completeness of {display_name}": "{display_name} veri bütünlüğü",
  "below {minimum}%": "%{minimum} altında",
  "{actual_records} of {expected_records}":
    "{actual_records} / {expected_records}",
  "{value} never received:": "{value}, hiç gelmeyenler:",
  "{start} to {end}": "{start} – {end}",
  "Only the longest gaps are listed.": "Yalnızca en uzun boşluklar listelenir.",
  "Source folder": "Kaynak klasör",
  "None (generator)": "Yok (üretici)",
  "Last successful import": "Son başarılı içe aktarma",
  Never: "Hiç",
  Freshness: "Güncellik",
  "Not applicable": "Geçerli değil",
  "Up to date": "Güncel",
  "Batches imported": "İçe aktarılan batch",
  "Batches rejected": "Reddedilen batch",
  "Invalid records": "Geçersiz kayıtlar",
  "Duplicate records": "Yinelenen kayıtlar",
  "Nothing to check yet": "Henüz kontrol edilecek bir şey yok",
  "Completeness is calculated after the first successful import.":
    "Veri bütünlüğü ilk başarılı içe aktarmadan sonra hesaplanır.",
  "{count} gap without any data": "hiç veri olmayan {count} boşluk",
  "{count} gaps without any data": "hiç veri olmayan {count} boşluk",
  "Run <a>docker compose ps</a> to check that every container is healthy.":
    "Tüm container'ların sağlıklı olduğunu görmek için <a>docker compose ps</a> çalıştırın.",
  "Try again": "Yeniden dene",
  "{batches_found} batches, {batches_new} new":
    "{batches_found} batch, {batches_new} yeni",
  "{files_found} data files": "{files_found} veri dosyası",
  "{unreadable_manifests} manifests that cannot be used":
    "kullanılamayan {unreadable_manifests} manifest",
  "{first_timestamp} to {last_timestamp}":
    "{first_timestamp} – {last_timestamp}",
  Checking: "Kontrol ediliyor",
  Working: "Çalışıyor",
  "Not working": "Çalışmıyor",
  "No size estimate yet": "Henüz boyut tahmini yok",
  "About {records} records and {size} in the database.":
    "Yaklaşık {records} kayıt, veritabanında {size}.",
  "The limit is {limit}. Use fewer days, workloads or a coarser resolution.":
    "Sınır {limit}. Daha az gün, daha az iş yükü veya daha seyrek çözünürlük kullanın.",
  "After {days} days, growth alone leads to {cpu} of CPU, {memory} of memory and {pods} of pod capacity.":
    "{days} gün sonunda yalnızca büyümeyle ulaşılan kapasite payı: CPU {cpu}, bellek {memory}, pod {pods}.",
  "Above 100%, part of the pods stays pending: add nodes or lower the growth.":
    "%100 üzerinde pod'ların bir kısmı beklemede kalır: node ekleyin veya büyümeyi azaltın.",
  "New dataset": "Yeni veri seti",
  Scenario: "Senaryo",
  "Dataset name": "Veri seti adı",
  "Days of history": "Geçmiş gün sayısı",
  "14 to 365.": "14 ile 365 arası.",
  "End of history (UTC)": "Geçmişin sonu (UTC)",
  "Empty: the last full hour.": "Boş: son tam saat.",
  "The same seed, settings and end give the same data.":
    "Aynı seed, ayarlar ve bitiş aynı veriyi üretir.",
  "Time zone": "Saat dilimi",
  "Decides when days start and end.":
    "Günlerin ne zaman başlayıp bittiğini belirler.",
  "Cluster and node interval": "Cluster ve node ölçüm aralığı",
  "Workload interval": "İş yükü ölçüm aralığı",
  "Cluster {index}": "Cluster {index}",
  Identifier: "Tanımlayıcı",
  "Created when it does not exist.": "Yoksa oluşturulur.",
  "Remove cluster {index}": "Cluster {index} kaldır",
  Remove: "Kaldır",
  "Add another cluster": "Başka cluster ekle",
  "Demand, workloads and defects": "Talep, iş yükleri ve kusurlar",
  "Generate dataset": "Veri seti üret",
  "System status": "Sistem durumu",
  "Version {version}": "Sürüm {version}",
  "No response": "Yanıt yok",
  "PostgreSQL {server_version}, {latency_ms} ms":
    "PostgreSQL {server_version}, {latency_ms} ms",
  "The backend cannot connect to PostgreSQL":
    "Backend PostgreSQL'e bağlanamıyor",
  "No information": "Bilgi yok",
  "Revision {current}, expected {expected}":
    "Revizyon {current}, beklenen {expected}",
  none: "yok",
  "Revision {current_revision}": "Revizyon {current_revision}",
  "Last checked at {time}": "Son kontrol {time}",
  "First check in progress": "İlk kontrol yapılıyor",
  SYNTHETIC: "SENTETİK",
  "Collected files": "Toplanan dosyalar",
  Keep: "Vazgeç",
  "Loading clusters": "Cluster'lar yükleniyor",
  "No cluster has data yet": "Henüz hiçbir cluster'da veri yok",
  "{purpose} Generate synthetic data or import collected files first.":
    "{purpose} Önce sentetik veri üretin veya toplanan dosyaları içe aktarın.",
  "Generate synthetic data": "Sentetik veri üret",
  "Checking system": "Sistem kontrol ediliyor",
  "System ready": "Sistem hazır",
  "System problem": "Sistem sorunu",
  "Use light theme": "Açık temayı kullan",
  "Use dark theme": "Koyu temayı kullan",
  Menu: "Menü",
  "Close menu": "Menüyü kapat",
  "Skip to content": "İçeriğe geç",
  "Open menu": "Menüyü aç",
  "Expand sidebar": "Kenar çubuğunu genişlet",
  "Collapse sidebar": "Kenar çubuğunu daralt",
  Language: "Dil",
  Analysis: "Analiz",
  Overview: "Genel bakış",
  Clusters: "Cluster'lar",
  "Capacity forecast": "Kapasite tahmini",
  "Resource optimization": "Kaynak optimizasyonu",
  "Model performance": "Model performansı",
  Data: "Veri",
  "Synthetic data": "Sentetik veri",
  "Import data": "Veri içe aktar",
  "Import history": "İçe aktarma geçmişi",
  "Data quality": "Veri kalitesi",
  Administration: "Yönetim",
  "Cluster management": "Cluster yönetimi",
  Reports: "Raporlar",
  "Share capacity findings with people who do not use OPIP.":
    "Kapasite bulgularını OPIP kullanmayan kişilerle paylaşın.",
  "Automated management reports": "Otomatik yönetim raporları",
  Settings: "Ayarlar",
  Main: "Ana menü",
  "Phase {phase}": "Faz {phase}",
  "Planned for {phase}": "{phase} için planlandı",
  "CPU limit": "CPU limit",
  "Memory working set": "Bellek working set",
  "Memory limit": "Bellek limit",
  "Workers ready": "Hazır worker",
  "Workers in total": "Toplam worker",
  "All nodes ready": "Hazır node (tümü)",
  "All nodes in total": "Toplam node (tümü)",
  "All nodes": "Tüm node'lar",
  "Control plane": "Control plane",
  Infra: "Infra",
  Worker: "Worker",
  "Capacity and forecasts count worker nodes only. Control-plane, infra and other nodes are shown for the health of the cluster.":
    "Kapasite ve tahminler yalnızca worker node'ları sayar. Control plane, infra ve diğer node'lar cluster'ın sağlığı için gösterilir.",
  "Pending pods": "Bekleyen pod'lar",
  Namespaces: "Namespace'ler",
  Environment: "Ortam",
  "Network zone": "Ağ bölgesi",
  "Not set": "Girilmedi",
  Group: "Grup",
  Enabled: "Etkin",
  Disabled: "Devre dışı",
  "Loading latest values": "Son değerler yükleniyor",
  "Latest values": "Son değerler",
  "No data yet": "Henüz veri yok",
  "Values appear here after the first import.":
    "Değerler ilk içe aktarmadan sonra burada görünür.",
  "Latest values, {timestamp}": "Son değerler, {timestamp}",
  "Loading data quality": "Veri kalitesi yükleniyor",
  "Switch cluster": "Cluster değiştir",
  "Cluster {id}": "Cluster {id}",
  "Edit cluster": "Cluster'ı düzenle",
  "Loading cluster": "Cluster yükleniyor",
  "Synthetic data generator": "Sentetik veri üreticisi",
  "Folder on this computer": "Bu bilgisayardaki klasör",
  "Shared folder, mounted on this computer":
    "Bu bilgisayara bağlanmış paylaşılan klasör",
  "Test data source": "Veri kaynağını test et",
  "Save your changes first.": "Önce değişiklikleri kaydedin.",
  "Cannot be changed.": "Değiştirilemez.",
  "Must match cluster_id in the metric files.":
    "Metrik dosyalarındaki cluster_id ile aynı olmalı.",
  "Optional, such as DMZ.": "İsteğe bağlı, örneğin DMZ.",
  "OpenShift version": "OpenShift sürümü",
  "Optional, such as 4.20.": "İsteğe bağlı, örneğin 4.20.",
  "Active-active group": "Active-active grubu",
  "Clusters with the same name are a group.":
    "Aynı adı taşıyan cluster'lar bir gruptur.",
  Description: "Açıklama",
  Folder: "Klasör",
  "A path below the import root, as the OPIP containers see it.":
    "OPIP container'larının gördüğü haliyle, içe aktarma kökü altında bir yol.",
  Browse: "Göz at",
  "Import new files automatically": "Yeni dosyaları otomatik içe aktar",
  "Check every (minutes)": "Kontrol aralığı (dakika)",
  "CPU warning (%)": "CPU uyarısı (%)",
  "Request compared with allocatable.":
    "Request değerinin ayrılabilir kapasiteye oranı.",
  "Memory warning (%)": "Bellek uyarısı (%)",
  "Pod warning (%)": "Pod uyarısı (%)",
  "Running pods compared with the limit.": "Çalışan pod'ların sınıra oranı.",
  "Minimum coverage (%)": "En düşük kapsam (%)",
  "Lower data coverage is flagged.": "Daha düşük veri kapsamı işaretlenir.",
  "Capacity headroom (%)": "Kapasite boş payı (%)",
  "Kept free on every node when forecasts count worker nodes.":
    "Tahminler worker node sayısını hesaplarken her node'da boş bırakılır.",
  Hardware: "Donanım",
  "Worker model": "Worker modeli",
  "For your information. Capacity comes from metrics.":
    "Bilgi amaçlıdır. Kapasite metriklerden alınır.",
  "CPU cores per node": "Node başına CPU çekirdeği",
  "Memory per node (GiB)": "Node başına bellek (GiB)",
  "Save changes": "Değişiklikleri kaydet",
  "Add cluster": "Cluster ekle",
  "Add a cluster": "Cluster ekle",
  "Describe the cluster and where its data comes from.":
    "Cluster'ı ve verisinin nereden geldiğini tanımlayın.",
  "Edit {display_name}": "Düzenle: {display_name}",
  "Configured clusters": "Tanımlı cluster'lar",
  Edit: "Düzenle",
  Disable: "Devre dışı bırak",
  Enable: "Etkinleştir",
  "The clusters OPIP analyzes and where their data comes from. Disabled clusters keep their data but are not imported or counted. Only a cluster without data can be deleted.":
    "OPIP'in analiz ettiği cluster'lar ve veri kaynakları. Devre dışı cluster'ların verisi korunur ama içe aktarılmaz ve sayılmaz. Yalnızca verisi olmayan bir cluster silinebilir.",
  "No clusters yet": "Henüz cluster yok",
  "Add a cluster that reads collected files. Generating synthetic data adds its own clusters.":
    "Toplanan dosyaları okuyan bir cluster ekleyin. Sentetik veri üretimi kendi cluster'larını ekler.",
  "Latest state of every cluster, arranged by active-active group. Groups are set in cluster management.":
    "Active-active grubuna göre her cluster'ın son durumu. Gruplar cluster yönetiminde belirlenir.",
  "Compare clusters": "Cluster'ları karşılaştır",
  "Add one in cluster management, or generate synthetic data.":
    "Cluster yönetiminden ekleyin veya sentetik veri üretin.",
  "Without a group": "Grupsuz",
  "All clusters": "Tüm cluster'lar",
  "Group {name}": "Grup {name}",
  "Show how {name} shares its load": "{name} yük dağılımını göster",
  "CPU request, % of allocatable": "CPU request, ayrılabilir kapasitenin %'si",
  "CPU usage, % of allocatable": "CPU kullanımı, ayrılabilir kapasitenin %'si",
  "Memory request, % of allocatable":
    "Bellek request, ayrılabilir kapasitenin %'si",
  "Memory working set, % of allocatable":
    "Bellek working set, ayrılabilir kapasitenin %'si",
  "Running pods, % of limit": "Çalışan pod'lar, sınırın %'si",
  "Clusters, at most {max}": "Cluster'lar, en fazla {max}",
  "Real and synthetic clusters cannot be combined":
    "Gerçek ve sentetik cluster'lar birleştirilemez",
  "No cluster chosen": "Cluster seçilmedi",
  "Choose at least one cluster above.": "Yukarıdan en az bir cluster seçin.",
  "{label}, distribution between the clusters":
    "{label}, cluster'lar arasındaki dağılım",
  "One metric of several clusters over time, for example both halves of an active-active group.":
    "Birden çok cluster'ın tek bir metriği zaman içinde; örneğin bir active-active grubun iki yarısı.",
  "Generate synthetic data or import collected files first.":
    "Önce sentetik veri üretin veya toplanan dosyaları içe aktarın.",
  "How complete the stored data is. Missing measurements are never counted as zero.":
    "Kayıtlı verinin ne kadar eksiksiz olduğu. Eksik ölçümler asla sıfır sayılmaz.",
  "Add a cluster or generate synthetic data first.":
    "Önce bir cluster ekleyin veya sentetik veri üretin.",
  Events: "Olaylar",
  "What-if only": "Yalnızca varsayım",
  "Not stated": "Belirtilmedi",
  "Edit {name}": "Düzenle: {name}",
  "Delete event": "Olayı sil",
  "Measurements and stored forecasts stay. New forecasts no longer know about it.":
    "Ölçümler ve kayıtlı tahminler kalır. Yeni tahminler bu olayı artık bilmez.",
  "Unusual days without an event": "Olayı olmayan sıra dışı günler",
  "Searching for unusual days": "Sıra dışı günler aranıyor",
  "Nothing stands out": "Göze çarpan bir şey yok",
  "Every larger change of level and every peak belongs to a registered event, or there is less than two weeks of history.":
    "Her büyük düzey değişimi ve her tepe kayıtlı bir olaya ait ya da iki haftadan az geçmiş var.",
  "Found by comparing days with the weeks around them. Register the ones you can explain. Nothing is corrected by itself, and ordinary changes can appear here too.":
    "Günler, çevresindeki haftalarla karşılaştırılarak bulundu. Açıklayabildiklerinizi kaydedin. Hiçbir şey kendiliğinden düzeltilmez; sıradan değişimler de burada görünebilir.",
  "Unusual days": "Sıra dışı günler",
  "Looks like": "Benzediği tür",
  Change: "Değişim",
  "Register the change {item}": "Değişimi kaydet: {item}",
  Register: "Kaydet",
  "New event": "Yeni olay",
  "Edit event": "Olayı düzenle",
  "Registered events": "Kayıtlı olaylar",
  "Loading events": "Olaylar yükleniyor",
  "No events yet": "Henüz olay yok",
  "Register decisions that changed demand, or will change it. Forecasts then separate them from growth.":
    "Talebi değiştirmiş veya değiştirecek kararları kaydedin. Tahminler bunları büyümeden ayırır.",
  "Decisions that change demand or capacity, so that forecasts do not mistake them for growth. Events belong to the data that a cluster shows.":
    "Talebi veya kapasiteyi değiştiren kararlar; böylece tahminler bunları büyüme sanmaz. Olaylar, cluster'ın gösterdiği veriye aittir.",
  "An event explains stored measurements.":
    "Bir olay, kayıtlı ölçümleri açıklar.",
  "Stored forecasts": "Kayıtlı tahminler",
  Starts: "Başlangıç",
  "Show {name}": "Göster: {name}",
  Shown: "Gösteriliyor",
  "New forecast": "Yeni tahmin",
  "Loading forecasts": "Tahminler yükleniyor",
  "No forecast yet": "Henüz tahmin yok",
  "Calculate one above. It covers CPU, memory and pods together and takes a few seconds.":
    "Yukarıdan bir tahmin hesaplayın. CPU, bellek ve pod'ları birlikte kapsar ve birkaç saniye sürer.",
  "When demand reaches the capacity of a cluster, how certain that is, and how many worker nodes it takes.":
    "Talebin cluster kapasitesine ne zaman ulaşacağı, bunun ne kadar kesin olduğu ve kaç worker node gerektiği.",
  "A forecast learns from stored history. Generate synthetic data or import collected files first.":
    "Tahmin, kayıtlı geçmişten öğrenir. Önce sentetik veri üretin veya toplanan dosyaları içe aktarın.",
  "The cluster is disabled, so nothing is imported.":
    "Cluster devre dışı, bu yüzden hiçbir şey içe aktarılmaz.",
  "Imported on request.": "İstendiğinde içe aktarılır.",
  "Imported automatically every {minutes} minutes.":
    "Her {minutes} dakikada bir otomatik içe aktarılır.",
  "Last success {last_import_success_at}.":
    "Son başarı {last_import_success_at}.",
  "No successful import yet.": "Henüz başarılı içe aktarma yok.",
  "Check folder": "Klasörü kontrol et",
  Importing: "İçe aktarılıyor",
  "Import now": "Şimdi içe aktar",
  "No cluster reads from a folder": "Klasörden okuyan cluster yok",
  "Add a cluster with a local or shared folder as its data source. Synthetic datasets are imported as part of their generation.":
    "Veri kaynağı yerel veya paylaşılan klasör olan bir cluster ekleyin. Sentetik veri setleri üretilirken içe aktarılır.",
  "Load collected metric files from a cluster's folder into the database.":
    "Bir cluster'ın klasöründeki metrik dosyalarını veritabanına yükleyin.",
  "Cluster folders": "Cluster klasörleri",
  "Imports appear here while they run.":
    "İçe aktarmalar çalışırken burada görünür.",
  Batch: "Batch",
  Source: "Kaynak",
  Imported: "İçe aktarıldı",
  Duplicate: "Yinelenen",
  Invalid: "Geçersiz",
  Finished: "Bitti",
  "{size_bytes}, every {interval_seconds}, {period_start} to {period_end}":
    "{size_bytes}, aralık {interval_seconds}, {period_start} – {period_end}",
  "Invalid records, first {shown} of {total}":
    "Geçersiz kayıtlar, {total} kaydın ilk {shown} tanesi",
  "{file}, line {line}: {problem}": "{file}, satır {line}: {problem}",
  "Loading batch": "Batch yükleniyor",
  Rejected: "Reddedildi",
  "Every batch that was imported or rejected, and why. Select a batch for details.":
    "İçe aktarılan veya reddedilen her batch ve nedeni. Ayrıntı için bir batch seçin.",
  All: "Tümü",
  "Loading import history": "İçe aktarma geçmişi yükleniyor",
  "No batch matches": "Eşleşen batch yok",
  "Nothing imported yet": "Henüz içe aktarma yok",
  "Choose other filters to see more batches.":
    "Daha fazla batch görmek için başka filtreler seçin.",
  "Batches appear here after the first import.":
    "Batch'ler ilk içe aktarmadan sonra burada görünür.",
  "{first} to {last} of {total} batches":
    "{total} batch içinden {first} – {last}",
  "{total} batches": "{total} batch",
  Newer: "Daha yeni",
  Older: "Daha eski",
  "Test the models": "Modelleri test et",
  "Start test": "Testi başlat",
  "Tell the models about registered events that had started before each test":
    "Her testten önce başlamış kayıtlı olayları modellere bildir",
  "Every model forecasts from up to 24 days in the past, sees only what was measured before that day, and is compared with what followed. It takes from under a minute to several minutes, depending on the length of the history.":
    "Her model geçmişteki en fazla 24 farklı günden tahmin yapar, yalnızca o günden önce ölçüleni görür ve sonrasıyla karşılaştırılır. Geçmişin uzunluğuna göre bir dakikadan kısa veya birkaç dakika sürer.",
  "The test failed.": "Test başarısız oldu.",
  Bias: "Sapma",
  "In 80%": "%80 içinde",
  "In 95%": "%95 içinde",
  "Comparison of the models": "Modellerin karşılaştırması",
  "Errors by model": "Modele göre hatalar",
  "(chosen)": "(seçilen)",
  "WAPE is the sum of all errors as a share of the sum of all measurements; it says nothing about how certain a forecast is. MASE below 1 is better than repeating the last week was in the past. A positive bias means the forecasts were too high. The intervals should contain about 80% and 95% of the measurements; a forecast widens those that contained less. “None” means that a test had too little history for an interval, or that an error cannot be divided by a measurement of zero.":
    "WAPE, tüm hataların toplamının tüm ölçümlerin toplamına oranıdır; tahminin ne kadar kesin olduğunu söylemez. MASE'nin 1'in altında olması, geçmişte son haftayı tekrarlamaktan daha iyi demektir. Pozitif sapma, tahminlerin fazla yüksek olduğunu gösterir. Aralıklar ölçümlerin yaklaşık %80 ve %95 kadarını içermelidir; daha azını içeren aralığı tahmin sayfası genişletir. “Yok”, testte aralık için geçmişin yetmediğini veya hatanın sıfır olan bir ölçüme bölünemediğini belirtir.",
  "Distribution of hourly errors": "Saatlik hataların dağılımı",
  Median: "Medyan",
  "Day to day correlation": "Günden güne korelasyon",
  "Forecast minus measurement: 5% of the hours had a lower error than the first column. A correlation near 1 means that a forecast that is wrong stays wrong in the same direction.":
    "Tahmin eksi ölçüm: saatlerin %5'inde hata ilk sütundan daha düşüktü. 1'e yakın korelasyon, yanılan bir tahminin aynı yönde yanılmayı sürdürdüğünü gösterir.",
  "How much history helps": "Ne kadar geçmiş işe yarıyor",
  "Errors by training window": "Öğrenme süresine göre hatalar",
  "All on the same {first} with {observations} hourly measurements, so these errors differ from the table above. More history is not always better: older data can come from another way of working.":
    "Hepsi aynı veriyle ölçüldü ({first}, {observations} saatlik ölçüm); bu yüzden hatalar yukarıdaki tablodan farklıdır. Daha fazla geçmiş her zaman daha iyi değildir: eski veri farklı bir çalışma düzeninden gelebilir.",
  "Not enough history to compare": "Karşılaştırmak için yeterli geçmiş yok",
  "At least two weeks to learn from, plus three tests of this length, are needed.":
    "Öğrenmek için en az iki hafta ve bu uzunlukta üç test gerekir.",
  "Model in the chart": "Grafikteki model",
  "Predicted and measured": "Tahmin edilen ve ölçülen",
  "Each point is the average of one day. The forecast was made {horizon} before the end of that day.":
    "Her nokta bir günün ortalamasıdır. Tahmin, o günün bitiminden {horizon} önce yapıldı.",
  "Error of each test": "Her testin hatası",
  "Average error over {horizon}, by the day on which the forecast was made.":
    "Tahminin yapıldığı güne göre {horizon} boyunca ortalama hata.",
  "Forecasts {horizon} ahead cannot be tested yet":
    "{horizon} ilerisi için tahminler henüz test edilemiyor",
  "{label} for {horizon} ahead": "{horizon} ilerisi için {label}",
  "Testing needs three weeks to learn from and {horizon} to compare with. Until then such a forecast is unproven.":
    "Test, öğrenmek için üç hafta ve karşılaştırmak için {horizon} ister. O zamana kadar böyle bir tahmin kanıtlanmamıştır.",
  "These are few tests, or tests that mostly cover the same days, so the choice may change with more history.":
    "Test sayısı az ya da testler çoğunlukla aynı günleri kapsıyor; daha fazla geçmişle seçim değişebilir.",
  "Loading errors": "Hatalar yükleniyor",
  "How it was tested": "Nasıl test edildi",
  Tested: "Test edildi",
  "History from": "Geçmiş başlangıcı",
  "History to": "Geçmiş sonu",
  Tests: "Testler",
  "Hourly comparisons": "Saatlik karşılaştırma",
  "These are errors of the past. A forecast can be worse when something happens that the history does not contain. The chosen model was picked on the same tests, so its error is slightly optimistic.":
    "Bunlar geçmişteki hatalardır. Geçmişte olmayan bir şey yaşanırsa tahmin daha kötü olabilir. Seçilen model aynı testlerle belirlendi, bu yüzden hatası biraz iyimserdir.",
  "Good results on synthetic data do not show how well the models work on a real cluster.":
    "Sentetik verideki iyi sonuçlar, modellerin gerçek bir cluster'da ne kadar iyi çalıştığını göstermez.",
  "Stored tests": "Kayıtlı testler",
  "Show test of {time}": "Testi göster: {time}",
  "Delete test of {time}": "Testi sil: {time}",
  "Loading test": "Test yükleniyor",
  "Loading tests": "Testler yükleniyor",
  "No test yet": "Henüz test yok",
  "Start one above to see how far the forecasts of this cluster can be trusted. It needs at least 22 days of history.":
    "Bu cluster'ın tahminlerine ne kadar güvenilebileceğini görmek için yukarıdan bir test başlatın. En az 22 günlük geçmiş gerekir.",
  "How well each forecasting model predicted measurements it had not seen.":
    "Her tahmin modelinin görmediği ölçümleri ne kadar iyi tahmin ettiği.",
  "Models are tested on stored history.":
    "Modeller kayıtlı geçmiş üzerinde test edilir.",
  "Page not found": "Sayfa bulunamadı",
  "Nothing exists at this address.": "Bu adreste bir şey yok.",
  "Go to the overview": "Genel bakışa git",
  "CPU allocatable": "Ayrılabilir CPU",
  "Memory allocatable": "Ayrılabilir bellek",
  "From {length} of {length2} clusters":
    "{length2} cluster'dan {length} tanesi",
  "Synthetic clusters": "Sentetik cluster'lar",
  "Real clusters": "Gerçek cluster'lar",
  "Clusters with data": "Verisi olan cluster'lar",
  "Above a warning threshold": "Uyarı eşiğinin üzerinde",
  "CPU, memory or pods": "CPU, bellek veya pod",
  "Warning at {threshold}%": "Uyarı eşiği %{threshold}",
  "{name}, % of capacity": "{name}, kapasitenin %'si",
  "Showing the first {shown} of {total} clusters. Choose others under <a>compare clusters</a>.":
    "{total} cluster'dan ilk {shown} tanesi gösteriliyor. Diğerleri için: <a>cluster'ları karşılaştır</a>.",
  "Generate synthetic history to try OPIP, or add a cluster that reads collected files.":
    "OPIP'i denemek için sentetik geçmiş üretin veya toplanan dosyaları okuyan bir cluster ekleyin.",
  "The latest measured capacity and demand of your OpenShift clusters.":
    "OpenShift cluster'larınızın son ölçülen kapasitesi ve talebi.",
  "This page is not built yet.": "Bu sayfa henüz yapılmadı.",
  "What it will include": "Neler içerecek",
  Light: "Açık",
  Dark: "Koyu",
  "Match system": "Sistemle aynı",
  Version: "Sürüm",
  "Schema revision": "Şema revizyonu",
  "Preferences for this browser and details of this installation.":
    "Bu tarayıcının tercihleri ve bu kurulumun bilgileri.",
  Appearance: "Görünüm",
  Theme: "Tema",
  "This installation": "Bu kurulum",
  Unavailable: "Alınamadı",
  "Data sources and thresholds": "Veri kaynakları ve eşikler",
  "Every cluster has its own data folder, import schedule and warning thresholds. Change them in <a>cluster management</a>.":
    "Her cluster'ın kendi veri klasörü, içe aktarma zamanlaması ve uyarı eşikleri vardır. Değiştirmek için: <a>cluster yönetimi</a>.",
  "Generate realistic metric history to test OPIP against a known answer. Synthetic data is always labeled and never mixed with real data.":
    "OPIP'i bilinen bir yanıta karşı sınamak için gerçekçi metrik geçmişi üretin. Sentetik veri her zaman etiketlenir ve gerçek veriyle asla karışmaz.",
  "Loading scenarios": "Senaryolar yükleniyor",
  "Generator runs appear here with their progress.":
    "Üretim işleri ilerlemeleriyle burada görünür.",
  "{value} GiB": "{value} GiB",
  "{name}: {low} to {high}": "{name}: {low} – {high}",
  "Event: {name}": "Olay: {name}",
  "Use 1 to 63 lowercase letters, digits and hyphens, starting and ending with a letter or digit":
    "1-63 küçük harf, rakam ve tire kullanın; harf veya rakamla başlayıp bitmeli",
  "Enter a number": "Bir sayı girin",
  "Enter a whole number": "Bir tam sayı girin",
  "Enter a name": "Bir ad girin",
  "Use a version such as 4.20": "4.20 gibi bir sürüm girin",
  "Enter a time zone": "Bir saat dilimi girin",
  "Choose the folder that holds this cluster's files":
    "Bu cluster'ın dosyalarının bulunduğu klasörü seçin",
  "Permanent change": "Kalıcı değişim",
  "Demand moves to another level and stays there, such as a migration.":
    "Talep başka bir düzeye geçer ve orada kalır; örneğin bir taşıma.",
  "Temporary change": "Geçici değişim",
  "Demand changes and returns, such as a load test.":
    "Talep değişir ve geri döner; örneğin bir yük testi.",
  "Change of growth": "Büyüme değişimi",
  "From the start on, demand grows faster or slower every day.":
    "Başlangıçtan itibaren talep her gün daha hızlı veya daha yavaş büyür.",
  "Recurring change": "Yinelenen değişim",
  "A temporary change that comes back after a fixed number of days.":
    "Sabit bir gün sayısıyla geri gelen geçici değişim.",
  "Change of capacity": "Kapasite değişimi",
  "Worker nodes are added or removed. Demand stays the same.":
    "Worker node eklenir veya çıkarılır. Talep aynı kalır.",
  "CPU request (cores)": "CPU request (çekirdek)",
  "Memory request (GiB)": "Bellek request (GiB)",
  "CPU usage (cores)": "CPU kullanımı (çekirdek)",
  "Memory working set (GiB)": "Bellek working set (GiB)",
  "Enter when it starts": "Başlangıç zamanını girin",
  "Enter when it ends": "Bitiş zamanını girin",
  "The end must be after the start": "Bitiş, başlangıçtan sonra olmalı",
  "Enter whole days from 1 to 366": "1 ile 366 arasında tam gün girin",
  "Enter a whole number, negative for removed nodes":
    "Tam sayı girin; çıkarılan node'lar için negatif",
  "From {start}": "Başlangıç {start}",
  "{count} worker node": "{count} worker node",
  "{count} worker nodes": "{count} worker node",
  "again every day": "her gün yinelenir",
  "again every {count} days": "{count} günde bir yinelenir",
  "Huber regression": "Huber regresyonu",
  "Constant growth. Short peaks have little influence. A good first choice.":
    "Sabit büyüme. Kısa tepelerin etkisi azdır. İyi bir ilk seçim.",
  "Theil-Sen regression": "Theil-Sen regresyonu",
  "Constant growth, as the median of many slopes. Peaks have little influence.":
    "Birçok eğimin medyanı olarak sabit büyüme. Tepelerin etkisi azdır.",
  "Linear regression": "Doğrusal regresyon",
  "Constant growth. Every day counts equally, so peaks can distort it.":
    "Sabit büyüme. Her gün eşit sayılır, bu yüzden tepeler sonucu bozabilir.",
  "Exponential smoothing": "Üstel düzleştirme",
  "Continues the recent level with the weekly pattern. No growth.":
    "Son düzeyi haftalık düzenle sürdürür. Büyüme yok.",
  "Seasonal naive": "Mevsimsel naif",
  "Repeats the last week. No growth; a baseline for the other models.":
    "Son haftayı tekrarlar. Büyüme yok; diğer modeller için temel karşılaştırma.",
  Naive: "Naif",
  "Repeats the last measured hour. No growth; the simplest baseline.":
    "Son ölçülen saati tekrarlar. Büyüme yok; en basit temel karşılaştırma.",
  "Automatic choice": "Otomatik seçim",
  "Tests all models on past data and takes the best one for each metric.":
    "Tüm modelleri geçmiş veride test eder ve her metrik için en iyisini seçer.",
  "Few tests": "Az test",
  "Not tested": "Test edilmedi",
  "{name}: capacity was not measured, so there is no threshold.":
    "{name}: kapasite ölçülmediği için eşik yok.",
  "{threshold_pct}% of capacity": "%{threshold_pct} kapasite eşiği",
  "{name}: {share} is already reached at peak hours.":
    "{name}: {share} yoğun saatlerde zaten aşılıyor.",
  "{name}: {share} expected at peak hours on {peak}, and on average on {average}.":
    "{name}: {share} için beklenen tarih yoğun saatlerde {peak}, ortalamada {average}.",
  "{name}: {share} expected at peak hours on {peak}.":
    "{name}: {share} için yoğun saatlerde beklenen tarih {peak}.",
  "{name}: no growth, so no date is expected for {share}.":
    "{name}: büyüme yok, bu yüzden {share} için tarih beklenmiyor.",
  "{name}: this model assumes no growth, so it gives no date for {share}.":
    "{name}: bu model büyüme varsaymaz, bu yüzden {share} için tarih vermez.",
  "{name}: {share} is not expected within {horizon_days}.":
    "{name}: {share} {horizon_days} içinde beklenmiyor.",
  "The highest expected demand needs {nodes} nodes with {headroom}% headroom.":
    "Beklenen en yüksek talep, %{headroom} boş payla {nodes} node gerektirir.",
  "There are {current} today.": "Bugün {current} node var.",
  "Planned events add {count}.": "Planlı olaylar {count} node ekler.",
  "Planned events remove {count}.": "Planlı olaylar {count} node çıkarır.",
  "Nodes missing: {count}.": "Eksik node: {count}.",
  "Scarcest resource: {names}.": "En kıt kaynak: {names}.",
  "The upper bound of the 80% interval needs {nodes}.":
    "%80 aralığının üst sınırı {nodes} node gerektirir.",
  Measured: "Ölçülen",
  "Model over the past": "Modelin geçmişe uyumu",
  "Forecast without events": "Olaylar olmadan tahmin",
  Capacity: "Kapasite",
  "{level}% prediction interval": "%{level} tahmin aralığı",
  "{bytes} TiB": "{bytes} TiB",
  "{bytes} GiB": "{bytes} GiB",
  "{bytes} MiB": "{bytes} MiB",
  "{bytes} KiB": "{bytes} KiB",
  "{seconds} h": "{seconds} sa",
  "{seconds} min": "{seconds} dk",
  "{seconds} s": "{seconds} sn",
  "24 hours": "24 saat",
  "Predicted {horizon_days} before": "{horizon_days} önce tahmin edilen",
  "{windows} tests": "{windows} test",
  "{windows} overlapping tests, worth about {count} separate one":
    "örtüşen {windows} test, yaklaşık {count} ayrı teste eşdeğer",
  "{windows} overlapping tests, worth about {count} separate ones":
    "örtüşen {windows} test, yaklaşık {count} ayrı teste eşdeğer",
  "At least {min}": "En az {min}",
  "At most {max}": "En fazla {max}",
  "Must be greater than 0": "0'dan büyük olmalı",
  "CPU per node (cores)": "Node başına CPU (çekirdek)",
  "Pod limit per node": "Node başına pod sınırı",
  "CPU request at start (cores)": "Başlangıç CPU request (çekirdek)",
  "Memory request at start (GiB)": "Başlangıç bellek request (GiB)",
  "Pods at start": "Başlangıç pod sayısı",
  "CPU growth per day (cores)": "Günlük CPU büyümesi (çekirdek)",
  "Memory growth per day (GiB)": "Günlük bellek büyümesi (GiB)",
  "Pod growth per day": "Günlük pod büyümesi",
  "Traffic weight": "Trafik ağırlığı",
  "Daily cycle (0 to 1)": "Günlük döngü (0-1)",
  "Difference between day and night.": "Gündüz ve gece farkı.",
  "Weekly cycle (0 to 1)": "Haftalık döngü (0-1)",
  "Difference between weekdays and weekends.": "Hafta içi ve hafta sonu farkı.",
  "Random variation (0 to 0.5)": "Rastgele değişim (0-0,5)",
  "Hour-to-hour fluctuation.": "Saatten saate dalgalanma.",
  "Short peaks per month": "Aylık kısa tepe sayısı",
  "Demand that goes away again.": "Sonradan ortadan kalkan talep.",
  "Business events per month": "Aylık iş olayı sayısı",
  "Campaigns, migrations and node changes.":
    "Kampanyalar, taşımalar ve node değişiklikleri.",
  "Over-allocation (%)": "Fazla ayırma (%)",
  "How far requests exceed usage.":
    "Request değerinin kullanımı ne kadar aştığı.",
  "Under-provisioned workloads (%)": "Yetersiz kaynaklı iş yükleri (%)",
  "Use more than they request.": "Request değerinden fazlasını kullanır.",
  "Detailed workloads per cluster": "Cluster başına ayrıntılı iş yükü",
  "Stored with container metrics.": "Container metrikleriyle saklanır.",
  "Containers per workload": "İş yükü başına container",
  "Missing records (%)": "Eksik kayıtlar (%)",
  "Left out, never written as zero.":
    "Hiç yazılmaz, asla sıfır olarak yazılmaz.",
  "Duplicate records (%)": "Yinelenen kayıtlar (%)",
  "Delivered twice.": "İki kez iletilir.",
  "Invalid records (%)": "Geçersiz kayıtlar (%)",
  "Must be refused by the import.": "İçe aktarma tarafından reddedilmelidir.",
  "5 minutes": "5 dakika",
  "15 minutes": "15 dakika",
  "1 hour": "1 saat",
  "1 to 3.": "1 ile 3 arası.",
  "{margin}%": "%{margin}",
  "Cluster to analyse": "Analiz edilecek cluster",
  "Measurements to use": "Kullanılacak ölçümler",
  "14 days or more are better.": "14 gün veya daha fazlası daha iyidir.",
  "CPU safety margin": "CPU güvenlik payı",
  "Added to the 95th percentile.": "95. yüzdelik değere eklenir.",
  "Memory safety margin": "Bellek güvenlik payı",
  "Added to the highest usage.": "En yüksek kullanıma eklenir.",
  "Critical namespaces": "Kritik namespace'ler",
  "Optional, such as payments-*, separated by commas. They get CPU for the 99th percentile.":
    "İsteğe bağlı, örneğin payments-*; virgülle ayırın. Bunlara 99. yüzdelik değere göre CPU verilir.",
  "{name} is not a namespace or a pattern with * and ?":
    "{name} bir namespace adı veya * ve ? içeren bir kalıp değil",
  "Analyse workloads": "İş yüklerini analiz et",
  "The analysis failed.": "Analiz başarısız oldu.",
  "Requested now": "Şu anki request",
  Recommended: "Önerilen",
  "Can be freed": "Boşa çıkarılabilir",
  "Needed in addition": "Ek gereken",
  Containers: "Container",
  "These containers hold {share} of everything requested in the cluster.":
    "Bu container'lar cluster'daki toplam request değerinin {share} kadarını tutuyor.",
  "{cluster}: {from} to {to}, margins CPU {cpu}% and memory {memory}%":
    "{cluster}: {from} – {to}, güvenlik payı CPU %{cpu}, bellek %{memory}",
  "critical: {names}": "kritik: {names}",
  "Calculated {time}.": "Hesaplandı: {time}.",
  Totals: "Toplamlar",
  "{containers} containers in {workloads} workloads":
    "{workloads} iş yükünde {containers} container",
  "Totals count all replicas. Freed requests give the scheduler room for other pods. They are neither unused physical CPU nor money saved.":
    "Toplamlar tüm replikaları sayar. Boşa çıkan request, scheduler'a başka pod'lar için yer açar. Bu, boşta duran fiziksel CPU veya parasal tasarruf anlamına gelmez.",
  "Namespaces with the most CPU to free":
    "En çok CPU boşa çıkarılabilecek namespace'ler",
  Namespace: "Namespace",
  "CPU gain": "CPU kazancı",
  "Memory gain": "Bellek kazancı",
  "A minus means that the namespace needs more than it requests.":
    "Eksi işareti, namespace'in request ettiğinden fazlasına ihtiyaç duyduğunu gösterir.",
  "Standard deviation": "Standart sapma",
  "Highest around a restart": "Yeniden başlatma çevresinde en yüksek",
  "To check, {resource}": "Kontrol edilecekler, {resource}",
  "Request now": "Şu anki request",
  "Recommended request": "Önerilen request",
  "Limit now": "Şu anki limit",
  "Suggested limit": "Önerilen limit",
  Unchanged: "Değişmez",
  "P95 as share of request": "P95'in request'e oranı",
  "Highest as share of request": "En yükseğin request'e oranı",
  "Gain, all replicas": "Kazanç, tüm replikalar",
  "The lower limit is a suggestion only and is left out of the YAML: a container above its memory limit is killed.":
    "Daha düşük limit yalnızca bir fikirdir ve YAML'a konmaz: bellek limitini aşan container sonlandırılır.",
  "Suggested patch": "Önerilen yama",
  "Not applied: OPIP cannot change a cluster. Review it, then put it into your own deployment process. Applying it restarts the pods.":
    "Uygulanmadı: OPIP bir cluster'ı değiştiremez. Gözden geçirip kendi dağıtım sürecinize ekleyin. Uygulanması pod'ları yeniden başlatır.",
  "Copy YAML": "YAML'ı kopyala",
  Copied: "Kopyalandı",
  "The browser refused. Select the text instead.":
    "Tarayıcı izin vermedi. Metni elle seçin.",
  "Loading usage": "Kullanım yükleniyor",
  "{resource} per replica over time": "{resource}: zaman içinde replika başına",
  "{resource} per replica over time. The table of usage has the figures.":
    "Zaman içinde replika başına {resource}. Değerler kullanım tablosunda.",
  "Each point covers {interval}: the highest value of the busiest replica, and the average of all replicas.":
    "Her nokta {interval} kapsar: en yoğun replikanın en yüksek değeri ve tüm replikaların ortalaması.",
  "Measured usage per replica": "Replika başına ölçülen kullanım",
  Statistic: "İstatistik",
  "Of the busiest replica at each moment, except the average, which is of all replicas.":
    "Her an için en yoğun replikanın değerleridir; ortalama ise tüm replikalarındır.",
  "What it is based on": "Dayandığı veri",
  "Observed from": "Gözlem başlangıcı",
  "Observed until": "Gözlem sonu",
  "Measured since first seen": "İlk görülmeden beri ölçülen",
  "Data coverage": "Veri kapsamı",
  "Replicas on average": "Ortalama replika",
  "{count}, changing often": "{count}, sık değişiyor",
  Restarts: "Yeniden başlatma",
  "Killed for lack of memory": "Bellek yetersizliğinden sonlandırılma",
  "Time slowed down by the CPU limit": "CPU limitinin yavaşlattığı süre",
  "Not measured.": "Ölçülmedi.",
  "{mean} on average, {high} at the 95th percentile":
    "ortalama {mean}, 95. yüzdelikte {high}",
  "Safety margins": "Güvenlik payları",
  "CPU {cpu}%, memory {memory}%": "CPU %{cpu}, bellek %{memory}",
  "Metrics do not show everything: a JVM heap size, a Horizontal Pod Autoscaler or a rare month-end load can call for other values. Ask the owner of the workload.":
    "Metrikler her şeyi göstermez: JVM heap boyutu, Horizontal Pod Autoscaler veya nadir bir ay sonu yükü başka değerler gerektirebilir. İş yükünün sahibine danışın.",
  "Back to the list": "Listeye dön",
  "Loading recommendation": "Öneri yükleniyor",
  "No request": "Request yok",
  "{from} to {to}": "{from} → {to}",
  "{gain} in total": "toplam {gain}",
  "Recommendations per container": "Container başına öneriler",
  "Loading recommendations": "Öneriler yükleniyor",
  "No container matches": "Eşleşen container yok",
  "Choose other filters to see more containers.":
    "Daha fazla container görmek için başka filtreler seçin.",
  "The analysis found no containers.": "Analiz hiç container bulamadı.",
  Container: "Container",
  "CPU per replica": "Replika başına CPU",
  "Memory per replica": "Replika başına bellek",
  Replicas: "Replika",
  "{coverage} of {days}": "{days}, kapsam {coverage}",
  "{first} to {last} of {total}": "{total} içinden {first} – {last}",
  Previous: "Önceki",
  Next: "Sonraki",
  "Export YAML": "YAML indir",
  "Both contain what the filters show; Excel opens the CSV. The YAML holds patches for one cluster and leaves out high risk. OPIP never applies them: use your own deployment process.":
    "İkisi de filtrelerin gösterdiğini içerir; CSV dosyası Excel'de açılır. YAML tek bir cluster için yamaları içerir ve yüksek risklileri dışarıda bırakır. OPIP bunları asla uygulamaz: kendi dağıtım sürecinizi kullanın.",
  "{count} thing to check": "kontrol edilecek {count} nokta",
  "{count} things to check": "kontrol edilecek {count} nokta",
  "Most CPU to free": "En çok CPU kazancı",
  "Most memory to free": "En çok bellek kazancı",
  "Most CPU missing": "En çok eksik CPU",
  "Most memory missing": "En çok eksik bellek",
  Filters: "Filtreler",
  Workload: "İş yükü",
  "Part of a workload, container or namespace name.":
    "İş yükü, container veya namespace adının bir parçası.",
  "The exact name.": "Tam adı.",
  "All containers": "Tüm container'lar",
  "Slowed down by a CPU limit": "CPU limitinin yavaşlattıkları",
  "At risk of being killed": "Sonlandırılma riski olanlar",
  "CPU or memory": "CPU veya bellek",
  Recommendation: "Öneri",
  Risk: "Risk",
  "Lowest gain": "En düşük kazanç",
  "In cores, for all replicas.": "Çekirdek olarak, tüm replikalar için.",
  "In GiB, for all replicas.": "GiB olarak, tüm replikalar için.",
  "Choose CPU or memory first.": "Önce CPU veya bellek seçin.",
  "Lowest data coverage (%)": "En düşük veri kapsamı (%)",
  Order: "Sıralama",
  "Clear filters": "Filtreleri temizle",
  "Request too little CPU": "CPU request değeri yetersiz",
  "Request too little memory": "Bellek request değeri yetersiz",
  "Without a recommendation": "Öneri verilemeyen",
  "Needs attention": "Dikkat gerektirenler",
  "No analysis yet": "Henüz analiz yok",
  "Start one above. It compares the requests of every container with what it used, and takes a few seconds to a minute.":
    "Yukarıdan bir analiz başlatın. Her container'ın request değerini gerçek kullanımıyla karşılaştırır; birkaç saniye ile bir dakika arasında sürer.",
  "All real clusters": "Tüm gerçek cluster'lar",
  "All synthetic clusters": "Tüm sentetik cluster'lar",
  "New analysis": "Yeni analiz",
  "Show recommendations of": "Önerileri gösterilecek cluster",
  "What containers request, compared with what they use, and what they should request instead. OPIP only recommends; it never changes a cluster.":
    "Container'ların request ettiği ile kullandığının karşılaştırması ve bunun yerine ne request etmeleri gerektiği. OPIP yalnızca önerir, bir cluster'ı asla değiştirmez.",
  "Recommendations come from stored history. Generate synthetic data or import collected files first.":
    "Öneriler kayıtlı geçmişten çıkar. Önce sentetik veri üretin veya toplanan dosyaları içe aktarın.",
  CPU: "CPU",
  "Request less": "Request azalt",
  "Request more": "Request artır",
  "Keep as it is": "Olduğu gibi bırak",
  "No recommendation": "Öneri yok",
  "Low risk": "Düşük risk",
  "Medium risk": "Orta risk",
  "High risk": "Yüksek risk",
  "Usage stays well below the request.":
    "Kullanım, request değerinin epey altında kalıyor.",
  "Usage is above the request.": "Kullanım, request değerinin üzerinde.",
  "The request fits the usage.": "Request, kullanıma uygun.",
  "The request covers the usage, with less than the chosen safety margin.":
    "Request kullanımı karşılıyor ama seçilen güvenlik payından azıyla.",
  "No request is set, so the scheduler does not reserve anything.":
    "Request tanımlı değil, bu yüzden scheduler hiçbir şey ayırmıyor.",
  "Less than 7 days of measurements: not every weekday was seen.":
    "7 günden az ölçüm var: haftanın her günü görülmedi.",
  "Too many measurements are missing for this cluster's minimum coverage.":
    "Cluster'ın en düşük kapsam ayarı için çok fazla ölçüm eksik.",
  "Nothing was measured on the last day; it probably no longer runs.":
    "Son gün hiç ölçüm yok; büyük olasılıkla artık çalışmıyor.",
  "The CPU limit slows it down, so its usage does not show how much it needs. Raise the limit first.":
    "CPU limiti onu yavaşlatıyor, bu yüzden kullanımı gerçek ihtiyacını göstermiyor. Önce limiti yükseltin.",
  "Usage differs too much from day to day for a single number.":
    "Kullanım günden güne tek bir sayı verilemeyecek kadar değişiyor.",
  "It was killed for lack of memory, so it must not get less.":
    "Bellek yetersizliğinden sonlandırıldı, bu yüzden daha az verilmemeli.",
  "Memory climbs until a restart, which looks like a leak. More memory only delays the next restart.":
    "Bellek, yeniden başlatmaya kadar tırmanıyor; bu bir sızıntıya benziyor. Daha fazla bellek yalnızca sonraki yeniden başlatmayı geciktirir.",
  "Memory use is growing steadily, so the request stays.":
    "Bellek kullanımı düzenli olarak artıyor, bu yüzden request değişmiyor.",
  "Slowed down by its CPU limit": "CPU limiti yavaşlatıyor",
  "The number of replicas changes often. An autoscaler that aims at a share of the CPU request starts more replicas when the request gets smaller.":
    "Replika sayısı sık değişiyor. CPU request oranını hedefleyen bir autoscaler, request küçülünce daha çok replika başlatır.",
  "In a critical namespace": "Kritik bir namespace'te",
  "Less than 14 days measured": "14 günden az ölçüldü",
  "Less than half of the present request: lower it in steps":
    "Şu anki request değerinin yarısından az: adım adım düşürün",
  "At least 1% of the measurements are above the recommended request":
    "Ölçümlerin en az %1'i önerilen request değerinin üzerinde",
  "Usage rose in the last week": "Kullanım son haftada yükseldi",
  "Looks like a memory leak": "Bellek sızıntısına benziyor",
  "Memory use is growing": "Bellek kullanımı artıyor",
  "Restarts often": "Sık yeniden başlıyor",
  "Only the average of the replicas was measured, not the busiest one":
    "Yalnızca replikaların ortalaması ölçülmüş, en yoğun replika ölçülmemiş",
  "Busiest replica": "En yoğun replika",
  "Average of the replicas": "Replikaların ortalaması",
  Limit: "Limit",
  "Backend API": "Backend API",
  Database: "Veritabanı",
  "Database schema": "Veritabanı şeması",
  // Login and access control
  "Sign in": "Giriş yap",
  "Sign in to OPIP": "OPIP'e giriş",
  "Use your company user name and password. What you can see depends on your groups.":
    "Şirket kullanıcı adınızı ve şifrenizi kullanın. Neleri görebileceğiniz gruplarınıza bağlıdır.",
  "User name": "Kullanıcı adı",
  Password: "Şifre",
  "Checking your session": "Oturumunuz kontrol ediliyor",
  "No access": "Erişim yok",
  "Your roles do not include this page. Ask an OPIP administrator to give one of your groups a role that does.":
    "Rolleriniz bu sayfayı kapsamıyor. Bir OPIP yöneticisinden gruplarınızdan birine bu sayfayı kapsayan bir rol vermesini isteyin.",
  "Sign out": "Çıkış yap",
  "Edit role {name}": "{name} rolünü düzenle",
  "New role": "Yeni rol",
  "The administrator role always has every permission on all data. Only the groups that receive it can change.":
    "Yönetici rolü her zaman tüm verilerde tüm izinlere sahiptir. Yalnızca bu rolü alan gruplar değiştirilebilir.",
  Permissions: "İzinler",
  "Data the role covers": "Rolün kapsadığı veriler",
  "All clusters, also those added later": "Tüm kümeler, sonradan eklenenler de",
  "Only these clusters": "Yalnızca bu kümeler",
  "Empty: all namespaces. Otherwise one per line; * stands for any text, e.g. shop-* for the namespaces of one application. Only with View recommendations alone.":
    "Boş: tüm namespace'ler. Aksi halde her satıra bir tane; * herhangi bir metin yerine geçer, örneğin bir uygulamanın namespace'leri için shop-*. Yalnızca tek izin Önerileri görüntüleme olduğunda kullanılabilir.",
  "Directory groups": "Dizin grupları",
  "One group per line, by its name (CN) or full DN, e.g. G_OPIP_Admins. Members get this role at their next sign-in.":
    "Her satıra bir grup, adıyla (CN) ya da tam DN ile, örneğin G_OPIP_Admins. Üyeler bu rolü bir sonraki girişlerinde alır.",
  "Save role": "Rolü kaydet",
  Role: "Rol",
  Roles: "Roller",
  "A role is a set of permissions on some data. Members of its directory groups receive it; someone in several groups gets all of their roles.":
    "Rol, belirli veriler üzerindeki izinlerin bir kümesidir. Dizin gruplarının üyeleri bu rolü alır; birden fazla grupta olan biri bu grupların tüm rollerini alır.",
  "Add a role": "Rol ekle",
  "Loading roles": "Roller yükleniyor",
  "No group yet": "Henüz grup yok",
  "Delete role {name}": "{name} rolünü sil",
  "Delete role {name}?": "{name} rolü silinsin mi?",
  "Delete role": "Rolü sil",
  "Its groups lose these permissions at their next request.":
    "Grupları bu izinleri bir sonraki isteklerinde kaybeder.",
  User: "Kullanıcı",
  "Last sign-in": "Son giriş",
  Users: "Kullanıcılar",
  "Everyone who signed in, with the groups the directory gave at their last sign-in. Group changes in the directory count from the next sign-in.":
    "Giriş yapmış herkes, dizinin son girişlerinde verdiği gruplarla birlikte. Dizindeki grup değişiklikleri bir sonraki girişten itibaren geçerli olur.",
  "Loading users": "Kullanıcılar yükleniyor",
  "Nobody signed in yet": "Henüz kimse giriş yapmadı",
  "Users appear here after their first sign-in.":
    "Kullanıcılar ilk girişlerinden sonra burada görünür.",
  "No role": "Rol yok",
  "Sign out {name} everywhere": "{name} kullanıcısının tüm oturumlarını kapat",
  "End {count} session": "{count} oturumu kapat",
  "End {count} sessions": "{count} oturumu kapat",
  Time: "Zaman",
  Details: "Ayrıntılar",
  "Audit log": "Denetim kaydı",
  "Loading the audit log": "Denetim kaydı yükleniyor",
  "{count} event": "{count} olay",
  "{count} events": "{count} olay",
  "Access control": "Erişim yönetimi",
  "Who may see and change what. Users sign in with the company directory; roles are given to directory groups.":
    "Kimin neyi görüp değiştirebileceği. Kullanıcılar şirket dizini ile giriş yapar; roller dizin gruplarına verilir.",
  "Data and clusters": "Veri ve kümeler",
  "View capacity": "Kapasiteyi görüntüleme",
  "Overview, clusters, nodes, comparison and history of cluster totals.":
    "Genel bakış, kümeler, node'lar, karşılaştırma ve küme toplamlarının geçmişi.",
  "View forecasts": "Tahminleri görüntüleme",
  "Stored forecasts and their charts.": "Kayıtlı tahminler ve grafikleri.",
  "Calculate forecasts": "Tahmin hesaplama",
  "Start and delete forecasts.": "Tahmin başlatma ve silme.",
  "View model tests": "Model testlerini görüntüleme",
  "How well each model predicted.": "Her modelin ne kadar iyi tahmin ettiği.",
  "Start and delete model tests.": "Model testlerini başlatma ve silme.",
  "View recommendations": "Önerileri görüntüleme",
  "Start and delete the analysis of a cluster.":
    "Bir kümenin analizini başlatma ve silme.",
  "View events": "Olayları görüntüleme",
  "Business events and unusual days.": "İş olayları ve olağan dışı günler.",
  "Edit events": "Olayları düzenleme",
  "Register, change and delete events.": "Olay kaydetme, değiştirme ve silme.",
  "View imports": "İçe aktarmaları görüntüleme",
  "Import history, jobs and data quality.":
    "İçe aktarma geçmişi, işler ve veri kalitesi.",
  "Import collected files.": "Toplanan dosyaları içe aktarma.",
  "Manage clusters": "Kümeleri yönetme",
  "Add, change and delete clusters and their data folders.":
    "Küme ve veri klasörü ekleme, değiştirme ve silme.",
  "Manage synthetic data": "Sentetik veriyi yönetme",
  "Generate and delete synthetic datasets.":
    "Sentetik veri setleri üretme ve silme.",
  "Manage access": "Erişimi yönetme",
  "Roles, groups, users and the audit log. Gives control over everything.":
    "Roller, gruplar, kullanıcılar ve denetim kaydı. Her şey üzerinde yetki verir.",
  "Signed in": "Giriş yaptı",
  "Wrong password": "Yanlış şifre",
  "Locked after failed attempts": "Başarısız denemeler nedeniyle kilitlendi",
  "Signed out": "Çıkış yaptı",
  "Role created": "Rol oluşturuldu",
  "Role changed": "Rol değiştirildi",
  "Role deleted": "Rol silindi",
  "Signed out by an administrator": "Bir yönetici tarafından çıkışı yapıldı",
  "Clusters: {list}": "Kümeler: {list}",
  "all namespaces": "tüm namespace'ler",
  "namespaces {list}": "namespace'ler: {list}",
  // Application growth and EgressIP pools (ADR 015)
  "Application growth": "Uygulama büyümesi",
  "EgressIP pools": "EgressIP havuzları",
  "Kind of forecast": "Tahmin türü",
  "Time series forecast": "Zaman serisi tahmini",
  "No application group found": "Uygulama grubu bulunamadı",
  "Namespaces whose names end in -dev, -test, -uat or -preprod become groups. Put others into groups by hand below.":
    "Adı -dev, -test, -uat veya -preprod ile biten namespace'ler gruplanır. Diğerlerini aşağıda elle bir gruba ekleyin.",
  "Application groups": "Uygulama grupları",
  Environments: "Ortamlar",
  "First seen": "İlk görülme",
  "CPU request, mean": "CPU request, ortalama",
  "CPU request, P95": "CPU request, P95",
  "CPU in use, mean": "Kullanılan CPU, ortalama",
  "Memory request, mean": "Bellek request, ortalama",
  "Memory working set, mean": "Bellek working set, ortalama",
  "Running pods, mean": "Çalışan pod'lar, ortalama",
  "by hand": "elle",
  "Put into the group": "Gruba ekle",
  "Namespaces put into groups by hand": "Elle gruba eklenen namespace'ler",
  "Changed by": "Değiştiren",
  "Return {name} to the suffix rule": "{name} için son ek kuralına dön",
  "Return to the rule": "Kurala dön",
  "Namespaces outside the groups": "Grup dışındaki namespace'ler",
  "System namespaces, left out": "Sistem namespace'leri, hesaba katılmaz",
  Conflicts: "Çakışmalar",
  "{group} {environment}: {namespaces}": "{group} {environment}: {namespaces}",
  "Order of rules: a mapping by hand, then the suffix rule. The collector of today only sends namespaces that follow the rule, so others appear once the namespace inventory exists (planned).":
    "Kural sırası: önce elle eşleştirme, sonra son ek kuralı. Bugünkü collector yalnızca kurala uyan namespace'leri gönderiyor; diğerleri namespace envanteri gelince görünecek (planlandı).",
  "First seen in the metrics": "Metriklerde ilk görülenler",
  "First running pod after {date}. These are observations, not creation or allocation dates: what existed when collection began is not counted as new, and closings are not known yet.":
    "{date} sonrasındaki ilk çalışan pod. Bunlar gözlemdir, oluşturulma veya tahsis tarihi değildir: toplama başladığında var olanlar yeni sayılmaz, kapanışlar henüz bilinmiyor.",
  "No measurement yet.": "Henüz ölçüm yok.",
  "Nothing new seen since collection began.":
    "Toplama başladığından beri yeni bir şey görülmedi.",
  Kind: "Tür",
  "New group": "Yeni grup",
  "New environment": "Yeni ortam",
  "Nothing to draw": "Çizilecek bir şey yok",
  "This resource has no measured capacity or no amount per group.":
    "Bu kaynağın ölçülmüş kapasitesi veya grup başına miktarı yok.",
  "{resource}: measured, stored forecast and scenario":
    "{resource}: ölçülen, kayıtlı tahmin ve senaryo",
  "Daily averages before the newest measurement, the scenario after it.":
    "En yeni ölçümden önce günlük ortalamalar, sonrasında senaryo.",
  "Day 0 is the newest measurement ({date}). The scenario band shows assumptions, not a prediction interval; the stored forecast is drawn as it was calculated and is not changed.":
    "0. gün en yeni ölçümdür ({date}). Senaryo bandı tahmin aralığı değil, varsayımları gösterir; kayıtlı tahmin hesaplandığı gibi çizilir ve değiştirilmez.",
  Decision: "Karar",
  "Calculated from": "Hesap başlangıcı",
  "Whole groups that still fit": "Hâlâ sığan tam grup sayısı",
  conditional: "koşullu",
  "Limited by": "Sınırlayan",
  "First bottleneck, {name}": "İlk darboğaz, {name}",
  "None within the horizon": "Ufuk içinde yok",
  "The newest measurement is old: dates count from it, not from today.":
    "En yeni ölçüm eski: tarihler bugünden değil, o ölçümden sayılır.",
  "Conditional: some resources are not known per group or not measured, and could be tighter.":
    "Koşullu: bazı kaynakların grup başına miktarı bilinmiyor veya ölçülmedi; bunlar daha dar olabilir.",
  "Planning limit: the earlier of {threshold}% and the reserve of {reserve}%, taken once. Latest request: the day the limit is reached minus {lead}. A month is {days} days.":
    "Planlama sınırı: %{threshold} ile %{reserve} güvenlik payından önce gelen, bir kez düşülür. Son talep tarihi: sınıra ulaşılan gün eksi {lead}. Bir ay {days} gündür.",
  "Measured now": "Şu an ölçülen",
  "Per group": "Grup başına",
  "Counts for": "Kullanım amacı",
  "Followed apart; not for planning": "Ayrı izlenir; planlamaya katılmaz",
  Planning: "Planlama",
  "Not calculated: the measurement, the capacity or the amount per group is missing.":
    "Hesaplanmadı: ölçüm, kapasite veya grup başına miktar eksik.",
  "Thresholds of {resource}": "{resource} eşikleri",
  "Change a day": "Günlük değişim",
  "Planning limit": "Planlama sınırı",
  "Latest request": "Son talep tarihi",
  "Horizons of {resource}": "{resource} ufukları",
  "Base scenario after": "Baz senaryo, şu süre sonra",
  Demand: "Talep",
  "Growth scenario": "Büyüme senaryosu",
  "A manual scenario next to the stored forecasts, never added to them. The amounts per group start from the measured groups, each weighing the same; change them freely. Usage is followed apart from the requests.":
    "Kayıtlı tahminlerin yanında duran, onlara hiç eklenmeyen elle girilmiş bir senaryo. Grup başına miktarlar, her grubun eşit ağırlıkla sayıldığı ölçülen gruplardan başlar; istediğiniz gibi değiştirin. Kullanım, request'lerden ayrı izlenir.",
  "One whole group, all environments": "Tüm ortamlarıyla bir tam grup",
  "CPU in use (cores)": "Kullanılan CPU (çekirdek)",
  "Per month": "Ayda",
  "Scenario cases": "Senaryolar",
  "New groups": "Yeni gruplar",
  "Closed groups": "Kapanan gruplar",
  "New environments of existing groups": "Mevcut gruplara eklenen ortamlar",
  "{field}, {name}": "{field}, {name}",
  "Environments per group": "Grup başına ortam",
  "Planning threshold (%)": "Planlama eşiği (%)",
  "Safety reserve (%)": "Güvenlik payı (%)",
  "Days to get capacity": "Kapasite tedarik süresi (gün)",
  "Horizon (days)": "Ufuk (gün)",
  "Calculate the scenario": "Senaryoyu hesapla",
  "Last {count} day": "Son {count} gün",
  "Last {count} days": "Son {count} gün",
  "All environments": "Tüm ortamlar",
  "Download CSV": "CSV indir",
  Groups: "Gruplar",
  "Applications in the active-active group": "Aktif-aktif gruptaki uygulamalar",
  "{count} in {clusters}": "{clusters} içinde {count}",
  "Not paired": "Eşleşmiş cluster yok",
  "Partial view: you see the namespaces of your role only, and the totals cover them only.":
    "Kısmi görünüm: yalnızca rolünüzün namespace'lerini görüyorsunuz; toplamlar da yalnızca onları kapsar.",
  "Source: stored workload metrics. At every measurement the environments of a group are added up (value per replica × running replicas), then averaged per hour; statistics come afterwards, so peaks at different hours are never added. Requests use the largest request of a container times its replicas: approximate when replicas differ. Missing measurements lower the coverage and are never zero.":
    "Kaynak: kayıtlı workload metrikleri. Her ölçümde grubun ortamları toplanır (replica başına değer × çalışan replica), sonra saatlik ortalama alınır; istatistikler bundan sonra hesaplanır, böylece farklı saatlerdeki tepeler hiç toplanmaz. Request'ler, container'ın en büyük request'i ile replica sayısının çarpımıdır: replica'lar farklıysa yaklaşıktır. Eksik ölçümler kapsamayı düşürür, hiçbir zaman sıfır sayılmaz.",
  "Application groups, what they use, and a manual growth scenario next to the time series forecast while history is short.":
    "Geçmiş kısayken, zaman serisi tahmininin yanında uygulama grupları, tüketimleri ve elle girilen bir büyüme senaryosu.",
  "Groups are found in stored workload metrics.":
    "Gruplar kayıtlı workload metriklerinden bulunur.",
  "One a line: a CIDR, a start-end range or one address.":
    "Satır başına bir tane: CIDR, başlangıç-bitiş aralığı veya tek adres.",
  "Change {name}": "{name} değiştir",
  "New pool": "Yeni havuz",
  "Clusters that draw from the pool": "Havuzu kullanan cluster'lar",
  "Several clusters share one pool: their addresses are counted once. Synthetic and real clusters never share one.":
    "Birden fazla cluster bir havuzu paylaşabilir: adresleri bir kez sayılır. Sentetik ve gerçek cluster'lar asla aynı havuzu paylaşmaz.",
  "Egress networks (CIDR)": "Egress ağları (CIDR)",
  "Included ranges must lie inside them.":
    "Dahil aralıklar bunların içinde olmalı.",
  "Included ranges": "Dahil aralıklar",
  "Excluded addresses": "Dışlanan adresler",
  "Gateway, VIPs, node addresses: only what is listed is taken off.":
    "Gateway, VIP'ler, node adresleri: yalnızca listelenenler düşülür.",
  Reserved: "Rezerve",
  "Given to other systems": "Diğer sistemlere ayrılan",
  "Valid from": "Geçerlilik başlangıcı",
  "Empty: now. A later time plans an extension; a change of addresses is a new version.":
    "Boş: şimdi. İleri bir tarih genişletme planlar; adres değişikliği yeni bir sürümdür.",
  "Days to get a new block": "Yeni blok tedarik süresi (gün)",
  "Alarm thresholds (%)": "Alarm eşikleri (%)",
  "Net addresses a day, by hand": "Günlük net adres, elle",
  "Used only while snapshots give no rate.":
    "Yalnızca snapshot'lar bir hız vermediği sürece kullanılır.",
  Save: "Kaydet",
  "Enter a snapshot": "Snapshot gir",
  "Taken at": "Alınma zamanı",
  "Empty: now.": "Boş: şimdi.",
  "Requested (spec.egressIPs)": "İstenen (spec.egressIPs)",
  "One address a line.": "Satır başına bir adres.",
  "Assigned (status.items)": "Atanmış (status.items)",
  "One a line: address, then node.":
    "Satır başına bir tane: önce adres, sonra node.",
  "The list is complete": "Liste tam",
  "An incomplete list is kept but never read as returned addresses. The same cluster and time again replaces the snapshot.":
    "Eksik liste saklanır ama hiçbir zaman iade edilmiş adres olarak okunmaz. Aynı cluster ve zaman tekrar girilirse snapshot'ın yerini alır.",
  "Save the snapshot": "Snapshot'ı kaydet",
  "Import a CSV prepared in-house": "Kurum içinde hazırlanmış CSV'yi içe aktar",
  Lines: "Satırlar",
  "cluster_id,taken_at,address,state,node; state is requested or assigned, the time with its zone.":
    "cluster_id,taken_at,address,state,node; state requested veya assigned olur, zaman saat dilimiyle yazılır.",
  Snapshots: "Snapshot'lar",
  "Loading snapshots": "Snapshot'lar yükleniyor",
  "No snapshot yet.": "Henüz snapshot yok.",
  Requested: "İstenen",
  Assigned: "Atanmış",
  Collector: "Collector",
  Yes: "Evet",
  No: "Hayır",
  "Delete the snapshot of {time}": "{time} snapshot'ını sil",
  "Entered by hand": "Elle girilen",
  "New groups × addresses per group": "Yeni grup × grup başına adres",
  "No rate known": "Bilinen hız yok",
  "When {name} runs out": "{name} ne zaman tükenir",
  Calculating: "Hesaplanıyor",
  "No complete snapshot of every cluster yet":
    "Henüz her cluster'ın tam bir snapshot'ı yok",
  "Missing: {list}. Enter a snapshot or import a CSV below.":
    "Eksik: {list}. Aşağıda bir snapshot girin veya CSV içe aktarın.",
  "Enter a complete snapshot or import a CSV below.":
    "Aşağıda tam bir snapshot girin veya CSV içe aktarın.",
  "Newest complete snapshot": "En yeni tam snapshot",
  "Usable addresses": "Kullanılabilir adresler",
  Taken: "Dolu",
  "Free as OPIP sees it": "OPIP'in gördüğü boş adres",
  "Assigned to a node": "Bir node'a atanmış",
  "Requested, not assigned": "İstenmiş, atanmamış",
  "Only in status": "Yalnızca status'ta",
  "Seen in snapshots": "Snapshot'larda görülen",
  "{given} given, {returned} returned in {days}":
    "{days} içinde {given} verildi, {returned} iade edildi",
  "Outside the pool or reserved": "Havuz dışında veya rezerve",
  "Requested but not assigned addresses stay taken. A node change is no allocation. Addresses given and taken back between two snapshots are not seen, so the flow is a lower bound. Without an IPAM, free means free as OPIP sees it, not a promise. Dates count from the newest snapshot, not from today.":
    "İstenmiş ama atanmamış adresler dolu sayılır. Node değişimi yeni tahsis değildir. İki snapshot arasında verilip geri alınan adresler görülmez, bu yüzden akış bir alt sınırdır. IPAM olmadan boş adres, OPIP'in gördüğü boş adrestir; tahsis garantisi değildir. Tarihler bugünden değil, en yeni snapshot'tan sayılır.",
  "New groups a month": "Ayda yeni grup",
  "New unique addresses per new group": "Yeni grup başına yeni benzersiz adres",
  "New addresses of existing groups a month":
    "Mevcut grupların ayda yeni adresi",
  "Addresses reclaimed a month": "Ayda geri kazanılan adres",
  "Thresholds of {name}": "{name} eşikleri",
  Rate: "Hız",
  "Net a day": "Günlük net",
  "The two rates are alternatives and are never added. No application is assumed to need an address of its own.":
    "İki hız birbirinin alternatifidir, asla toplanmaz. Hiçbir uygulamanın kendine ait bir adrese ihtiyaç duyduğu varsayılmaz.",
  Pools: "Havuzlar",
  "Its versions and snapshots are deleted too. Nothing changes on any cluster.":
    "Sürümleri ve snapshot'ları da silinir. Hiçbir cluster'da bir şey değişmez.",
  "Addresses that clusters may use as egress IPs, entered by hand, and when they run out. OPIP never assigns an address and never reads a cluster for this.":
    "Cluster'ların egress IP olarak kullanabileceği, elle girilen adresler ve bunların ne zaman tükeneceği. OPIP bunun için hiçbir zaman adres atamaz ve cluster okumaz.",
  "Loading pools": "Havuzlar yükleniyor",
  "No pool yet": "Henüz havuz yok",
  "Enter the egress networks and ranges of a cluster. Pod and service networks are never counted as egress addresses.":
    "Bir cluster'ın egress ağlarını ve aralıklarını girin. Pod ve service ağları hiçbir zaman egress adresi sayılmaz.",
  "Egress networks, ranges and reservations of each cluster, and when they run out: <a>EgressIP pools</a>.":
    "Her cluster'ın egress ağları, aralıkları, rezervleri ve ne zaman tükenecekleri: <a>EgressIP havuzları</a>.",
  "Recommended requests of containers. A namespace role can have this and application groups only.":
    "Container'lar için önerilen request değerleri. Namespace ile sınırlı bir rol yalnızca bunu ve uygulama gruplarını alabilir.",
  "View application groups": "Uygulama gruplarını görüntüle",
  "Application groups and what they use. A namespace role sees its own namespaces only.":
    "Uygulama grupları ve tüketimleri. Namespace rolü yalnızca kendi namespace'lerini görür.",
  "Manage EgressIP pools": "EgressIP havuzlarını yönet",
  "Add, change and delete pools and their snapshots.":
    "Havuzları ve snapshot'larını ekle, değiştir ve sil.",
  "Namespace put into a group": "Namespace bir gruba eklendi",
  "Namespace returned to the suffix rule": "Namespace son ek kuralına döndü",
  "EgressIP pool created": "EgressIP havuzu oluşturuldu",
  "EgressIP pool changed": "EgressIP havuzu değiştirildi",
  "EgressIP pool deleted": "EgressIP havuzu silindi",
  "EgressIP snapshot saved": "EgressIP snapshot'ı kaydedildi",
  "EgressIP snapshots imported": "EgressIP snapshot'ları içe aktarıldı",
  "EgressIP snapshot deleted": "EgressIP snapshot'ı silindi",
  "CPU in use": "Kullanılan CPU",
  Low: "Düşük",
  Base: "Baz",
  High: "Yüksek",
  Reached: "Ulaşıldı",
  "{date}, in {days}": "{date}, {days} sonra",
  "Not within {days}": "{days} içinde değil",
  "Not growing: no date": "Büyüme yok: tarih yok",
  "No capacity to fill": "Doldurulacak kapasite yok",
  "No rate known yet": "Henüz bilinen hız yok",
  "No request needed within the horizon": "Ufuk içinde talep gerekmiyor",
  "Request overdue since {date}": "Talep gecikmiş, {date} tarihinden beri",
  "Request by {date}": "En geç {date} tarihinde talep edin",
  "Stored forecast": "Kayıtlı tahmin",
  "Scenario: {name}": "Senaryo: {name}",
  "OPIP is still summarising older measurements, newest first. Until it is done the period starts at {time}, and namespaces may have existed earlier than shown.":
    "OPIP eski ölçümleri hâlâ özetliyor; en yenisinden başlıyor. Bu bitene kadar dönem {time} itibarıyla başlar ve namespace'ler gösterilenden daha önce var olmuş olabilir.",
  "Calculating application groups. A long period of a large cluster takes up to half a minute.":
    "Uygulama grupları hesaplanıyor. Büyük bir cluster'ın uzun bir dönemi yarım dakika kadar sürebilir.",
  "Namespace capacity": "Namespace kapasitesi",
  "Calculating namespace capacity.": "Namespace kapasitesi hesaplanıyor.",
  "Rate from": "Hızın dönemi",
  "Namespaces that exist": "Var olan namespace'ler",
  "Inventory since": "Envanter başlangıcı",
  "Not collected yet": "Henüz toplanmıyor",
  "Planning threshold": "Planlama eşiği",
  "Creation times are not collected yet: the collector needs data contract 1.2. Until then the room below uses the namespaces seen in the metrics, and no date can be given.":
    "Oluşturulma tarihleri henüz toplanmıyor: collector'ın veri sözleşmesi 1.2'ye geçmesi gerekiyor. O zamana kadar aşağıdaki boş yer metriklerde görülen namespace'lerle hesaplanır ve tarih verilemez.",
  "How many more namespaces fit is not known: no resource has a measured namespace size.":
    "Kaç namespace daha sığdığı bilinmiyor: hiçbir kaynak için ölçülmüş namespace büyüklüğü yok.",
  "{count} more namespaces fit below the planning limit; {resource} runs out first.":
    "Planlama sınırının altına {count} namespace daha sığar; önce {resource} biter.",
  "A resource without measurements may be tighter.":
    "Ölçümü olmayan bir kaynak daha dar olabilir.",
  "At {rate} new namespaces a month, the planning limit is reached: {when}.":
    "Ayda {rate} yeni namespace ile planlama sınırına ulaşılır: {when}.",
  "Closings are known only since {date}, less than the window: they count as zero, so the date may come too early.":
    "Kapanışlar yalnızca {date} tarihinden beri biliniyor, bu da seçilen dönemden kısa: sıfır sayılıyorlar, bu yüzden tarih erken çıkabilir.",
  "Openings and closings": "Açılışlar ve kapanışlar",
  "New namespaces": "Yeni namespace'ler",
  "Closed namespaces": "Kapanan namespace'ler",
  "Room for namespaces": "Namespace'ler için boş yer",
  "Per namespace, mean": "Namespace başına, ortalama",
  "Namespaces that fit": "Sığan namespace'ler",
  "Planning limit reached": "Planlama sınırına ulaşma",
  "Capacity full": "Kapasitenin dolması",
  "All namespaces ({count})": "Tüm namespace'ler ({count})",
  Created: "Oluşturulma",
  Age: "Yaş",
  "Deleted after {time}": "{time} sonrasında silindi",
  Exists: "Var",
  "{amount} (over {days})": "{amount} ({days} üzerinden)",
  "Source: creation times from the cluster (metadata.creationTimestamp), capacity of the worker nodes, and per namespace the mean of its concurrent total over the period of the page. Namespaces deleted before collection began are not known, so the opening rate describes the namespaces that exist; the oldest one starts the history. Days count from the newest measurement ({time}). Empty namespaces have no measurements and are left out of the mean, never counted as zero.":
    "Kaynak: cluster'daki oluşturulma tarihleri (metadata.creationTimestamp), worker node'ların kapasitesi ve her namespace için sayfadaki dönem boyunca eşzamanlı toplamının ortalaması. Toplama başlamadan önce silinen namespace'ler bilinmiyor; bu yüzden açılış hızı var olan namespace'leri anlatır ve geçmiş en eskisiyle başlar. Günler en yeni ölçümden ({time}) sayılır. Boş namespace'lerin ölçümü yoktur; ortalamaya katılmazlar, asla sıfır sayılmazlar.",
  // Remaining group capacity (ADR 017)
  "No group has a creation date yet.":
    "Henüz hiçbir grubun oluşturulma tarihi yok.",
  "Enter a whole number of days from 1 to {max}.":
    "1 ile {max} arasında tam gün sayısı girin.",
  "Enter a percentage from 0 up to, but not including, 100.":
    "0 dahil, 100 hariç bir yüzde girin.",
  "Not for a role limited to namespaces":
    "Namespace ile sınırlı rol için hesaplanmaz",
  "Insufficient data":
    "Yetersiz veri",
  "{count} group (≈{namespaces} NS)":
    "{count} grup (≈{namespaces} NS)",
  "{count} groups (≈{namespaces} NS)":
    "{count} grup (≈{namespaces} NS)",
  "No group is old enough for the reference yet.":
    "Referans için yeterince olgun grup henüz yok.",
  "{resource}: no mature group has a value in the period.":
    "{resource}: dönemde değeri olan olgun grup yok.",
  "{resource}: the average of the mature groups is zero.":
    "{resource}: olgun grupların ortalaması sıfır.",
  "{resource}: allocatable capacity is not measured.":
    "{resource}: tahsis edilebilir kapasite ölçülmedi.",
  "{resource}: the current load is not measured.":
    "{resource}: güncel yük ölçülmedi.",
  "{resource}: a new group has no current value.":
    "{resource}: yeni bir grubun güncel değeri yok.",
  "{resource}: a new group has containers without limits.":
    "{resource}: yeni bir grupta limiti tanımsız container var.",
  "Your role sees only some namespaces, so the reference cannot be calculated.":
    "Rolünüz yalnızca bazı namespace'leri görüyor; referans hesaplanamaz.",
  "There are no namespace totals for this cluster yet.":
    "Bu cluster için henüz namespace toplamı yok.",
  "{first} and {last}":
    "{first} ve {last}",
  "In the Request calculation each new group is assumed to request {cpu} CPU cores and {memory} of memory on average, with {pods} pods and {namespaces} namespaces.":
    "Request hesabında her yeni grubun ortalama {cpu} CPU core ve {memory} bellek talep edeceği, {pods} pod ve {namespaces} namespace içereceği varsayıldı.",
  "In the Usage calculation each new group is assumed to use {cpu} CPU cores and {memory} of memory on average, with {pods} pods and {namespaces} namespaces.":
    "Usage hesabında her yeni grubun ortalama {cpu} CPU core ve {memory} bellek kullanacağı, {pods} pod ve {namespaces} namespace içereceği varsayıldı.",
  "In the Limit calculation, a hypothetical case in which every defined limit is used at once, each new group is assumed to have limits of {cpu} CPU cores and {memory} of memory on average, with {pods} pods and {namespaces} namespaces.":
    "Tüm tanımlı limitlerin aynı anda kullanıldığı varsayımsal Limit hesabında her yeni grubun ortalama {cpu} CPU core ve {memory} bellek limiti olacağı, {pods} pod ve {namespaces} namespace içereceği varsayıldı.",
  "Only groups at least {maturity} old are in the average of the last {window}.":
    "Son {window} ortalamasına yalnızca en az {maturity} önce açılmış gruplar dahil edildi.",
  "After the expected extra need of the new groups and a {safety} safety margin, there is room for about {count} group ({namespaces} namespaces).":
    "Yeni grupların beklenen ek ihtiyacı ve {safety} güvenlik payı ayrıldığında yaklaşık {count} gruba ({namespaces} namespace) yer kalıyor.",
  "After the expected extra need of the new groups and a {safety} safety margin, there is room for about {count} groups ({namespaces} namespaces).":
    "Yeni grupların beklenen ek ihtiyacı ve {safety} güvenlik payı ayrıldığında yaklaşık {count} gruba ({namespaces} namespace) yer kalıyor.",
  "{resource} limits the capacity.":
    "Kapasiteyi {resource} sınırlıyor.",
  "{resources} limit the capacity.":
    "Kapasiteyi {resources} sınırlıyor.",
  "Remaining NS capacity":
    "Kalan NS kapasitesi",
  "About OPIP":
    "OPIP hakkında",
  "OpenShift Predictive Intelligence Platform":
    "OpenShift Öngörüsel Zekâ Platformu",
  "Capacity forecasts for every cluster":
    "Her cluster için kapasite tahmini",
  "Right-sized requests from measured use":
    "Ölçülen kullanıma göre doğru boyutlu request'ler",
  "Room for new applications, group by group":
    "Grup grup yeni uygulamalara kalan yer",
  "For authorised users only.":
    "Yalnızca yetkili kullanıcılar içindir.",
  "Show the password":
    "Parolayı göster",
  "Hide the password":
    "Parolayı gizle",
  "Checking with the directory…":
    "Dizinde doğrulanıyor…",
  "Whole group":
    "Grubun tamamı",
  "A new application runs in every cluster of the group, so the group can take only what the cluster with the least room can.":
    "Yeni bir uygulama grubun her cluster'ında çalışır; bu yüzden grup, en az yeri kalan cluster'ın alabildiği kadarını alabilir.",
  "Bottleneck: {clusters}":
    "Darboğaz: {clusters}",
  "Bottlenecks: {clusters}":
    "Darboğazlar: {clusters}",
  "No number for {clusters}":
    "{clusters} için sayı yok",
  "Not every cluster has data":
    "Her cluster'ın verisi yok",
  "Calculation for remaining NS capacity":
    "Kalan NS kapasitesi hesaplama türü",
  "Check the settings":
    "Ayarları kontrol edin",
  "Calculating…":
    "Hesaplanıyor…",
  "Updating…":
    "Yenileniyor…",
  "Average of a mature group":
    "Olgun grup ortalaması",
  "Extra need of new groups":
    "Yeni grupların ek talebi",
  "Budget after the safety margin":
    "Güvenlik payı sonrası bütçe",
  "Current load":
    "Güncel yük",
  "Remaining budget":
    "Kalan bütçe",
  "{amount} short":
    "{amount} açık",
  "Groups that fit":
    "Açılabilecek grup",
  "Remaining capacity by calculation":
    "Hesaplama türüne göre kalan kapasite",
  "Resource and value":
    "Kaynak ve değer",
  "Result":
    "Sonuç",
  "Reference profile":
    "Referans profili",
  "Value":
    "Değer",
  "Mean of the mature groups":
    "Olgun grupların ortalaması",
  "Hours of data":
    "Veri saati",
  "New groups ({count})":
    "Yeni gruplar ({count})",
  "Opened":
    "Açılış",
  "{cluster}, {kind} calculation":
    "{cluster}, {kind} hesabı",
  "Limits added up can exceed capacity without stopping new pods: the scheduler places pods by their requests.":
    "Limitlerin toplamı kapasiteyi aşsa da yeni podlar planlanabilir: scheduler podları request değerine göre yerleştirir.",
  "A planning estimate from cluster totals; it does not promise that pods fit on a particular node.":
    "Cluster toplamlarına dayalı bir planlama tahminidir; podların belirli bir node'a sığacağını garanti etmez.",
  "Mature groups":
    "Olgun gruplar",
  "Groups without a creation date":
    "Oluşturulma tarihi olmayan gruplar",
  "{count}, their load stays in the cluster total":
    "{count}, yükleri cluster toplamında kalıyor",
  "Namespaces per mature group":
    "Olgun grup başına namespace",
  "Safety margin":
    "Güvenlik payı",
  "Period of the average":
    "Ortalama dönemi",
  "{used} of {asked} days with data":
    "{asked} günün {used} günü veriyle",
  "Values from the hour":
    "Değerlerin saati",
  "Groups with containers without limits":
    "Limitsiz container'ı olan gruplar",
  "Group maturity (days)":
    "Grup olgunluk süresi (gün)",
  "Default: {value}":
    "Varsayılan: {value}",
  "When the {count} new group matures, {resource} reaches {amount} of {capacity}: {pct} of the capacity.":
    "{count} yeni grup olgunlaştığında {resource} {amount} / {capacity} olacak; kapasite kullanımı {pct}.",
  "When the {count} new groups mature, {resource} reaches {amount} of {capacity}: {pct} of the capacity.":
    "{count} yeni grup olgunlaştığında {resource} {amount} / {capacity} olacak; kapasite kullanımı {pct}.",
  "Average over the last (days)":
    "Ortalama tüketim dönemi (son gün)",
  "Safety margin (%)":
    "Güvenlik payı (%)",
  "Choose a value in the table to explain another cluster.":
    "Başka bir cluster'ın açıklaması için tablodaki değerini seçin.",
};
