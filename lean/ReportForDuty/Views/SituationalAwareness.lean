import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Algebra.Order.Field.Basic
import Mathlib.Data.Rat.Defs

/-!
# Situational Awareness: the timeline argument, checked

Leopold Aschenbrenner, *Situational Awareness: The Decade Ahead* (June 2024).
Chapter I:  https://situational-awareness.ai/from-gpt-4-to-agi/
Chapter II: https://situational-awareness.ai/from-agi-to-superintelligence/

The essay's dates come from an argument with numbers in it. This file states the numbers as
the essay gives them and proves what follows from them. Lean checks the steps, not the
premises: each premise is either a definition carrying the essay's figure, with the passage
it comes from, or a hypothesis of a theorem, so you can see exactly which conclusions use it.

What this shows that reading the essay does not:

* `trend_short_of_jump`: the trend lines the essay cites (0.5 + 0.5 OOMs a year) give 4 OOMs
  by 2027, half an OOM short of the smallest size it gives for the GPT-2 to GPT-4 jump. The
  best guess of ~5 OOMs needs faster-than-trend growth.
* `unhobbling_needed_at_low_end`: at the low end of the essay's own range for 2027, the date
  rests on "unhobbling" being worth 1.5 to 3 OOMs, a quantity the essay never puts a number on.
* `bridge_is_needed`: no amount of compute implies the conclusion without the premise that
  the same size of jump buys the same qualitative gain again. Someone can accept every number
  in the essay and still reject the date; this is the step to argue about.
* `amdahl_bound`: the tenfold speedup behind "a decade of algorithmic progress in a year"
  is impossible if more than a tenth of research is held up by compute for experiments.
* `measured_clears_smallest_jump`: at the rates measured since (Epoch AI), the four years to
  2027 give about 40,000x, more than the smallest past jump and less than the best guess.

Unit: orders of magnitude (OOMs, factors of ten) of *effective compute*, meaning physical
compute multiplied by algorithmic efficiency. Numbers are rationals, so every step is exact.
-/

namespace ReportForDuty.Views.SituationalAwareness

/-! ## The essay's figures -/

/-- "Tracing trendlines in compute (~0.5 orders of magnitude or OOMs/year), algorithmic
efficiencies (~0.5 OOMs/year), and “unhobbling” gains (from chatbot to agent), we should
expect another preschooler-to-high-schooler-sized qualitative jump by 2027." (chapter I) -/
def computePerYear : ℚ := 1 / 2

/-- Algorithmic efficiency, OOMs a year: the same passage, and chapter II: "the existing
trendlines of algorithmic progress (currently at ~0.5 OOMs/year)". -/
def algorithmsPerYear : ℚ := 1 / 2

/-- "GPT-2 to GPT-4 was roughly a 4.5–6 OOM base effective compute scaleup (physical compute
and algorithmic efficiencies), plus major “unhobbling” gains (from base model to chatbot)."
(chapter I) -/
def jumpLow : ℚ := 9 / 2

/-- The top of the same range. -/
def jumpHigh : ℚ := 6

/-- "In the subsequent 4 years, we should expect 3–6 OOMs of base effective compute scaleup
(physical compute and algorithmic efficiencies)—with perhaps a best guess of ~5 OOMs—plus
step-changes in utility and applications unlocked by “unhobbling”" (chapter I) -/
def nextLow : ℚ := 3

/-- The best guess from the same passage; the essay also writes it as "~100,000x". -/
def nextBest : ℚ := 5

/-- The top of the same range. -/
def nextHigh : ℚ := 6

/-- Base effective compute gained over `years` at the given rates (OOMs a year). -/
def gained (compute algorithms years : ℚ) : ℚ := (compute + algorithms) * years

/-! ## What follows from the figures alone -/

/-- Straight trend lines for the four years after GPT-4 (2023 to 2027) give 4 OOMs. -/
theorem trend_four_years : gained computePerYear algorithmsPerYear 4 = 4 := by
  norm_num [gained, computePerYear, algorithmsPerYear]

