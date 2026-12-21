"""Retrieval evaluation: does the right passage come back, and are unanswerable questions refused?

    python -m evals.retrieval_eval          # prints metrics and every miss

Each answerable case lists acceptable chunk ids (a trailing * matches a prefix). Unanswerable cases
(relevant=None) must NOT be judged grounded, so Priya admits she doesn't know and logs a KB gap.
Labels were written by reading the KB, before tuning, and cover English and Hinglish phrasing.
"""

from __future__ import annotations

from dataclasses import dataclass
from fnmatch import fnmatch

from app.ai.retrieval import is_grounded, most_relevant, passages_for, search
from app.config import settings

CASES: list[tuple[str, list[str] | None]] = [
    # Costs
    ("What is the tuition for MSc Data Science at UCL?", ["course:ucl:msc-data-science"]),
    (
        "How much does it cost to live in London per month?",
        ["cost:london", "faq:living_cost_breakdown_uk", "faq:total_cost_first_year_uk_london"],
    ),
    (
        "London mein rehne ka kitna kharcha hai?",
        ["cost:london", "faq:total_cost_first_year_uk_london", "faq:living_cost_breakdown_uk"],
    ),
    (
        "Total cost of first year in Ireland",
        ["faq:total_cost_first_year_ireland", "guide:all_expenses_complete.ireland*"],
    ),
    ("Is Ireland cheaper than the UK?", ["faq:cost_comparison_uk_vs_ireland", "guide:cost_comparison_table"]),
    ("Living expenses in Dublin", ["cost:dublin", "faq:living_cost_breakdown_ireland"]),
    ("What does it cost to live in Dubai as a student?", ["cost:dubai"]),
    (
        "How much is the UK student visa fee?",
        ["guide:all_expenses_complete.uk.visa_costs*", "guide:quick_reference*", "faq:uk_student_visa_process"],
    ),
    ("What is the IHS health surcharge?", ["faq:ihs_what_is_it"]),
    ("How much deposit do I pay after getting an offer?", ["faq:deposit_after_offer"]),
    ("When do I pay the tuition fees?", ["faq:tuition_fee_payment_schedule"]),
    ("Application fee for UK universities", ["faq:application_fee_all_universities"]),
    ("Manchester mein kharcha kitna hoga monthly?", ["cost:manchester"]),
    # Visa & money
    (
        "What bank balance do I need for the UK visa?",
        [
            "faq:visa_bank_balance_requirement",
            "faq:uk_visa_financial_proof_rules",
            "guide:visa_financial_requirements_calculator*",
        ],
    ),
    ("Can my father show the bank balance for my visa?", ["faq:can_family_show_bank_balance"]),
    ("How does the UK student visa process work?", ["faq:uk_student_visa_process"]),
    ("What is the Ireland study visa process?", ["faq:ireland_visa_process", "guide:ireland.ireland_visa*"]),
    ("What is a CAS letter?", ["faq:cas_letter_what_is_it"]),
    ("Do I need a police clearance certificate?", ["faq:police_clearance_certificate"]),
    ("What is the genuine student interview?", ["guide:genuine_student_assessment*"]),
    ("Can I bring my wife to the UK while I study?", ["faq:can_i_bring_family_to_uk"]),
    # Conversational messages with context around the question (found in demo-seed gaps; tuning set)
    ("What is the IELTS requirement for Trinity College Dublin? I scored IELTS 7", ["uni:trinity_college_dublin"]),
    (
        "My family can arrange maybe 18 lakhs, is that enough for the UK?",
        ["faq:total_cost_first_year_uk_outside_london", "faq:total_cost_first_year_uk_london"],
    ),
    (
        "I'm comparing UCL and the University of Edinburgh for an MSc Computer Science, what are the deadlines?",
        ["course:ucl:msc-computer-science", "course:university_of_edinburgh:msc-computer-science"],
    ),
    # Work & careers
    ("Can I work part time while studying in the UK?", ["faq:can_i_work_part_time_uk", "faq:work_rights_during_study"]),
    (
        "How long is the graduate route after a masters?",
        ["faq:graduate_route_visa_18_months", "faq:graduate_route_visa_change", "guide:uk.post_study_work_visa*"],
    ),
    (
        "stay back period in Ireland after masters",
        ["guide:ireland._overview*", "faq:job_market_ireland_for_indians", "guide:quick_reference*"],
    ),
    ("Job market for Indians in the UK", ["faq:job_market_uk_for_indians"]),
    ("Skilled worker visa salary requirement", ["faq:skilled_worker_visa_uk_requirements"]),
    # English tests
    ("Should I take IELTS or PTE?", ["faq:ielts_vs_pte"]),
    ("Minimum IELTS score for UK masters", ["faq:ielts_minimum_for_uk", "guide:uk.english_language_requirements*"]),
    ("Can I get an IELTS waiver with an MOI certificate?", ["faq:ielts_waiver_moi_certificate", "faq:ielts_waiver"]),
    ("How long is an IELTS score valid?", ["faq:how_long_is_ielts_valid"]),
    ("IELTS requirement for Trinity College Dublin", ["uni:trinity_college_dublin", "course:trinity_college_dublin:*"]),
    # Admissions
    (
        "Is a 3 year bachelor's degree accepted in the UK?",
        ["faq:3_year_degree_accepted", "faq:three_year_degree_accepted"],
    ),
    ("I have 4 backlogs, will that affect my admission?", ["faq:backlog_impact", "faq:backlog_policy"]),
    ("I have a 2 year gap after graduation, is that a problem?", ["faq:gap_year_policy"]),
    ("What is the minimum percentage for UK masters?", ["faq:minimum_gpa_for_uk_masters"]),
    ("What is the Russell Group?", ["faq:what_is_russell_group"]),
    ("September or January intake, which is better?", ["faq:september_vs_january_intake"]),
    ("Conditional vs unconditional offer", ["faq:conditional_vs_unconditional_offer"]),
    ("How do I write my SOP?", ["faq:sop_what_to_write", "guide:sop_guidance*"]),
    ("How many recommendation letters do I need?", ["faq:lor_recommendation_letters"]),
    (
        "Which documents are needed for the application?",
        ["faq:documents_required_for_application", "guide:documents_checklist*"],
    ),
    (
        "Which universities in Dubai offer MSc AI?",
        [
            "course:heriot_watt_dubai:*",
            "uni:heriot_watt_dubai",
            "course:middlesex_university_dubai:*",
            "uni:middlesex_university_dubai",
            "course:university_of_birmingham_dubai:*",
            "course:uowd:*",
            "course:university_of_wollongong_dubai:*",
        ],
    ),
    ("Is UCL a good university for computer science?", ["uni:ucl", "course:ucl:*"]),
    # Money & loans & scholarships
    ("Education loan without collateral", ["guide:education_loans*", "faq:education_loan_india"]),
    ("Chevening scholarship eligibility", ["scholarship:chevening", "guide:scholarships.uk.chevening*"]),
    ("Scholarships for Indian students in Ireland", ["guide:scholarships.ireland*", "scholarship:*"]),
    (
        "Best way to send money abroad, what is TCS?",
        ["faq:tcs_on_foreign_remittance", "faq:currency_exchange_best_way", "guide:pre_departure_guidance.remittance*"],
    ),
    # Student life
    ("How do I open a bank account in the UK?", ["faq:opening_bank_account_uk"]),
    ("Where can I buy Indian groceries in the UK?", ["faq:indian_grocery_uk"]),
    ("University halls or private accommodation?", ["guide:accommodation*"]),
    # Unanswerable: on-domain but not covered, and off-topic
    ("Can I take my pet dog with me to Ireland?", None),
    ("What is the capital of France?", None),
    ("Best pizza place in Mumbai", None),
    ("Do you offer coaching for the GRE quant section?", None),
    ("Who won the cricket match yesterday?", None),
    ("Can I study medicine in Germany for free?", None),
    ("What is the weather in Dublin today?", None),
    ("How do I reset my Instagram password?", None),
    ("Is there a direct flight from Pune to Belfast on Tuesdays?", None),
    ("What is the stock price of Tata Motors?", None),
    ("Recommend a good laptop for coding under 50000", None),
    ("Can I bring my car from India to the UK?", None),
]

