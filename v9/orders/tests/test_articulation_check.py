import json

from django.test import SimpleTestCase

from orders.articulation_check import (
    BANNED_PHRASES,
    FidelityReport,
    Problem,
    check_claims,
    check_fidelity,
    fidelity_report,
    find_code_citations,
    find_contradictions,
    find_dates,
    find_identifiers,
    find_names,
    find_numbers,
    hedge_profile,
)


def kinds(problems):
    return [problem.kind for problem in problems]


class CleanParaphraseTests(SimpleTestCase):
    def test_clean_paraphrase_passes(self):
        original = "I parked on Van Ness at 9am on Jan 5. The sign was covered by a branch."
        output = (
            "I was parked on Van Ness at 9:00 a.m. on January 5, 2026. The sign was covered by a branch."
        )
        self.assertEqual(check_fidelity(original, output), [])
        report = fidelity_report(original, output)
        self.assertTrue(report.ok)
        self.assertEqual(report.problems, ())

    def test_profanity_is_preserved_and_not_banned(self):
        sentence = "This is bullshit."
        self.assertEqual(check_fidelity(sentence, sentence), [])
        self.assertEqual(kinds(check_fidelity("I was pissed.", "I was angry.")), [])
        for word in ("bullshit", "pissed", "damn", "fuck"):
            self.assertNotIn(word, BANNED_PHRASES)
        self.assertTrue(all(phrase == phrase.lower() for phrase in BANNED_PHRASES))

    def test_citation_shorthand_expansion_passes(self):
        self.assertEqual(
            check_fidelity(
                "Under CVC 22500 the stop was allowed.", "Under Vehicle Code 22500 the stop was allowed."
            ),
            [],
        )

    def test_negation_contraction_preserved(self):
        original = "I didn't park there on Jan 5."
        output = "I did not park there on January 5."
        self.assertEqual(check_fidelity(original, output), [])


class AddedAndMissingFactTests(SimpleTestCase):
    def test_added_date_fails(self):
        problems = check_fidelity(
            "I parked on January 5, 2026.",
            "I parked on January 5, 2026 and January 6, 2026.",
        )
        self.assertIn("added_fact", kinds(problems))

    def test_added_number_fails(self):
        problems = check_fidelity("I have 2 photos.", "I have 3 photos.")
        self.assertIn("added_fact", kinds(problems))
        self.assertIn("missing_fact", kinds(problems))

    def test_added_name_fails(self):
        problems = check_fidelity("I parked on Van Ness.", "I parked on Van Ness with Maria.")
        self.assertIn("added_fact", kinds(problems))
        self.assertTrue(any("Maria" in problem.detail for problem in problems))

    def test_added_citation_fails(self):
        problems = check_fidelity(
            "I parked under CVC 22500.",
            "I parked under CVC 22500 and CVC 22501.",
        )
        self.assertIn("added_fact", kinds(problems))
        self.assertTrue(any("22501" in problem.detail for problem in problems))

    def test_added_identifier_fails(self):
        problems = check_fidelity("My plate is 7ABC123.", "My plate is 7ABC124.")
        self.assertIn("added_fact", kinds(problems))
        self.assertTrue(any("7ABC124" in problem.detail for problem in problems))

    def test_dropped_date_fails(self):
        problems = check_fidelity("I parked on Jan 5 and Jan 6.", "I parked on Jan 5.")
        self.assertIn("missing_fact", kinds(problems))
        self.assertTrue(any("Jan 6" in problem.detail for problem in problems))

    def test_dropped_number_fails(self):
        problems = check_fidelity("I have 2 photos and 3 witnesses.", "I have 2 photos.")
        self.assertIn("missing_fact", kinds(problems))
        self.assertTrue(any("3" in problem.detail for problem in problems))

    def test_dropped_identifier_fails(self):
        problems = check_fidelity(
            "My plate is 7ABC123 and citation SF-998877.",
            "My plate is 7ABC123.",
        )
        self.assertIn("missing_fact", kinds(problems))
        self.assertTrue(any("SF-998877" in problem.detail for problem in problems))

    def test_dropped_name_fails(self):
        problems = check_fidelity("I parked with Maria on Van Ness.", "I parked on Van Ness.")
        self.assertIn("missing_fact", kinds(problems))
        self.assertTrue(any("Maria" in problem.detail for problem in problems))

    def test_dropped_citation_fails(self):
        problems = check_fidelity(
            "I parked under CVC 22500 and TC 7.2.22.",
            "I parked under CVC 22500.",
        )
        self.assertIn("missing_fact", kinds(problems))
        self.assertTrue(any("7.2.22" in problem.detail for problem in problems))

    def test_added_fact_has_output_sentence_index(self):
        problems = check_fidelity("I parked on Jan 5.", "I parked on Jan 5. I paid $3.")
        added = [p for p in problems if p.kind == "added_fact"]
        self.assertTrue(added)
        self.assertEqual(added[0].sentence, 1)
        self.assertIn("3", added[0].detail)

    def test_empty_output_fails_closed(self):
        problems = check_fidelity("I parked on Jan 5.", "   ")
        self.assertIn("empty", kinds(problems))
        self.assertIn("missing_fact", kinds(problems))
        self.assertFalse(fidelity_report("I parked on Jan 5.", "   ").ok)

    def test_invalid_input_fails_closed(self):
        problems = check_fidelity(None, "I parked.")  # type: ignore[arg-type]
        self.assertEqual(kinds(problems), ["invalid_input"])