/-- Those 4 OOMs fall half an OOM short of the smallest size the essay gives for the GPT-2 to
GPT-4 jump. The trend lines alone do not deliver "another GPT-2-to-GPT-4-sized jump" in base
effective compute. -/
theorem trend_short_of_jump : gained computePerYear algorithmsPerYear 4 < jumpLow := by
  norm_num [gained, computePerYear, algorithmsPerYear, jumpLow]

/-- The best guess, 5 OOMs, is at least the smallest past jump and short of the largest. -/
theorem best_guess_between : jumpLow ≤ nextBest ∧ nextBest < jumpHigh := by
  norm_num [jumpLow, nextBest, jumpHigh]

/-- The best guess is above the trend lines: it assumes 1.25 OOMs a year, not 1. -/
theorem best_guess_needs_faster_growth : gained computePerYear algorithmsPerYear 4 < nextBest ∧
    gained (5 / 8) (5 / 8) 4 = nextBest := by
  norm_num [gained, computePerYear, algorithmsPerYear, nextBest]

/-- To match even the smallest past jump in base compute by 2027, combined growth must be at
least 1.125 OOMs a year (about 13x a year). -/
theorem rate_needed (c a : ℚ) : jumpLow ≤ gained c a 4 ↔ 9 / 8 ≤ c + a := by
  unfold gained jumpLow
  constructor <;> intro h <;> linarith

/-- At the low end of the essay's range for 2027 (3 OOMs), "unhobbling" has to be worth at
least 1.5 OOMs of effective compute to reach the smallest past jump, and 3 OOMs to reach the
largest. The essay gives no figure for unhobbling in OOMs. -/
theorem unhobbling_needed_at_low_end (u : ℚ) :
    (jumpLow ≤ nextLow + u ↔ 3 / 2 ≤ u) ∧ (jumpHigh ≤ nextLow + u ↔ 3 ≤ u) := by
  unfold jumpLow jumpHigh nextLow
  refine ⟨⟨fun h => ?_, fun h => ?_⟩, ⟨fun h => ?_, fun h => ?_⟩⟩ <;> linarith

/-! ## The bridge from compute to capability

The step from "another jump of this size" to "able to do the work of an AI researcher/engineer"
is not arithmetic. It is the premise that the same size of jump buys the same size of
qualitative gain (in the essay, "~preschooler to ~smart high-schooler"), applied once more from
GPT-4. It is stated here as a hypothesis about an unspecified property `ResearcherLevel g`:
"g OOMs of effective compute past GPT-4 are enough to do the work of an AI researcher". -/

/-- The essay's conclusion, from its premises: if the scaleup by 2027 is at least the past jump,
and any scaleup that large reaches researcher level, then the scaleup by 2027 reaches it. -/
theorem researcher_level_by_2027 (ResearcherLevel : ℚ → Prop) (g : ℚ)
    (scaleup : jumpLow ≤ g) (bridge : ∀ x, jumpLow ≤ x → ResearcherLevel x) :
    ResearcherLevel g :=
  bridge g scaleup

/-- With the essay's best guess for the scaleup, the bridge alone gives the conclusion. -/
theorem researcher_level_at_best_guess (ResearcherLevel : ℚ → Prop)
    (bridge : ∀ x, jumpLow ≤ x → ResearcherLevel x) : ResearcherLevel nextBest :=
  bridge nextBest best_guess_between.1

/-- Without the bridge, no amount of compute implies the conclusion: under some reading of
`ResearcherLevel` every figure above holds and the conclusion fails. So critics who doubt that
GPT-4 is a "smart high-schooler", or that more scale keeps buying reasoning, can accept every
number in the essay and still reject its date. -/
theorem bridge_is_needed :
    ¬ ∀ (ResearcherLevel : ℚ → Prop) (g : ℚ), jumpLow ≤ g → ResearcherLevel g := by
  intro h
  exact h (fun _ => False) jumpLow le_rfl

/-! ## Chapter II: the intelligence explosion -/

/-- "Hundreds of millions of AGIs could automate AI research, compressing a decade of
algorithmic progress (5+ OOMs) into ≤1 year." At ~0.5 OOMs a year, a decade is 5 OOMs. -/
theorem decade_is_five : algorithmsPerYear * 10 = 5 := by
  norm_num [algorithmsPerYear]

