# KYC Document Processing Pipeline (MVP)

A lightweight MVP multi-agent pipeline for processing Indian identity documents with OCR, field extraction, validation, and security features using Groq API.

## 🎯 Overview

This system processes scanned images or PDFs of Indian identity documents, identifies the document type, extracts structured fields, validates the data, applies mandatory masking, and returns a clean JSON response via an API endpoint.

### Supported Document Types
- **Aadhaar Card** (with mandatory masking)
- **PAN Card** 
- **Voter ID Card**
- **Driving Licence**
- **Passport** (with MRZ validation)

## 🏗️ Architecture

The pipeline follows a sequential agent chain with one parallel stage:

```
Orchestrator → Ingestion → [PDF Text Agent | OCR Agent]
             → Classifier → Extractor (LLM)
             → [Validator ‖ Masker] (parallel)
             → Aggregator → JSON response
```

### Agent Responsibilities

| Agent | Role | Key Features |
|-------|------|--------------|
| **Orchestrator** | Entry point, coordinates all agents | API endpoint, request/response lifecycle |
| **Ingestion** | File format detection and routing | PDF vs image detection, quality checks |
| **PDF Text Agent** | Digital PDF text extraction | Uses `pdfplumber` for direct text extraction |
| **OCR Agent** | Image processing and OCR | Deskew, denoise, binarize, upscale, Tesseract |
| **Classifier** | Document type identification | Keyword matching + LLM fallback |
| **Extractor (LLM)** | Structured field extraction | Groq Mixtral with schema-guided prompts |
| **Validator** | Field validation | PAN regex, Aadhaar Luhn, DL expiry, MRZ checksums |
| **Masker** | Security masking | Mandatory Aadhaar masking with compliance |
| **Aggregator** | Response generation | Merges results into final JSON |

## 🚀 Quick Start

### Prerequisites

- Python 3.8+
- Tesseract OCR engine
- Groq API key (free tier available)
- System dependencies for image processing

### Installation

1. **Clone the repository**
```bash
git clone <repository-url>
cd kyc_doc_process
```

2. **Install system dependencies**

**Ubuntu/Debian:**
```bash
sudo apt update
sudo apt install tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin
sudo apt install libgl1-mesa-glx libglib2.0-0
```

**macOS:**
```bash
brew install tesseract
brew install tesseract-lang  # For Hindi support
```

3. **Install Python dependencies**
```bash
pip install -r requirements.txt
```

