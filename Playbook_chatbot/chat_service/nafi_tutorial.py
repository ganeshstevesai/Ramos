import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from session_redis import get_session, set_session, delete_session
from db import log_prompt_and_update_activity, Session
PROJECT_NAME = "Playbook_Chatbot"

QUESTIONS = [
    {
        "id": "nafi_01",
        "scenario_text": "A caller says her brother is in county jail and has not been receiving proper medication while incarcerated. She wants Ramos Law to sue the jail for violating his constitutional rights.",
        "correct_decision": "yes_nafi",
        "acceptable_missing_info_keywords": [],
        "explanation": "This is a classic jail or prison constitutional complaint, which the SOP lists as a common NAFI example.",
        "risk_level": "low"
    },
    {
        "id": "nafi_02",
        "scenario_text": "A caller says her doctor’s office and pharmacy have delayed refilling her medication for two weeks. She is upset and says they are ignoring her, but she does not report any injury, hospitalization, or medical event caused by the delay.",
        "correct_decision": "yes_nafi",
        "acceptable_missing_info_keywords": [],
        "explanation": "Medication access disputes without malpractice indicators are listed in the SOP as common NAFI examples.",
        "risk_level": "low"
    },
    {
        "id": "nafi_03",
        "scenario_text": "A caller says a physician was rude, did not listen, and made her feel disrespected during an office visit. She does not identify a misdiagnosis, treatment error, physical injury, or worsening condition.",
        "correct_decision": "yes_nafi",
        "acceptable_missing_info_keywords": [],
        "explanation": "General dissatisfaction with a provider, without negligence or injury, is identified in the SOP as a common NAFI example.",
        "risk_level": "low"
    },
    {
        "id": "nafi_04",
        "scenario_text": "A caller wants help getting custody of her children and says her spouse is hiding assets and refusing visitation.",
        "correct_decision": "yes_nafi",
        "acceptable_missing_info_keywords": [],
        "explanation": "Family law disputes like divorce and custody are outside the firm’s listed practice areas and are clearly NAFI.",
        "risk_level": "low"
    },
    {
        "id": "nafi_05",
        "scenario_text": "A tenant says her landlord is trying to evict her unfairly and kept her security deposit. She wants Ramos Law to represent her in the housing dispute.",
        "correct_decision": "yes_nafi",
        "acceptable_missing_info_keywords": [],
        "explanation": "Landlord-tenant and housing disputes are outside the listed Ramos practice areas and are clearly NAFI.",
        "risk_level": "low"
    },
    {
        "id": "nafi_06",
        "scenario_text": "A caller needs help with an asylum application and says prior immigration counsel failed to complete the paperwork on time.",
        "correct_decision": "yes_nafi",
        "acceptable_missing_info_keywords": [],
        "explanation": "Immigration matters are outside the listed Ramos practice areas and are clearly NAFI.",
        "risk_level": "low"
    },
    {
        "id": "nafi_07",
        "scenario_text": "A caller was rear-ended at a stoplight three weeks ago. She went to urgent care for neck and back pain, has missed work, and the at-fault driver’s insurer has already contacted her.",
        "correct_decision": "no_not_nafi",
        "acceptable_missing_info_keywords": [],
        "explanation": "This is a straightforward personal injury fact pattern, which falls within the firm’s practice areas.",
        "risk_level": "low"
    },
    {
        "id": "nafi_08",
        "scenario_text": "A caller slipped on spilled liquid in a grocery store aisle, fractured her wrist, and has photos of the area and names of two witnesses.",
        "correct_decision": "no_not_nafi",
        "acceptable_missing_info_keywords": [],
        "explanation": "This is a standard personal injury and premises liability-type scenario, not NAFI.",
        "risk_level": "low"
    },
    {
        "id": "nafi_09",
        "scenario_text": "A caller says a neighbor’s dog bit his hand while he was walking past the property. He went to the ER, got stitches, and now has numbness in two fingers.",
        "correct_decision": "no_not_nafi",
        "acceptable_missing_info_keywords": [],
        "explanation": "This is a personal injury matter with physical injury and damages, so it is not NAFI.",
        "risk_level": "low"
    },
    {
        "id": "nafi_10",
        "scenario_text": "A caller says she underwent surgery, afterward developed severe complications, and another physician told her the first surgeon may have operated on the wrong site.",
        "correct_decision": "no_not_nafi",
        "acceptable_missing_info_keywords": [],
        "explanation": "This presents a possible medical malpractice fact pattern, which is within the firm’s listed practice areas.",
        "risk_level": "medium"
    },
    {
        "id": "nafi_11",
        "scenario_text": "A warehouse employee says he injured his shoulder lifting inventory at work and his employer’s insurance carrier has denied parts of his claim.",
        "correct_decision": "no_not_nafi",
        "acceptable_missing_info_keywords": [],
        "explanation": "Workers’ compensation is one of the listed Ramos practice areas, so this is not NAFI.",
        "risk_level": "low"
    },
    {
        "id": "nafi_12",
        "scenario_text": "A passenger says a falling overhead-bin item struck her head during a commercial flight, and she later required emergency treatment for dizziness and vision problems.",
        "correct_decision": "no_not_nafi",
        "acceptable_missing_info_keywords": [],
        "explanation": "Aviation is one of the listed practice areas, so this is not NAFI.",
        "risk_level": "low"
    },
    {
        "id": "nafi_13",
        "scenario_text": "A caller says an ER doctor sent him home and another hospital later found appendicitis. He says the first doctor “missed it,” but he does not explain whether the delay caused any rupture, added treatment, or lasting harm.",
        "correct_decision": "more_info_needed",
        "acceptable_missing_info_keywords": ["injury", "rupture", "hospitalization", "damages", "missed diagnosis", "treatment"],
        "explanation": "Possible malpractice may exist, but the harm caused by the delay is not clear. Under the SOP, if there is doubt, it is not NAFI, and clarification or escalation is appropriate.",
        "risk_level": "high"
    },
    {
        "id": "nafi_14",
        "scenario_text": "A caller says the pharmacy gave her the wrong medication. She noticed something was off after taking it, but she does not say whether she suffered any actual medical harm or needed treatment.",
        "correct_decision": "more_info_needed",
        "acceptable_missing_info_keywords": ["injury", "symptoms", "treatment", "harm"],
        "explanation": "This could be a medication-related injury matter, but the injury and causation facts are not yet clear. The SOP says doubtful matters should not be treated as NAFI.",
        "risk_level": "high"
    },
    {
        "id": "nafi_15",
        "scenario_text": "A daughter says her father’s nursing home has been neglectful and slow to respond to calls for help. She is upset and believes he is being treated badly, but she does not identify a fall, untreated injury, bed sore, hospitalization, or other concrete harm.",
        "correct_decision": "more_info_needed",
        "acceptable_missing_info_keywords": ["injury", "fall", "hospitalization", "decline", "document", "physical", "harm"],
        "explanation": "There may be a viable injury-related claim, but there are not enough facts yet to classify it. Uncertain cases should not be labeled NAFI.",
        "risk_level": "high"
    },
    {
        "id": "nafi_16",
        "scenario_text": "A caller says police used excessive force during an arrest. He says his shoulder still hurts, but he gives no details about diagnosis, treatment, fracture, dislocation, or whether the claim is mainly constitutional versus bodily injury.",
        "correct_decision": "more_info_needed",
        "acceptable_missing_info_keywords": ["injury", "treatment", "records", "diagnosis", "medical", "physical", "bodily"],
        "explanation": "The SOP identifies jail or prison constitutional complaints as common NAFI, but here there may also be a bodily injury component. That uncertainty means more information is needed.",
        "risk_level": "high"
    },
    {
        "id": "nafi_17",
        "scenario_text": "A caller says her employer demoted her after she complained about safety issues. She mentions stress, headaches, and lost sleep, but does not describe an accident, physical trauma, or a clear workplace injury event.",
        "correct_decision": "more_info_needed",
        "acceptable_missing_info_keywords": ["injury", "incident", "treatment", "workers", "physical", "bodily"],
        "explanation": "Need to determine if there is a physical injury vs employment issue.",
        "risk_level": "high"
    },
    {
        "id": "nafi_18",
        "scenario_text": "A tenant says she was assaulted in her apartment building parking lot after repeated complaints about broken security gates and lighting. She suffered a concussion and facial fractures.",
        "correct_decision": "no_not_nafi",
        "acceptable_missing_info_keywords": [],
        "explanation": "This is a bodily injury scenario with a possible premises or negligent security angle, so it should not be classified as NAFI at first impression.",
        "risk_level": "medium"
    },
    {
        "id": "nafi_19",
        "scenario_text": "A caller says a pressure cooker malfunctioned and exploded, causing second-degree burns to his arm and chest. He has photos, ER records, and the product is still in his possession.",
        "correct_decision": "no_not_nafi",
        "acceptable_missing_info_keywords": [],
        "explanation": "The SOP lists consumer protection among firm practice-area anchors. This is not a clear outside-scope matter and should not be marked NAFI.",
        "risk_level": "medium"
    },
    {
        "id": "nafi_20",
        "scenario_text": "A caller says her son was arrested for DUI and wants to know whether Ramos Law can represent him in the criminal case.",
        "correct_decision": "no_not_nafi",
        "acceptable_missing_info_keywords": [],
        "explanation": "Criminal is one of the listed Ramos practice areas in the SOP, so this should not be treated as NAFI.",
        "risk_level": "low"
    }
]

