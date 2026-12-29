/** What the class reads on the projector, in the lesson's language. The teacher's own buttons stay in English. */
import { fill } from './join/words'

const KEYS = ['scan', 'answered', 'find', 'explain', 'listen', 'ask', 'again', 'done'] as const
type Board = Record<(typeof KEYS)[number], string>
const ROWS: Record<string, string[]> = {
  en: ['Scan the code, or go to', '{n} answered', 'Find the phone with your number', 'Explain your question. Give the reason.', 'Listen while yours is explained.', 'Unsure? Ask “how do you know?”', 'Now answer yours once more', '{n} of {all} done'],
  es: ['Escanea el código o entra en', '{n} han respondido', 'Busca el teléfono con tu número', 'Explica tu pregunta. Da la razón.', 'Escucha mientras te explican la tuya.', '¿Dudas? Pregunta: «¿cómo lo sabes?»', 'Ahora responde la tuya otra vez', '{n} de {all} listos'],
  fr: ['Scanne le code ou va sur', '{n} ont répondu', 'Trouve le téléphone qui a ton numéro', 'Explique ta question. Donne la raison.', 'Écoute pendant qu’on t’explique la tienne.', 'Un doute ? Demande : « comment le sais-tu ? »', 'Réponds encore une fois à la tienne', '{n} sur {all} ont fini'],
  pt: ['Escaneie o código ou acesse', '{n} responderam', 'Encontre o celular com o seu número', 'Explique a sua pergunta. Diga o motivo.', 'Ouça enquanto explicam a sua.', 'Em dúvida? Pergunte: “como você sabe?”', 'Agora responda a sua mais uma vez', '{n} de {all} prontos'],
  de: ['Scanne den Code oder öffne', '{n} haben geantwortet', 'Finde das Handy mit deiner Nummer', 'Erkläre deine Frage. Nenne den Grund.', 'Hör zu, während dir deine erklärt wird.', 'Unsicher? Frag: „Woher weißt du das?“', 'Beantworte deine jetzt noch einmal', '{n} von {all} fertig'],
  it: ['Inquadra il codice o vai su', '{n} hanno risposto', 'Trova il telefono con il tuo numero', 'Spiega la tua domanda. Di’ il perché.', 'Ascolta mentre ti spiegano la tua.', 'Hai dubbi? Chiedi: «come lo sai?»', 'Ora rispondi di nuovo alla tua', '{n} su {all} pronti'],
  id: ['Pindai kode atau buka', '{n} sudah menjawab', 'Temukan ponsel dengan nomormu', 'Jelaskan soalmu. Sebutkan alasannya.', 'Dengarkan saat soalmu dijelaskan.', 'Ragu? Tanyakan “dari mana kamu tahu?”', 'Sekarang jawab soalmu sekali lagi', '{n} dari {all} selesai'],
  tr: ['Kodu tara ya da şu adrese git', '{n} kişi yanıtladı', 'Numaran olan telefonu bul', 'Sorunu anlat. Nedenini söyle.', 'Seninki anlatılırken dinle.', 'Emin değil misin? “Nereden biliyorsun?” diye sor.', 'Şimdi seninkini bir kez daha yanıtla', '{all} kişiden {n} kişi bitirdi'],
  vi: ['Quét mã hoặc vào', '{n} em đã trả lời', 'Tìm điện thoại có cùng số với em', 'Giải thích câu của em. Nêu lý do.', 'Lắng nghe khi bạn giải thích câu của em.', 'Chưa chắc? Hãy hỏi “sao bạn biết?”', 'Bây giờ trả lời lại câu của em', '{n} trên {all} đã xong'],
  sw: ['Skani msimbo au nenda', '{n} wamejibu', 'Tafuta simu yenye namba yako', 'Eleza swali lako. Toa sababu.', 'Sikiliza unapoelezwa lako.', 'Huna uhakika? Uliza “unajuaje?”', 'Sasa jibu lako mara moja tena', '{n} kati ya {all} wamemaliza'],
  ru: ['Отсканируй код или открой', 'Ответили: {n}', 'Найди телефон с твоим номером', 'Объясни свой вопрос. Назови причину.', 'Слушай, пока объясняют твой.', 'Сомневаешься? Спроси: «Откуда ты знаешь?»', 'Теперь ответь на свой ещё раз', 'Готово: {n} из {all}'],
  uk: ['Відскануй код або відкрий', 'Відповіли: {n}', 'Знайди телефон із твоїм номером', 'Поясни своє питання. Назви причину.', 'Слухай, поки пояснюють твоє.', 'Сумніваєшся? Запитай: «Звідки ти знаєш?»', 'Тепер дай відповідь на своє ще раз', 'Готово: {n} з {all}'],
  hi: ['कोड स्कैन करें या यहाँ जाएँ', '{n} ने उत्तर दिए', 'अपने नंबर वाला फ़ोन ढूँढें', 'अपना प्रश्न समझाएँ। कारण बताएँ।', 'जब आपका प्रश्न समझाया जाए, ध्यान से सुनें।', 'शक है? पूछें, “तुम्हें कैसे पता?”', 'अब अपने प्रश्न का एक बार फिर उत्तर दें', '{all} में से {n} ने पूरा किया'],
  ar: ['امسح الرمز أو انتقل إلى', 'أجاب {n}', 'ابحث عن الهاتف الذي يحمل رقمك', 'اشرح سؤالك واذكر السبب.', 'استمع بينما يُشرح لك سؤالك.', 'غير متأكد؟ اسأل: «كيف عرفت؟»', 'أجب الآن عن سؤالك مرة أخرى', 'انتهى {n} من {all}'],
  zh: ['扫描二维码，或打开', '已有 {n} 人作答', '找到显示你号码的手机', '讲解你的题目，说出理由。', '听同伴讲解你的那道题。', '不确定？问一句：“你怎么知道的？”', '现在再回答一次你的那道题', '{all} 人中 {n} 人完成'],
}
export function boardWords(language: string): Board {
  const row = ROWS[language] ?? ROWS.en
  return Object.fromEntries(KEYS.map((k, i) => [k, row[i]])) as Board
}
export { fill }
