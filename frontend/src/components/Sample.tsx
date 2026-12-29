import { SAMPLE_QUIZ, SAMPLE_RESULTS } from '../sample'
import { GoLink } from '../fx/go'
import { Results } from './class/Results'

/** The real Results screen, fed made-up numbers and labelled as such. */
export function Sample() {
  return (
    <div className="sample">
      <Results quiz={SAMPLE_QUIZ} r={SAMPLE_RESULTS} sample />
      <div className="grid"><div className="stage-go wide-go">
        <GoLink to="/new" className="btn primary large">Write your own lesson</GoLink>
      </div></div>
    </div>
  )
}
