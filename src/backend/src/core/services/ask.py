from datetime import datetime
import logging
import time
from typing import Generator, Optional, Union
import uuid
from accounts.models import User
from backend import settings
from core.milvus_utils import get_contexts, get_milvus_client
from core.models import PamType, Question
from dataclasses import dataclass

from core.requester import GeminiRequester
from core.services.questions import format_question_history, get_question_history, get_question_summary
from core.utils import get_default_settings

logger = logging.getLogger(__name__)

@dataclass
class APIAskResponse:
    """Response object for widget_ask function containing all possible return values"""
    content: Optional[Union[str, Generator]]  # Either direct content or stream generator
    error: Optional[str]                      # Error message if any
    question_obj: Optional[Question]                 # Question model instance if exists
    is_existing: bool                         # Whether this is an existing question
    question: Optional[str]                   # Question text

    @classmethod
    def from_existing(cls, question_obj: Question) -> 'APIAskResponse':
        """Create response for existing question"""
        return cls(
            content=question_obj.content,
            error=None,
            question_obj=question_obj,
            is_existing=True,
            question=question_obj.question
        )

    @classmethod
    def from_stream(cls, stream_generator: Generator, question: str) -> 'APIAskResponse':
        """Create response for new streaming question"""
        return cls(
            content=stream_generator,
            error=None,
            question_obj=None,
            is_existing=False,
            question=question
        )

    @classmethod
    def from_error(cls, error_msg: str) -> 'APIAskResponse':
        """Create response for error case"""
        return cls(
            content=None,
            error=error_msg,
            question_obj=None,
            is_existing=False,
            question=None
        )

def stream_and_save(
        user_question, 
        question, 
        pam_type_object, 
        question_slug, 
        description, 
        response, 
        prompt, 
        links, 
        context_distances, 
        times, # Includes before_stream and summary
        enhanced_question,
        user=None,
        parent=None):
    
    start_total = time.perf_counter()
    times['total'] = 0
    times['stream_and_save'] = {
        'time_to_stream': 0,
        'processing_before_save': 0,
        'total': 0
    }
    
    start_stream = time.perf_counter()
    total_response = []
    chunks = []
    for chunk in response:
        chunks.append(chunk)
        try:
            if len(chunk.candidates) == 0:
                yield 'data: [DONE]\n\n'
            else:
                data = chunk.candidates[0].content.parts[0]

                if data is None:
                    continue

                total_response.append(data.text)
                yield f"data: {data.text}\n\n"

        except Exception as e:
            logger.error(f'Error while streaming the response: {e}', exc_info=True)
            break
    times['stream_and_save']['time_to_stream'] = time.perf_counter() - start_stream

    start_processing = time.perf_counter()

    answer = ''.join(total_response)
    
    existing_question = Question.objects.filter(
        slug=question_slug,
        pam_type=pam_type_object,
    ).first()
    times['stream_and_save']['processing_before_save'] = time.perf_counter() - start_processing
    times['stream_and_save']['total'] = time.perf_counter() - start_total
    times['total'] = sum(time_dict.get('total', 0) for time_dict in times.values() if isinstance(time_dict, dict))

    try:
        if existing_question:
            question_obj = existing_question
            question_obj.question = question
            question_obj.user_question = user_question
            question_obj.content = answer
            question_obj.description = description
            question_obj.change_count += 1
            question_obj.prompt = prompt
            question_obj.references = links
            question_obj.context_distances = context_distances
            question_obj.parent = parent
            question_obj.user = user
            question_obj.times = times
            question_obj.enhanced_question = enhanced_question
            question_obj.save()
            
        else:
            question_obj = Question(
                slug=question_slug,
                question=question,
                user_question=user_question,
                content=answer,
                description=description,
                pam_type=pam_type_object,
                prompt=prompt,
                references=links,
                context_distances=context_distances,
                parent=parent,
                user=user,
                times=times,
                enhanced_question=enhanced_question
            )
            question_obj.save()
    except Exception as e:
        logger.error(f'Error while saving question after stream. Arguments are: \nQuestion: {question}\nUser question: {user_question}\nSlug: {question_slug}\nPam Type: {pam_type_object}', exc_info=True)
        raise e

def prepare_chat_messages(pam_variables, context_vals, question, history=None):
    from core.prompts import prompt_template, binge_answer_prompt
    
    if history:
        question_history = format_question_history(history)
        last_answer = history[-1]['answer']
        binge_answer_prompt = binge_answer_prompt.format(
            question_history=question_history,
            answer=last_answer
        )
    else:
        binge_answer_prompt = ""
    
    # Process custom instruction prompt
    custom_instruction_prompt = pam_variables.get('custom_instruction_prompt', '')
    if custom_instruction_prompt and custom_instruction_prompt.strip():
        custom_instruction_section = f"\nCUSTOM INSTRUCTIONS (These take priority if there are conflicts with other guidelines):\n\n{custom_instruction_prompt}\n\nDEFAULT INSTRUCTIONS (These are the default instructions that will be used if there are no conflicts with the custom instructions):\n"
    else:
        custom_instruction_section = ""
    
    # Insert binge_answer_prompt into the main prompt
    final_prompt = prompt_template.format(
        binge_answer_prompt=binge_answer_prompt if history else "",
        custom_instruction_section=custom_instruction_section,
        user_question=question,
        **pam_variables,
        **context_vals
    )

    return final_prompt

