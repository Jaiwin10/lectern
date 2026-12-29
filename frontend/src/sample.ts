import type { Quiz, QuizResults } from './types'

/** MADE-UP DATA for the sample results page, which is labelled as a sample.
 *  Same shape as the real API, so the page uses the real Results screen. */
export const SAMPLE_QUIZ: Quiz = {
  id: 'sample-2', lesson_id: 'sample', parent_id: 'sample-1', warnings: [], excluded: [], totals: {}, same_group: true, version_id: null, created_at: 0, frozen_at: 1,
  misconceptions: [],
  questions: [
    { id: 'Q1', text: 'Where does most of a tree’s mass come from?', explanation: '', options: [{ key: 'A', text: 'Carbon dioxide and water', correct: true, misconception_id: null }, { key: 'B', text: 'Soil', correct: false, misconception_id: 'soil' }, { key: 'C', text: 'Sunlight', correct: false, misconception_id: null }, { key: 'D', text: 'Fertiliser', correct: false, misconception_id: null }] },
    { id: 'Q2', text: 'A plant gives out oxygen. Which molecule was that oxygen part of?', explanation: '', options: [{ key: 'A', text: 'Carbon dioxide', correct: false, misconception_id: 'oxy' }, { key: 'B', text: 'Water', correct: true, misconception_id: null }, { key: 'C', text: 'Glucose', correct: false, misconception_id: null }, { key: 'D', text: 'Chlorophyll', correct: false, misconception_id: null }] },
    { id: 'Q3', text: 'What do roots take in that a plant can use as food?', explanation: '', options: [{ key: 'A', text: 'Nothing. It makes its own', correct: true, misconception_id: null }, { key: 'B', text: 'Soil', correct: false, misconception_id: 'soil' }, { key: 'C', text: 'Minerals', correct: false, misconception_id: null }, { key: 'D', text: 'Oxygen', correct: false, misconception_id: null }] },
    { id: 'Q4', text: 'A plant is given carbon dioxide with labelled oxygen atoms. Is the oxygen gas it releases labelled?', explanation: '', options: [{ key: 'A', text: 'Yes, all of it', correct: false, misconception_id: 'oxy' }, { key: 'B', text: 'No', correct: true, misconception_id: null }, { key: 'C', text: 'Only at night', correct: false, misconception_id: 'night' }, { key: 'D', text: 'Only half', correct: false, misconception_id: null }] },
    { id: 'Q5', text: 'When do plants respire?', explanation: '', options: [{ key: 'A', text: 'Only at night', correct: false, misconception_id: 'night' }, { key: 'B', text: 'Only in the day', correct: false, misconception_id: null }, { key: 'C', text: 'All the time', correct: true, misconception_id: null }, { key: 'D', text: 'Never', correct: false, misconception_id: null }] },
  ],
}
export const SAMPLE_RESULTS: QuizResults = {
  quiz_id: 'sample-2', respondents: 30, small_group: false, sheets: 30, totals: {}, excluded: [], to_settle: [], duplicates: [],
  counts: {
    Q1: { A: 21, B: 4, C: 3, D: 2, blank: 0 },
    Q2: { A: 9, B: 17, C: 3, D: 1, blank: 0 },
    Q3: { A: 20, B: 5, C: 4, D: 1, blank: 0 },
    Q4: { A: 8, B: 18, C: 3, D: 1, blank: 0 },
    Q5: { A: 2, B: 2, C: 25, D: 1, blank: 0 },
  },
  findings: [
    { misconception_id: 'oxy', text: 'Oxygen comes from carbon dioxide', heading: 'What plants take in', excerpt: 'Plants take in carbon dioxide and give out oxygen.', linked: true, flagged: true, choices: 17, answers: 60, rate: 17 / 60, questions: [{ question_id: 'Q2', options: ['A'], choices: 9, answers: 30, excluded: false }, { question_id: 'Q4', options: ['A'], choices: 8, answers: 30, excluded: false }] },
    { misconception_id: 'soil', text: 'Plants get their food from soil', heading: 'What plants take in', excerpt: 'Roots take in water and minerals from the soil, but these are not food.', linked: true, flagged: false, choices: 9, answers: 60, rate: 9 / 60, questions: [{ question_id: 'Q1', options: ['B'], choices: 4, answers: 30, excluded: false }, { question_id: 'Q3', options: ['B'], choices: 5, answers: 30, excluded: false }] },
    { misconception_id: 'night', text: 'Plants only respire at night', heading: 'Day and night', excerpt: 'Plants respire all the time, day and night.', linked: true, flagged: false, choices: 5, answers: 60, rate: 5 / 60, questions: [{ question_id: 'Q4', options: ['C'], choices: 3, answers: 30, excluded: false }, { question_id: 'Q5', options: ['A'], choices: 2, answers: 30, excluded: false }] },
  ],
  comparison: {
    same_group: true,
    notes: ['Other things can change results too: a different quiz, extra teaching, or who was in class.'],
    rows: [
      { misconception_id: 'oxy', text: 'Oxygen comes from carbon dioxide', repaired: false, before: { choices: 18, answers: 64, rate: 18 / 64 }, after: { choices: 17, answers: 60, rate: 17 / 60 }, change: 17 / 60 - 18 / 64 },
      { misconception_id: 'soil', text: 'Plants get their food from soil', repaired: true, before: { choices: 25, answers: 64, rate: 25 / 64 }, after: { choices: 9, answers: 60, rate: 9 / 60 }, change: 9 / 60 - 25 / 64 },
      { misconception_id: 'night', text: 'Plants only respire at night', repaired: false, before: { choices: 7, answers: 64, rate: 7 / 64 }, after: { choices: 5, answers: 60, rate: 5 / 60 }, change: 5 / 60 - 7 / 64 },
    ],
  },
}