/-- Doing a decade's 5 OOMs in one year takes exactly the tenfold speedup the essay names:
"A 10x acceleration from a million times more research effort, which seems conservative if
anything. That would be 5+ OOMs right there." -/
theorem decade_in_a_year (speedup : ℚ) : 5 ≤ algorithmsPerYear * speedup ↔ 10 ≤ speedup := by
  unfold algorithmsPerYear
  constructor <;> intro h <;> linarith

/-- The essay names compute for experiments as a bottleneck ("Limited compute for experiments")
and argues it will not bind. Amdahl's law says why it matters: if a fraction `f` of the work of
research waits on experiments that do not speed up, and the rest speeds up `s` times, the
overall speedup `1 / (f + (1 - f) / s)` can never exceed `1 / f`. -/
theorem amdahl_bound (f s : ℚ) (hf : 0 < f) (hf1 : f ≤ 1) (hs : 1 ≤ s) :
    1 / (f + (1 - f) / s) ≤ 1 / f := by
  apply one_div_le_one_div_of_le hf
  have : 0 ≤ (1 - f) / s := div_nonneg (by linarith) (by linarith)
  linarith

/-- So the tenfold speedup requires that no more than a tenth of research waits on compute for
experiments, however many automated researchers there are. -/
theorem tenfold_needs_small_bottleneck (f s : ℚ) (hf : 0 < f) (hf1 : f ≤ 1) (hs : 1 ≤ s)
    (h : 10 ≤ 1 / (f + (1 - f) / s)) : f ≤ 1 / 10 := by
  have h2 : 10 ≤ 1 / f := le_trans h (amdahl_bound f s hf hf1 hs)
  rw [le_div_iff₀ hf] at h2
  linarith

/-! ## The trends as measured since

Epoch AI's trends page (November 2026): "Training compute for frontier language models has been
growing at 0.7 OOMs per year since 2020", about 5x a year (90% interval 4x to 6x).
https://epoch.ai/trends
Epoch AI (March 2024): "the level of compute needed to achieve a given level of performance has
halved roughly every 8 months, with a 95% confidence interval of 5 to 14 months."
https://epoch.ai/blog/algorithmic-progress-in-language-models

Over the four years from GPT-4 to the end of 2027 that is 5^4 from compute and six halvings of eight
months from algorithms. The theorems work in factors rather than OOMs, so they need no logarithms:
a factor is at least 10^4.5 exactly when its square is at least 10^9. -/

/-- Four years at the measured central rates: 5⁴ · 2⁶ = 40,000x. -/
theorem measured_four_years : (5 : ℕ) ^ 4 * 2 ^ 6 = 40000 := by
  norm_num

/-- 40,000x clears the smallest past jump, 10^4.5 (about 31,623x)... -/
theorem measured_clears_smallest_jump : (10 : ℕ) ^ 9 ≤ (5 ^ 4 * 2 ^ 6) ^ 2 := by
  norm_num

/-- ...and falls short of the essay's best guess, ~100,000x. -/
theorem measured_short_of_best_guess : (5 : ℕ) ^ 4 * 2 ^ 6 < 10 ^ 5 := by
  norm_num

/-- At the slow ends of Epoch's intervals (4x a year; halving every 14 months, so fewer than four
halvings in 48 months) four years give less than 4⁴ · 2⁴ = 4,096x, short of the smallest past jump. -/
theorem slow_end_short_of_jump : ((4 : ℕ) ^ 4 * 2 ^ 4) ^ 2 < 10 ^ 9 := by
  norm_num

/-- At the fast ends (6x a year; halving every 5 months, so more than nine halvings) they give more
than 6⁴ · 2⁹ = 663,552x, beyond the best guess. The measured uncertainty spans the essay's own range of
3 to 6 OOMs, so the data so far neither confirms nor rules out its 2027 scaleup. -/
theorem fast_end_beyond_best_guess : (10 : ℕ) ^ 5 < 6 ^ 4 * 2 ^ 9 := by
  norm_num

end ReportForDuty.Views.SituationalAwareness