4. **Get Groq API Key (Free)**
   - Visit [https://console.groq.com/](https://console.groq.com/)
   - Sign up for free account
   - Generate API key from dashboard

5. **Configure environment**
```bash
cp .env.example .env
# Edit .env and add your GROQ_API_KEY
```

6. **Run the server**
```bash
python main.py
```

The application will be available at:
- **Frontend**: `http://localhost:9000` (Web interface)
- **API**: `http://localhost:9000/api/v1/kyc/process` (Direct API access)
- **Demo**: `http://localhost:9000/demo` (Supported documents showcase)

> **Note**: Port can be configured in `.env` file via `PORT` variable

## 🖥️ Web Interface

The pipeline includes a modern, responsive web interface with:

### Features
- **Drag & Drop Upload**: Intuitive file upload with visual feedback
- **Real-time Progress**: Live processing status and progress bars
- **Rich Results Display**: Formatted field extraction with confidence scores
- **Security Indicators**: Visual masking indicators for sensitive data
- **Responsive Design**: Works on desktop and mobile devices
- **Document Demo**: Showcase of supported document types

### Usage
1. Visit `http://localhost:9000` in your browser
2. Drag and drop your document or click to browse
3. Click "Process Document" to analyze
4. View extracted fields, confidence scores, and warnings
5. Process additional documents as needed

## 📚 API Documentation

For direct API integration:

### Process Document Endpoint

**POST** `/api/v1/kyc/process`

Upload and process a KYC document.

**Request:**
```http
POST /api/v1/kyc/process
Content-Type: multipart/form-data

file: <binary data> (PDF, PNG, JPEG, TIFF)
```

**Response (Success - HTTP 200):**
```json
{
  "document_type": "aadhaar",
  "confidence": 0.97,
  "fields": {
    "name": "Priya Sharma",
    "dob": "1990-04-12", 
    "gender": "F",
    "address": "12 MG Road, Bengaluru, Karnataka 560001",
    "aadhaar_number": "XXXX XXXX 3456"
  },
  "masked": true,
  "field_level_scores": {
    "name": 0.99,
    "dob": 0.98,
    "aadhaar_number": 0.95,
    "address": 0.81
  },
  "extraction_warnings": ["low_scan_quality_on_address_field"]
}
```

**Response (Unsupported Document - HTTP 422):**
```json
{
  "document_type": null,
  "confidence": 0.0,
  "fields": {},
  "masked": false,
  "extraction_warnings": [],
  "error": "unsupported_document_type",
  "error_detail": "Document could not be classified as one of the five supported types."
}
```

**Response Codes:**
- `200` - Success (document processed, may include warnings)
- `400` - File unreadable/corrupt or invalid format
- `422` - Unsupported document type
- `500` - Pipeline internal error

### Health Check Endpoints

**GET** `/` - Root endpoint with service information  
**GET** `/health` - Health check endpoint

## 📋 Document Schemas

### Aadhaar Card
| Field | Format | Validation | Masking |
|-------|--------|------------|---------|
| `name` | String | Non-empty | None |
| `dob` | YYYY-MM-DD | ISO 8601 date | None |
| `gender` | M/F/O | Enum validation | None |
| `address` | String | Non-empty | None |
| `aadhaar_number` | 12 digits | Luhn checksum | **XXXX XXXX NNNN** |

### PAN Card
| Field | Format | Validation |
|-------|--------|------------|
| `name` | String | Non-empty |
| `fathers_name` | String | Non-empty |
| `dob` | YYYY-MM-DD | ISO 8601 date |
| `pan_number` | ABCDE1234F | Regex: `^[A-Z]{5}[0-9]{4}[A-Z]$` |

### Voter ID
| Field | Notes |
|-------|-------|
| `name` | Full name |
| `relative_name` | Father's or husband's name |
| `dob` | YYYY-MM-DD format |
| `voter_id_number` | State-specific format |
| `address` | Full address |
| `constituency` | Electoral constituency |

### Driving Licence
| Field | Validation |
|-------|------------|
| `name` | Non-empty string |
| `dob` | YYYY-MM-DD format |
| `dl_number` | License number |
| `valid_from` | Issue date |
| `valid_until` | **Must be future date** |
| `vehicle_classes` | Array: `["LMV", "MCWG"]` |
| `address` | Full address |

### Passport
| Field | Validation |
|-------|------------|
| `name` | Must match MRZ |
| `dob` | Must match MRZ |
| `passport_number` | Must match MRZ |
| `nationality` | 3-letter ISO code |
| `expiry_date` | Must match MRZ |
| `mrz_line` | MRZ checksum validation |

## 🔧 Configuration

### Environment Variables

```bash
# Required
GROQ_API_KEY=your_groq_api_key_here

# Optional
HOST=0.0.0.0
PORT=8000
DEBUG=False
LOG_LEVEL=INFO
MAX_FILE_SIZE_MB=10
OCR_CONFIDENCE_THRESHOLD=60
CLASSIFICATION_MIN_CONFIDENCE=0.5
ENABLE_PII_REDACTION=True
```

### OCR Configuration

The OCR agent applies preprocessing in this order:
1. **Deskew** - Correct rotation using Hough transform
2. **Denoise** - Bilateral and median filters
3. **Binarize** - Otsu thresholding
4. **Upscale** - 2× upscaling if DPI < 150
5. **OCR** - Tesseract with `eng+hin` for Aadhaar, `eng` for others

## 🔒 Security & Compliance

### Aadhaar Masking (Mandatory)
- **Rule:** First 8 digits → `XXXX XXXX`, last 4 preserved
- **Format:** `XXXX XXXX 1234`
- **Enforcement:** Applied before any serialization, logging, or API response
- **Compliance:** Unmasked Aadhaar numbers never appear in logs or responses

### PII Redaction
- Automatic redaction of sensitive patterns in all log messages
- 12-digit sequences → `XXXX XXXX XXXX`
- PAN numbers → `XXXXX0000X`
- Passport numbers → `X0000000X`

### Data Security
- Files processed in memory or temporary directories
- Temporary files deleted immediately after processing
- No PII persistence beyond request lifecycle
- HTTPS-only API responses (recommended)

## 🧪 Testing

### Run Tests
```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=agents --cov=models

# Run specific test categories
pytest -m unit        # Unit tests only
pytest -m integration # Integration tests only
```

### Test Coverage

The test suite covers all 5 required scenarios:

1. **Aadhaar Clean Scan** - Verify masking and field extraction
2. **PAN Clean Scan** - Verify format validation
3. **Degraded Scan** - Verify warning generation
4. **Unsupported Document** - Verify graceful rejection
5. **Expired Driving Licence** - Verify expiry warnings

### Sample Test Results
```bash
pytest tests/ -v

tests/test_agents.py::TestClassifierAgent::test_classify_aadhaar_by_keywords PASSED
tests/test_agents.py::TestValidatorAgent::test_validate_aadhaar_fields PASSED
tests/test_agents.py::TestMaskerAgent::test_mask_aadhaar_number PASSED
tests/test_api.py::TestProcessEndpoint::test_process_endpoint_success PASSED
```

## 📊 Performance & Monitoring

### Expected Processing Times (MVP with Groq)
- **PDF Text Extraction:** < 1 second
- **OCR Processing:** 2-5 seconds (depends on image size/quality)  
- **LLM Field Extraction:** 0.5-2 seconds (Groq is very fast!)
- **Total Pipeline:** 2.5-7 seconds per document

### Common Warnings Reference

| Warning | Meaning |
|---------|---------|
| `low_scan_quality_on_<field>` | OCR confidence below threshold |
| `field_unreadable_<field>` | Field could not be extracted |
| `pan_format_invalid` | PAN doesn't match required format |
| `aadhaar_luhn_failed` | Aadhaar fails Luhn checksum |
| `dl_expired` | Driving Licence is expired |
| `mrz_checksum_failed` | Passport MRZ validation failed |

## 🚀 Production Deployment

### Simple Deployment

This is an MVP version focused on simplicity. For production deployment:

### MVP Considerations

1. **API Limits:** Groq has rate limits on free tier
2. **Monitoring:** Basic health checks included
3. **Logging:** PII redaction implemented
4. **Security:** HTTPS recommended for production
5. **Storage:** Files processed in memory/temp directories
6. **Scaling:** Consider upgrading to Groq paid tier for higher throughput

## 🛠️ Development

### Project Structure
```
kyc_doc_process/
├── agents/                 # Agent implementations
│   ├── orchestrator.py     # Main coordinator
│   ├── ingestion.py        # File format detection
│   ├── pdf_text_agent.py   # PDF text extraction
│   ├── ocr_agent.py        # Image OCR processing
│   ├── classifier.py       # Document classification
│   ├── extractor.py        # LLM field extraction
│   ├── validator.py        # Field validation
│   ├── masker.py          # Security masking
│   └── aggregator.py      # Response aggregation
├── models/                # Pydantic schemas
│   └── schemas.py         # Data models
├── utils/                 # Utilities
│   └── logger.py          # Logging with PII redaction
├── tests/                 # Test suite
│   ├── test_agents.py     # Agent tests
│   └── test_api.py        # API tests
├── main.py               # FastAPI application
├── requirements.txt      # Dependencies
└── README.md            # Documentation
```

### Adding New Document Types

1. **Update schemas.py** - Add new Pydantic model
2. **Update classifier.py** - Add keyword patterns
3. **Update extractor.py** - Add LLM extraction prompt
4. **Update validator.py** - Add validation rules
5. **Update masker.py** - Add masking rules (if needed)
6. **Add tests** - Add test scenarios

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/new-feature`)
3. Add tests for new functionality
4. Ensure all tests pass (`pytest`)
5. Submit a pull request

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🆘 Support

For issues, questions, or contributions:
1. Check existing GitHub issues
2. Create a new issue with detailed description
3. Include sample documents and error logs (with PII redacted)

## 📈 MVP Roadmap

- [ ] Google Vision API integration as OCR fallback
- [ ] Support for additional Indian documents
- [ ] Better error handling for API rate limits
- [ ] Batch processing capabilities
- [ ] Performance optimizations
- [ ] Docker containerization (removed for simplicity)