# HELPERS
def get_key(user_email):
    return f"nafi_tutorial:{user_email}"


async def evaluate_answer(user_answer, followup_questions, question):
    correct = question["correct_decision"]

    # YES / NO
    if correct in ["yes_nafi", "no_not_nafi"]:
        return ("correct", 1) if user_answer == correct else ("incorrect", 0)

    # MORE INFO NEEDED
    if correct == "more_info_needed":
        if user_answer != "more_info_needed":
            return ("incorrect", 0)

        if (
            not followup_questions
            or not isinstance(followup_questions, list)
            or len(followup_questions) != 2
            or any(not q.strip() for q in followup_questions)
        ):
            return ("incorrect", 0)

        meaningful_count = 0

        for q_text in followup_questions:
            q_text = q_text.lower()

            for phrase in question["acceptable_missing_info_keywords"]:
                for word in phrase.lower().split():
                    if word in q_text:
                        meaningful_count += 1
                        break  # stop after first match per question

        # BOTH questions must be meaningful
        if meaningful_count >= 2:
            return ("correct", 1)

        return ("incorrect", 0)

    return ("incorrect", 0)


async def get_coaching_tag(result, user_answer, correct):
    if result == "correct":
        return "Correct"

    if correct == "more_info_needed" and user_answer == "yes_nafi":
        return "Too aggressive"

    if correct in ["yes_nafi", "no_not_nafi"] and user_answer == "more_info_needed":
        return "Too hesitant"

    if correct == "more_info_needed":
        return "Needed better follow-up facts"

    return "Incorrect"


