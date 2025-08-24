import json
import logging
import time
from django.conf import settings
from pymilvus import DataType, MilvusClient
import traceback

import requests

from core.utils import embed_texts_with_model, get_default_settings
logger = logging.getLogger(__name__)

client = MilvusClient(
    uri = f"http://{settings.MILVUS_HOST}:{settings.MILVUS_PORT}"
)

def get_milvus_client():
    try:
        milvus_client = MilvusClient(
            uri = f"http://{settings.MILVUS_HOST}:{settings.MILVUS_PORT}"
        )
    except Exception as e:
        logger.error(f'Error while connecting to Milvus: {e}', exc_info=True)
        milvus_client = None

    return milvus_client

def drop_collection(collection_name):
    try:
        client.drop_collection(collection_name)
    except Exception as e:
        logger.error(f'Exception while dropping collection {collection_name}: {traceback.format_exc()}')

    logger.info(f'Dropped collection {collection_name}')

def create_similarity_collection(collection_name):
    # 1. Create schema
    schema = MilvusClient.create_schema(
        enable_dynamic_field=False,
    )

    # 2. Add fields to schema
    schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)
    schema.add_field(field_name='on_sitemap', datatype=DataType.BOOL)
    schema.add_field(field_name="description_vector", datatype=DataType.FLOAT_VECTOR, dim=1024)
    schema.add_field(field_name="title_vector", datatype=DataType.FLOAT_VECTOR, dim=1024)
    schema.add_field(field_name="content_vector", datatype=DataType.FLOAT_VECTOR, dim=1024)
    schema.add_field(field_name="title", datatype=DataType.VARCHAR, max_length=65535)
    schema.add_field(field_name="slug", datatype=DataType.VARCHAR, max_length=65535)
    schema.add_field(field_name="pam_type", datatype=DataType.VARCHAR, max_length=65535)

    logger.info(f'Created schema for collection {collection_name}')

    # 3. Prepare index parameters
    index_params = client.prepare_index_params()

    # 4. Add indexes
    index_params.add_index(
        field_name="id",
        index_type="STL_SORT"
    )

    index_params.add_index(
        field_name="description_vector", 
        index_type="AUTOINDEX",
        metric_type="L2",
    )

    index_params.add_index(
        field_name="title_vector", 
        index_type="AUTOINDEX",
        metric_type="L2",
    )

    index_params.add_index(
        field_name="content_vector", 
        index_type="AUTOINDEX",
        metric_type="L2",
    )

    index_params.add_index(
        field_name="pam_type", 
        index_type="AUTOINDEX",
        metric_type="L2",
    )

    logger.info(f'Added indexes to collection {collection_name}')

    # 3. Create a collection
    client.create_collection(
        collection_name=collection_name,
        schema=schema,
        index_params=index_params
    )

    logger.info(f'Created collection {collection_name}')


def create_context_collection(collection_name, dimension):
    # 1. Create schema
    schema = MilvusClient.create_schema(
        auto_id=True,
        enable_dynamic_field=False,
    )

    # 2. Add fields to schema
    schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)
    schema.add_field(field_name="vector", datatype=DataType.FLOAT_VECTOR, dim=dimension)
    schema.add_field(field_name="text", datatype=DataType.VARCHAR, max_length=65535)
    schema.add_field(field_name='metadata', datatype=DataType.JSON)

    print(f'Created schema for collection {collection_name}')

    # 3. Prepare index parameters
    index_params = client.prepare_index_params()

    # 4. Add indexes
    index_params.add_index(
        field_name="id",
        index_type="STL_SORT"
    )

    index_params.add_index(
        field_name="vector", 
        index_type="AUTOINDEX",
        metric_type="COSINE",
    )

    print(f'Added indexes to collection {collection_name}')

    # 3. Create a collection
    client.create_collection(
        collection_name=collection_name,
        schema=schema,
        index_params=index_params
    )

    print(f'Created collection {collection_name}')

