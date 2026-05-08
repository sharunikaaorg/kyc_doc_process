"""
Orchestrator Agent - Main API endpoint handler and agent coordination
"""

import asyncio
import logging
import tempfile
import os
from typing import Optional, Dict, Any
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse

from models.schemas import ProcessingResult, AgentResponse
from agents.ingestion import IngestionAgent
from agents.classifier import ClassifierAgent
from agents.extractor import ExtractorAgent
from agents.validator import ValidatorAgent
from agents.masker import MaskerAgent
from agents.aggregator import AggregatorAgent
from utils.logger import get_logger, setup_pii_redaction

# Setup logging with PII redaction
logger = get_logger(__name__)
setup_pii_redaction()

router = APIRouter()


class OrchestratorAgent:
    """
    Orchestrator Agent - Entry point for document processing pipeline
    Coordinates all other agents in the correct sequence
    """
    
    def __init__(self):
        self.ingestion_agent = IngestionAgent()
        self.classifier_agent = ClassifierAgent()
        self.extractor_agent = ExtractorAgent()
        self.validator_agent = ValidatorAgent()
        self.masker_agent = MaskerAgent()
        self.aggregator_agent = AggregatorAgent()
    
    async def process_document(self, file: UploadFile) -> ProcessingResult:
        """
        Main processing pipeline coordinator
        
        Pipeline flow:
        Orchestrator → Ingestion → [PDF Text Agent | OCR Agent]
                     → Classifier → Extractor (LLM)
                     → [Validator ‖ Masker] (parallel)
                     → Aggregator → JSON response
        """
        try:
            logger.info(f"Processing document: {file.filename}, content_type: {file.content_type}")
            
            # Step 1: Ingestion - Read and route file
            logger.info("Step 1: Starting ingestion...")
            ingestion_result = await self.ingestion_agent.process_file(file)
            if not ingestion_result.success:
                raise HTTPException(status_code=400, detail=f"Ingestion failed: {ingestion_result.error}")
            
            raw_text = ingestion_result.data.raw_text
            logger.info(f"Ingestion completed. Processing path: {ingestion_result.data.processing_path}")
            
            # Step 2: Classification - Identify document type
            logger.info("Step 2: Starting classification...")
            classifier_result = await self.classifier_agent.classify_document(raw_text)
            if not classifier_result.success:
                return ProcessingResult(
                    document_type=None,
                    confidence=0.0,
                    fields={},
                    masked=False,
                    field_level_scores={},
                    extraction_warnings=[],
                    error="unsupported_document_type",
                    error_detail=classifier_result.error or "Document could not be classified as one of the five supported types."
                )
            
            doc_type = classifier_result.data.document_type
            confidence = classifier_result.data.confidence
            logger.info(f"Document classified as: {doc_type} (confidence: {confidence:.3f})")
            
            # Step 3: Extraction - Extract structured fields using LLM
            logger.info("Step 3: Starting field extraction...")
            extractor_result = await self.extractor_agent.extract_fields(raw_text, doc_type)
            if not extractor_result.success:
                raise HTTPException(status_code=500, detail=f"Extraction failed: {extractor_result.error}")
            
            extracted_fields = extractor_result.data.fields
            field_confidence = extractor_result.data.field_confidence
            logger.info("Field extraction completed")
            
            # Step 4: Parallel Processing - Validator and Masker run in parallel
            logger.info("Step 4: Starting parallel validation and masking...")
            validator_task = self.validator_agent.validate_fields(extracted_fields, doc_type)
            masker_task = self.masker_agent.mask_fields(extracted_fields, doc_type)
            
            # Execute validation and masking in parallel
            validator_result, masker_result = await asyncio.gather(
                validator_task,
                masker_task,
                return_exceptions=True
            )
            
            # Handle any exceptions from parallel execution
            if isinstance(validator_result, Exception):
                raise HTTPException(status_code=500, detail=f"Validation failed: {str(validator_result)}")
            if isinstance(masker_result, Exception):
                raise HTTPException(status_code=500, detail=f"Masking failed: {str(masker_result)}")
            
            if not validator_result.success:
                raise HTTPException(status_code=500, detail=f"Validation failed: {validator_result.error}")
            if not masker_result.success:
                raise HTTPException(status_code=500, detail=f"Masking failed: {masker_result.error}")
            
            logger.info("Parallel validation and masking completed")
            
            # Step 5: Aggregation - Merge results into final JSON
            logger.info("Step 5: Starting result aggregation...")
            final_result = await self.aggregator_agent.aggregate_results(
                doc_type=doc_type,
                confidence=confidence,
                field_confidence=field_confidence,
                validator_result=validator_result.data,
                masker_result=masker_result.data
            )
            
            if not final_result.success:
                raise HTTPException(status_code=500, detail=f"Aggregation failed: {final_result.error}")
            
            logger.info("Document processing pipeline completed successfully")
            return final_result.data
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Unexpected error in orchestrator: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Pipeline internal error: {str(e)}")


# Global orchestrator instance
orchestrator = OrchestratorAgent()


@router.post("/process", response_model=ProcessingResult)
async def process_kyc_document(
    file: UploadFile = File(..., description="Document file (PDF, PNG, JPEG, TIFF)")
) -> ProcessingResult:
    """
    Process KYC document and extract structured fields
    
    Supported document types: Aadhaar Card, PAN Card, Voter ID, Driving Licence, Passport
    
    Returns:
    - HTTP 200: Success (document processed, may include warnings)
    - HTTP 422: Unsupported document type (error_json returned in body)
    - HTTP 400: File unreadable/corrupt
    - HTTP 500: Pipeline internal error
    """
    
    # Validate file type (by MIME type or file extension)
    allowed_types = [
        "application/pdf",
        "image/png", "image/jpeg", "image/jpg", "image/tiff", "image/tif"
    ]
    allowed_extensions = {".pdf", ".png", ".jpg", ".jpeg", ".tiff", ".tif"}
    
    ext = os.path.splitext(file.filename or "")[1].lower()
    if file.content_type not in allowed_types and ext not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {file.content_type}. Allowed types: {', '.join(allowed_types)}"
        )
    
    # Validate file size (max 10MB)
    max_size = 10 * 1024 * 1024  # 10MB
    file_content = await file.read()
    await file.seek(0)  # Reset file pointer
    
    if len(file_content) > max_size:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Maximum size: 10MB, received: {len(file_content)/1024/1024:.2f}MB"
        )
    
    try:
        # Process document through pipeline
        result = await orchestrator.process_document(file)
        
        # Return appropriate HTTP status based on result
        if result.error:
            return JSONResponse(
                status_code=422,
                content=result.dict()
            )
        else:
            return result
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error processing document: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail="Internal server error processing document"
        )