# Held-out set: written after tuning on CASES and never used for tuning. Reported separately.
HOLDOUT: list[tuple[str, list[str] | None]] = [
    ("fees for Imperial MSc computing", ["course:imperial_college_london:*", "uni:imperial_college_london"]),
    ("how expensive is Edinburgh for students", ["cost:edinburgh"]),
    ("Glasgow monthly budget for a student", ["cost:glasgow"]),
    (
        "do i need to show funds for 28 days",
        [
            "faq:visa_bank_balance_requirement",
            "faq:uk_visa_financial_proof_rules",
            "guide:visa_financial_requirements_calculator*",
        ],
    ),
    ("what happens after I get my CAS", ["faq:cas_letter_what_is_it", "faq:uk_student_visa_process"]),
    ("can my husband come with me to Ireland", ["faq:dependant_visa_ireland"]),
    ("how many hours can students work in Ireland", ["faq:work_rights_during_study"]),
    (
        "PTE score needed for UK universities",
        ["faq:ielts_vs_pte", "faq:ielts_minimum_for_uk", "guide:uk.english_language_requirements*"],
    ),
    (
        "my degree is only 3 years, can I still apply for masters in UK",
        ["faq:3_year_degree_accepted", "faq:three_year_degree_accepted"],
    ),
    ("what should I pack before flying to the UK", ["guide:pre_departure_guidance.what_to_pack*"]),
    ("is the NHS free for international students", ["faq:nhs_uk_what_is_it", "faq:ihs_what_is_it"]),
    ("sim card when I land in London", ["faq:sim_card_uk"]),
    ("loan from SBI for studying abroad", ["guide:education_loans*", "faq:education_loan_india"]),
    (
        "Great scholarship amount",
        ["guide:scholarships.uk.great_scholarship*", "scholarship:great*", "guide:quick_reference*"],
    ),
    ("Oxford admission process for Indians", ["faq:oxford_cambridge_admission"]),
    ("are post 92 universities worth it", ["faq:post_92_universities_good_or_bad"]),
    ("UCAS or apply directly to the university", ["faq:ucas_vs_direct_application"]),
    (
        "MBA options in Dubai",
        [
            "course:heriot_watt_dubai:mba",
            "course:middlesex_university_dubai:mba",
            "course:university_of_wollongong_dubai:mba",
            "uni:*dubai*",
        ],
    ),
    ("Trinity College Dublin LLM fees", ["course:trinity_college_dublin:llm"]),
    ("I am an OCI card holder, do I pay international fees?", ["faq:nri_oci_study_uk"]),
    ("Can I learn to fly planes at a UK university?", None),
    ("What is the visa process for Canada?", None),
    ("Can you book my train tickets to Delhi?", None),
    ("Which Netflix series should I watch?", None),
    ("How do I cook biryani?", None),
]