def create_code_context_collection(collection_name, dimension):
    if client.has_collection(collection_name):
        return
    # 1. Create schema
    schema = MilvusClient.create_schema(
        auto_id=True,
        enable_dynamic_field=False,
    )

    # 2. Add fields to schema
    schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)
    schema.add_field(field_name="vector", datatype=DataType.FLOAT_VECTOR, dim=dimension)
    schema.add_field(field_name="text", datatype=DataType.VARCHAR, max_length=65535)
    schema.add_field(field_name='metadata', datatype=DataType.JSON)
    schema.add_field(field_name='pam_slug', datatype=DataType.VARCHAR, max_length=65535)

    print(f'Created schema for collection {collection_name}')

    # 3. Prepare index parameters
    index_params = client.prepare_index_params()

    # 4. Add indexes
    index_params.add_index(
        field_name="id",
        index_type="STL_SORT"
    )

    index_params.add_index(
        field_name="vector", 
        index_type="AUTOINDEX",
        metric_type="COSINE",
    )

    index_params.add_index(
        field_name="pam_slug", 
        index_type="AUTOINDEX",
        metric_type="L2",
    )

    print(f'Added indexes to collection {collection_name}')

    # 3. Create a collection
    client.create_collection(
        collection_name=collection_name,
        schema=schema,
        index_params=index_params
    )

    print(f'Created collection {collection_name}')


def collection_exists(collection_name):
    return client.has_collection(collection_name=collection_name)

    
def insert_vectors(collection_name, docs, code=False, dimension=None):
    assert dimension is not None, "Milvus insert_vectors: Dimension must be provided"

    if not client.has_collection(collection_name):
        if code:
            create_code_context_collection(collection_name, dimension)
        else:
            create_context_collection(collection_name, dimension)

    try:
        result = client.insert(
            collection_name=collection_name,
            data=docs,
        )
    except Exception as e:
        logger.error(f'Exception while inserting vectors into collection {collection_name}: {traceback.format_exc()}')
        raise e

    ids = result['ids']

    # logger.info(f'Upserted {len(docs)} vectors into collection {collection_name}')

    return ids


def delete_vectors(collection_name, ids):
    if not client.has_collection(collection_name):
        return

    try:
        client.delete(
            collection_name=collection_name,
            ids=ids
        )
    except Exception as e:
        logger.error(f'Exception while deleting vectors from collection {collection_name}: {traceback.format_exc()}')

    # logger.info(f'Deleted {len(ids)} vectors from collection {collection_name}')


def delete_vectors_by_filter(collection_name, filter):
    if not client.has_collection(collection_name):
        return

    try:
        response = client.delete(
            collection_name=collection_name,
            filter=filter
        )
    except Exception as e:
        logger.error(f'Exception while deleting vectors from collection {collection_name}: {traceback.format_exc()}')

    # logger.info(f'Deleted {response["delete_count"]} vectors from collection {collection_name}')


def search_for_closest(collection_name, vector, pam_type, sitemap_constraint, top_k=1, column='title'):
    if column not in ['title', 'description', 'content']:
        raise ValueError(f'Invalid column: {column}')

    
    try:
        anns_field = f'{column}_vector'
        if sitemap_constraint:
            filter = f'on_sitemap == True and pam_type == "{pam_type}"'
        else:
            filter = f'pam_type == "{pam_type}"'

        results = client.search(
            collection_name=collection_name,
            data=[vector],
            anns_field=anns_field,
            top_k=top_k + 1, # +1 to exclude the query vector itself
            output_fields=['title', 'slug'],
            filter=filter
        )
    except Exception as e:
        logger.error(f'Exception while searching for closest vectors in collection {collection_name}: {traceback.format_exc()}')
        return []

    # order by distance
    results = sorted(results[0], key=lambda x: x['distance'])

    return results


def delete_non_positive_scores(collection_name):
    filter = f'metadata["score"] <= 0'
    try:
        client.delete(
            collection_name=collection_name,
            filter=filter
        )
    except Exception as e:
        logger.error(f'Exception while deleting vectors from collection {collection_name}: {traceback.format_exc()}')

    logger.info(f'Deleted non-positive score vectors from collection {collection_name}')


def rename_collection(old_collection_name, new_collection_name):
    try:
        client.rename_collection(old_collection_name, new_collection_name)
    except Exception as e:
        logger.error(f'Exception while renaming collection {old_collection_name} to {new_collection_name}: {traceback.format_exc()}')

    logger.info(f'Renamed collection {old_collection_name} to {new_collection_name}')

    
def fetch_vectors(collection_name, filter, output_fields=None):
    if not client.has_collection(collection_name):
        return []

    try:
        results = client.query(
            collection_name=collection_name,
            filter=filter,
            output_fields=output_fields
        )
    except Exception as e:
        logger.error(f'Exception while fetching vectors from collection {collection_name}: {traceback.format_exc()}')
        return []

    return results