/** Starting points for a new lesson. These only fill in the form. */
export const TOPICS = [
  { short: 'Photosynthesis', title: 'Photosynthesis', objective: 'Explain how plants make glucose from water, carbon dioxide and light.' },
  { short: 'HTTP', title: 'HTTP requests and responses', objective: 'Explain GET and POST methods and distinguish between 2xx, 4xx, and 5xx response status categories.' },
  { short: 'World War I', title: 'Causes of the First World War', objective: 'Compare the long-term and short-term causes of the First World War.' },
  { short: 'Quadratics', title: 'Completing the square', objective: 'Solve quadratic equations by completing the square and explain each step.' },
  { short: 'Supply and demand', title: 'Supply and demand', objective: 'Predict how a shift in supply or demand changes the price of a good.' },
  { short: 'Git branches', title: 'Git branching and merging', objective: 'Create and switch between Git branches, merge a branch into main, and resolve a simple merge conflict.' },
  { short: 'Contract law', title: 'Offer and acceptance', objective: 'Identify whether an offer and an acceptance have formed a contract in a short case.' },
  { short: 'Newton’s third', title: 'Newton’s third law', objective: 'Identify the force pairs acting between two objects in everyday situations.' },
  { short: 'Narrators', title: 'Unreliable narrators', objective: 'Explain how a writer signals that a narrator cannot be trusted, using evidence.' },
  { short: 'Bonding', title: 'Ionic and covalent bonds', objective: 'Compare ionic and covalent bonding and predict which one two elements will form.' },
]

/** The find-the-mistake game on the home page. One line in each has a `fix`. */
export const PASSAGES: { topic: string; lines: { text: string; why: string; fix?: string }[] }[] = [
  {
    topic: 'biology',
    lines: [
      { text: 'Plants make glucose from water and carbon dioxide.', why: 'Those are the two raw materials of photosynthesis.' },
      { text: 'Chlorophyll absorbs mostly red and blue light.', why: 'It reflects much of the green, which is why leaves look green.' },
      { text: 'The oxygen they release comes from the carbon dioxide.', why: 'Light energy splits water, and the oxygen is what is left over.', fix: 'The oxygen they release comes from the water.' },
      { text: 'Plants respire in the day as well as at night.', why: 'Respiration never stops. Photosynthesis is the part that needs light.' },
    ],
  },
  {
    topic: 'history',
    lines: [
      { text: 'Archduke Franz Ferdinand was assassinated in Sarajevo in June 1914.', why: 'It happened on 28 June 1914.' },
      { text: 'Italy entered the First World War in 1914 on Germany’s side.', why: 'Italy was allied to Germany on paper, but stayed out and then joined the other side.', fix: 'Italy stayed neutral in 1914 and joined the Allies in 1915.' },
      { text: 'The United States joined the war in 1917.', why: 'It declared war on Germany in April 1917.' },
      { text: 'The Treaty of Versailles was signed in 1919.', why: 'It was signed on 28 June 1919, five years to the day after the assassination.' },
    ],
  },
  {
    topic: 'computing',
    lines: [
      { text: 'A 404 response means the server could not find what was asked for.', why: 'The 4xx range covers problems with the request.' },
      { text: 'A 500 response points to a fault on the server.', why: 'The 5xx range covers problems on the server’s side.' },
      { text: 'A 201 response means something new was created.', why: 'It is the usual reply to a successful POST that adds something.' },
      { text: 'A GET request is meant to change data on the server.', why: 'GET is defined as safe. Changes belong to methods such as POST, PUT and DELETE.', fix: 'A GET request is meant only to read data.' },
    ],
  },
]
