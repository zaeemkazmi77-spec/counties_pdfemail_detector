import os
import re
import fitz  # PyMuPDF
import pytesseract
from PIL import Image
import cv2
import numpy as np
from pdf2image import convert_from_path
import logging

# Configure Tesseract path if not in system PATH
# Uncomment and modify the path below if Tesseract is not found automatically
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class EmailOCRDetector:
    def __init__(self, pdfs_folder="pdfs", output_folder="screenshots"):
        """
        Initialize the EmailOCRDetector
        
        Args:
            pdfs_folder (str): Path to the folder containing PDF subfolders
            output_folder (str): Path to save screenshots
        """
        self.pdfs_folder = pdfs_folder
        self.output_folder = output_folder
        self.email_pattern = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b')
        
        # Create output folder if it doesn't exist
        if not os.path.exists(self.output_folder):
            os.makedirs(self.output_folder)
            logger.info(f"Created output folder: {self.output_folder}")
    
    def extract_text_from_pdf_page(self, pdf_path, page_num):
        """
        Extract text from a specific page of PDF using OCR
        
        Args:
            pdf_path (str): Path to the PDF file
            page_num (int): Page number (0-indexed)
            
        Returns:
            str: Extracted text from the page
        """
        try:
            # Convert PDF page to image
            images = convert_from_path(pdf_path, first_page=page_num+1, last_page=page_num+1, dpi=300)
            
            if not images:
                return ""
            
            # Convert PIL image to numpy array for OpenCV
            page_image = images[0]
            opencv_image = cv2.cvtColor(np.array(page_image), cv2.COLOR_RGB2BGR)
            
            # Preprocess image for better OCR
            gray = cv2.cvtColor(opencv_image, cv2.COLOR_BGR2GRAY)
            
            # Apply threshold to get better OCR results
            _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            
            # Use pytesseract to extract text
            text = pytesseract.image_to_string(thresh, config='--psm 6')
            
            return text
            
        except Exception as e:
            logger.error(f"Error extracting text from {pdf_path}, page {page_num}: {str(e)}")
            return ""
    
    def has_email_address(self, text):
        """
        Check if text contains an email address with @ and .com
        
        Args:
            text (str): Text to search for email addresses
            
        Returns:
            tuple: (bool, list) - Whether email found and list of found emails
        """
        emails = self.email_pattern.findall(text)
        return len(emails) > 0, emails
    
    def has_email_block(self, text):
        """
        Check if text contains a proper email block structure with 
        contact information (email, phone/fax numbers, and names)
        
        Args:
            text (str): Text to search for email block structure
            
        Returns:
            tuple: (bool, dict) - Whether email block found and details
        """
        # Normalize text for better matching
        normalized_text = re.sub(r'\s+', ' ', text.lower().strip())
        
        # Check for email addresses first
        emails = self.email_pattern.findall(text)
        if not emails:
            return False, {}
        
        # Look for signature block indicators in the text
        # Check for common signature block elements
        has_name = bool(re.search(r'\b(jordan|joshua|mike|attorney|counsel|esq\.?|lawyer)\b', normalized_text))
        has_phone = bool(re.search(r'\b(?:ph|phone|tel|telephone)?\s*:?\s*\(?[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4}\b', normalized_text))
        has_fax = bool(re.search(r'\b(?:fax|facsimile)\s*:?\s*\(?[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4}\b', normalized_text))
        
        # Look for address indicators (street, city, state, zip)
        has_address = bool(re.search(r'\b(?:street|st\.?|avenue|ave\.?|road|rd\.?|drive|dr\.?|suite|ste\.?|floor|fl\.?)\b', normalized_text))
        has_city_state = bool(re.search(r'\b[a-z]+,\s*[a-z]{2}\s*[0-9]{5}\b', normalized_text))
        
        # Look for law firm indicators
        has_law_firm = bool(re.search(r'\b(?:law|legal|firm|llc|pllc|p\.c\.|pc|professional|associates)\b', normalized_text))
        
        # Calculate confidence score
        indicators = {
            'has_email': len(emails) > 0,
            'has_name': has_name,
            'has_phone': has_phone,
            'has_fax': has_fax,
            'has_address': has_address or has_city_state,
            'has_law_firm': has_law_firm,
            'emails_found': emails
        }
        
        # Require at least email + phone/fax + one of (name, law firm, or address)
        # This ensures we have proper contact blocks, not just random email mentions
        contact_elements = sum([
            indicators['has_email'],           # Required
            indicators['has_phone'] or indicators['has_fax'],  # Required (phone OR fax)
            indicators['has_name'] or indicators['has_law_firm'] or indicators['has_address']  # At least one
        ])
        
        is_valid_block = contact_elements >= 3  # All 3 requirements met
        
        return is_valid_block, indicators
    
    def save_page_screenshot(self, pdf_path, page_num, folder_name):
        """
        Save a screenshot of the specified page
        
        Args:
            pdf_path (str): Path to the PDF file
            page_num (int): Page number (0-indexed)
            folder_name (str): Name of the folder for naming the screenshot
        """
        try:
            # Convert PDF page to image with high DPI for better quality
            images = convert_from_path(pdf_path, first_page=page_num+1, last_page=page_num+1, dpi=300)
            
            if images:
                page_image = images[0]
                
                # Create filename with folder name and page info
                pdf_filename = os.path.basename(pdf_path).replace('.pdf', '')
                screenshot_filename = f"{folder_name}_{pdf_filename}_page_{page_num+1}_email_block_found.png"
                screenshot_path = os.path.join(self.output_folder, screenshot_filename)
                
                # Save the image
                page_image.save(screenshot_path, 'PNG', quality=95)
                logger.info(f"Screenshot saved: {screenshot_path}")
                
                return screenshot_path
        except Exception as e:
            logger.error(f"Error saving screenshot for {pdf_path}, page {page_num}: {str(e)}")
            return None
    
    def process_pdf_file(self, pdf_path, folder_name):
        """
        Process a single PDF file to find pages with email blocks
        
        Args:
            pdf_path (str): Path to the PDF file
            folder_name (str): Name of the folder containing the PDF
            
        Returns:
            list: List of pages with email blocks found
        """
        email_pages = []
        
        try:
            # Open PDF to get page count
            pdf_document = fitz.open(pdf_path)
            total_pages = len(pdf_document)
            pdf_document.close()
            
            logger.info(f"Processing {pdf_path} ({total_pages} pages)")
            
            # Process each page
            for page_num in range(total_pages):
                logger.info(f"  Checking page {page_num + 1}/{total_pages}")
                
                # Extract text using OCR
                text = self.extract_text_from_pdf_page(pdf_path, page_num)
                
                # First check if page has any email addresses
                has_email, emails = self.has_email_address(text)
                
                if has_email:
                    # If emails found, check if it's part of a proper email block
                    has_block, block_details = self.has_email_block(text)
                    
                    if has_block:
                        logger.info(f"  ✓ Email block found on page {page_num + 1}")
                        logger.info(f"    Emails: {block_details.get('emails_found', [])}")
                        logger.info(f"    Block elements: {[k for k, v in block_details.items() if v and k != 'emails_found']}")
                        
                        # Save screenshot of the page
                        screenshot_path = self.save_page_screenshot(pdf_path, page_num, folder_name)
                        
                        email_pages.append({
                            'page_num': page_num + 1,
                            'emails': block_details.get('emails_found', []),
                            'block_details': block_details,
                            'screenshot': screenshot_path
                        })
                    else:
                        logger.info(f"  ⚠ Email found but not in proper block structure on page {page_num + 1}: {emails}")
                else:
                    logger.info(f"  ✗ No email found on page {page_num + 1}")
        
        except Exception as e:
            logger.error(f"Error processing PDF {pdf_path}: {str(e)}")
        
        return email_pages
    
    def process_all_pdfs(self):
        """
        Process all PDF files in all subfolders
        
        Returns:
            dict: Results summary with folder names as keys
        """
        results = {}
        
        if not os.path.exists(self.pdfs_folder):
            logger.error(f"PDFs folder not found: {self.pdfs_folder}")
            return results
        
        # Get all subfolders in pdfs folder
        subfolders = [f for f in os.listdir(self.pdfs_folder) 
                     if os.path.isdir(os.path.join(self.pdfs_folder, f))]
        
        logger.info(f"Found {len(subfolders)} subfolders to process")
        
        for folder_name in subfolders:
            folder_path = os.path.join(self.pdfs_folder, folder_name)
            logger.info(f"\nProcessing folder: {folder_name}")
            
            # Find all PDF files in the folder
            pdf_files = [f for f in os.listdir(folder_path) if f.lower().endswith('.pdf')]
            
            if not pdf_files:
                logger.info(f"  No PDF files found in {folder_name}")
                continue
            
            folder_results = []
            
            for pdf_file in pdf_files:
                pdf_path = os.path.join(folder_path, pdf_file)
                email_pages = self.process_pdf_file(pdf_path, folder_name)
                
                if email_pages:
                    folder_results.append({
                        'pdf_file': pdf_file,
                        'email_pages': email_pages
                    })
            
            results[folder_name] = folder_results
            
            if folder_results:
                logger.info(f"  ✓ Found emails in {len(folder_results)} PDF(s) in {folder_name}")
            else:
                logger.info(f"  ✗ No emails found in any PDFs in {folder_name}")
        
        return results
    
    def print_summary(self, results):
        """
        Print a summary of the processing results
        
        Args:
            results (dict): Results from process_all_pdfs()
        """
        print("\n" + "="*60)
        print("EMAIL BLOCK DETECTION SUMMARY")
        print("="*60)
        
        total_folders = len(results)
        folders_with_emails = len([folder for folder, data in results.items() if data])
        total_pdfs_with_emails = sum(len(data) for data in results.values())
        total_pages_with_emails = sum(
            len(pdf_data['email_pages']) 
            for folder_data in results.values() 
            for pdf_data in folder_data
        )
        
        print(f"Total folders processed: {total_folders}")
        print(f"Folders with email blocks found: {folders_with_emails}")
        print(f"Total PDF files with email blocks: {total_pdfs_with_emails}")
        print(f"Total pages with email blocks: {total_pages_with_emails}")
        print(f"Screenshots saved in: {self.output_folder}")
        
        print("\nDetailed Results:")
        print("-" * 40)
        
        for folder_name, folder_data in results.items():
            if folder_data:
                print(f"\n📁 {folder_name}:")
                for pdf_data in folder_data:
                    print(f"  📄 {pdf_data['pdf_file']}:")
                    for page_info in pdf_data['email_pages']:
                        print(f"    📄 Page {page_info['page_num']}: {page_info['emails']}")
                        
                        # Show block details
                        block_details = page_info.get('block_details', {})
                        elements = []
                        if block_details.get('has_name'):
                            elements.append("Name")
                        if block_details.get('has_phone'):
                            elements.append("Phone")
                        if block_details.get('has_fax'):
                            elements.append("Fax")
                        if block_details.get('has_address'):
                            elements.append("Address")
                        if block_details.get('has_law_firm'):
                            elements.append("Law Firm")
                        
                        if elements:
                            print(f"       📋 Block elements: {', '.join(elements)}")
                        
                        if page_info['screenshot']:
                            print(f"       📸 Screenshot: {os.path.basename(page_info['screenshot'])}")


def main():
    """
    Main function to run the email block OCR detector
    """
    print("Email Block OCR Detector - Starting...")
    print("This script will scan all PDF files for pages containing complete email blocks")
    print("(including email addresses, phone/fax numbers, and names/law firms)")
    print("and save screenshots of those pages.\n")
    
    # Initialize the detector
    detector = EmailOCRDetector()
    
    # Process all PDFs
    results = detector.process_all_pdfs()
    
    # Print summary
    detector.print_summary(results)
    
    print(f"\nProcessing complete! Check the '{detector.output_folder}' folder for screenshots.")


if __name__ == "__main__":
    main()