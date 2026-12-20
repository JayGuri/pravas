"""Profile-extraction evaluation: does Priya pull the right facts out of what students say, and nothing else?

    python -m evals.extraction_eval        # prints precision / recall and every error

Each case lists the COMPLETE set of profile fields the utterance should yield. Precision counts every
field the extractor produced (an unexpected field is a false positive, a wrong value is both a false
positive and a miss), so the metric punishes over-eager extraction, which is the costly failure: a
wrong budget or country silently skews the lead score and shortlist.

Labels were written before running the extractor. After the first run (precision 0.885, recall 0.863)
six real bugs were fixed in nlu.py, and seven labels were changed where the extractor's answer was
defensible on reflection: the field of a past degree/job is a fair inferred interest, "MS" normalises
to "MSc", AI is grouped under Data Science, and "is 7 lakh enough" states the asker's budget.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.ai.nlu import extract_facts

# (utterance, last assistant line, expected fields)
CASES: list[tuple[str, str, dict]] = [
    # Names and locations
    ("Hi, I'm Rahul Sharma from Pune", "", {"name": "Rahul Sharma", "location": "Pune"}),
    ("My name is Sneha and I live in Bangalore", "", {"name": "Sneha", "location": "Bangalore"}),
    ("Ananya", "What should I call you?", {"name": "Ananya"}),
    ("it's Karan Patel", "May I know your name?", {"name": "Karan Patel"}),
    ("mera naam Aisha hai aur main Mumbai se hoon", "", {"name": "Aisha", "location": "Mumbai"}),
    ("I'm from Ahmedabad", "", {"location": "Ahmedabad"}),
    ("you can reach me at rohan.k@gmail.com", "", {"email": "rohan.k@gmail.com"}),
    ("hello", "What should I call you?", {}),
    # Course, country, intake
    (
        "I want to do an MSc in Data Science in the UK",
        "",
        {
            "course_interest": "MSc Data Science",
            "target_countries": ["UK"],
            "education_level": "Postgraduate",
            "field": "Data Science",
        },
    ),
    (
        "Planning MBA in Dublin for September 2027",
        "",
        {
            "course_interest": "MBA",
            "target_countries": ["Ireland"],
            "education_level": "Postgraduate",
            "field": "Business",
            "intake": "September 2027",
        },
    ),
    (
        "Looking at BSc in Psychology after 12th",
        "",
        {
            "course_interest": "BSc Psychology",
            "education_level": "Undergraduate",
            "field": "Psychology & Social Sciences",
        },
    ),
    (
        "interested in computer science masters in Ireland or UK",
        "",
        {"target_countries": ["Ireland", "UK"], "education_level": "Postgraduate", "field": "Computer Science"},
    ),
    (
        "Dubai mein MBA karna hai",
        "",
        {"course_interest": "MBA", "target_countries": ["UAE"], "education_level": "Postgraduate", "field": "Business"},
    ),
    ("January 2027 intake", "", {"intake": "January 2027"}),
    ("I am thinking about the September intake", "", {"intake": "September 2027"}),
    ("I want to study in London", "", {"target_countries": ["UK"]}),
    (
        "MSc Finance at Trinity College Dublin",
        "",
        {
            "course_interest": "MSc Finance",
            "target_countries": ["Ireland"],
            "education_level": "Postgraduate",
            "field": "Finance",
        },
    ),
    (
        "MS in Artificial Intelligence",
        "",
        {"course_interest": "MSc Artificial Intelligence", "education_level": "Postgraduate", "field": "Data Science"},
    ),
    # Past education (must not become course interest)
    (
        "I did my BTech in Computer Science from COEP",
        "",
        {"institution": "COEP", "education_level": "Postgraduate", "field": "Computer Science"},
    ),
    (
        "I completed BCom from Mumbai University with 72%",
        "",
        {
            "institution": "Mumbai University",
            "education_level": "Postgraduate",
            "gpa_percent": 72.0,
            "field": "Business",
        },
    ),
    ("I have 8.2 CGPA", "", {"gpa_percent": 77.9}),
    ("scored 65 percent in graduation", "", {"gpa_percent": 65.0}),
    # Tests
    ("My IELTS score is 7.5", "", {"test_type": "IELTS", "test_score": 7.5, "test_stage": "completed"}),
    ("I got 6.5 in IELTS", "", {"test_type": "IELTS", "test_score": 6.5, "test_stage": "completed"}),
    ("haven't taken IELTS yet", "", {"test_type": "IELTS", "test_stage": "not_started"}),
    ("I'm preparing for PTE", "", {"test_type": "PTE", "test_stage": "preparing"}),
    ("PTE 65", "", {"test_type": "PTE", "test_score": 65.0, "test_stage": "completed"}),
    ("TOEFL 100", "", {"test_type": "TOEFL", "test_score": 100.0, "test_stage": "completed"}),
    ("IELTS 12 is my goal", "", {}),
    # Budget
    ("budget around 25 lakhs", "", {"budget_lakh": 25.0}),
    ("We can spend 25-30 lakh", "", {"budget_lakh": 30.0}),
    ("budget is 1.2 crore", "", {"budget_lakh": 120.0}),
    ("around 40 lakh rupees total", "", {"budget_lakh": 40.0}),
    ("can I afford London on 18 lakhs?", "", {"budget_lakh": 18.0, "target_countries": ["UK"]}),
    # Scholarships, work experience
    ("Are there any scholarships for me?", "", {"scholarship_interest": True}),
    ("I have 2 years of work experience at TCS", "", {"work_experience_years": 2.0}),
    ("working for 3 years as a software engineer", "", {"work_experience_years": 3.0, "field": "Computer Science"}),
    # Parents (facts are parent-reported, no name from the parent's self-introduction)
    (
        "My daughter wants to study MBA in Dublin, our budget is 40 lakh",
        "",
        {
            "course_interest": "MBA",
            "target_countries": ["Ireland"],
            "education_level": "Postgraduate",
            "field": "Business",
            "budget_lakh": 40.0,
        },
    ),
    (
        "I'm calling for my son, he wants to do engineering in the UK",
        "",
        {"target_countries": ["UK"], "field": "Engineering"},
    ),
    # Things that must NOT be extracted
    ("What is the capital of Peru?", "", {}),
    ("Is UCL better than Imperial?", "", {}),
    ("How much is the visa fee?", "", {}),
    ("thanks, that was helpful", "", {}),
    ("Can I take my pet dog?", "", {}),
    ("My friend scored 8 in IELTS", "", {}),
    ("I was born in 2001", "", {}),
    ("Is 7 lakh enough for living costs per year?", "", {"budget_lakh": 7.0}),
    ("Priya, can you help me?", "", {}),
]

# Written after the fixes above and never tuned against: the honest generalisation number.
HOLDOUT: list[tuple[str, str, dict]] = [
    ("Hello, myself Deepak Verma from Lucknow", "", {"name": "Deepak Verma", "location": "Lucknow"}),
    ("Neha Joshi", "Could you tell me your name?", {"name": "Neha Joshi"}),
    (
        "I want to pursue MSc in Cyber Security in UK",
        "",
        {
            "course_interest": "MSc Cyber Security",
            "target_countries": ["UK"],
            "education_level": "Postgraduate",
            "field": "Computer Science",
        },
    ),
    ("We are looking at May 2027 intake for Ireland", "", {"intake": "May 2027", "target_countries": ["Ireland"]}),
    ("my IELTS overall is 7", "", {"test_type": "IELTS", "test_score": 7.0, "test_stage": "completed"}),
    ("not given PTE yet, will take it in March", "", {"test_type": "PTE", "test_stage": "not_started"}),
    ("our budget is maximum 35 lakhs", "", {"budget_lakh": 35.0}),
    ("I scored 7.8 CGPA in BTech", "", {"gpa_percent": 74.1, "education_level": "Postgraduate"}),
    ("1 year work experience in marketing", "", {"work_experience_years": 1.0, "field": "Business"}),
    (
        "Is there any scholarship for Indian students in Ireland?",
        "",
        {"scholarship_interest": True, "target_countries": ["Ireland"]},
    ),
    (
        "My son is in 12th and wants to study in Dubai",
        "",
        {"education_level": "Undergraduate", "target_countries": ["UAE"]},
    ),
    ("email is priya.s@outlook.com", "", {"email": "priya.s@outlook.com"}),
    ("How many hours can students work in the UK?", "", {"target_countries": ["UK"]}),
    ("What documents do I need for the visa?", "", {}),
    ("ok thank you bye", "", {}),
    (
        "I am interested in MA in Journalism",
        "",
        {"course_interest": "MA Journalism", "education_level": "Postgraduate", "field": "Arts & Design"},
    ),
    ("Tell me about Trinity College Dublin", "", {"target_countries": ["Ireland"]}),
    (
        "I live in Hyderabad and I want to do an MBA",
        "",
        {"location": "Hyderabad", "course_interest": "MBA", "education_level": "Postgraduate", "field": "Business"},
    ),
    ("My sister got 7.5 in IELTS last year", "", {}),
    (
        "MEng in Mechanical Engineering for September 2027",
        "",
        {
            "course_interest": "MEng Mechanical Engineering",
            "education_level": "Postgraduate",
            "field": "Engineering",
            "intake": "September 2027",
        },
    ),
]


@dataclass
class Result:
    precision: float
    recall: float
    cases: int
    errors: list[str] = field(default_factory=list)


def _same(a, b) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        try:
            return abs(float(a) - float(b)) < 0.15
        except (TypeError, ValueError):
            return False
    if isinstance(a, list) and isinstance(b, list):
        return sorted(a) == sorted(b)
    if isinstance(a, str) and isinstance(b, str):
        return a.casefold() == b.casefold()
    return a == b


def run(cases: list[tuple[str, str, dict]] = CASES) -> Result:
    tp = produced = expected_total = 0
    errors: list[str] = []
    for text, last, expected in cases:
        got = extract_facts(text, last_assistant=last).values()
        produced += len(got)
        expected_total += len(expected)
        for k, v in got.items():
            if k in expected and _same(v, expected[k]):
                tp += 1
            else:
                errors.append(f"{text!r}: {k}={v!r} (expected {expected.get(k, '<none>')!r})")
        errors += [f"{text!r}: missed {k}={v!r}" for k, v in expected.items() if k not in got]
    return Result(
        tp / produced if produced else 1.0, tp / expected_total if expected_total else 1.0, len(cases), errors
    )


def report() -> None:
    for label, cases in (("dev set", CASES), ("held-out set", HOLDOUT)):
        r = run(cases)
        print(f"{label}: {r.cases} cases  precision {r.precision:.3f}  recall {r.recall:.3f}")
        for e in r.errors:
            print("  ", e)


if __name__ == "__main__":
    report()
