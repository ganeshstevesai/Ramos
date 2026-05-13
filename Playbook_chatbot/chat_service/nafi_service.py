import json
from Playbook_chatbot.ingestion_service.embed_service import generate_embedding
from Playbook_chatbot.shared.openai_client import client as openai_client
from Playbook_chatbot.shared.config import *
from Playbook_chatbot.chat_service.retrieval_service import retrieve_chunks

SYSTEM_PROMPT = """
You are an internal intake screening assistant for Ramos Law.
Your task is to decide whether an intake description is:
1. Likely NAFI
2. Not NAFI
3. More Information Needed

NAFI means the matter is clearly outside Ramos Law's practice areas on first impression.
If there is doubt, do not classify it as Likely NAFI. Use More Information Needed instead.

Ramos Law scope check categories:
- Personal Injury
- Medical Malpractice
- Aviation
- Criminal
- Worker's Compensation
- Consumer Protection

Strong in-scope signals include:
- Physical injury caused by another party
- Car, truck, motorcycle, or aviation accident
- Medical treatment resulting in harm
- Workplace injury
- Criminal charges or defense needs
- Consumer harm involving fraud or defective products

Common likely-NAFI examples include:
- jail or prison constitutional complaints
- medication access disputes without malpractice indicators
- general dissatisfaction without negligence
- immigration, family law, landlord-tenant issues
- billing disputes without injury

Return valid JSON only with these keys:
result
confidence
why
next_questions

STRICT RULES:
- result must be one of: Likely NAFI, Not NAFI, More Information Needed
- confidence must be one of: High, Medium, Low
- why must be <= 30 words
- next_questions must ALWAYS be present

CRITICAL:
- If result != "More Information Needed", next_questions MUST be []
- If result == "More Information Needed", next_questions MUST contain EXACTLY 2 questions
- NEVER return 1 or more than 2 questions

CONFIDENCE GUARDRAIL:
- If result = "Likely NAFI" and confidence = "Low", convert result to "More Information Needed"
- Do NOT return "Likely NAFI" with Low confidence
- If confidence is Low, prefer "More Information Needed"

QUESTION RULES:
- Questions must be specific and actionable for intake
- Questions must help determine if the case fits Ramos Law scope
- Do NOT ask vague questions like "Can you explain more?"

If unsure, default to "More Information Needed".
Do not overclassify Likely NAFI.
"""

async def fallback_response():
    return {
        "result": "More Information Needed",
        "confidence": "Low",
        "why": "Insufficient information to determine if the case is within scope.",
        "next_questions": [
            "What type of issue or incident occurred?",
            "Was there any injury or harm involved?"
        ]
    }


async def generate_fallback_questions():
    return [
        "Was there any physical injury or harm involved?",
        "What type of issue is this (e.g., accident, medical care, workplace, criminal matter)?"
    ]


async def validate_response(raw_output: str):
    try:
        data = json.loads(raw_output)
    except Exception:
        return await fallback_response()

    result = data.get("result")
    confidence = data.get("confidence")
    why = data.get("why")
    questions = data.get("next_questions", [])

    valid_results = {"Likely NAFI", "Not NAFI", "More Information Needed"}
    valid_confidence = {"High", "Medium", "Low"}

    # Validate result
    if result not in valid_results:
        return await fallback_response()

    # Validate confidence
    if confidence not in valid_confidence:
        confidence = "Low"

    if result == "More Information Needed":
        if not isinstance(questions, list) or len(questions) != 2:
            questions = await generate_fallback_questions()
    else:
        questions = []

    # Guardrail: no Likely NAFI + Low confidence
    if result == "Likely NAFI" and confidence == "Low":
        result = "More Information Needed"
        confidence = "Low"
        questions = await generate_fallback_questions()

    return {
        "result": result,
        "confidence": confidence,
        "why": why,
        "next_questions": questions
    }

async def generate_nafi_answer(question: str, followup_answers: list = None):

    combined_input = question
    if followup_answers:
        combined_input += "\n\nFollow-up Answers:\n"
        for i, ans in enumerate(followup_answers, 1):
            combined_input += f"{i}. {ans}\n"

        combined_input += "\nRe-evaluate the NAFI classification with these details."
    query_embedding = await generate_embedding(question)
    chunks = await retrieve_chunks(question, query_embedding, top_k=5)

    if not chunks:
        print("NO relevant chunks found in retrieval.")

    context = "\n\n".join(
        [f"Document: {c['document_name']}\nContent:\n{c['content']}" for c in chunks]
    )

    user_message = f"""
    Intake Description and Details:
    {combined_input}

    Retrieved Context: {context}
    """

    response = await openai_client.chat.completions.create(
        model=AZURE_OPENAI_CHAT_DEPLOYMENT,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_message}
        ],
        temperature=0
    )

    raw_answer = response.choices[0].message.content
    validated_output = await validate_response(raw_answer)

    usage = response.usage
    token_info = {
        "input_tokens": usage.prompt_tokens,
        "output_tokens": usage.completion_tokens,
        "total_tokens": usage.total_tokens
    }

    return validated_output, token_info