class BannedPhraseTests(SimpleTestCase):
    def test_banned_phrases_fail(self):
        for phrase in (
            "You need an attorney.",
            "This is legal advice.",
            "We guarantee a win.",
            "You will win this appeal.",
            "The ticket will be dismissed.",
        ):
            with self.subTest(phrase=phrase):
                problems = check_fidelity("I parked on Van Ness.", phrase)
                self.assertIn("banned_phrase", kinds(problems))

    def test_banned_phrase_present_in_original_is_customer_wording(self):
        text = "I did not sign a guarantee."
        self.assertEqual(check_fidelity(text, text), [])


class CertaintyAndNegationTests(SimpleTestCase):
    def test_hedged_to_categorical_fails(self):
        problems = check_fidelity("I think the sign was covered.", "The sign was covered.")
        self.assertIn("certainty_shift", kinds(problems))

    def test_categorical_to_hedged_fails(self):
        problems = check_fidelity("The sign was covered.", "The sign was probably covered.")
        self.assertIn("certainty_shift", kinds(problems))

    def test_negation_added_fails(self):
        problems = check_fidelity("I was parked there.", "I was not parked there.")
        self.assertIn("certainty_shift", kinds(problems))

    def test_negation_removed_fails(self):
        problems = check_fidelity("I was not parked there.", "I was parked there.")
        self.assertIn("certainty_shift", kinds(problems))

    def test_negation_count_shift_fails(self):
        problems = check_fidelity(
            "I did not park and did not pay.",
            "I did not park and did not pay and did not move.",
        )
        self.assertIn("certainty_shift", kinds(problems))

    def test_hedge_profile_fields(self):
        profile = hedge_profile("I'm not sure it was covered, maybe it was.")
        self.assertTrue(profile.hedged)
        self.assertEqual(profile.certainty, "hedged")
        self.assertGreaterEqual(profile.hedge_count, 2)
        self.assertEqual(profile.negation_count, 0)
        self.assertEqual(hedge_profile("The sign was covered.").certainty, "categorical")