def merge_splits(milvus_client, text_embedding, fetched_doc, collection_name, link_key, link, code=False, merge_limit=None):
    # TODO: This does not have question / user question / enhanced question separation. It only uses the question.
    # Merge fetched doc with its other splits
    merged_text = {}
    used_indices = set()

    if merge_limit:
        # Get the closest vector's split_num (should be in fetched_doc)
        closest_split_num = fetched_doc['entity']['metadata'].get('split_num', 1)
        merged_text[closest_split_num] = fetched_doc['entity']['text']
        used_indices = {closest_split_num}

        # Determine potential adjacent indices
        adjacent_indices = [closest_split_num - 2, closest_split_num - 1, closest_split_num + 1, closest_split_num + 2]
        
        # Query for adjacent splits
        if adjacent_indices:
            adjacent_filter = " || ".join([f'metadata["split_num"] == {idx}' for idx in adjacent_indices if idx >= 0])
            if adjacent_filter:
                adjacent_results = milvus_client.search(
                    collection_name=collection_name,
                    data=[text_embedding],
                    limit=4,  # Max number of adjacent splits we're looking for
                    output_fields=['text', 'metadata'],
                    filter=f'metadata["{link_key}"] == "{link}" && ({adjacent_filter})'
                )[0]

                adjacent_results.sort(key=lambda x: x['entity']['metadata'].get('split_num', 1))

                if len(adjacent_results) > 2:
                    adjacent_results = adjacent_results[1:3] # Get the middle to find the closest adjacents

                for result in adjacent_results:
                    split_num = result['entity']['metadata'].get('split_num', len(merged_text))
                    if split_num not in used_indices:
                        merged_text[split_num] = result['entity']['text']
                        used_indices.add(split_num)

        # Get additional non-adjacent splits (up to 3 more)
        exclude_filter = " && ".join([f'metadata["split_num"] != {idx}' for idx in used_indices])
        additional_results = milvus_client.search(
            collection_name=collection_name,
            data=[text_embedding],
            limit=merge_limit - len(used_indices),
            output_fields=['text', 'metadata'],
            filter=f'metadata["{link_key}"] == "{link}" && ({exclude_filter})'
        )[0]

        for result in additional_results:
            split_num = result['entity']['metadata'].get('split_num', len(merged_text))
            if split_num not in used_indices:
                merged_text[split_num] = result['entity']['text']
                used_indices.add(split_num)
    else:
        results = milvus_client.search(
            collection_name=collection_name, 
            data=[text_embedding], 
            limit=16384,
            output_fields=['text', 'metadata'], 
            filter=f'metadata["{link_key}"] == "{link}"'
        )[0]
        for result in results:
            split_num = result['entity']['metadata'].get('split_num', len(merged_text))
            merged_text[split_num] = result['entity']['text']
            used_indices.add(split_num)

    # Check if this is an Excel document
    
    sorted_indices = sorted(merged_text.keys())
    merged_parts = []
    
    for i, idx in enumerate(sorted_indices):
        if i > 0 and sorted_indices[i] - sorted_indices[i-1] > 1:
            merged_parts.append("\n...truncated...\n")
        merged_parts.append(merged_text[idx])

    fetched_doc['entity']['text'] = '\n'.join(merged_parts)

    return fetched_doc

