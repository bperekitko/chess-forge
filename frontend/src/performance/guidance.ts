const exercises = {
  tactics: {
    name: "Tactical warm-up",
    id: "a4713d26-e485-4b6a-9b76-856e6ec747ca",
  },
  endgame: {
    name: "Endgame practice",
    id: "a8c3572c-810b-4ddc-b9e2-12144c7540f7",
  },
} as const;

export interface Guidance {
  meaning: string;
  hypotheses: string;
  practice: string;
  method: string;
  exercise: keyof typeof exercises;
}

export const guidance = {
  loss: {
    meaning:
      "How much expected score your moves give away on average. Lower loss is preferable in comparable positions.",
    hypotheses:
      "A missed reply, a loose piece or a line stopped one move too early could explain a costly decision.",
    practice:
      "Replay a costly position before checking the engine. Calculate your candidate moves through the opponent’s strongest reply.",
    method:
      "Mean positive drop in player-relative engine expectation across eligible before-and-after pairs, including zero-loss moves. Engine expectation describes the position.",
    exercise: "tactics",
  },
  preliminary_major: {
    meaning:
      "How often eligible moves received a Mistake or Blunder label. A lower share is preferable in comparable games.",
    hypotheses:
      "An overlooked forcing reply or a tactical threat may explain individual errors.",
    practice:
      "Before committing to a puzzle move, check the opponent’s checks, captures and direct threats.",
    method:
      "Preliminary Mistake and Blunder labels divided by eligible classified decisions. Targeted verification has a separate sample.",
    exercise: "tactics",
  },
  concentration: {
    meaning:
      "Shows whether a few decisions account for much of the observed loss. The share has no preferred direction on its own.",
    hypotheses:
      "One missed tactic can dominate the total in an otherwise steady game.",
    practice:
      "Start with the highest-loss moves. Write down the reply you expected and compare it with the strongest reply.",
    method:
      "Share of total expected loss from the highest-loss 10% of eligible decisions, rounded up to whole moves. Unavailable when total loss is zero.",
    exercise: "tactics",
  },
  converted: {
    meaning:
      "How often an advantageous position led to a win. Higher conversion is desirable within comparable opportunities.",
    hypotheses:
      "Counterplay, a premature exchange or a difficult winning endgame may explain an unconverted advantage.",
    practice:
      "Replay a winning position from both sides. Identify the opponent’s counterplay before choosing a simplification.",
    method:
      "Wins among games with a known result after the first established position with at least 80% engine expectation.",
    exercise: "endgame",
  },
  recovered: {
    meaning:
      "How often a disadvantaged position returned to at least an even engine expectation. More recoveries are favorable within comparable opportunities.",
    hypotheses:
      "A forcing defensive resource, practical counterplay or an opponent’s mistake could contribute.",
    practice:
      "Replay a difficult position and compare an active defense with a passive one. In endgames, work out a drawing setup.",
    method:
      "Recoveries to at least 50% expectation after a first established position at or below 20%. Gaps can leave outcomes unknown.",
    exercise: "endgame",
  },
  missed: {
    meaning:
      "How often an eligible opportunity was followed by a significant drop. Fewer misses are preferable in comparable positions.",
    hypotheses:
      "The strongest forcing move may be easy to overlook when a safe move already looks good.",
    practice:
      "In puzzle positions, list forcing candidates before calculating. Revisit missed opportunities and look for the move that preserves the advantage.",
    method:
      "Losses of at least 10 expectation points from eligible decisions starting at 65% expectation or higher, divided by opportunities with known outcomes.",
    exercise: "tactics",
  },
  score: {
    meaning:
      "Points earned as a share of the points available. Higher scores are preferable against comparable opposition and time controls.",
    hypotheses:
      "Opponent strength, time control or the balance of wins and draws may affect the score.",
    practice:
      "Review a few games against similar opposition. Look for an important decision you can replay from both sides.",
    method:
      "A win counts as one point and a draw as half a point across valid completed results. Mixed game groups are descriptive.",
    exercise: "tactics",
  },
  first_error_rate: {
    meaning:
      "How often the opening included a first significant loss. A lower share is preferable in comparable openings.",
    hypotheses:
      "An unfamiliar move order, an exposed king or an early tactical threat could contribute.",
    practice:
      "Replay the opening up to the first costly decision. Explain the opponent’s threat and calculate a safer continuation.",
    method:
      "Games with a first loss of at least 10 expectation points in the initial opening segment, divided by games whose first-event status can be established.",
    exercise: "tactics",
  },
  first_error_median: {
    meaning:
      "The typical move number of the first significant opening error among games with such an error. Read it alongside how often errors occur.",
    hypotheses:
      "A change in opening choices or game length may shift when the first event appears.",
    practice:
      "Compare the positions just before the first errors. Practice spotting early threats and work out why the move order matters.",
    method:
      "Median full-move number across identifiable first opening errors. The sample excludes games without an identifiable event.",
    exercise: "tactics",
  },
  "phase:endgame:loss": {
    meaning:
      "Average expected score given away per endgame decision. Lower loss is preferable across comparable endgames.",
    hypotheses:
      "King activity, pawn races or an uncertain drawing setup may explain particular losses.",
    practice:
      "Set up an endgame from a supporting game and play both sides. Explain the winning or drawing method before checking it.",
    method:
      "Mean eligible expected-score loss for moves whose starting position is classified as Endgame by the material rule.",
    exercise: "endgame",
  },
  analyzed: {
    meaning:
      "Shows how much of the selected game group has compatible analysis. Coverage provides context for the estimates.",
    hypotheses:
      "Recent imports may still lack completed analysis, or older games may use a different search profile.",
    practice:
      "Use analyzed games to select positions for review. Where analysis is sparse, replay a position and calculate alternatives on the board.",
    method:
      "Counts games with a selected completed run. Eligibility is checked separately for each move and metric.",
    exercise: "tactics",
  },
  snapshot_change: {
    meaning:
      "Shows how the same games changed between two opening positions. A positive change means better observed positions at move 15.",
    hypotheses:
      "Development, king safety or an opponent’s tactical error may affect either position.",
    practice:
      "Replay moves 10–15 and explain both sides’ threats and plans. Calculate where a different move order could matter.",
    method:
      "Mean change in player-relative expectation from after move 10 to after move 15, using games with both positions eligible.",
    exercise: "tactics",
  },
  "time:debit_seconds": {
    meaning:
      "Average decrease recorded on the clock per eligible decision. The useful amount of time depends on the position.",
    hypotheses:
      "Forcing replies may take little time, while unfamiliar positions with several candidates may take longer.",
    practice:
      "Compare a quick and a slow decision from similar positions. Try a short threat check before spending time on longer lines.",
    method:
      "Mean nominal decrease between eligible same-side clock readings. Archive precision, lag and corrections can affect it.",
    exercise: "tactics",
  },
  clock_coverage: {
    meaning:
      "How often the archive has usable clock readings. This describes the data available for review.",
    hypotheses:
      "Missing readings, coarse precision or incomplete game records can reduce coverage.",
    practice:
      "Use games with reliable clocks to review time decisions. Practice checking forcing replies even when no clock data is available.",
    method:
      "Eligible recorded debits divided by recorded player decisions in the supported archive group.",
    exercise: "tactics",
  },
  time_forfeit: {
    meaning:
      "Counts confirmed games lost on time. Compare the rate in similar time controls, since the count also grows with games played.",
    hypotheses:
      "Several lengthy calculations, pressure in an endgame or a difficult defense may leave too little time.",
    practice:
      "Replay a time loss and find where the clock became restrictive. Practice a short threat check before deeper calculation.",
    method:
      "Source-confirmed player time losses among valid completed games with identifiable termination. Clock readings alone cannot confirm a forfeit.",
    exercise: "tactics",
  },
  full_phase_shares: {
    meaning:
      "A phase share would describe how recorded time was divided across the opening, middlegame and endgame. This measure is unavailable.",
    hypotheses:
      "Missing clock readings or uncertain phase assignments can leave the distribution incomplete.",
    practice:
      "Compare individual decisions with reliable readings. Practice familiar endgame positions to make those clock reviews more concrete.",
    method:
      "Full-game phase timing requires reliable clock and phase coverage across the game. It remains outside the approved archive scope.",
    exercise: "endgame",
  },
  clock_contrast: {
    meaning:
      "Compares observed loss on rapid and intermediate decisions. The sign describes the association and gives no preferred playing speed.",
    hypotheses:
      "Forced moves or familiar patterns may be both quicker and easier to play accurately.",
    practice:
      "Compare decisions with similar threats and available replies. Practice recognizing forcing moves before deciding how much time to spend.",
    method:
      "Rapid minus intermediate expected loss, adjusted on shared phase and starting-position groups. This association does not establish a causal effect.",
    exercise: "tactics",
  },
  win: {
    meaning:
      "Higher win share is favorable against comparable opposition and time controls.",
    hypotheses:
      "Opponent strength, starting positions and how often games reach a convertible advantage may affect win share.",
    practice:
      "Replay a win and find where the opponent still had counterplay. Try another continuation from the same position.",
    method:
      "Wins divided by all valid completed source results, independently of engine coverage.",
    exercise: "endgame",
  },
  draw: {
    meaning:
      "A draw can save a difficult position or concede part of an advantage. The draw share has no preferred direction on its own.",
    hypotheses:
      "Repetition, a well-defended endgame or missed winning chances may lead to draws.",
    practice:
      "Review one draw from each side. Identify a reliable drawing method or test a plausible winning attempt.",
    method:
      "Draws divided by all valid completed source results, independently of engine coverage.",
    exercise: "endgame",
  },
  loss_result: {
    meaning:
      "A lower loss share is favorable against comparable opposition and time controls.",
    hypotheses:
      "A tactical slip, an unsuccessful defense or time pressure may explain individual losses.",
    practice:
      "Record the last position where you had a practical alternative and calculate a different defense.",
    method:
      "Losses divided by all valid completed source results, independently of engine coverage.",
    exercise: "tactics",
  },
  rating: {
    meaning:
      "Shows recorded pregame ratings within one pool. A rise within that pool is favorable over time, though short swings are common.",
    hypotheses:
      "Opponent mix, result streaks and rating-system adjustments may influence the sequence.",
    practice:
      "Review representative games from the same pool. Set a process goal such as checking the strongest reply before committing.",
    method:
      "Dated pregame ratings within one compatible group. Endpoint change requires an unambiguous order. These observations have no sampling interval.",
    exercise: "tactics",
  },
} satisfies Record<string, Guidance>;

export type MeasureKey = keyof typeof guidance;

export function linkedExercise(key: MeasureKey) {
  const { name, id } = exercises[guidance[key].exercise];
  return { name, href: `/training?exercise=${id}` };
}
