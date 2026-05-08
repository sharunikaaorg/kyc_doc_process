"""
Aggregator Agent - Merges validator warnings and masked fields into final JSON
"""

from typing import Dict, Any
from models.schemas import ProcessingResult, ValidatorResult, MaskerResult, AgentResponse
from utils.logger import get_logger

logger = get_logger(__name__)


class AggregatorAgent:
    """
    Aggregator Agent - Merges outputs from Validator and Masker into final response
    
    Combines:
    - Document type and classification confidence
    - Masked fields from Masker agent
    - Warnings from Validator agent
    - Field-level confidence scores from Extractor
    """
    
    def __init__(self):
        self.name = "Aggregator Agent"
    
    async def aggregate_results(
        self,
        doc_type: str,
        confidence: float,
        field_confidence: Dict[str, float],
        validator_result: ValidatorResult,
        masker_result: MaskerResult
    ) -> AgentResponse:
        """
        Aggregate all processing results into final JSON response
        
        Args:
            doc_type: Classified document type
            confidence: Classification confidence
            field_confidence: Field-level extraction confidence scores
            validator_result: Results from validator agent
            masker_result: Results from masker agent
            
        Returns:
            AgentResponse with ProcessingResult
        """
        try:
            logger.info("Starting result aggregation...")
            
            # Build final response according to expected output structure
            final_result = ProcessingResult(
                document_type=doc_type,
                confidence=confidence,
                fields=masker_result.masked_fields,
                masked=masker_result.masking_applied,
                field_level_scores=field_confidence,
                extraction_warnings=validator_result.warnings,
                error=None,
                error_detail=None
            )
            
            # Validate that no sensitive data leaked through
            if not self._validate_response_security(final_result):
                logger.error("Security validation failed - sensitive data may be present")
                # Create a safe error response
                return AgentResponse(
                    success=False,
                    error="Response security validation failed"
                )
            
            # Log summary (with PII redaction)
            self._log_processing_summary(final_result)
            
            logger.info("Result aggregation completed successfully")
            
            return AgentResponse(
                success=True,
                data=final_result
            )
        
        except Exception as e:
            logger.error(f"Error in result aggregation: {str(e)}")
            return AgentResponse(
                success=False,
                error=f"Aggregation failed: {str(e)}"
            )
    
    def _validate_response_security(self, result: ProcessingResult) -> bool:
        """
        Validate that the final response doesn't contain unmasked sensitive data
        
        Args:
            result: Final processing result
            
        Returns:
            True if secure, False if potentially contains sensitive data
        """
        try:
            # Check for unmasked Aadhaar numbers in Aadhaar documents
            if result.document_type == "aadhaar":
                aadhaar_number = result.fields.get("aadhaar_number")
                
                if aadhaar_number:
                    # Ensure Aadhaar number is properly masked
                    if not self._is_properly_masked_aadhaar(aadhaar_number):
                        logger.error("Unmasked Aadhaar number detected in response")
                        return False
                    
                    # Ensure masking flag is set
                    if not result.masked:
                        logger.error("Masking flag not set for Aadhaar document")
                        return False
            
            # Check all field values for potential sensitive patterns
            for field_name, field_value in result.fields.items():
                if isinstance(field_value, str):
                    if self._contains_sensitive_pattern(field_value):
                        logger.warning(f"Potential sensitive pattern in field {field_name}")
                        # Don't fail for warnings, just log
            
            return True
        
        except Exception as e:
            logger.error(f"Security validation failed: {e}")
            return False
    
    def _is_properly_masked_aadhaar(self, aadhaar_number: str) -> bool:
        """
        Check if Aadhaar number is properly masked
        
        Args:
            aadhaar_number: Aadhaar number to check
            
        Returns:
            True if properly masked, False otherwise
        """
        # Expected format: "XXXX XXXX NNNN" where N is digit
        import re
        
        # Pattern for properly masked Aadhaar
        masked_pattern = re.compile(r'^XXXX XXXX \d{4}$')
        
        return bool(masked_pattern.match(aadhaar_number))
    
    def _contains_sensitive_pattern(self, text: str) -> bool:
        """
        Check if text contains potential sensitive patterns
        
        Args:
            text: Text to check
            
        Returns:
            True if contains sensitive patterns, False otherwise
        """
        import re
        
        # Look for 12-digit sequences (potential unmasked Aadhaar)
        if re.search(r'\b\d{12}\b', text):
            return True
        
        # Look for PAN-like patterns in non-PAN fields
        if re.search(r'\b[A-Z]{5}\d{4}[A-Z]\b', text):
            # This is OK for PAN fields, but might be sensitive elsewhere
            pass
        
        return False
    
    def _log_processing_summary(self, result: ProcessingResult):
        """
        Log processing summary with PII redaction
        
        Args:
            result: Final processing result
        """
        try:
            summary = {
                "document_type": result.document_type,
                "confidence": result.confidence,
                "fields_count": len(result.fields),
                "masked": result.masked,
                "warnings_count": len(result.extraction_warnings),
                "has_error": result.error is not None
            }
            
            # Log field names (not values) for debugging
            field_names = list(result.fields.keys())
            
            logger.info(f"Processing summary: {summary}")
            logger.info(f"Extracted fields: {field_names}")
            
            if result.extraction_warnings:
                logger.info(f"Warnings: {result.extraction_warnings}")
            
            if result.error:
                logger.warning(f"Error in result: {result.error}")
        
        except Exception as e:
            logger.error(f"Failed to log processing summary: {e}")
    
    def create_error_response(self, error_type: str, error_detail: str) -> ProcessingResult:
        """
        Create standardized error response
        
        Args:
            error_type: Type of error (e.g., "unsupported_document_type")
            error_detail: Detailed error message
            
        Returns:
            ProcessingResult with error information
        """
        return ProcessingResult(
            document_type=None,
            confidence=0.0,
            fields={},
            masked=False,
            field_level_scores={},
            extraction_warnings=[],
            error=error_type,
            error_detail=error_detail
        )
    
    def get_response_stats(self, result: ProcessingResult) -> Dict[str, Any]:
        """
        Get statistics about the processing result
        
        Args:
            result: Processing result
            
        Returns:
            Dictionary with response statistics
        """
        stats = {
            "success": result.error is None,
            "document_type": result.document_type,
            "classification_confidence": result.confidence,
            "fields_extracted": len(result.fields),
            "fields_with_confidence": len(result.field_level_scores),
            "warnings_generated": len(result.extraction_warnings),
            "masking_applied": result.masked,
            "has_errors": result.error is not None
        }
        
        # Calculate average field confidence
        if result.field_level_scores:
            avg_confidence = sum(result.field_level_scores.values()) / len(result.field_level_scores)
            stats["average_field_confidence"] = round(avg_confidence, 3)
        else:
            stats["average_field_confidence"] = 0.0
        
        # Categorize warnings
        warning_types = {}
        for warning in result.extraction_warnings:
            category = warning.split('_')[0] if '_' in warning else 'other'
            warning_types[category] = warning_types.get(category, 0) + 1
        
        stats["warning_categories"] = warning_types
        
        return stats