def rerank_texts(query, texts):
    # Using BAAI/bge-reranker-large model for reranking
    # This model's input size is limited to 512 tokens and batch size limited to 32
    # We will try to rerank the results in batches
    max_limits = [1300, 1200, 1000, 800, 500, 100]
    url = settings.RERANK_API_URL
    headers = {"Content-Type": "application/json"}
    if settings.RERANK_API_KEY:
        headers["Authorization"] = f"Bearer {settings.RERANK_API_KEY}"

    BATCH_SIZE = 32
    all_results = []
    
    # Process texts in batches of 32
    for batch_start in range(0, len(texts), BATCH_SIZE):
        batch_end = min(batch_start + BATCH_SIZE, len(texts))
        batch_texts = texts[batch_start:batch_end]
        batch_results = None
        
        # Try with original query first
        for limit in max_limits:
            truncated_texts = [text[:limit] for text in batch_texts]
            data = json.dumps({"query": query, "texts": truncated_texts})
            
            try:
                response = requests.post(url, headers=headers, data=data, timeout=30)
            except Exception as e:
                logger.error(f'Reranking: Error while reranking the batch {batch_start}-{batch_end}: {[text[:100] for text in batch_texts]}. Response: {e}. Url: {url}')
                continue  # Try with a smaller limit instead of returning None immediately
            
            if response.status_code == 200:
                batch_results = response.json()
                break
            
            if response.reason == "Payload Too Large" and response.status_code == 413:
                # '{"error":"Input validation error: `inputs` must have less than 512 tokens. Given: 565","error_type":"Validation"}'
                logger.warning(f'Reranking: Text is too long for limit {limit}. Trying again with new limit. Question: {query}')
                continue
        
        # If all limits failed with original query, try with shorter query
        if batch_results is None and len(query) > 200:
            short_query = query[:200]
            logger.warning(f'Reranking: Trying with shortened query for batch {batch_start}-{batch_end}. Original length: {len(query)}, new length: 200')
            
            for limit in max_limits:
                truncated_texts = [text[:limit] for text in batch_texts]
                data = json.dumps({"query": short_query, "texts": truncated_texts})
                
                try:
                    response = requests.post(url, headers=headers, data=data, timeout=30)
                except Exception as e:
                    logger.error(f'Reranking: Error while reranking with shortened query: {e}. Url: {url}')
                    continue
                
                if response.status_code == 200:
                    batch_results = response.json()
                    break
                
                if response.reason == "Payload Too Large" and response.status_code == 413:
                    logger.warning(f'Reranking: Text is too long for limit {limit} with shortened query. Trying again with new limit.')
                    continue
        
        if batch_results is None:
            logger.error(f'Reranking: Tried all the limits for batch {batch_start}-{batch_end}. Error while reranking the batch: {[text[:100] for text in batch_texts]}. Response: {response.text if "response" in locals() else "No response"}. Url: {url}')
            return None
        
        # Adjust indices to be relative to the full list
        for result in batch_results:
            result['index'] += batch_start
        
        all_results.extend(batch_results)
    
    # Sort results by score to maintain the same behavior as before
    all_results.sort(key=lambda x: x['score'], reverse=True)
    return all_results


def vector_db_fetch(
    milvus_client, 
    collection_name, 
    question, 
    pam_type_slug, 
    user_question, 
    enhanced_question):
    from core.models import PamType
    pam_type = PamType.objects.get(slug=pam_type_slug)
    
    start_embedding = time.perf_counter()
    
    # Prepare texts to embed
    texts_to_embed = [question] # Assuming question is always present

    text_embedding_user = None
    text_embedding_enhanced_question = None
    if user_question and len(user_question) < 300:
        texts_to_embed.append(user_question)
    else:
        text_embedding_user = None
        code_embedding_user = None

    if enhanced_question:
        texts_to_embed.append(enhanced_question)
    else:
        text_embedding_enhanced_question = None
        code_embedding_enhanced_question = None
    
    # Get all text and code embeddings in two batched calls
    embedding_start = time.perf_counter()
    text_embeddings = embed_texts_with_model(texts_to_embed)

    # Unpack the embeddings
    text_embedding = text_embeddings[0]

    text_collection_name = pam_type.milvus_collection_name
    
    all_docs = {}
    search_params = None

    def fetch_sources():
        sources = []
        question_milvus_limit = 3
            
        batch = milvus_client.search(
            collection_name=text_collection_name,
            data=[text_embedding],
            limit=question_milvus_limit,
            output_fields=['id', 'text', 'metadata'],
            filter='metadata["type"] not in ["question", "answer", "comment"]',
            search_params=search_params,
        )[0]

        for index, item in enumerate(batch):
            if len(sources) >= 3:
                break
            
            try:
                link = batch[index]['entity']['metadata'].get('link') or batch[index]['entity']['metadata'].get('url')
                if link and link not in [doc['entity']['metadata'].get('link') or doc['entity']['metadata'].get('url') for doc in sources]:
                    merged_doc = merge_splits(milvus_client, text_embedding, batch[index], text_collection_name, 'link' if 'link' in batch[index]['entity']['metadata'] else 'url', link, code=False, merge_limit=6)
                    sources.append(merged_doc)
            except Exception as e:
                logger.error(f'Error while fetching sources: {e}', exc_info=True)
        return sources
   
    try:
        try:
            sources = fetch_sources()
            for source in sources:
                source['prefix'] = 'Text'
        except Exception as e:
            logger.error(f'Error while fetching sources: {e}', exc_info=True)
            sources = []
    except Exception as e:
        logger.info(f'Vector db fetch failed for question: {question}. Error: {e}', exc_info=True)
        sources = []

    return sources



