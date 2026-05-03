"""
OCR Agent - Processes images and scanned PDFs with preprocessing and OCR
"""

import cv2
import numpy as np
import pytesseract
from PIL import Image, ImageFilter
import tempfile
import os
from typing import Tuple, Optional, Dict, Any
from pathlib import Path

from models.schemas import AgentResponse
from utils.logger import get_logger

logger = get_logger(__name__)


class OCRAgent:
    """
    OCR Agent - Processes images and scanned PDFs
    
    Preprocessing pipeline:
    1. Deskew - detect and correct rotation
    2. Denoise - apply filters for low-resolution scans
    3. Binarize - Otsu threshold for clean black-and-white output
    4. Upscale - if DPI < 150, upscale 2× before OCR
    5. OCR - Tesseract with appropriate language settings
    """
    
    def __init__(self):
        self.name = "OCR Agent"
        self.min_confidence = 60  # Minimum OCR confidence threshold
        self.target_dpi = 150
        self.max_dpi = 300
    
    async def extract_text(self, file_path: str) -> AgentResponse:
        """
        Extract text from image file using OCR with preprocessing
        
        Args:
            file_path: Path to image file or PDF
            
        Returns:
            AgentResponse with extracted text and confidence warnings
        """
        try:
            logger.info(f"Starting OCR processing for: {file_path}")
            
            # Validate file exists
            if not Path(file_path).exists():
                return AgentResponse(
                    success=False,
                    error=f"File not found: {file_path}"
                )
            
            # Convert PDF to image if needed
            if file_path.lower().endswith('.pdf'):
                image_path = await self._pdf_to_image(file_path)
                if not image_path:
                    return AgentResponse(
                        success=False,
                        error="Failed to convert PDF to image"
                    )
            else:
                image_path = file_path
            
            try:
                # Load image
                image = cv2.imread(image_path)
                if image is None:
                    return AgentResponse(
                        success=False,
                        error=f"Could not load image: {image_path}"
                    )
                
                logger.info(f"Original image size: {image.shape}")
                
                # Step 1: Deskew
                logger.info("Step 1: Deskewing image...")
                deskewed_image, skew_angle = self._deskew_image(image)
                if abs(skew_angle) > 0.1:
                    logger.info(f"Applied skew correction: {skew_angle:.2f} degrees")
                
                # Step 2: Denoise (skip for small/low-res images where it blurs text)
                h, w = deskewed_image.shape[:2]
                if max(h, w) > 1500:
                    logger.info("Step 2: Denoising image...")
                    denoised_image = self._denoise_image(deskewed_image)
                else:
                    logger.info("Step 2: Skipping denoise for low-res image")
                    denoised_image = deskewed_image
                
                # Step 3: Upscale if needed (before binarize for better detail)
                logger.info("Step 3: Checking image resolution...")
                upscaled_image = self._upscale_if_needed(denoised_image)
                
                # Step 4: Prepare image variants for OCR
                logger.info("Step 4: Preparing image for OCR...")
                if len(upscaled_image.shape) == 3:
                    grayscale_image = cv2.cvtColor(upscaled_image, cv2.COLOR_BGR2GRAY)
                else:
                    grayscale_image = upscaled_image
                binary_image = self._binarize_image(upscaled_image)
                
                # Step 5: OCR - try grayscale first (better for phone photos),
                # fall back to binary (better for clean scans)
                logger.info("Step 5: Running OCR...")
                gray_result = self._run_ocr(grayscale_image)
                
                if len(gray_result["text"].strip()) > 50:
                    ocr_result = gray_result
                else:
                    bin_result = self._run_ocr(binary_image)
                    ocr_result = bin_result if len(bin_result["text"]) > len(gray_result["text"]) else gray_result
                
                if not ocr_result["text"].strip():
                    return AgentResponse(
                        success=False,
                        error="No text could be extracted from image"
                    )
                
                # Fallback: if preprocessed result is poor, try original image
                if ocr_result["confidence"] < 50 or len(ocr_result["text"].strip()) < 30:
                    logger.info("Low confidence from preprocessed image, trying original...")
                    orig_gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
                    orig_result = self._run_ocr(orig_gray)
                    if orig_result["confidence"] > ocr_result["confidence"] or len(orig_result["text"]) > len(ocr_result["text"]):
                        logger.info(f"Original image OCR better: conf={orig_result['confidence']:.1f}% vs {ocr_result['confidence']:.1f}%")
                        ocr_result = orig_result
                
                # Check confidence and generate warnings
                warnings = []
                avg_confidence = ocr_result["confidence"]
                
                if avg_confidence < self.min_confidence:
                    warnings.append(f"low_scan_quality_overall")
                    logger.warning(f"Low OCR confidence: {avg_confidence:.1f}%")
                
                logger.info(f"OCR completed. Confidence: {avg_confidence:.1f}%, Text length: {len(ocr_result['text'])}")
                
                return AgentResponse(
                    success=True,
                    data=ocr_result["text"],
                    warnings=warnings
                )
            
            finally:
                # Clean up temporary image file if it was created
                if image_path != file_path:
                    try:
                        os.unlink(image_path)
                    except Exception as e:
                        logger.warning(f"Failed to delete temporary image {image_path}: {e}")
        
        except Exception as e:
            logger.error(f"Error in OCR processing: {str(e)}")
            return AgentResponse(
                success=False,
                error=f"OCR processing failed: {str(e)}"
            )
    
    def _deskew_image(self, image: np.ndarray) -> Tuple[np.ndarray, float]:
        """
        Detect and correct image skew using Hough transform.
        Conservative: only corrects small angles with strong line agreement.
        """
        try:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            edges = cv2.Canny(gray, 50, 150, apertureSize=3)
            lines = cv2.HoughLines(edges, 1, np.pi/180, threshold=150)

            if lines is not None and len(lines) >= 5:
                angles = []
                for rho, theta in lines[:, 0]:
                    angle = theta * 180 / np.pi
                    if angle > 90:
                        angle = angle - 180
                    angles.append(angle)

                skew_angle = np.median(angles)
                # IQR check: only trust if angles are consistent
                q1, q3 = np.percentile(angles, [25, 75])
                iqr = q3 - q1

                # Only correct if: small angle AND lines agree (low spread)
                if 0.5 < abs(skew_angle) <= 5.0 and iqr < 5.0:
                    (h, w) = image.shape[:2]
                    center = (w // 2, h // 2)
                    rotation_matrix = cv2.getRotationMatrix2D(center, skew_angle, 1.0)
                    cos = np.abs(rotation_matrix[0, 0])
                    sin = np.abs(rotation_matrix[0, 1])
                    new_w = int((h * sin) + (w * cos))
                    new_h = int((h * cos) + (w * sin))
                    rotation_matrix[0, 2] += (new_w / 2) - center[0]
                    rotation_matrix[1, 2] += (new_h / 2) - center[1]
                    deskewed = cv2.warpAffine(image, rotation_matrix, (new_w, new_h),
                                              flags=cv2.INTER_CUBIC,
                                              borderMode=cv2.BORDER_REPLICATE)
                    return deskewed, skew_angle
                else:
                    logger.info(f"Skipping deskew: angle={skew_angle:.1f}°, IQR={iqr:.1f}° (too uncertain or too large)")

            return image, 0.0

        except Exception as e:
            logger.warning(f"Deskewing failed, using original image: {e}")
            return image, 0.0
    
    def _denoise_image(self, image: np.ndarray) -> np.ndarray:
        """
        Apply denoising filters for better OCR
        
        Args:
            image: Input image
            
        Returns:
            Denoised image
        """
        try:
            # Apply bilateral filter to reduce noise while preserving edges
            denoised = cv2.bilateralFilter(image, 9, 75, 75)
            
            # Apply median blur for salt-and-pepper noise
            denoised = cv2.medianBlur(denoised, 3)
            
            return denoised
        
        except Exception as e:
            logger.warning(f"Denoising failed, using original image: {e}")
            return image
    
    def _binarize_image(self, image: np.ndarray) -> np.ndarray:
        """
        Convert image to binary using Otsu's thresholding
        
        Args:
            image: Input image
            
        Returns:
            Binary image
        """
        try:
            # Convert to grayscale if needed
            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            else:
                gray = image
            
            # Apply Otsu's thresholding, fall back to adaptive for uneven lighting
            _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            adaptive = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 10)
            
            # Use adaptive if it produces more text-like content (more edge pixels)
            if np.count_nonzero(255 - adaptive) > np.count_nonzero(255 - otsu) * 0.5:
                return adaptive
            return otsu
        
        except Exception as e:
            logger.warning(f"Binarization failed, using grayscale: {e}")
            # Fallback to simple grayscale conversion
            if len(image.shape) == 3:
                return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            return image
    
    def _upscale_if_needed(self, image: np.ndarray) -> np.ndarray:
        """
        Upscale image if DPI is too low for good OCR
        
        Args:
            image: Input image
            
        Returns:
            Upscaled image if needed
        """
        try:
            height, width = image.shape[:2]
            
            # For small images (e.g. phone photos of ID cards), always upscale
            # The DPI heuristic assumes A4 paper and fails for small card images
            min_dimension = 2500
            if max(width, height) < min_dimension:
                scale_factor = min_dimension / max(width, height)
                scale_factor = min(scale_factor, 3.0)  # Cap at 3x upscale
            else:
                scale_factor = 0  # No upscale needed
            
            if scale_factor > 1.0:
                new_width = int(width * scale_factor)
                new_height = int(height * scale_factor)
                
                logger.info(f"Upscaling image from {width}x{height} to {new_width}x{new_height} (factor: {scale_factor:.2f})")
                
                # Use INTER_CUBIC for better quality upscaling
                upscaled = cv2.resize(image, (new_width, new_height), interpolation=cv2.INTER_CUBIC)
                return upscaled
            
            return image
        
        except Exception as e:
            logger.warning(f"Upscaling failed, using original size: {e}")
            return image
    
    def _run_ocr(self, image: np.ndarray) -> Dict[str, Any]:
        """
        Run Tesseract OCR on processed image
        
        Args:
            image: Processed image
            
        Returns:
            Dictionary with text and confidence
        """
        try:
            # Configure Tesseract
            # Use eng+hin for Aadhaar cards (may contain Hindi text)
            # Use eng for other documents
            custom_config = r'--oem 3 --psm 6 -l eng+hin'
            
            # Get detailed OCR data for confidence calculation
            ocr_data = pytesseract.image_to_data(image, config=custom_config, output_type=pytesseract.Output.DICT)
            
            # Extract text
            text = pytesseract.image_to_string(image, config=custom_config)
            
            # Calculate average confidence
            confidences = [int(conf) for conf in ocr_data['conf'] if int(conf) > 0]
            avg_confidence = np.mean(confidences) if confidences else 0
            
            return {
                "text": text.strip(),
                "confidence": avg_confidence,
                "word_count": len([word for word in ocr_data['text'] if word.strip()])
            }
        
        except Exception as e:
            logger.error(f"Tesseract OCR failed: {e}")
            # Fallback: try with English only
            try:
                logger.info("Trying OCR with English only...")
                custom_config = r'--oem 3 --psm 6 -l eng'
                text = pytesseract.image_to_string(image, config=custom_config)
                return {
                    "text": text.strip(),
                    "confidence": 50.0,  # Default confidence for fallback
                    "word_count": len(text.split())
                }
            except Exception as e2:
                logger.error(f"Fallback OCR also failed: {e2}")
                raise e
    
    async def _pdf_to_image(self, pdf_path: str) -> Optional[str]:
        """
        Convert PDF to image for OCR processing
        
        Args:
            pdf_path: Path to PDF file
            
        Returns:
            Path to converted image file, or None if conversion failed
        """
        try:
            from pdf2image import convert_from_path
            
            logger.info("Converting PDF to image for OCR processing...")
            
            # Convert first page of PDF to image
            images = convert_from_path(pdf_path, first_page=1, last_page=1, dpi=200)
            
            if not images:
                logger.error("No images could be extracted from PDF")
                return None
            
            # Save first page as temporary image
            first_page = images[0]
            temp_image_path = pdf_path.replace('.pdf', '_page1.png')
            
            first_page.save(temp_image_path, 'PNG')
            logger.info(f"PDF converted to image: {temp_image_path}")
            
            return temp_image_path
        
        except ImportError:
            logger.error("pdf2image library not available, cannot convert PDF to image")
            return None
        
        except Exception as e:
            logger.error(f"PDF to image conversion failed: {e}")
            return None