import type { BallEvent, LanguageCode } from "../types";

/**
 * Zero-cost client-side localized broadcast commentary generator.
 * Keeps WS commentary in English and translates instantly from structured ball JSON
 * when Hinglish or Hindi is selected — zero extra LLM quota consumed.
 */
export function getLocalizedCommentary(
  ball: BallEvent,
  language: LanguageCode
): string | null {
  if (language === "en") {
    return ball.commentary;
  }

  const overLabel = `${ball.over_number}.${ball.ball_in_over}`;
  const score = `${ball.total_runs}/${ball.total_wickets}`;
  const variant = ball.seq % 2;

  if (language === "hinglish") {
    if (ball.is_wicket) {
      const wt = ball.wicket_type ?? "out";
      return variant === 0
        ? `${overLabel}: WICKET! ${ball.bowler} ne ${ball.batter} ko bheja pavillion (${wt})! Score ${score}.`
        : `${overLabel}: Bada jhatka! ${ball.batter} out (${wt}) ${ball.bowler} ki ball pe. Ab score ${score}.`;
    }
    if (ball.extra_type === "wide") {
      return `${overLabel}: Wide ball! ${ball.bowler} ki line se bahar, +${ball.extras} extra run. Score ${score}.`;
    }
    if (ball.extra_type === "noball") {
      return `${overLabel}: NO-BALL! ${ball.bowler} ne overstep kiya, ${ball.runs_off_bat} bat se (+${ball.extras} extra). Score ${score}.`;
    }
    if (ball.runs_off_bat === 6) {
      return variant === 0
        ? `${overLabel}: CHHAKKA! ${ball.batter} ne ${ball.bowler} ko seedha stadium ke bahar bheja! Score ${score}.`
        : `${overLabel}: Kamaal ka shot! ${ball.batter} ke bat se shaandar 6 run! Ab score ${score}.`;
    }
    if (ball.runs_off_bat === 4) {
      return variant === 0
        ? `${overLabel}: CHAUKA! ${ball.batter} ne gap dhoondh ke boundary maar di! Score ${score}.`
        : `${overLabel}: Shaandar timing ${ball.batter} ki, ${ball.bowler} pe 4 run! Total ${score}.`;
    }
    if (ball.runs_off_bat === 0 && ball.extras === 0) {
      return `${overLabel}: Dot ball! ${ball.bowler} ki tight line, ${ball.batter} ne defence kiya. Score ${score}.`;
    }
    const total = ball.runs_off_bat + ball.extras;
    return `${overLabel}: ${ball.batter} ne ${ball.bowler} pe ${total} run joda, scoreboard chal raha hai. Score ${score}.`;
  }

  // Hindi (Devanagari)
  if (ball.is_wicket) {
    const wt = ball.wicket_type ?? "आउट";
    return variant === 0
      ? `${overLabel}: विकेट! ${ball.bowler} ने ${ball.batter} को आउट किया (${wt})। स्कोर ${score}।`
      : `${overLabel}: बड़ा झटका! ${ball.batter} पवेलियन लौटे (${wt})। अब स्कोर ${score}।`;
  }
  if (ball.extra_type === "wide") {
    return `${overLabel}: वाइड गेंद! ${ball.bowler} लाइन से बाहर, +${ball.extras} एक्स्ट्रा। स्कोर ${score}।`;
  }
  if (ball.extra_type === "noball") {
    return `${overLabel}: नो-बॉल! ${ball.bowler} ने ओवरस्टेप किया, बल्ले से ${ball.runs_off_bat} (+${ball.extras} एक्स्ट्रा)। स्कोर ${score}।`;
  }
  if (ball.runs_off_bat === 6) {
    return variant === 0
      ? `${overLabel}: छक्का! ${ball.batter} ने ${ball.bowler} की गेंद को सीधे सीमा रेखा के पार पहुँचाया! स्कोर ${score}।`
      : `${overLabel}: शानदार शॉट! ${ball.batter} के बल्ले से लंबा 6 रन! स्कोर ${score}।`;
  }
  if (ball.runs_off_bat === 4) {
    return variant === 0
      ? `${overLabel}: चौका! ${ball.batter} ने ${ball.bowler} के खिलाफ गेंद को बाउंड्री पार भेजा। स्कोर ${score}।`
      : `${overLabel}: बेहतरीन टाइमिंग ${ball.batter} की, शानदार 4 रन! कुल स्कोर ${score}।`;
  }
  if (ball.runs_off_bat === 0 && ball.extras === 0) {
    return `${overLabel}: डॉट बॉल! ${ball.bowler} की सटीक लाइन, ${ball.batter} कोई रन नहीं ले पाए। स्कोर ${score}।`;
  }
  const total = ball.runs_off_bat + ball.extras;
  return `${overLabel}: ${ball.batter} ने ${ball.bowler} की गेंद पर ${total} रन लिया। स्कोर ${score}।`;
}
