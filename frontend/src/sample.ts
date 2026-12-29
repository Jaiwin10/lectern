/** MADE-UP DATA. Quizzes and results have no backend yet. This file feeds only the
 *  sample page and the home page, both labelled as samples. Swap it out when
 *  the real endpoints exist. */

export const SAMPLE_RESULTS = {
  lesson: 'Photosynthesis',
  level: 'Grade 9',
  sheets: { first: 32, second: 30 },
  flagged: {
    idea: 'Oxygen comes from carbon dioxide',
    first: { wrong: 18, answers: 64 },
    second: { wrong: 17, answers: 60 },
    questions: 'Question 2: 9 of 30. Question 4: 8 of 30.',
    section: 'What plants take in',
    before: 'Roots take in water and minerals. Leaves take in carbon dioxide through small pores called stomata.',
    passage: 'Plants take in carbon dioxide and give out oxygen.',
    repair: 'Plants split water using light energy, and that is where the oxygen they give out comes from. The carbon dioxide goes into making glucose.',
    starter: [
      ['1 min', 'Ask: when a plant gives out oxygen, which molecule did it come from? Everyone writes one answer.'],
      ['3 min', 'Pairs use counters to split water, then set the oxygen aside before touching the carbon dioxide.'],
      ['1 min', 'Ask the same question again and compare answers.'],
    ],
  },
  others: [
    { idea: 'Plants get their food from soil', first: { wrong: 25, answers: 64 }, second: { wrong: 9, answers: 60 }, note: 'Changed after the repair.' },
    { idea: 'Plants only respire at night', first: { wrong: 7, answers: 64 }, second: { wrong: 5, answers: 60 }, note: 'Below the level that gets flagged.' },
  ],
}

/** Starting points for a new lesson. These only fill in the form. */
export const TOPICS = [
  { subject: 'Biology', title: 'Photosynthesis', objective: 'Explain how plants make glucose from water, carbon dioxide and light.' },
  { subject: 'Computing', title: 'HTTP requests and responses', objective: 'Explain GET and POST methods and distinguish between 2xx, 4xx, and 5xx response status categories.' },
  { subject: 'History', title: 'Causes of the First World War', objective: 'Compare the long-term and short-term causes of the First World War.' },
  { subject: 'Maths', title: 'Completing the square', objective: 'Solve quadratic equations by completing the square and explain each step.' },
  { subject: 'Economics', title: 'Supply and demand', objective: 'Predict how a shift in supply or demand changes the price of a good.' },
  { subject: 'Computing', title: 'Git branching and merging', objective: 'Create and switch between Git branches, merge a branch into main, and resolve a simple merge conflict.' },
  { subject: 'Law', title: 'Offer and acceptance', objective: 'Identify whether an offer and an acceptance have formed a contract in a short case.' },
  { subject: 'Physics', title: 'Newton’s third law', objective: 'Identify the force pairs acting between two objects in everyday situations.' },
  { subject: 'Literature', title: 'Unreliable narrators', objective: 'Explain how a writer signals that a narrator cannot be trusted, using evidence.' },
  { subject: 'Chemistry', title: 'Ionic and covalent bonds', objective: 'Compare ionic and covalent bonding and predict which one two elements will form.' },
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
