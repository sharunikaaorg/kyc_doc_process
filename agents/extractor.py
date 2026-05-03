"""
Extractor Agent - LLM-based field extraction using schema-guided prompts
"""

import json
import re
from typing import Dict, Any, Optional
from groq import Groq
import os

from models.schemas import ExtractorResult, AgentResponse, SUPPORTED_DOCUMENT_TYPES
from utils.logger import get_logger

logger = get_logger(__name__)


class ExtractorAgent:
    """
    Extractor Agent - Extracts structured fields using LLM with schema-guided prompts
    
    Uses document-type-specific system prompts that:
    - List every required field by name
    - Specify expected format (e.g., dob → YYYY-MM-DD)
    - Instruct model to return only valid JSON
    - Instruct model to emit null for unreadable fields
    - Include field_confidence block (0.0–1.0 per field)
    """
    
    def __init__(self):
        self.name = "Extractor Agent"
        
        # Initialize Groq client
        api_key = os.getenv("GROQ_API_KEY")
        if api_key:
            self.groq_client = Groq(api_key=api_key)
        else:
            self.groq_client = None
            logger.warning("GROQ_API_KEY not found. Extractor agent will not function without it.")
        
        # Define extraction schemas and prompts for each document type
        self.extraction_prompts = {
            "aadhaar": self._create_aadhaar_prompt(),
            "pan": self._create_pan_prompt(),
            "voter_id": self._create_voter_id_prompt(),
            "driving_licence": self._create_driving_licence_prompt(),
            "passport": self._create_passport_prompt()
        }
    
    async def extract_fields(self, raw_text: str, document_type: str) -> AgentResponse:
        """
        Extract structured fields from raw text using LLM
        
        Args:
            raw_text: Raw text extracted from document
            document_type: Type of document (aadhaar, pan, etc.)
            
        Returns:
            AgentResponse with ExtractorResult
        """
        try:
            logger.info(f"Starting field extraction for document type: {document_type}")
            
            if not self.groq_client:
                return AgentResponse(
                    success=False,
                    error="GROQ_API_KEY not configured. Please set your Groq API key in the .env file."
                )
            
            if document_type not in SUPPORTED_DOCUMENT_TYPES:
                return AgentResponse(
                    success=False,
                    error=f"Unsupported document type: {document_type}"
                )
            
            if not raw_text or not raw_text.strip():
                return AgentResponse(
                    success=False,
                    error="No text provided for extraction"
                )
            
            # Get extraction prompt for document type
            system_prompt = self.extraction_prompts[document_type]
            
            # Create user message with the raw text
            user_prompt = f"Extract fields from this {document_type} document:\n\n{raw_text}"
            
            # Call Groq for field extraction
            logger.info("Calling Groq for field extraction...")
            response = self.groq_client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                max_tokens=1000,
                temperature=0.1
            )
            
            # Parse response
            response_text = response.choices[0].message.content.strip()
            logger.info(f"LLM response received ({len(response_text)} characters)")
            
            # Extract JSON from response
            extracted_data = self._parse_extraction_response(response_text)
            
            if not extracted_data:
                return AgentResponse(
                    success=False,
                    error="Failed to parse extraction response as JSON"
                )
            
            # Separate fields and confidence scores
            fields = {k: v for k, v in extracted_data.items() if k != "field_confidence"}
            field_confidence = extracted_data.get("field_confidence", {})
            
            # Validate extracted fields against schema
            validated_fields = self._validate_extracted_fields(fields, document_type)
            
            logger.info(f"Field extraction completed. Extracted {len(validated_fields)} fields")
            
            return AgentResponse(
                success=True,
                data=ExtractorResult(
                    fields=validated_fields,
                    field_confidence=field_confidence
                )
            )
        
        except Exception as e:
            logger.error(f"Error in field extraction: {str(e)}")
            return AgentResponse(
                success=False,
                error=f"Field extraction failed: {str(e)}"
            )
    
    def _parse_extraction_response(self, response_text: str) -> Optional[Dict[str, Any]]:
        """
        Parse LLM response and extract JSON
        
        Args:
            response_text: Raw LLM response
            
        Returns:
            Parsed JSON data or None if parsing failed
        """
        try:
            # Try to parse as direct JSON first
            try:
                return json.loads(response_text)
            except json.JSONDecodeError:
                pass
            
            # Look for JSON block in markdown format
            json_match = re.search(r'```(?:json)?\s*\n(.*?)\n```', response_text, re.DOTALL)
            if json_match:
                json_str = json_match.group(1).strip()
                return json.loads(json_str)
            
            # Look for JSON between curly braces
            json_match = re.search(r'(\{.*\})', response_text, re.DOTALL)
            if json_match:
                json_str = json_match.group(1)
                return json.loads(json_str)
            
            logger.error("No valid JSON found in LLM response")
            return None
        
        except Exception as e:
            logger.error(f"Failed to parse extraction response: {e}")
            return None
    
    def _validate_extracted_fields(self, fields: Dict[str, Any], document_type: str) -> Dict[str, Any]:
        """
        Validate extracted fields against document schema
        
        Args:
            fields: Extracted fields
            document_type: Type of document
            
        Returns:
            Validated fields with type conversions
        """
        try:
            schema_class = SUPPORTED_DOCUMENT_TYPES[document_type]
            
            # Create instance to validate fields
            validated_instance = schema_class(**fields)
            
            # Convert back to dict, excluding None values
            validated_dict = {}
            for field_name, field_value in validated_instance.dict().items():
                if field_value is not None:
                    validated_dict[field_name] = field_value
            
            return validated_dict
        
        except Exception as e:
            logger.warning(f"Field validation failed, returning raw fields: {e}")
            # Return raw fields if validation fails
            return {k: v for k, v in fields.items() if v is not None}
    
    def _create_aadhaar_prompt(self) -> str:
        """Create system prompt for Aadhaar card extraction"""
        return """You are an OCR post-processor that extracts structured data from Aadhaar cards.

Extract the following fields from the raw text of an Aadhaar card:
- name: Full name as printed on card (string)
- dob: Date of birth in YYYY-MM-DD format (string)  
- gender: Gender as M, F, or O (string)
- address: Full address as printed (string)
- aadhaar_number: 12-digit Aadhaar number with no spaces (string)
- field_confidence: Confidence score 0.0-1.0 for each field (object)

Return ONLY a JSON object with these exact keys. If a field is unreadable or missing, set it to null. Do not invent or hallucinate values.

Example output format:
{
  "name": "PRIYA SHARMA", 
  "dob": "1990-04-12",
  "gender": "F",
  "address": "12 MG Road, Bengaluru, Karnataka 560001",
  "aadhaar_number": "123456789012",
  "field_confidence": {
    "name": 0.99,
    "dob": 0.95,
    "gender": 0.98,
    "address": 0.85,
    "aadhaar_number": 0.92
  }
}"""

    def _create_pan_prompt(self) -> str:
        """Create system prompt for PAN card extraction"""
        return """You are an OCR post-processor that extracts structured data from PAN cards.

Extract the following fields from the raw text of a PAN card:
- name: Full name as printed on card (string)
- fathers_name: Father's name as printed (string)
- dob: Date of birth in YYYY-MM-DD format (string)
- pan_number: 10-character PAN number in format ABCDE1234F (string)
- field_confidence: Confidence score 0.0-1.0 for each field (object)

Return ONLY a JSON object with these exact keys. If a field is unreadable or missing, set it to null. Do not invent or hallucinate values.

Example output format:
{
  "name": "RAJESH KUMAR",
  "fathers_name": "SURESH KUMAR", 
  "dob": "1985-07-20",
  "pan_number": "ABCDE1234F",
  "field_confidence": {
    "name": 0.97,
    "fathers_name": 0.89,
    "dob": 0.93,
    "pan_number": 0.99
  }
}"""

    def _create_voter_id_prompt(self) -> str:
        """Create system prompt for Voter ID extraction"""
        return """You are an OCR post-processor that extracts structured data from Voter ID cards.

Extract the following fields from the raw text of a Voter ID card:
- name: Full name as printed on card (string)
- relative_name: Father's or husband's name (string)
- dob: Date of birth in YYYY-MM-DD format (string)
- voter_id_number: Voter ID number (string)
- address: Full address as printed (string)
- constituency: Electoral constituency name (string)
- field_confidence: Confidence score 0.0-1.0 for each field (object)

Return ONLY a JSON object with these exact keys. If a field is unreadable or missing, set it to null. Do not invent or hallucinate values.

Example output format:
{
  "name": "ANITA SINGH",
  "relative_name": "RAM SINGH",
  "dob": "1988-03-15", 
  "voter_id_number": "ABC1234567",
  "address": "House No 45, Sector 12, Noida, UP 201301",
  "constituency": "Noida",
  "field_confidence": {
    "name": 0.96,
    "relative_name": 0.91,
    "dob": 0.94,
    "voter_id_number": 0.98,
    "address": 0.87,
    "constituency": 0.89
  }
}"""

    def _create_driving_licence_prompt(self) -> str:
        """Create system prompt for Driving Licence extraction"""
        return """You are an OCR post-processor that extracts structured data from Driving Licence cards.

Extract the following fields from the raw text of a Driving Licence:
- name: Full name as printed on licence (string)
- dob: Date of birth in YYYY-MM-DD format (string)
- dl_number: Driving licence number (string)
- valid_from: Issue date in YYYY-MM-DD format (string)
- valid_until: Expiry date in YYYY-MM-DD format (string)
- vehicle_classes: Array of vehicle class codes like ["LMV", "MCWG"] (array)
- address: Full address as printed (string)
- field_confidence: Confidence score 0.0-1.0 for each field (object)

Return ONLY a JSON object with these exact keys. If a field is unreadable or missing, set it to null. Do not invent or hallucinate values.

Example output format:
{
  "name": "VIKRAM SINGH",
  "dob": "1992-12-08",
  "dl_number": "DL1420110012345",
  "valid_from": "2015-06-10",
  "valid_until": "2035-06-09", 
  "vehicle_classes": ["LMV", "MCWG"],
  "address": "Plot 67, Janakpuri, New Delhi 110058",
  "field_confidence": {
    "name": 0.98,
    "dob": 0.95,
    "dl_number": 0.99,
    "valid_from": 0.93,
    "valid_until": 0.94,
    "vehicle_classes": 0.88,
    "address": 0.86
  }
}"""

    def _create_passport_prompt(self) -> str:
        """Create system prompt for Passport extraction"""  
        return """You are an OCR post-processor that extracts structured data from Indian passports.

Extract the following fields from the raw text of a passport:
- name: Full name as printed in passport (string)
- dob: Date of birth in YYYY-MM-DD format (string)
- passport_number: Passport number (string)
- nationality: 3-letter ISO country code, usually "IND" (string)
- expiry_date: Passport expiry date in YYYY-MM-DD format (string)
- mrz_line: Full MRZ (Machine Readable Zone) string if present (string)
- field_confidence: Confidence score 0.0-1.0 for each field (object)

Return ONLY a JSON object with these exact keys. If a field is unreadable or missing, set it to null. Do not invent or hallucinate values.

Example output format:
{
  "name": "MEERA PATEL",
  "dob": "1987-11-22",
  "passport_number": "A1234567",
  "nationality": "IND",
  "expiry_date": "2030-10-15",
  "mrz_line": "P<INDPATEL<<MEERA<<<<<<<<<<<<<<<<<<<<<<<<<<<A1234567<IND8711225F3010155<<<<<<<<<<<<<<06",
  "field_confidence": {
    "name": 0.97,
    "dob": 0.94,
    "passport_number": 0.99,
    "nationality": 0.98,
    "expiry_date": 0.96,
    "mrz_line": 0.91
  }
}"""