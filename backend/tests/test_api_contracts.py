from app.main import app


def test_public_endpoints_are_registered_in_openapi() -> None:
    paths = app.openapi()["paths"]
    expected = {
        ("/health/live", "get"),
        ("/health/ready", "get"),
        ("/v1/documents", "get"),
        ("/v1/documents/upload", "post"),
        ("/v1/search/dense", "post"),
        ("/v1/search/hybrid", "post"),
        ("/v1/search/graph", "post"),
        ("/v1/answers", "post"),
        ("/v1/graph/status", "get"),
        ("/v1/graph/reindex", "post"),
        ("/v1/graph/jobs", "get"),
        ("/v1/graph/entities", "get"),
        ("/v1/graph/entities/{entity_id}", "get"),
        ("/v1/metrics/overview", "get"),
    }

    registered = {(path, method) for path, operations in paths.items() for method in operations}

    assert expected <= registered


def test_search_and_answer_request_schemas_are_documented() -> None:
    schemas = app.openapi()["components"]["schemas"]

    assert {"query", "top_k"} <= set(schemas["DenseSearchRequest"]["properties"])
    assert {"candidate_k", "rrf_k"} <= set(schemas["HybridSearchRequest"]["properties"])
    assert {"question", "retrieval_mode", "top_k", "candidate_k", "max_hops"} <= set(
        schemas["AnswerRequest"]["properties"]
    )


def test_document_upload_is_documented_as_multipart_form_data() -> None:
    operation = app.openapi()["paths"]["/v1/documents/upload"]["post"]
    content_types = operation["requestBody"]["content"]

    assert "multipart/form-data" in content_types
    properties = content_types["multipart/form-data"]["schema"]["$ref"]
    assert properties.endswith("/Body_upload_pdf_v1_documents_upload_post")
