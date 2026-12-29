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
