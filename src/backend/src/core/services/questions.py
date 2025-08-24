import logging
import time
import uuid

from datetime import datetime, timedelta

from django.conf import settings

from core.pam_types import get_pam_type_prompt_map
from core.models import Question
from core.requester import GeminiRequester
from core.utils import generate_jwt, get_default_settings, validate_slug


logger = logging.getLogger(__name__)

def get_question_history(question):
    history = []
    if question is None:
        return history

    # while question.parent:
    #     history.append({
    #         'prompt': question.prompt,
    #         'question': question.question,
    #         'user_question': question.user_question,
    #         'answer': question.content,
    #     })
    #     question = question.parent

    history.append({
        'prompt': question.prompt,
        'question': question.question,
        'user_question': question.user_question,
        'answer': question.content,
    })

    history.reverse()
    return history

def format_question_history(history):
    """Format the question history for the binge mini prompt."""
    history_text = ""
    for i, h in enumerate(history, 1):
        history_text += f"{i}. User Question: {h['user_question']}\n   Question: {h['question']}\n"
    return history_text.strip()

def get_summary(question, pam_type, parent_question: Question | None = None):
    times = {
        'total': 0,
        'prompt_prep': 0,
        'response_await': 0
    }
    start_total = time.perf_counter()
    start_prompt_prep = time.perf_counter()
    from core.prompts import summary_template, summary_short_answer_addition, summary_addition, github_summary_template, binge_summary_prompt
    
    context_variables = get_pam_type_prompt_map(pam_type)
    context_variables['date'] = datetime.now().strftime("%Y-%m-%d")

    if parent_question:
        history = get_question_history(parent_question)
        question_history = format_question_history(history)
        binge_summary_prompt = binge_summary_prompt.format(
            question_history=question_history,
            answer=parent_question.content
        )
    else:
        binge_summary_prompt = ""


    prompt = summary_template.format(
        **context_variables, 
        summary_addition=summary_addition,
        binge_summary_prompt=binge_summary_prompt,
        user_question=question,
    )

    times['prompt_prep'] = time.perf_counter() - start_prompt_prep

    start_response_await = time.perf_counter()
    try:
        response = GeminiRequester(settings.SUMMARY_GENERATION_MODEL).summarize_question(prompt)
        times['response_await'] = time.perf_counter() - start_response_await
    except Exception as e:
        logger.error(f'Error while getting summary: {question}. Exception: {e}', exc_info=True)
        times['total'] = time.perf_counter() - start_total
        return None, times

    times['total'] = time.perf_counter() - start_total
    return response, times


def get_question_summary(question: str, pam_type: str, parent_question: Question | None = None):
    times = {
        'total': 0,
    }
    start_total = time.perf_counter()

    response, get_summary_times = get_summary(question, pam_type, parent_question)
    times['get_summary'] = get_summary_times

    start_parse_summary_response = time.perf_counter()
    times['parse_summary_response'] = time.perf_counter() - start_parse_summary_response

    # if binge:
    # response['question_slug'] = f'{response["question_slug"]}-{uuid.uuid4()}'
    times['total'] = time.perf_counter() - start_total
    
    return response, times