def ask_question_with_stream(
    milvus_client, 
    collection_name, 
    question, 
    pam_type_obj, 
    user_intent, 
    answer_length, 
    user_question, 
    parent_question,
    enhanced_question,
    user=None):

    start_total = time.perf_counter()
    times = {
        'total': 0,
        'get_contexts': {},
        'get_question_history': 0,
        'prepare_chat_messages': 0,
        'chatgpt_completion': 0
    }

    start_get_contexts = time.perf_counter()
    context_vals, links, context_distances = get_contexts(milvus_client, collection_name, question, pam_type_obj, user_question, enhanced_question)

    # if not reranked_scores:
        # OutOfContextQuestion.objects.create(
        #     question=question, 
        #     pam_type=pam_type_obj, 
        #     user_question=user_question, 
        #     rerank_threshold=default_settings.rerank_threshold, 
        #     trust_score_threshold=default_settings.trust_score_threshold,  # No need to use the dynamic trust score. Because we haven't found any valid contexts to update the trust score.
        #     processed_ctx_relevances=processed_ctx_relevances, 
        #     source=source,
        #     enhanced_question=enhanced_question
        # )

        # times['total'] = time.perf_counter() - start_total
        # return None, None, None, None, None, None, None, None, None, times

    pam_variables = pam_type_obj.prompt_map
    pam_variables['streaming_type']='streaming'
    pam_variables['date'] = datetime.now().strftime("%Y-%m-%d")
    pam_variables['user_intent'] = user_intent
    pam_variables['answer_length'] = answer_length

    start_history = time.perf_counter()
    # todo history = get_question_history(parent_question)
    times['get_question_history'] = time.perf_counter() - start_history

    start_prepare_messages = time.perf_counter()
    messages = prepare_chat_messages(pam_variables, context_vals, question)
    times['prepare_chat_messages'] = time.perf_counter() - start_prepare_messages
    
    used_prompt = messages
                       
    start_chatgpt = time.perf_counter()
    response = GeminiRequester("gemini-2.5-flash").ask_question(messages)
    times['chatgpt_completion'] = time.perf_counter() - start_chatgpt
    times['total'] = time.perf_counter() - start_total

    return response, used_prompt, links, context_vals, context_distances


def stream_question_answer(
        question, 
        pam_type_obj, 
        user_intent, 
        answer_length, 
        user_question, 
        source,
        enhanced_question,
        parent_question=None,
        user=None,
        github_comments: list | None = None
    ):
    collection_name = pam_type_obj.milvus_collection_name
    milvus_client = get_milvus_client()

    response, prompt, links, context_vals, context_distances = ask_question_with_stream(
        milvus_client, 
        collection_name, 
        question, 
        pam_type_obj, 
        user_intent, 
        answer_length, 
        user_question, 
        parent_question,
        enhanced_question,
        user
    )
    if not response:
        return None, None, None, None, None

    return response, prompt, links, context_vals, context_distances


def api_ask(question: str, 
            pam_type: PamType, 
            parent: Question | None, 
            fetch_existing: bool, 
            user: User | None) -> APIAskResponse:
    """
    API ask endpoint.
    It either returns the existing answer or streams the new one
    
    Args:
        question (str): The question to simulate the summary and answer for.
        pam_type (PamType): The pam type to simulate the summary and answer for.
        binge (Binge): The binge to simulate the summary and answer for.
        parent (Question): The parent question.
        fetch_existing (bool): Whether to fetch the existing question data.
        api_type (APIType): The type of API call (WIDGET, API, DISCORD, SLACK, GITHUB).
        user (User): The user making the request.
        github_comments (list): The comments for the GitHub issue.

    Returns:
        APIAskResponse: A dataclass containing all response information
    """

    # Search the question with only the question text (this will return the last question with the same text)
    # if fetch_existing:
    #     existing_question = search_question(
    #         user, 
    #         pam_type, 
    #         binge, 
    #         None, 
    #         question,
    #         will_check_binge_auth=False,
    #         include_api=include_api,
    #         only_widget=only_widget
    #     )
    #     if existing_question:
    #         logger.info(f"Found existing question with slug for {question} in pam type {pam_type.slug}")
    #         return APIAskResponse.from_existing(existing_question)

    summary_data, summary_times = get_question_summary(question, pam_type.slug, parent_question=parent)
    
    if 'valid_question' not in summary_data or not summary_data['valid_question']:
        msg = f"This question is not related to {pam_type.name}."

        return APIAskResponse.from_error(msg)

    # Prepare summary data
    user_intent = summary_data.get('user_intent', '')
    answer_length = summary_data.get('answer_length', '')
    enhanced_question = summary_data.get('enhanced_question', [])
    
    user_question = summary_data['user_question']
    question_slug = summary_data['question_slug']
    description = summary_data['description']
    question = summary_data['question']

    question_slug += f'-{uuid.uuid4()}'

    try:
        # Get streaming response
        response, prompt, links, context_vals, context_distances = stream_question_answer(
            question, 
            pam_type, 
            user_intent, 
            answer_length, 
            user_question,
            enhanced_question,
            parent,
            user,
        )

        if not response:
            msg = f"{pam_type.name} Pam doesn't have enough data as a source to generate a reliable answer for this question."
            return APIAskResponse.from_error(msg)

        times = {}
        times['summary'] = summary_times

        stream_generator = stream_and_save(
            user_question=user_question,
            question=question,
            pam_type_object=pam_type,
            question_slug=question_slug,
            description=description,
            response=response,
            prompt=prompt,
            links=links,
            context_distances=context_distances,
            enhanced_question=enhanced_question,
            times=times,
            parent=parent,
            user=user,
        )
    except Exception as e:
        logger.error(f"Error in api_ask: {str(e)}", exc_info=True)
        msg = "There was an error in the stream. We are investigating the issue. Please try again later."
        return APIAskResponse.from_error(msg)
    
    return APIAskResponse.from_stream(stream_generator, question)