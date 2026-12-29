"""The few words PDFs add around a lesson, in the lesson's own language."""

from __future__ import annotations

import re

KEYS = (
    "teacher", "student", "students_can", "you_can", "plan", "bars", "before", "checked", "claims", "flagged", "unchecked",
    "edited", "thin", "open", "sources", "read_on", "further", "work", "video", "book", "yours", "page",
)
_ROWS: dict[str, tuple[str, ...]] = {
    "en": ("Teacher edition", "Student handout", "By the end, students can", "By the end, you can", "{n} minutes, section by section",
           "Dark bars are for doing. Light bars are for reading and explaining.", "Before you start", "What has been checked",
           "{n} claims checked on {date}: {good} supported or well established", "{n} flagged", "The facts have not been checked yet. Check them before you teach this.",
           "The text has been edited since the fact check.", "Few reliable sources were found for this topic. Check the facts with extra care.",
           "Suggestions still open in Lectern: {n}. Important ones: {k}.", "Sources", "Read on {date}. The small codes in the text point here.", "Further reading",
           "Work here", "Video", "Book", "Your material", "page {n}"),
    "es": ("Edición del docente", "Material del alumno", "Al terminar, los alumnos podrán", "Al terminar, podrás", "{n} minutos, sección por sección",
           "Las barras oscuras son para hacer. Las claras, para leer y explicar.", "Antes de empezar", "Qué se ha comprobado",
           "{n} afirmaciones comprobadas ({date}): {good} respaldadas o bien establecidas", "{n} señaladas", "Los datos aún no se han comprobado. Compruébalos antes de enseñar.",
           "El texto se ha editado después de la comprobación.", "Se encontraron pocas fuentes fiables. Comprueba los datos con especial cuidado.",
           "Sugerencias pendientes en Lectern: {n}. Importantes: {k}.", "Fuentes", "Consultadas: {date}. Los códigos del texto remiten aquí.", "Para saber más",
           "Trabaja aquí", "Vídeo", "Libro", "Tu material", "página {n}"),
    "fr": ("Version enseignant", "Document de l’élève", "À la fin, les élèves sauront", "À la fin, tu sauras", "{n} minutes, étape par étape",
           "Barres foncées : activités. Barres claires : lecture et explications.", "Avant de commencer", "Ce qui a été vérifié",
           "{n} affirmations vérifiées ({date}) : {good} confirmées ou bien établies", "{n} signalées", "Les faits n’ont pas encore été vérifiés. Vérifiez-les avant le cours.",
           "Le texte a été modifié depuis la vérification.", "Peu de sources fiables ont été trouvées. Vérifiez les faits avec soin.",
           "Suggestions en attente dans Lectern : {n}. Importantes : {k}.", "Sources", "Consultées : {date}. Les codes dans le texte renvoient ici.", "Pour aller plus loin",
           "Travaille ici", "Vidéo", "Livre", "Vos documents", "page {n}"),
    "pt": ("Edição do professor", "Folha do aluno", "No fim, os alunos conseguem", "No fim, você consegue", "{n} minutos, seção por seção",
           "Barras escuras: fazer. Barras claras: ler e explicar.", "Antes de começar", "O que foi verificado",
           "{n} afirmações verificadas ({date}): {good} confirmadas ou bem estabelecidas", "{n} sinalizadas", "Os fatos ainda não foram verificados. Verifique antes de ensinar.",
           "O texto foi editado depois da verificação.", "Foram encontradas poucas fontes confiáveis. Verifique os fatos com cuidado.",
           "Sugestões pendentes no Lectern: {n}. Importantes: {k}.", "Fontes", "Consultadas: {date}. Os códigos no texto apontam para cá.", "Leitura adicional",
           "Trabalhe aqui", "Vídeo", "Livro", "Seu material", "página {n}"),
    "de": ("Lehrerausgabe", "Arbeitsblatt", "Am Ende können die Lernenden", "Am Ende kannst du", "{n} Minuten, Abschnitt für Abschnitt",
           "Dunkle Balken: selbst tun. Helle Balken: lesen und erklären.", "Bevor es losgeht", "Was geprüft wurde",
           "{n} Aussagen geprüft ({date}): {good} belegt oder allgemein anerkannt", "{n} beanstandet", "Die Fakten sind noch nicht geprüft. Bitte vor dem Unterricht prüfen.",
           "Der Text wurde nach der Prüfung bearbeitet.", "Es wurden nur wenige verlässliche Quellen gefunden. Bitte besonders sorgfältig prüfen.",
           "Offene Vorschläge in Lectern: {n}. Davon wichtig: {k}.", "Quellen", "Gelesen: {date}. Die Kürzel im Text verweisen hierher.", "Zum Weiterlesen",
           "Platz zum Arbeiten", "Video", "Buch", "Ihr Material", "Seite {n}"),
    "it": ("Edizione per l’insegnante", "Scheda per lo studente", "Alla fine, gli studenti sapranno", "Alla fine, saprai", "{n} minuti, sezione per sezione",
           "Barre scure: attività. Barre chiare: lettura e spiegazione.", "Prima di iniziare", "Che cosa è stato verificato",
           "{n} affermazioni verificate ({date}): {good} confermate o ben note", "{n} segnalate", "I fatti non sono ancora stati verificati. Controllali prima della lezione.",
           "Il testo è stato modificato dopo la verifica.", "Sono state trovate poche fonti affidabili. Controlla i fatti con attenzione.",
           "Suggerimenti ancora aperti in Lectern: {n}. Importanti: {k}.", "Fonti", "Consultate: {date}. I codici nel testo rimandano qui.", "Per approfondire",
           "Lavora qui", "Video", "Libro", "Il tuo materiale", "pagina {n}"),
    "id": ("Edisi guru", "Lembar siswa", "Di akhir pelajaran, siswa dapat", "Di akhir pelajaran, kamu dapat", "{n} menit, bagian demi bagian",
           "Batang gelap untuk kegiatan. Batang terang untuk membaca dan penjelasan.", "Sebelum mulai", "Yang sudah diperiksa",
           "{n} pernyataan diperiksa ({date}): {good} didukung atau sudah mapan", "{n} ditandai", "Fakta belum diperiksa. Periksa sebelum mengajar.",
           "Teks diubah setelah pemeriksaan.", "Hanya sedikit sumber tepercaya ditemukan. Periksa fakta dengan lebih teliti.",
           "Saran yang masih terbuka di Lectern: {n}. Penting: {k}.", "Sumber", "Dibaca: {date}. Kode kecil dalam teks merujuk ke sini.", "Bacaan lanjutan",
           "Kerjakan di sini", "Video", "Buku", "Materi Anda", "halaman {n}"),
    "tr": ("Öğretmen baskısı", "Öğrenci çalışma kâğıdı", "Ders sonunda öğrenciler şunu yapabilir:", "Ders sonunda şunu yapabilirsin:", "{n} dakika, bölüm bölüm",
           "Koyu çubuklar etkinlik, açık çubuklar okuma ve anlatım içindir.", "Başlamadan önce", "Neler kontrol edildi",
           "{n} iddia kontrol edildi ({date}): {good} tanesi doğrulandı veya yerleşik bilgi", "{n} tanesi işaretlendi", "Bilgiler henüz kontrol edilmedi. Dersten önce kontrol edin.",
           "Metin kontrolden sonra değiştirildi.", "Az sayıda güvenilir kaynak bulundu. Bilgileri dikkatle kontrol edin.",
           "Lectern’de açık öneriler: {n}. Önemli: {k}.", "Kaynaklar", "Okunma: {date}. Metindeki kodlar buraya işaret eder.", "Ek okuma",
           "Burada çalış", "Video", "Kitap", "Sizin materyaliniz", "sayfa {n}"),
    "vi": ("Bản dành cho giáo viên", "Phiếu học sinh", "Cuối bài, học sinh có thể", "Cuối bài, em có thể", "{n} phút, từng phần",
           "Thanh đậm là hoạt động. Thanh nhạt là đọc và giải thích.", "Trước khi bắt đầu", "Những gì đã được kiểm tra",
           "Đã kiểm tra {n} nhận định ({date}): {good} có nguồn hoặc đã được công nhận", "{n} bị đánh dấu", "Dữ kiện chưa được kiểm tra. Hãy kiểm tra trước khi dạy.",
           "Văn bản đã được sửa sau khi kiểm tra.", "Tìm thấy ít nguồn đáng tin cậy. Hãy kiểm tra dữ kiện thật kỹ.",
           "Gợi ý còn mở trong Lectern: {n}. Quan trọng: {k}.", "Nguồn", "Đã đọc: {date}. Các mã nhỏ trong bài chỉ đến đây.", "Đọc thêm",
           "Làm bài ở đây", "Video", "Sách", "Tài liệu của bạn", "trang {n}"),
    "sw": ("Toleo la mwalimu", "Karatasi ya mwanafunzi", "Mwishoni, wanafunzi wataweza", "Mwishoni, utaweza", "Dakika {n}, sehemu kwa sehemu",
           "Pau nyeusi ni za vitendo. Pau hafifu ni za kusoma na kueleza.", "Kabla ya kuanza", "Kilichokaguliwa",
           "Madai {n} yamekaguliwa ({date}): {good} yana ushahidi au yanakubalika", "{n} yametiwa alama", "Ukweli bado haujakaguliwa. Kagua kabla ya kufundisha.",
           "Maandishi yamebadilishwa baada ya ukaguzi.", "Vyanzo vichache vya kuaminika vimepatikana. Kagua ukweli kwa makini.",
           "Mapendekezo yaliyobaki katika Lectern: {n}. Muhimu: {k}.", "Vyanzo", "Vilisomwa: {date}. Alama ndogo katika maandishi zinaelekeza hapa.", "Kusoma zaidi",
           "Fanya kazi hapa", "Video", "Kitabu", "Nyenzo zako", "ukurasa {n}"),
    "ru": ("Для учителя", "Для ученика", "К концу урока ученики смогут", "К концу урока ты сможешь", "{n} минут по разделам",
           "Тёмные полосы — практика. Светлые — чтение и объяснение.", "Перед началом", "Что проверено",
           "Проверено утверждений: {n} ({date}). Подтверждены или общеизвестны: {good}", "отмечено: {n}", "Факты ещё не проверены. Проверьте их до урока.",
           "Текст изменён после проверки.", "Найдено мало надёжных источников. Проверьте факты особенно внимательно.",
           "Открытых замечаний в Lectern: {n}. Важных: {k}.", "Источники", "Прочитано: {date}. На них указывают коды в тексте.", "Что ещё почитать",
           "Место для работы", "Видео", "Книга", "Ваш материал", "с. {n}"),
    "uk": ("Для вчителя", "Для учня", "Наприкінці уроку учні зможуть", "Наприкінці уроку ти зможеш", "{n} хвилин за розділами",
           "Темні смуги — практика. Світлі — читання й пояснення.", "Перед початком", "Що перевірено",
           "Перевірено тверджень: {n} ({date}). Підтверджені або загальновідомі: {good}", "позначено: {n}", "Факти ще не перевірено. Перевірте їх до уроку.",
           "Текст змінено після перевірки.", "Знайдено мало надійних джерел. Перевірте факти особливо уважно.",
           "Відкритих зауважень у Lectern: {n}. Важливих: {k}.", "Джерела", "Прочитано: {date}. На них вказують коди в тексті.", "Що ще почитати",
           "Місце для роботи", "Відео", "Книга", "Ваш матеріал", "с. {n}"),
}
WORDS = {code: dict(zip(KEYS, row, strict=True)) for code, row in _ROWS.items()}


def words(language: str | None) -> dict[str, str]:
    return WORDS.get(language or "en", WORDS["en"])


# Headings that open an answer section, in every language Lectern writes.
ANSWERS = re.compile(
    r"\b(answers?|solutions?|respuestas?|soluci[oó]n(?:es)?|r[eé]ponses?|corrig[eé]s?|respostas?|gabarito|solu[cç][oõ]es|antwort(?:en)?|l[oö]sung(?:en)?|risposte?|soluzion[ei]"
    r"|jawaban|cevap(?:lar[ıi]?|\s+anahtar[ıi])?|yan[ıi]tlar|đáp án|trả lời|lời giải|majibu|ответы?|решени[ея]|відповід[ьі]|розв[’']яз)", re.I)
