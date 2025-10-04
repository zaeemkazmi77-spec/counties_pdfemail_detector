# OCR Email Detector - Final Setup

This workspace contains a complete system for detecting email addresses in PDF files using OCR and AI-powered email block parsing.

## 📁 Project Structure

```
OCR_detector/
├── email_ocr_detector.py          # Main OCR script - detects emails in PDFs and takes screenshots
├── batch_email_processor.py       # AI parser - extracts structured data from screenshots
├── pdfs/                          # Input PDF files organized in subfolders
├── json_outputs_batch/            # Final structured results (emails, phones, addresses, etc.)
└── .venv/                         # Python virtual environment
```

## 🚀 How to Use

### Step 1: OCR Email Detection
Run the main OCR script to scan PDFs and capture screenshots of pages with emails:

```bash
python email_ocr_detector.py
```

This will:
- Scan all PDF files in `pdfs/` subfolders
- Use OCR to detect pages containing email addresses
- Save screenshots of those pages to `screenshots/` folder
- Detect emails with any domain (.com, .gov, .org, etc.)

### Step 2: AI Email Block Parsing
Process the screenshots to extract structured data:

```bash
python batch_email_processor.py "screenshots" --glob "*email_found.png" --api-key "YOUR_GEMINI_API_KEY" --output-dir "json_outputs_batch" --all-json "all_results.json"
```

This will:
- Process screenshots in batches (handles rate limits automatically)
- Extract structured data: emails, phones, fax numbers, people, organizations, addresses
- Save individual JSON files for each screenshot
- Create a master JSON file with all results

## 📊 Results

The `json_outputs_batch/` folder contains:
- Individual JSON files for each screenshot with structured email block data
- Master JSON file (`all_batch_results.json`) with combined results
- Clean format with only the essential fields:
  - `emails`: Email addresses found
  - `phones`: Phone numbers
  - `fax_numbers`: Fax numbers
  - `people_lines`: Individual names (with Esq., etc.)
  - `organization_lines`: Law firms, companies, agencies
  - `address`: Physical addresses (separate from organizations)

## 🔧 Technical Details

### OCR Detection
- Uses Tesseract OCR for text extraction
- Processes PDFs at 300 DPI for high accuracy
- Supports multiple email domains (.com, .gov, .org, .edu, etc.)
- Automatic image preprocessing for better OCR results

### AI Parsing
- Uses Google Gemini AI for intelligent email block parsing
- Automatic rate limit handling (10 requests/minute for free tier)
- Robust error handling with retry logic
- Structured JSON output with clean field separation

### Performance
- Batch processing to handle large document sets
- Automatic rate limit management
- Resume capability (skips already processed files)
- Progress tracking and detailed logging

## 📈 Example Results

Successfully processed 11 files with email addresses found, extracting data like:
- Legal firm contact information
- Government agency emails
- Attorney signature blocks
- Complete address and contact details

## 🔑 Requirements

- Python 3.7+
- Tesseract OCR installed and in PATH
- Google Gemini API key for AI parsing
- Required Python packages (installed in `.venv`)

## 💡 Next Steps

To process more PDF files:
1. Add new PDF files to subfolders in `pdfs/`
2. Run `python email_ocr_detector.py` to detect new email pages
3. Run the batch processor to extract structured data from new screenshots

The system is ready for production use and can handle large document collections efficiently.

You must have to use your own Api Key