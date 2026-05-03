"""
PDF Text Agent - Extracts raw text from digital PDFs using pdfplumber
"""

import pdfplumber
from typing import Optional
from pathlib import Path

from models.schemas import AgentResponse
from utils.logger import get_logger

logger = get_logger(__name__)


class PDFTextAgent:
    """
    PDF Text Agent - Extracts raw text from digital PDFs
    
    Uses pdfplumber for direct text extraction from PDFs that contain
    selectable text (non-scanned documents)
    """
    
    def __init__(self):
        self.name = "PDF Text Agent"
    
    async def extract_text(self, file_path: str) -> AgentResponse:
        """
        Extract raw text from PDF file
        
        Args:
            file_path: Path to PDF file
            
        Returns:
            AgentResponse with extracted text as data
        """
        try:
            logger.info(f"Starting PDF text extraction for: {file_path}")
            
            # Validate file exists
            if not Path(file_path).exists():
                return AgentResponse(
                    success=False,
                    error=f"PDF file not found: {file_path}"
                )
            
            # Extract text using pdfplumber
            extracted_text = ""
            page_count = 0
            
            with pdfplumber.open(file_path) as pdf:
                logger.info(f"PDF has {len(pdf.pages)} page(s)")
                
                for page_num, page in enumerate(pdf.pages, 1):
                    try:
                        page_text = page.extract_text()
                        if page_text:
                            extracted_text += f"\n--- Page {page_num} ---\n"
                            extracted_text += page_text
                            page_count += 1
                        else:
                            logger.warning(f"No text found on page {page_num}")
                    
                    except Exception as e:
                        logger.warning(f"Error extracting text from page {page_num}: {e}")
                        continue
            
            # Clean up extracted text
            cleaned_text = self._clean_text(extracted_text)
            
            if not cleaned_text.strip():
                logger.info("No extractable text found in PDF - likely scanned document")
                return AgentResponse(
                    success=True,
                    data="",
                    warnings=["pdf_no_extractable_text"]
                )
            
            logger.info(f"Successfully extracted text from {page_count} pages ({len(cleaned_text)} characters)")
            
            return AgentResponse(
                success=True,
                data=cleaned_text
            )
        
        except FileNotFoundError:
            return AgentResponse(
                success=False,
                error=f"PDF file not found: {file_path}"
            )
        
        except Exception as e:
            logger.error(f"Error extracting text from PDF: {str(e)}")
            return AgentResponse(
                success=False,
                error=f"PDF text extraction failed: {str(e)}"
            )
    
    def _clean_text(self, text: str) -> str:
        """
        Clean and normalize extracted text
        
        Args:
            text: Raw extracted text
            
        Returns:
            Cleaned text
        """
        if not text:
            return ""
        
        # Remove excessive whitespace
        lines = []
        for line in text.split('\n'):
            cleaned_line = ' '.join(line.split())  # Normalize whitespace
            if cleaned_line:  # Only keep non-empty lines
                lines.append(cleaned_line)
        
        # Join lines with single newlines
        cleaned_text = '\n'.join(lines)
        
        # Remove page markers if they exist
        cleaned_text = self._remove_page_markers(cleaned_text)
        
        return cleaned_text.strip()
    
    def _remove_page_markers(self, text: str) -> str:
        """
        Remove page markers added during extraction
        
        Args:
            text: Text with page markers
            
        Returns:
            Text without page markers
        """
        import re
        # Remove "--- Page X ---" markers
        text = re.sub(r'\n--- Page \d+ ---\n', '\n', text)
        return text
    
    async def validate_pdf(self, file_path: str) -> bool:
        """
        Validate that file is a readable PDF
        
        Args:
            file_path: Path to PDF file
            
        Returns:
            True if valid PDF, False otherwise
        """
        try:
            with pdfplumber.open(file_path) as pdf:
                # Check if we can read basic PDF properties
                return len(pdf.pages) > 0
        except Exception as e:
            logger.error(f"PDF validation failed: {e}")
            return False
    
    def get_pdf_metadata(self, file_path: str) -> dict:
        """
        Extract PDF metadata
        
        Args:
            file_path: Path to PDF file
            
        Returns:
            Dictionary with PDF metadata
        """
        try:
            with pdfplumber.open(file_path) as pdf:
                metadata = pdf.metadata or {}
                return {
                    "page_count": len(pdf.pages),
                    "title": metadata.get("Title", ""),
                    "author": metadata.get("Author", ""),
                    "creator": metadata.get("Creator", ""),
                    "producer": metadata.get("Producer", ""),
                    "creation_date": metadata.get("CreationDate", ""),
                    "modification_date": metadata.get("ModDate", "")
                }
        except Exception as e:
            logger.error(f"Error extracting PDF metadata: {e}")
            return {}