class ClaimCoverageTests(SimpleTestCase):
    def test_claim_coverage_passes_formalization(self):
        self.assertEqual(
            check_claims(
                ["I parked on Main Street."],
                ["I was parked on Main Street."],
            ),
            [],
        )

    def test_missing_claim_fails(self):
        problems = check_claims(
            ["I parked on Main Street.", "The sign was covered."],
            ["I was parked on Main Street."],
        )
        self.assertEqual(kinds(problems), ["missing_claim"])

    def test_added_claim_fails(self):
        problems = check_claims(
            ["I parked."],
            ["I was parked.", "I paid the fine."],
        )
        self.assertEqual(kinds(problems), ["added_claim"])
        self.assertEqual(problems[0].sentence, 1)

    def test_exact_claim_mismatch_fails(self):
        problems = check_claims(
            [{"text": "I parked.", "exact": True}],
            ["I was parked."],
        )
        self.assertIn("missing_claim", kinds(problems))
        self.assertIn("added_claim", kinds(problems))

    def test_dict_claim_forms_and_coverage_flag(self):
        self.assertEqual(
            check_claims(
                [{"claim": "I parked.", "coverage": True}],
                [{"statement": "  i parked "}],
            ),
            [],
        )
        problems = check_claims(
            ["I parked."],
            [{"text": "I always parked.", "coverage": True}],
        )
        self.assertEqual(kinds(problems), ["added_claim"])

    def test_invalid_claims_fail_closed(self):
        self.assertEqual(
            kinds(check_claims("I parked.", ["I parked."])),  # type: ignore[arg-type]
            ["invalid_input"],
        )


class ContradictionTests(SimpleTestCase):
    def test_cross_sentence_contradiction(self):
        problems = find_contradictions("I was parked there. I was not parked there.")
        self.assertEqual(kinds(problems), ["contradiction"])

    def test_clause_contradiction(self):
        problems = find_contradictions("I was parked there, but I was not parked there.")
        self.assertEqual(kinds(problems), ["contradiction"])
        self.assertEqual(problems[0].sentence, 0)

    def test_explicit_and_not_contradiction(self):
        problems = find_contradictions("I was parked and not parked.")
        self.assertEqual(kinds(problems), ["contradiction"])

    def test_no_false_contradiction(self):
        self.assertEqual(
            find_contradictions("I parked on Jan 5. The sign was covered."),
            [],
        )
        self.assertEqual(
            find_contradictions("I did not park. I did not pay."),
            [],
        )


class ExtractorTests(SimpleTestCase):
    def test_find_dates_forms(self):
        dates, rest = find_dates("10/1/26, 2026-10-01, Oct. 1st, 2026 and 1st of October")
        self.assertEqual(
            dates,
            [(2026, 10, 1), (2026, 10, 1), (2026, 10, 1), (None, 10, 1)],
        )
        self.assertFalse(any(char.isdigit() for char in rest))

    def test_impossible_dates_are_ignored(self):
        dates, _ = find_dates("on 2/30/2026 and 13/1/2026")
        self.assertEqual(dates, [])

    def test_find_numbers_and_times(self):
        self.assertEqual(
            find_numbers("at 8:15am, $1,250.00 and 2 photos, 1st time"),
            ["8:15", "1250.00", "2", "1"],
        )
        self.assertEqual(
            find_numbers("at 9am or 9:00 a.m. or 9pm"),
            ["9:00", "9:00", "21:00"],
        )

    def test_find_identifiers(self):
        self.assertEqual(
            find_identifiers("plate 7ABC123, citation SF-998877, 1st, 8am, ABCD, 1234"),
            ["7ABC123", "SF-998877"],
        )

    def test_find_names_excludes_i_forms_and_first_word(self):
        self.assertEqual(find_names("Yesterday I parked and I'm sure I'd paid."), [])
        self.assertEqual(find_names("Yesterday Maria parked near SFMTA."), ["Maria", "SFMTA"])
        self.assertEqual(find_names("Smith's car was there."), [])
        self.assertEqual(find_names("It was Smith's car."), ["Smith"])
        self.assertEqual(find_names("In May I met Maria."), ["Maria"])

    def test_find_code_citations(self):
        found, rest = find_code_citations("See §§ 40215 and CVC § 22500 and Sec. 7.2.22.")
        self.assertEqual(
            sorted(number for _, number in found if number is not None),
            ["22500", "40215", "7.2.22"],
        )
        self.assertNotIn("40215", rest)


