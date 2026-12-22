/**
 * Messages of the backend, which answers in English. {} stands for a value; {1} in the translation
 * is the first of them. The first template that fits is used.
 */
export const MESSAGES: Record<string, string> = {
  // Requests
  "The OPIP backend did not respond.": "OPIP backend yanıt vermedi.",
  "The OPIP backend is not reachable.": "OPIP backend'e ulaşılamıyor.",
  "Request failed with status {}.": "İstek {1} durum koduyla başarısız oldu.",
  "Internal server error": "Sunucuda beklenmeyen bir hata oluştu",
  "Database is unavailable": "Veritabanına ulaşılamıyor",
  "Cross-site requests are not allowed":
    "Başka sitelerden gelen isteklere izin verilmez",
  "Field required": "Bu alan zorunlu",
  "Input should be greater than or equal to {}": "En az {1} olmalı",
  "Input should be less than or equal to {}": "En fazla {1} olmalı",
  "Input should be greater than {}": "{1} değerinden büyük olmalı",
  "Input should be a valid {}": "Geçersiz değer",
  "String should match pattern {}": "Geçersiz biçim",
  "String should have at least {} character": "En az {1} karakter olmalı",
  "String should have at most {} characters": "En fazla {1} karakter olabilir",

  // Clusters and folders
  "Cluster {} does not exist": "{1} cluster'ı bulunamadı",
  "Cluster {} already exists": "{1} cluster'ı zaten var",
  "There is no cluster {}": "{1} adlı bir cluster yok",
  "This cluster already has data. Synthetic and real data must not mix, so create a separate cluster for the other source.":
    "Bu cluster'da zaten veri var. Sentetik ve gerçek veri karışmamalı; diğer kaynak için ayrı bir cluster oluşturun.",
  "This cluster has measurements. Delete its synthetic datasets first. Real data cannot be deleted here; disable the cluster instead.":
    "Bu cluster'da ölçümler var. Önce sentetik veri setlerini silin. Gerçek veri buradan silinemez; bunun yerine cluster'ı devre dışı bırakın.",
  "Data is being imported or generated. Try again when it has finished.":
    "Veri içe aktarılıyor veya üretiliyor. Bitince yeniden deneyin.",
  "Unknown timezone": "Bilinmeyen saat dilimi",
  "This is a Windows path. OPIP runs in a container, where the host folder set as OPIP_IMPORT_ROOT in .env appears as {}. Enter a path below {}, for example {}/my-cluster.":
    "Bu bir Windows yolu. OPIP container içinde çalışır; .env dosyasında OPIP_IMPORT_ROOT olarak verilen klasör orada {1} olarak görünür. {2} altında bir yol girin, örneğin {3}/my-cluster.",
  "Enter a folder path.": "Bir klasör yolu girin.",
  "The path must not contain '..'.": "Yol '..' içeremez.",
  "The folder must be below {}.": "Klasör {1} altında olmalı.",
  "{} is not available in the container. Check OPIP_IMPORT_ROOT in .env and restart with 'docker compose up -d'.":
    "{1} container içinde yok. .env dosyasındaki OPIP_IMPORT_ROOT değerini kontrol edip 'docker compose up -d' ile yeniden başlatın.",
  "{} does not exist in the container. Create the folder below the host folder that is mounted as {} (OPIP_IMPORT_ROOT in .env).":
    "{1} container içinde yok. Klasörü, {2} olarak bağlanan klasörün altında oluşturun (.env içindeki OPIP_IMPORT_ROOT).",
  "The path leads outside the allowed folder.":
    "Yol, izin verilen klasörün dışına çıkıyor.",
  "This cluster uses the synthetic data generator and needs no folder.":
    "Bu cluster sentetik veri üreticisini kullanıyor; klasör gerekmez.",
  "The folder exists but cannot be read. Check its permissions.":
    "Klasör var ama okunamıyor. İzinlerini kontrol edin.",
  "The folder is readable, but it has no batch manifests yet.":
    "Klasör okunabiliyor ama içinde henüz batch manifesti yok.",
  "The folder is readable and has {} new batches.":
    "Klasör okunabiliyor, {1} yeni batch var.",
  "The folder is readable. Only the newest {} batches were inspected.":
    "Klasör okunabiliyor. Yalnızca en yeni {1:number} batch incelendi.",
  "The folder is readable. Every batch in it was already processed.":
    "Klasör okunabiliyor. İçindeki tüm batch'ler zaten işlenmiş.",
  "The folder cannot be read.": "Klasör okunamıyor.",

  // Import
  "Synthetic datasets are imported when they are generated":
    "Sentetik veri setleri üretilirken içe aktarılır",
  "The cluster is disabled": "Cluster devre dışı",
  "An import of this cluster is already queued or running":
    "Bu cluster için bir içe aktarma zaten sırada veya çalışıyor",
  "This batch does not exist": "Bu batch bulunamadı",
  "This job does not exist": "Bu iş bulunamadı",
  "The cluster has no folder to import from":
    "Cluster için içe aktarılacak klasör tanımlı değil",
  "Importing {}, batch {} of {}": "{1} içe aktarılıyor, batch {2} / {3}",
  "Checking data quality of {}": "{1} için veri kalitesi kontrol ediliyor",
  "batch_id differs from the manifest file name":
    "batch_id, manifest dosya adından farklı",
  "The batch belongs to cluster {}, not {}":
    "Batch {2} değil, {1} cluster'ına ait",
  "Source {} is not allowed for this cluster: synthetic and real data must not mix":
    "Bu cluster için {1} kaynağına izin verilmez: sentetik ve gerçek veri karışmamalı",
  "dataset_id does not match the dataset being imported":
    "dataset_id, içe aktarılan veri setiyle eşleşmiyor",
  "Different content was already imported with this batch_id":
    "Bu batch_id ile daha önce farklı bir içerik aktarılmış",
  "{} of {} records are invalid": "{2} kayıttan {1} tanesi geçersiz",
  "{}: has {} records, the manifest says {}":
    "{1}: {2} kayıt var, manifestte {3} yazıyor",
  "period_end must be after period_start":
    "period_end, period_start değerinden sonra olmalı",
  "a file must not cover more than 400 days":
    "bir dosya 400 günden fazlasını kapsayamaz",
  "The manifest is larger than 1 MiB": "Manifest 1 MiB sınırını aşıyor",
  "The manifest cannot be read": "Manifest okunamıyor",
  "Unsupported schema version {}": "Desteklenmeyen şema sürümü {1}",
  "record_count does not equal the sum of its files":
    "record_count, dosyalardaki toplama eşit değil",
  "{}: unsafe path": "{1}: güvenli olmayan yol",
  "{}: only .jsonl.gz files are supported":
    "{1}: yalnızca .jsonl.gz dosyaları desteklenir",
  "{}: not a regular file": "{1}: normal bir dosya değil",
  "{}: missing or outside the cluster folder":
    "{1}: eksik veya cluster klasörünün dışında",
  "{}: cannot be read": "{1}: okunamıyor",
  "{}: larger than the limit of {} bytes": "{1}: {2} bayt sınırını aşıyor",
  "{}: size differs from the manifest": "{1}: boyutu manifestten farklı",
  "{}: checksum differs from the manifest":
    "{1}: sağlama toplamı manifestten farklı",
  "{}: a line is longer than 64 KiB": "{1}: bir satır 64 KiB sınırını aşıyor",
  "{}: too large after decompression": "{1}: açıldığında çok büyük",
  "{}: damaged gzip file": "{1}: bozuk gzip dosyası",
  "not valid JSON": "geçerli JSON değil",
  "not a JSON object": "JSON nesnesi değil",
  "unsupported schema_version": "desteklenmeyen schema_version",
  "cluster_id differs from the manifest": "cluster_id manifestten farklı",
  "unknown metric_name": "bilinmeyen metric_name",
  "{} does not belong in a {} file": "{1}, {2} dosyasına ait değil",
  "the unit of {} must be {}": "{1} için birim {2} olmalı",
  "quality must be valid or suspect":
    "quality değeri valid veya suspect olmalı",
  "timestamp must be UTC and end with Z":
    "zaman damgası UTC olmalı ve Z ile bitmeli",
  "timestamp is not valid": "zaman damgası geçersiz",
  "timestamp is in the future": "zaman damgası gelecekte",
  "timestamp is outside the period of the file":
    "zaman damgası dosyanın döneminin dışında",
  "value is not a number": "değer sayı değil",
  "value is out of range": "değer aralığın dışında",
  "value is negative or not finite": "değer negatif veya sonlu değil",
  "ratio is greater than 1": "oran 1'den büyük",
  "labels must be an object": "labels bir nesne olmalı",
  "label {} is missing or not valid": "{1} etiketi eksik veya geçersiz",
  "Invalid manifest: {}": "Geçersiz manifest: {1}",

  // Synthetic data
  "This dataset would have about {} records; the limit is {}. Use a shorter history, a coarser resolution or fewer workloads.":
    "Bu veri seti yaklaşık {1:number} kayıt içerir; sınır {2:number}. Daha kısa bir geçmiş, daha seyrek bir çözünürlük veya daha az iş yükü kullanın.",
  "{} reads real data. Choose another identifier for synthetic data.":
    "{1} gerçek veri okuyor. Sentetik veri için başka bir tanımlayıcı seçin.",
  "This synthetic dataset does not exist": "Bu sentetik veri seti bulunamadı",
  "Another job is still using this dataset":
    "Başka bir iş bu veri setini hâlâ kullanıyor",
  "A cluster of this dataset no longer uses synthetic data":
    "Bu veri setinin bir cluster'ı artık sentetik veri kullanmıyor",
  "Workload resolution must not be finer than the metric resolution":
    "İş yükü aralığı, metrik aralığından daha sık olamaz",
  "Cluster identifiers must be different":
    "Cluster tanımlayıcıları birbirinden farklı olmalı",
  "{} needs at least {} pods for {} detailed deployments":
    "{1} için {3} ayrıntılı deployment en az {2} pod gerektirir",
  "{} of {} would fall below 60% of its start value":
    "{2}: {1}, başlangıç değerinin %60'ının altına düşerdi",
  "History cannot end in the future": "Geçmiş veri gelecekte bitemez",
  "Pod count": "Pod sayısı",
  "Memory request": "Bellek request",
  "Writing files of {}": "{1} dosyaları yazılıyor",
  "Deleting measurements": "Ölçümler siliniyor",
  "Deleting files": "Dosyalar siliniyor",
  "Stable cluster": "Durağan cluster",
  "Demand varies through the day and week but does not grow.":
    "Talep gün ve hafta içinde değişir ama büyümez.",
  "Slowly growing cluster": "Yavaş büyüyen cluster",
  "A small, steady increase in requests.":
    "Request değerlerinde küçük ve düzenli artış.",
  "Rapidly growing cluster": "Hızlı büyüyen cluster",
  "Growth that reaches capacity within weeks.":
    "Haftalar içinde kapasiteye ulaşan büyüme.",
  "Highly seasonal cluster": "Mevsimselliği yüksek cluster",
  "Strong daily and weekly cycles.": "Belirgin günlük ve haftalık döngüler.",
  "Temporary business peaks": "Geçici iş yoğunlukları",
  "Three short periods of higher demand that should not count as growth.":
    "Büyüme sayılmaması gereken üç kısa yoğun dönem.",
  "Permanent migration impact": "Kalıcı taşıma etkisi",
  "A lasting 20% step in demand after 60% of the history.":
    "Geçmişin %60'ından sonra talepte kalıcı %20 artış.",
  "Active-active imbalance": "Active-active dengesizliği",
  "Two paired clusters that receive 70% and 30% of the traffic.":
    "Trafiğin %70 ve %30'unu alan eşlenmiş iki cluster.",
  "Over-provisioned cluster": "Fazla kaynak ayrılmış cluster",
  "Requests about four times the actual usage.":
    "Request, gerçek kullanımın yaklaşık dört katı.",
  "Under-provisioned cluster": "Yetersiz kaynak ayrılmış cluster",
  "Half of the detailed workloads use more than they request.":
    "Ayrıntılı iş yüklerinin yarısı request değerinden fazlasını kullanır.",
  "Data quality problems": "Veri kalitesi sorunları",
  "Gaps, duplicates, invalid values and one batch with a missing file.":
    "Boşluklar, yinelenen ve geçersiz değerler ve dosyası eksik bir batch.",

  // Jobs
  "The worker or the database stopped unexpectedly several times":
    "Worker veya veritabanı birkaç kez beklenmedik şekilde durdu",
  "The database has no disk space left": "Veritabanı için diskte yer kalmadı",
  "Unexpected error; see the worker log":
    "Beklenmeyen hata; worker günlüğüne bakın",
  "The worker stopped unexpectedly several times":
    "Worker birkaç kez beklenmedik şekilde durdu",
  "Reading measurements": "Ölçümler okunuyor",
  "Testing forecasts of {}": "{1} tahminleri test ediliyor",
  "Saving the results": "Sonuçlar kaydediliyor",
  "Saving the forecast": "Tahmin kaydediliyor",
  "Analysing workloads": "İş yükleri analiz ediliyor",
  "Saving the recommendations": "Öneriler kaydediliyor",

  // Events
  "The end must be after the start": "Bitiş, başlangıçtan sonra olmalı",
  "This type of event needs an end": "Bu olay türü için bitiş gerekir",
  "A permanent change has no end; choose a temporary one instead":
    "Kalıcı değişimin bitişi olmaz; bunun yerine geçici değişim seçin",
  "Recurring events, and only those, need a number of days to repeat":
    "Tekrar aralığı yalnızca yinelenen olaylarda girilir ve onlarda zorunludur",
  "A recurring event must end before it starts again":
    "Yinelenen olay, yeniden başlamadan önce bitmeli",
  "This type of event cannot change {}": "Bu olay türü şunu değiştiremez: {1}",
  "State how many worker nodes are added or removed":
    "Kaç worker node eklendiğini veya çıkarıldığını girin",
  "This cluster has no data yet, so an event has nothing to explain":
    "Bu cluster'da henüz veri yok, bu yüzden olayın açıklayacağı bir şey de yok",
  "An event cannot move to another cluster":
    "Olay başka bir cluster'a taşınamaz",
  "This event does not exist": "Bu olay bulunamadı",
  "This cluster has no event {}": "Bu cluster'da {1} numaralı olay yok",

  // Forecasts and their tests
  "This cluster has no data yet": "Bu cluster'da henüz veri yok",
  "This cluster has no data": "Bu cluster'da veri yok",
  "Forecasts need measurements at least once an hour":
    "Tahmin için en az saatte bir ölçüm gerekir",
  "There is less than one day of history": "Bir günden az geçmiş veri var",
  "There are no measurements in the last 24 hours": "Son 24 saatte ölçüm yok",
  "There are no measurements in this period": "Bu dönemde ölçüm yok",
  "There are no measurements to test with": "Test edilecek ölçüm yok",
  "This model needs at least {} days of history; there are {}":
    "Bu model en az {1} günlük geçmiş ister; {2} gün var",
  "This model needs {} days with enough measurements, and every weekday; there are {} such days":
    "Bu model yeterli ölçümü olan {1} gün ve haftanın her gününü ister; böyle {2} gün var",
  "This forecast is already being calculated": "Bu tahmin zaten hesaplanıyor",
  "This forecast does not exist": "Bu tahmin bulunamadı",
  "This forecast does not contain {}": "Bu tahmin {1} içermiyor",
  "The models of this cluster are already being tested":
    "Bu cluster'ın modelleri zaten test ediliyor",
  "Testing needs at least {} days of history: {} to learn from and one to compare with; there are {}":
    "Test en az {1} günlük geçmiş ister: {2} gün öğrenmek, bir gün karşılaştırmak için; {3} gün var",
  "This test does not exist": "Bu test bulunamadı",
  "This test does not contain {}": "Bu test {1} içermiyor",
  "{}: this model does not separate past events from the measurements.":
    "{1}: bu model geçmiş olayları ölçümlerden ayırmaz.",
  "{}: no expected change is stated for this metric, so it is left out.":
    "{1}: bu metrik için beklenen değişim girilmemiş, bu yüzden dikkate alınmadı.",
  "{}: its effect cannot be told apart from growth and the weekly pattern with this history, so the measurements are used as they are.":
    "{1}: bu geçmişle etkisi büyümeden ve haftalık düzenden ayırt edilemiyor, bu yüzden ölçümler olduğu gibi kullanıldı.",
  "The history is too short to test a forecast {} day{} ahead, so this is the default and not a tested choice.":
    "Geçmiş, {1} gün ilerisi için bir tahmini test etmeye yetmiyor; bu yüzden bu, test edilmiş bir seçim değil, varsayılandır.",
  "The history is too short to test models, and for any model with growth.":
    "Geçmiş, modelleri test etmek ve büyüme içeren bir model kullanmak için çok kısa.",
  "Its average error was {}% lower than the better baseline in {} test{} {} day{} ahead, and it was closer in {}% of them.":
    "{4} günlük tahminlerle yapılan {2} testte ortalama hatası, daha iyi olan temel modelden %{1} daha düşüktü; testlerin %{6} kadarında ölçüme daha yakındı.",
  "No other model was clearly better than this baseline in {} test{} {} day{} ahead.":
    "{3} günlük tahminlerle yapılan {1} testte başka hiçbir model bu temel modelden açıkça daha iyi değildi.",
  "No forecast of {}. {}.": "{1} için tahmin yok. {2}.",
  "Only {} days of history. Growth and weekly patterns are uncertain; {} days or more are better.":
    "Yalnızca {1} günlük geçmiş var. Büyüme ve haftalık düzen belirsiz; {2} gün veya daha fazlası daha iyi olur.",
  "{} days of history are too short to test a forecast {} days ahead. Treat it as unvalidated.":
    "{1} günlük geçmiş, {2} gün ilerisi için bir tahmini test etmeye yetmiyor. Doğrulanmamış kabul edin.",
  "The newest data was {} days old when this was calculated.":
    "Hesaplama sırasında en yeni veri {1} günlüktü.",
  "Only {}% of the hours were measured.":
    "Saatlerin yalnızca %{1} kadarı ölçülmüş.",
  "No prediction interval: the history holds fewer than {} comparable days.":
    "Tahmin aralığı yok: geçmişte karşılaştırılabilir gün sayısı {1} değerinin altında.",
  "The prediction interval ends after {} days: the history holds too few past forecasts that look further ahead.":
    "Tahmin aralığı {1} gün sonra bitiyor: geçmiş, daha ilerisi için yeterli sayıda karşılaştırma içermiyor.",
  "In {} tests on past data the 80% interval contained only {}% of the measurements, so it was made {} times as wide.":
    "Geçmiş veride yapılan {1} testte %80 aralığı ölçümlerin yalnızca %{2} kadarını içerdi; bu yüzden aralık {3:number} katına genişletildi.",
  "The data was changed or deleted during the calculation. Start it again.":
    "Hesaplama sırasında veri değişti veya silindi. Yeniden başlatın.",
  "On past data the prediction interval was too narrow: in {} tests, the 80% interval contained only {}% of the measurements. Changes that could not be known at the time count too.":
    "Geçmiş veride tahmin aralığı fazla dar kaldı: {1} testte %80 aralığı, ölçümlerin yalnızca %{2} kadarını içerdi. O sırada bilinemeyecek değişimler de buna dahildir.",
  "The growth cannot be told apart from zero.":
    "Büyüme sıfırdan ayırt edilemiyor.",
  "Capacity was not measured, so no threshold can be calculated.":
    "Kapasite ölçülmediği için eşik hesaplanamıyor.",

  // History
  "Unknown metric {}": "Bilinmeyen metrik {1}",
  "{}: both metrics need the same unit and level":
    "{1}: iki metriğin birimi ve düzeyi aynı olmalı",
  "Choose metrics of one level": "Aynı düzeydeki metrikleri seçin",
  "Workload metrics have no history view yet":
    "İş yükü metrikleri için henüz geçmiş görünümü yok",
  "Choose at most {} clusters": "En fazla {1} cluster seçin",
  "Real and synthetic clusters cannot be combined":
    "Gerçek ve sentetik cluster'lar birleştirilemez",
  "A node can only be chosen for node metrics":
    "Node yalnızca node metrikleri için seçilebilir",
  "Choose the node to show": "Gösterilecek node'u seçin",
  "The start must be before the end": "Başlangıç, bitişten önce olmalı",
  "Give either a start or a number of days":
    "Ya bir başlangıç ya da gün sayısı verin",
  "Only measured metrics can be exported":
    "Yalnızca ölçülen metrikler dışa aktarılabilir",

  // Resource optimization
  "This cluster has no workload measurements yet":
    "Bu cluster'da henüz iş yükü ölçümü yok",
  "The workloads of this cluster are already being analysed":
    "Bu cluster'ın iş yükleri zaten analiz ediliyor",
  "There are no workload measurements in this period":
    "Bu dönemde iş yükü ölçümü yok",
  "A lowest gain needs a choice of CPU or memory":
    "En düşük kazanç filtresi için CPU veya bellek seçilmeli",
  "Choose a cluster, or either real or synthetic clusters":
    "Bir cluster seçin ya da yalnızca gerçek veya yalnızca sentetik cluster'ları seçin",
  "This recommendation no longer exists; a newer analysis replaced it":
    "Bu öneri artık yok; yerini daha yeni bir analiz aldı",
  "This analysis does not exist": "Bu analiz bulunamadı",
  "The measurements of this analysis are no longer shown":
    "Bu analizin ölçümleri artık gösterilmiyor",
  "Choose one cluster: a patch belongs to one cluster":
    "Tek bir cluster seçin: bir yama tek bir cluster'a aittir",
  "There is no analysis of this cluster yet":
    "Bu cluster için henüz analiz yok",
  // Login and access control
  "Sign in to continue": "Devam etmek için giriş yapın",
  "You do not have permission for this": "Bunun için izniniz yok",
  "Wrong user name or password": "Kullanıcı adı veya şifre yanlış",
  "Too many failed attempts. Try again later.":
    "Çok fazla başarısız deneme oldu. Daha sonra tekrar deneyin.",
  "The directory cannot be reached": "Kullanıcı dizinine ulaşılamıyor",
  "Login is not enabled": "Giriş etkin değil",
  "A role limited to namespaces can only view resource optimization and application groups; remove {}":
    "Namespace ile sınırlı bir rol yalnızca kaynak optimizasyonunu ve uygulama gruplarını görüntüleyebilir; şunları kaldırın: {1}",
  // Application growth and EgressIP pools
  "New environments need the number of environments per group":
    "Yeni ortamlar için grup başına ortam sayısı gerekir",
  "Every scenario case needs its own name": "Her senaryonun kendi adı olmalı",
  "Namespace {} has no mapping": "{1} namespace'inin eşleştirmesi yok",
  "Pool {} does not exist": "{1} havuzu yok",
  "Snapshot {} does not exist": "{1} snapshot'ı yok",
  "A pool cannot mix synthetic and real clusters":
    "Bir havuz sentetik ve gerçek cluster'ları karıştıramaz",
  "Addresses of this pool are also in pool {} of the same network zone":
    "Bu havuzun adresleri aynı ağ bölgesindeki {1} havuzunda da var",
  "A new definition must hold from after the current one":
    "Yeni tanımın geçerliliği mevcut tanımdan sonra başlamalı",
  "A pool with this name already exists": "Bu adla bir havuz zaten var",
  "Cluster {} does not draw from this pool":
    "{1} cluster'ı bu havuzu kullanmıyor",
  "A snapshot cannot be taken in the future":
    "Snapshot gelecekte alınmış olamaz",
  "{} is not a single address": "{1} tek bir adres değil",
  "{} is not an address": "{1} bir adres değil",
  "{} is not a network address with a prefix": "{1} önekli bir ağ adresi değil",
  "{} mixes address families": "{1} farklı adres ailelerini karıştırıyor",
  "The start of {} comes after its end":
    "{1} aralığının başlangıcı bitişinden sonra",
  "{} is of another address family": "{1} başka bir adres ailesinden",
  "A pool needs at least one included range":
    "Bir havuzun en az bir dahil aralığı olmalı",
  "The ranges and the networks are of another address family":
    "Aralıklar ve ağlar farklı adres ailelerinden",
  "An included range lies outside the egress networks of the pool":
    "Dahil bir aralık havuzun egress ağlarının dışında",
  "Line {} needs cluster_id, taken_at, address and state":
    "{1}. satırda cluster_id, taken_at, address ve state gerekli",
  "Line {}: {} is not a time": "{1}. satır: {2} bir zaman değil",
  "Line {}: the time needs a time zone":
    "{1}. satır: zamanın saat dilimi olmalı",
  "Line {}: state must be requested or assigned":
    "{1}. satır: state requested veya assigned olmalı",
  "The file has no addresses": "Dosyada adres yok",
  "Namespace pattern {} is not valid": "{1} geçerli bir namespace deseni değil",
  "Unknown clusters: {}": "Bilinmeyen kümeler: {1}",
  "A role with this name already exists": "Bu adla bir rol zaten var",
  "The administrator role cannot be deleted": "Yönetici rolü silinemez",
  "Role {} does not exist": "{1} rolü yok",
};
