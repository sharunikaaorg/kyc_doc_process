"""
Validator Agent - Validates extracted fields with document-specific rules
"""

import re
from datetime import datetime, date
from typing import Dict, Any, List
from mrz.checker.td1 import TD1CodeChecker
from mrz.checker.td3 import TD3CodeChecker

from models.schemas import ValidatorResult, AgentResponse
from utils.logger import get_logger

logger = get_logger(__name__)


class ValidatorAgent:
    """
    Validator Agent - Validates extracted fields using document-specific rules
    
    Validations by document type:
    - PAN: Regex format validation
    - Aadhaar: Luhn algorithm validation  
    - Driving Licence: Expiry date validation
    - Passport: MRZ checksum validation and field consistency
    - Common: Date format validation
    """
    
    def __init__(self):
        self.name = "Validator Agent"
        
        # PAN format regex
        self.pan_regex = re.compile(r'^[A-Z]{5}[0-9]{4}[A-Z]$')
        
        # Date format regex
        self.date_regex = re.compile(r'^\d{4}-\d{2}-\d{2}$')
    
    async def validate_fields(self, fields: Dict[str, Any], document_type: str) -> AgentResponse:
        """
        Validate extracted fields based on document type
        
        Args:
            fields: Extracted fields to validate
            document_type: Type of document
            
        Returns:
            AgentResponse with ValidatorResult
        """
        try:
            logger.info(f"Starting field validation for document type: {document_type}")
            
            warnings = []
            is_valid = True
            
            # Document-specific validations
            if document_type == "aadhaar":
                aadhaar_warnings = self._validate_aadhaar(fields)
                warnings.extend(aadhaar_warnings)
            
            elif document_type == "pan":
                pan_warnings = self._validate_pan(fields)
                warnings.extend(pan_warnings)
            
            elif document_type == "voter_id":
                voter_warnings = self._validate_voter_id(fields)
                warnings.extend(voter_warnings)
            
            elif document_type == "driving_licence":
                dl_warnings = self._validate_driving_licence(fields)
                warnings.extend(dl_warnings)
            
            elif document_type == "passport":
                passport_warnings = self._validate_passport(fields)
                warnings.extend(passport_warnings)
            
            # Common validations for all document types
            common_warnings = self._validate_common_fields(fields)
            warnings.extend(common_warnings)
            
            # Validation is considered failed only for critical errors
            # Warnings don't fail validation, they just provide information
            
            logger.info(f"Validation completed. {len(warnings)} warnings generated")
            
            return AgentResponse(
                success=True,
                data=ValidatorResult(
                    warnings=warnings,
                    is_valid=is_valid
                )
            )
        
        except Exception as e:
            logger.error(f"Error in field validation: {str(e)}")
            return AgentResponse(
                success=False,
                error=f"Validation failed: {str(e)}"
            )
    
    def _validate_aadhaar(self, fields: Dict[str, Any]) -> List[str]:
        """
        Validate Aadhaar-specific fields
        
        Args:
            fields: Extracted fields
            
        Returns:
            List of warning strings
        """
        warnings = []
        
        # Validate Aadhaar number format and Luhn checksum
        aadhaar_number = fields.get("aadhaar_number")
        if aadhaar_number:
            # Remove spaces and validate length
            clean_aadhaar = aadhaar_number.replace(" ", "")
            
            if len(clean_aadhaar) != 12:
                warnings.append("aadhaar_invalid_length")
            elif not clean_aadhaar.isdigit():
                warnings.append("aadhaar_invalid_format")
            elif not self._validate_luhn(clean_aadhaar):
                warnings.append("aadhaar_luhn_failed")
        
        # Validate gender
        gender = fields.get("gender")
        if gender and gender not in ["M", "F", "O"]:
            warnings.append("aadhaar_invalid_gender")
        
        return warnings
    
    def _validate_pan(self, fields: Dict[str, Any]) -> List[str]:
        """
        Validate PAN-specific fields
        
        Args:
            fields: Extracted fields
            
        Returns:
            List of warning strings
        """
        warnings = []
        
        # Validate PAN number format
        pan_number = fields.get("pan_number")
        if pan_number:
            if not self.pan_regex.match(pan_number):
                warnings.append("pan_format_invalid")
        
        return warnings
    
    def _validate_voter_id(self, fields: Dict[str, Any]) -> List[str]:
        """
        Validate Voter ID specific fields
        
        Args:
            fields: Extracted fields
            
        Returns:
            List of warning strings
        """
        warnings = []
        
        # Voter ID doesn't have specific format validations beyond common ones
        # Could add state-specific validations here if needed
        
        return warnings
    
    def _validate_driving_licence(self, fields: Dict[str, Any]) -> List[str]:
        """
        Validate Driving Licence specific fields
        
        Args:
            fields: Extracted fields
            
        Returns:
            List of warning strings
        """
        warnings = []
        
        # Validate expiry date is in the future
        valid_until = fields.get("valid_until")
        if valid_until:
            try:
                expiry_date = datetime.strptime(valid_until, "%Y-%m-%d").date()
                if expiry_date <= date.today():
                    warnings.append("dl_expired")
            except ValueError:
                warnings.append("dl_invalid_expiry_format")
        
        # Validate date consistency (valid_from should be before valid_until)
        valid_from = fields.get("valid_from")
        if valid_from and valid_until:
            try:
                from_date = datetime.strptime(valid_from, "%Y-%m-%d").date()
                until_date = datetime.strptime(valid_until, "%Y-%m-%d").date()
                
                if from_date >= until_date:
                    warnings.append("dl_invalid_date_range")
            except ValueError:
                pass  # Date format errors already caught above
        
        return warnings
    
    def _validate_passport(self, fields: Dict[str, Any]) -> List[str]:
        """
        Validate Passport specific fields including MRZ
        
        Args:
            fields: Extracted fields
            
        Returns:
            List of warning strings
        """
        warnings = []
        
        # Validate nationality format
        nationality = fields.get("nationality")
        if nationality and len(nationality) != 3:
            warnings.append("passport_invalid_nationality_format")
        
        # Validate MRZ if present
        mrz_line = fields.get("mrz_line")
        if mrz_line:
            mrz_warnings = self._validate_mrz(mrz_line, fields)
            warnings.extend(mrz_warnings)
        
        return warnings
    
    def _validate_mrz(self, mrz_line: str, fields: Dict[str, Any]) -> List[str]:
        """
        Validate MRZ checksum and consistency with biographical data
        
        Args:
            mrz_line: MRZ string
            fields: Biographical fields for comparison
            
        Returns:
            List of warning strings
        """
        warnings = []
        
        try:
            # Determine MRZ type and validate
            if len(mrz_line) == 90:  # TD3 format (3 lines of 30 chars)
                # Split into 3 lines of 30 characters each
                lines = [mrz_line[i:i+30] for i in range(0, 90, 30)]
                mrz_data = '\n'.join(lines)
                
                checker = TD3CodeChecker(mrz_data)
                
            elif len(mrz_line) == 88:  # TD1 format (3 lines of variable length)
                # This is more complex, simplified for now
                checker = None
                
            else:
                warnings.append("mrz_invalid_format")
                return warnings
            
            if checker:
                # Validate checksum
                if not checker.check():
                    warnings.append("mrz_checksum_failed")
                
                # Compare with biographical data
                mrz_fields = checker.fields()
                
                # Compare DOB
                if fields.get("dob") and mrz_fields.get("birth_date"):
                    bio_dob = fields["dob"].replace("-", "")
                    mrz_dob = mrz_fields["birth_date"].replace("-", "")
                    if bio_dob != mrz_dob:
                        warnings.append("mrz_dob_mismatch")
                
                # Compare passport number
                if fields.get("passport_number") and mrz_fields.get("document_number"):
                    if fields["passport_number"] != mrz_fields["document_number"]:
                        warnings.append("mrz_passport_number_mismatch")
                
                # Compare name (simplified - just check if surnames match)
                if fields.get("name") and mrz_fields.get("surname"):
                    bio_surname = fields["name"].split()[0] if fields["name"] else ""
                    if bio_surname.upper() != mrz_fields["surname"].upper():
                        warnings.append("mrz_name_mismatch")
        
        except Exception as e:
            logger.warning(f"MRZ validation failed: {e}")
            warnings.append("mrz_validation_failed")
        
        return warnings
    
    def _validate_common_fields(self, fields: Dict[str, Any]) -> List[str]:
        """
        Validate common fields across all document types
        
        Args:
            fields: Extracted fields
            
        Returns:
            List of warning strings
        """
        warnings = []
        
        # Validate date formats
        date_fields = ["dob", "valid_from", "valid_until", "expiry_date"]
        for field_name in date_fields:
            if field_name in fields and fields[field_name]:
                if not self._validate_date_format(fields[field_name]):
                    warnings.append(f"invalid_date_format_{field_name}")
        
        # Validate that required fields are not empty
        name = fields.get("name")
        if name and (not name.strip() or len(name.strip()) < 2):
            warnings.append("name_too_short")
        
        return warnings
    
    def _validate_date_format(self, date_str: str) -> bool:
        """
        Validate date string is in YYYY-MM-DD format
        
        Args:
            date_str: Date string to validate
            
        Returns:
            True if valid format, False otherwise
        """
        try:
            if not self.date_regex.match(date_str):
                return False
            
            # Try to parse the date
            datetime.strptime(date_str, "%Y-%m-%d")
            return True
        
        except ValueError:
            return False
    
    def _validate_luhn(self, number_str: str) -> bool:
        """
        Validate number using Luhn algorithm (for Aadhaar)
        
        Args:
            number_str: Number string to validate
            
        Returns:
            True if valid, False otherwise
        """
        try:
            # Luhn algorithm implementation
            def luhn_checksum(card_num):
                def digits_of(n):
                    return [int(d) for d in str(n)]
                
                digits = digits_of(card_num)
                odd_digits = digits[-1::-2]
                even_digits = digits[-2::-2]
                checksum = sum(odd_digits)
                for d in even_digits:
                    checksum += sum(digits_of(d * 2))
                return checksum % 10
            
            return luhn_checksum(number_str) == 0
        
        except Exception:
            return False