@dataclass
class Result:
    recall_at_5: float
    mrr: float
    answerable_accepted: float
    unanswerable_refused: float
    quote_correct: float  # rules mode quotes the right passage (the one it would read out without an LLM)
    misses: list[str]


def _match(chunk_id: str, patterns: list[str]) -> bool:
    return any(fnmatch(chunk_id, p) for p in patterns)


def run(cases: list[tuple[str, list[str] | None]] = CASES) -> Result:
    found = rr = accepted = refused = quoted = 0
    answerable = [c for c in cases if c[1] is not None]
    unanswerable = [c for c in cases if c[1] is None]
    misses: list[str] = []
    for query, relevant in cases:
        hits = search(query, k=5)
        grounded = is_grounded(hits, settings.RETRIEVAL_MIN_SCORE)
        top = f"{hits[0].chunk.id} ({hits[0].score}, cov {hits[0].coverage})" if hits else "none"
        if relevant is None:
            if grounded:
                misses.append(f"FALSE GROUNDING  {query!r} -> {top}")
            else:
                refused += 1
            continue
        rank = next((i + 1 for i, h in enumerate(hits) if _match(h.chunk.id, relevant)), None)
        if rank:
            found += 1
            rr += 1 / rank
        else:
            misses.append(f"MISS  {query!r} -> {top}")
        if grounded:
            accepted += 1
            quoted += _match(
                most_relevant(passages_for(hits, settings.RETRIEVAL_MIN_SCORE) or hits[:1], query).chunk.id, relevant
            )
        elif rank:
            misses.append(f"REFUSED (but found at {rank})  {query!r} -> {top}")
    return Result(
        found / len(answerable),
        rr / len(answerable),
        accepted / len(answerable),
        refused / len(unanswerable),
        quoted / len(answerable),
        misses,
    )


def report(name: str, cases: list[tuple[str, list[str] | None]]) -> Result:
    r = run(cases)
    n_ans = sum(1 for c in cases if c[1] is not None)
    print(f"{name}: {len(cases)} cases ({n_ans} answerable, {len(cases) - n_ans} unanswerable)")
    print(
        f"  recall@5 {r.recall_at_5:.3f} | MRR {r.mrr:.3f} | answerable accepted {r.answerable_accepted:.3f} "
        f"| unanswerable refused {r.unanswerable_refused:.3f} | rules-mode quote correct {r.quote_correct:.3f}"
    )
    for m in r.misses:
        print("    " + m)
    return r


if __name__ == "__main__":
    report("tuning set", CASES)
    report("held-out set", HOLDOUT)