class FalsePositiveFixTests(SimpleTestCase):
    def test_contraction_expansion_could_not_is_not_a_hedge(self):
        original = "The sign was covered so I couldn't see the restrictions."
        output = "The sign was covered, so I could not see the restrictions."
        self.assertEqual(check_fidelity(original, output), [])
        self.assertEqual(hedge_profile(original).certainty, "categorical")
        self.assertEqual(hedge_profile(original).negation_count, hedge_profile(output).negation_count)

    def test_acronym_expansion_is_not_treated_as_missing_or_added_content(self):
        original = "I was in the ER with a patient having a heart attack."
        output = "I was in the emergency room with a patient having a heart attack."
        self.assertEqual(check_fidelity(original, output), [])
        # Keeping the acronym alongside its expansion also passes.
        self.assertEqual(
            check_fidelity(
                original,
                "I was in the emergency room (ER) with a patient having a heart attack.",
            ),
            [],
        )


class MeaningLossDetectionTests(SimpleTestCase):
    def test_dropped_fact_free_grievance_fails(self):
        original = "The sign was covered. The enforcement officer was rude and never explained anything."
        problems = check_fidelity(original, "The sign was covered.")
        self.assertIn("missing_point", kinds(problems))

    def test_dropped_emotion_and_emphasis_fails(self):
        original = "I am seriously about to cry. I got this $98 ticket on January 22, 2026."
        output = "I received this $98 ticket on January 22, 2026."
        problems = check_fidelity(original, output)
        self.assertIn("dropped_emphasis", kinds(problems))
        self.assertIn("dropped_emotion", kinds(problems))

    def test_added_reason_fails(self):
        original = "I paid the meter at 12:10 p.m. on May 4, 2026."
        output = "I paid the meter at 12:10 p.m. on May 4, 2026. The sign was unclear."
        problems = check_fidelity(original, output)
        added = [p for p in problems if p.kind == "added_content"]
        self.assertTrue(added)
        self.assertIn("unclear", added[0].detail)
        self.assertEqual(added[0].sentence, 1)

    def test_softened_emphasis_fails(self):
        original = "The sign was definitely missing on the north side of the street."
        output = "The sign was missing on the north side of the street."
        self.assertIn("dropped_emphasis", kinds(check_fidelity(original, output)))

    def test_sarcasm_literalized_fails(self):
        original = "Oh yeah, sure I had a choice to park elsewhere."
        output = "I did have a choice to park elsewhere."
        self.assertIn("rhetorical_shift", kinds(check_fidelity(original, output)))

    def test_hedge_strength_reduction_fails(self):
        original = "I think I paid, maybe around 8 p.m., possibly $2."
        output = "I think I paid around 8 p.m. for $2."
        self.assertIn("certainty_shift", kinds(check_fidelity(original, output)))

    def test_clean_formalization_still_passes(self):
        original = "I parked at the meter on 4th and Wilshire at like 6:15pm on March 3rd, 2026."
        output = "I parked at the meter at 4th and Wilshire at approximately 6:15 p.m. on March 3, 2026."
        self.assertEqual(check_fidelity(original, output), [])


class SerializationTests(SimpleTestCase):
    def test_problem_json_roundtrip(self):
        problem = Problem(1, "added_fact", "added number '3'")
        payload = json.loads(problem.to_json())
        self.assertEqual(
            payload,
            {"sentence": 1, "kind": "added_fact", "detail": "added number '3'"},
        )
        self.assertEqual(str(problem), "sentence 2: added_fact: added number '3'")

    def test_report_json_roundtrip(self):
        report = fidelity_report("I have 2 photos.", "I have 3 photos.")
        self.assertFalse(report.ok)
        payload = json.loads(report.to_json())
        self.assertFalse(payload["ok"])
        self.assertGreaterEqual(len(payload["problems"]), 1)
        for item in payload["problems"]:
            self.assertEqual(set(item), {"sentence", "kind", "detail"})
            # Each serialized problem can be turned back into a Problem.
            rebuilt = Problem(**item)
            self.assertIn(rebuilt.kind, {"added_fact", "missing_fact"})
        self.assertTrue(FidelityReport(True, ()).ok)