def prepare_contexts(contexts):
    references = {}
    formatted_contexts = []
    # The contexts are already sorted by their trust score
    
    # Find the PDF files that need to be masked
    file_links = []
    for context in contexts:
        if ('entity' in context and 
            'metadata' in context['entity'] and 
            'type' in context['entity']['metadata'] and 
            context['entity']['metadata']['type'] in ['PDF'] and 
            'link' in context['entity']['metadata']):
            file_links.append(context['entity']['metadata']['link'])
    
    private_file_links = set()
    if file_links:
        from core.models import DataSource
        private_file_links = set(DataSource.objects.filter(url__in=file_links, private=True).values_list('url', flat=True))

    for context_num, context in enumerate(contexts, start=1):
        if 'type' in context['entity']['metadata'] and context['entity']['metadata']['type'] in ['PDF', 'YOUTUBE']:
            from core.gcp import replace_media_root_with_base_url
            # Data Sources except Github Repo (unchanged)
            metadata = {
                'type': context['entity']['metadata']['type'],
                'title': context['entity']['metadata']['title'],
                'link': context['entity']['metadata']['link']
            }
            
            # Remove link from metadata if it's a private PDF
            if metadata['type'] in ['PDF', 'EXCEL']:
                if metadata['link'] in private_file_links:
                    metadata['link'] = None
                else:
                    metadata['link'] = replace_media_root_with_base_url(metadata['link'])

            context_parts = [
                f"<{context['prefix']} context>\n",
                f"Context {context_num}:",
                f"Metadata: '''{metadata}'''",
                f"Text: '''{context['entity']['text']}'''"
                f"</{context['prefix']} context>"
            ]
            
            formatted_contexts.append('\n'.join(context_parts))

            references[context['entity']['metadata']['title']] = {
                'question': context['entity']['metadata']['title'],
                'link': context['entity']['metadata']['link']
            }
        else:
            # YC essays or videos (unchanged)
            metadata = {
                'title': context['entity']['metadata']['title'],
                'author': context['entity']['metadata']['author'],
            }
            if 'type' in context['entity']['metadata']:
                # Essay
                metadata['type'] = context['entity']['metadata']['type']
                link = context['entity']['metadata']['url']
                metadata['link'] = link
            else:
                # YC videos
                metadata['view_count'] = context['entity']['metadata']['view_count']
                link = f'https://www.youtube.com/watch?v={context["entity"]["metadata"]["source"]}'
                metadata['link'] = link
            
            context_parts = [
                f"<{context['prefix']} context>\n",
                f"Context {context_num}:",
                f"Metadata: '''{metadata}'''",
                f"Text: '''{context['entity']['text']}'''"
                f"</{context['prefix']} context>"
            ]
            
            formatted_contexts.append('\n'.join(context_parts))

            references[context['entity']['metadata']['title']] = {
                'question': context['entity']['metadata']['title'],
                'link': link
            }

    formatted_contexts = '\n\n'.join(formatted_contexts)
    
    # Get unique references
    references = list(references.values())

    return {'contexts': formatted_contexts}, references


def get_contexts(
    milvus_client, 
    collection_name, 
    question, 
    pam_type_slug, 
    user_question, 
    enhanced_question):
    times = {
        'vector_db_fetch': {},
        'prepare_contexts': 0,
        'context_distances_processing': 0
    }
    
    try:
        contexts = vector_db_fetch(
            milvus_client, 
            collection_name, 
            question, 
            pam_type_slug, 
            user_question, 
            enhanced_question)
        
    except Exception as e:
        logger.error(f'Error while fetching the context from the vector database: {e}', exc_info=True)
        contexts = []

    logger.debug(f'Contexts: {contexts}')
    
    start_prepare_contexts = time.perf_counter()
    context_vals, links = prepare_contexts(contexts)
    times['prepare_contexts'] = time.perf_counter() - start_prepare_contexts
    
    start_context_distances = time.perf_counter()
    context_distances = []
    for ctx in contexts:
        context_distances.append({'context_id': ctx['id'],'distance': ctx['distance']})

    times['context_distances_processing'] = time.perf_counter() - start_context_distances
    
    return context_vals, links, context_distances