# START
async def start_tutorial(user_email):
    # existing = await get_session(get_key(user_email))

    # if existing:
    #     q = QUESTIONS[existing["q_index"]]
    #     return {
    #         "message": f"Welcome back! Resuming at Case {existing['q_index']+1}:\n{q['scenario_text']}",
    #         "options": ["yes_nafi", "no_not_nafi", "more_info_needed"]
    #     }
    
    session = {
        "q_index": 0,
        "score": 0,
        "max_score": 0,
        "awaiting_text": False,
        "last_answer": None,
        "high_risk_errors": 0,
        "good_explanations": 0,
        "history": []
    }

    await set_session(get_key(user_email), session)

    q = QUESTIONS[0]

    return {
        "message": f"Hi {user_email.split('@')[0]}, welcome to the NAFI Screening Tutorial.\n\nCase 1 of {len(QUESTIONS)}:\n{q['scenario_text']}",
        "options": ["yes_nafi", "no_not_nafi", "more_info_needed"]
    }


# MAIN HANDLER
async def handle_tutorial(user_email, request, db: Session):
    session = await get_session(get_key(user_email))
    if not session:
        return {"message": "Please start the tutorial first."}

    q = QUESTIONS[session["q_index"]]

    if session["awaiting_text"]:
        followup_questions = request.get("followup_questions")

        if not followup_questions or len(followup_questions) != 2:
            return {
                "message": "Please Provide TWO follow-up questions you would ask to clarify the case.",
                "expected_fields": ["followup_questions"]
            }
        
        result, points = await evaluate_answer(
            session["last_answer"],
            followup_questions,
            q
        )

        session["awaiting_text"] = False

    else:
        user_answer = request.get("answer")

        if user_answer == "more_info_needed":
            session["awaiting_text"] = True
            session["last_answer"] = user_answer
            await set_session(get_key(user_email), session)

            return {
                "message": "Provide TWO follow-up questions you would ask to clarify the case.",
                "expected_fields": ["followup_questions"]
            }

        session["last_answer"] = user_answer
        result, points = await evaluate_answer(user_answer, None, q)

    # scoring
    session["score"] += points
    session["max_score"] += 1

    # high risk
    if q["correct_decision"] == "more_info_needed" and session["last_answer"] == "yes_nafi":
        session["high_risk_errors"] += 1

    # track good explanations
    if result == "correct" and q["correct_decision"] == "more_info_needed":
        session["good_explanations"] += 1

    badge = "👍 Correct" if result == "correct" else "👎 Incorrect"
    tag = await get_coaching_tag(result, session["last_answer"], q["correct_decision"])

    session["history"].append({
    "case_number": session["q_index"] + 1,
    "question": q["scenario_text"],
    "user_answer": session["last_answer"],
    "followup_questions": request.get("followup_questions", []),
    "correct_answer": q["correct_decision"],
    "result": result,
    "coaching": tag
    })

    feedback = f"""
        Case {session['q_index']+1} of {len(QUESTIONS)}

        Your answer: {session['last_answer']}
        Correct answer: {q['correct_decision']}

        Why:
        {q['explanation']}

        Result: {badge}
        Coaching: {tag}
    """

    session["q_index"] += 1
    await set_session(get_key(user_email), session)

    # END
    if session["q_index"] >= len(QUESTIONS):

        # build log text of tutorial session
        log_text = f"NAFI Screening Tutorial Summary\n"
        log_text += f"User: {user_email.split('@')[0]}\n\n"

        for item in session["history"]:
            log_text += f"Case {item['case_number']}:\n"

            # Scenario
            log_text += f"{item['question'].strip()}\n\n"

            # Answers
            log_text += f"User Answer: {item['user_answer']}\n"
            log_text += f"Correct Answer: {item['correct_answer']}\n"

            log_text += f"Result: {'Correct' if item['result']=='correct' else 'Incorrect'}\n"
            log_text += f"Coaching: {item['coaching']}\n"

            # Follow-ups (only if present)
            if item["followup_questions"]:
                log_text += "\nFollow-up Questions:\n"
                for i, q in enumerate(item["followup_questions"], 1):
                    log_text += f"{i}. {q.strip()}\n"

            log_text += "\n"

        # Final summary
        log_text += "Final Score:\n"
        log_text += f"{session['score']} / {session['max_score']}\n"
        log_text += f"High-risk errors: {session['high_risk_errors']}\n"
        log_text += f"Strong explanations: {session['good_explanations']}\n"

        # log in db and clean up session
        await log_prompt_and_update_activity(
            db=db,
            project_name=PROJECT_NAME,
            user_email=user_email,
            prompt_text=log_text,
            prompt_type="NAFI Screening Tutorial",
            model="NAFI tutorial engine",
            input_tokens=0,
            output_tokens=0,
            input_cost_usd=0,
            output_cost_usd=0
        )
        await delete_session(get_key(user_email))

        return {
            "message": f"""
                Hi {user_email.split('@')[0]},

                Final Score: {session['score']} / {session['max_score']}
                High-risk errors: {session['high_risk_errors']}
                Strong explanations: {session['good_explanations']}

                Reminder:
                If there is doubt, it is NOT NAFI.
            """
        }

    next_q = QUESTIONS[session["q_index"]]

    return {
        "message": feedback + f"\n\nCase {session['q_index']+1} of {len(QUESTIONS)}:\n{next_q['scenario_text']}",
        "options": ["yes_nafi", "no_not_nafi", "more_info_needed"]
    }