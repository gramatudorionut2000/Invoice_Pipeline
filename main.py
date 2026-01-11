#!/usr/bin/env python3
"""
Practical example: Full invoice processing with parsing, classification, and categorization.

This script shows how to integrate all pipeline components together.

Usage:
    python full_pipeline_example.py /path/to/invoice.jpg
    python full_pipeline_example.py /path/to/invoices/ --output ./results
"""

import argparse
import json
import gc
from pathlib import Path
from typing import List, Optional
from dataclasses import dataclass

# Pipeline components
from .config import PipelineConfig
from .preprocessing.image_preprocessor import ImagePreprocessor
from .ocr.ocr_engine import OCREngine
from .parsing.text_parser import TextParser, ParsedInvoice
from .classification.product_classifier import ProductClassifier, ClassificationSummary
from .categorization.categorization_engine import CategorizationEngine, CategorizedInvoice
from .output.output_formatter import OutputFormatter
from .utils import logger


@dataclass
class PipelineResult:
    source_path: str
    ocr_text: str
    parsed_invoice: ParsedInvoice
    classification_summary: Optional[ClassificationSummary]
    categorized_invoice: CategorizedInvoice
    success: bool = True
    error: Optional[str] = None


class InvoicePipeline:

    
    def __init__(
        self,
        config: Optional[PipelineConfig] = None,
        min_confidence: float = 0.7,
        rules_file: Optional[str] = None,
    ):
        """
        Initialize the  pipeline.
        
        Args:
            config: Pipeline configuration
            min_confidence: Minimum confidence for classification
            rules_file: Path to custom rules JSON file
        """
        self.config = config or PipelineConfig()
        
        
        self.preprocessor = ImagePreprocessor(self.config.preprocessing)
        self.ocr = OCREngine(self.config.ocr)
        self.parser = TextParser()
        self.classifier = ProductClassifier(min_confidence=min_confidence)
        self.engine = CategorizationEngine(rules_file=rules_file) if rules_file else CategorizationEngine()
        self.formatter = OutputFormatter()
        
    
    def process_single(
        self,
        image_path: str,
        output_dir: Optional[str] = None,
        save_annotated: bool = False,
    ) -> PipelineResult:
        """
        
        Args:
            image_path: Path to invoice image
            output_dir: Directory for output files
            save_annotated: Save image with OCR bounding boxes
            
        Returns:
            PipelineResult with all extracted data
        """
        import cv2
        
        image_path = Path(image_path)  # pyright: ignore[reportAssignmentType]
        logger.info("Processing: %s", image_path)
        
        try:
            # Step 1: Preprocess image
            logger.debug("Step 1: Preprocessing")
            prep_result = self.preprocessor.process(image_path)
            
            # Step 2: Run OCR
            logger.debug("Step 2: OCR extraction")
            ocr_image = prep_result.image
            if len(ocr_image.shape) == 2:
                ocr_image = cv2.cvtColor(ocr_image, cv2.COLOR_GRAY2BGR)
            
            viz_path = None
            if save_annotated and output_dir:
                viz_path = str(Path(output_dir) / f"{image_path.stem}_annotated.png")  # pyright: ignore[reportAttributeAccessIssue]
            
            ocr_result = self.ocr.extract_text(ocr_image, save_visualization=viz_path)
            ocr_text = ocr_result.full_text
            
            logger.info("Extracted %d text blocks", len(ocr_result.text_blocks))
            
            # Step 3: Parse text into structured fields
            logger.debug("Step 3: Parsing invoice fields")
            parsed_invoice = self.parser.parse(ocr_text)
            
            logger.info(
                "Parsed: invoice=%s, date=%s, total=%s, items=%d",
                parsed_invoice.invoice_number,
                parsed_invoice.date,
                parsed_invoice.total_amount,
                len(parsed_invoice.line_items)
            )
            
            # Step 4: Classify line items
            logger.debug("Step 4: Classifying line items")
            classification_summary = None
            classified_items = []
            
            if parsed_invoice.line_items:
                classified_items, classification_summary = self.classifier.classify_items(
                    parsed_invoice.line_items
                )
                logger.info(
                    "Classified: %d/%d items, unknown=%d",
                    classification_summary.classified_items,
                    classification_summary.total_items,
                    classification_summary.unknown_items
                )
            
            # Step 5: Apply business rules
            logger.debug("Step 5: Applying categorization rules")
            categorized_invoice = self.engine.categorize(
                invoice=parsed_invoice,
                classification_summary=classification_summary,
                classified_items=classified_items,
            )
            
            logger.info(
                "Categorized: category=%s, priority=%s, tags=%s",
                categorized_invoice.category,
                categorized_invoice.priority,
                list(categorized_invoice.tags)
            )
            
            # Step 6: Save outputs
            if output_dir:
                self._save_outputs(
                    image_path.stem,  # pyright: ignore[reportAttributeAccessIssue]
                    output_dir,
                    categorized_invoice,
                    ocr_text
                )
            
            return PipelineResult(
                source_path=str(image_path),
                ocr_text=ocr_text,
                parsed_invoice=parsed_invoice,
                classification_summary=classification_summary,
                categorized_invoice=categorized_invoice,
                success=True
            )
            
        except Exception as e:
            logger.error("Failed to process %s: %s", image_path, e)
            import traceback
            traceback.print_exc()
            
            return PipelineResult(
                source_path=str(image_path),
                ocr_text="",
                parsed_invoice=ParsedInvoice(),
                classification_summary=None,
                categorized_invoice=CategorizedInvoice(invoice=ParsedInvoice()),
                success=False,
                error=str(e)
            )
    
    def process_batch(
        self,
        input_dir: str,
        output_dir: str,
        save_annotated: bool = False,
        cleanup_interval: int = 50,
    ) -> List[PipelineResult]:
        """
        Process all images in a directory.
        
        Args:
            input_dir: Directory containing invoice images
            output_dir: Directory for outputs
            save_annotated: Save annotated images
            cleanup_interval: Clear GPU memory every N images
            
        Returns:
            List of PipelineResult objects
        """
        input_dir = Path(input_dir)  # pyright: ignore[reportAssignmentType]
        output_dir = Path(output_dir)  # pyright: ignore[reportAssignmentType]
        output_dir.mkdir(parents=True, exist_ok=True)  # pyright: ignore[reportAttributeAccessIssue]
        
        # Find images
        extensions = ('.png', '.jpg', '.jpeg', '.tiff', '.tif', '.bmp')
        image_files = [f for f in input_dir.iterdir()   # pyright: ignore[reportAttributeAccessIssue]
                      if f.is_file() and f.suffix.lower() in extensions]
        
        if not image_files:
            logger.warning("No images found in %s", input_dir)
            return []
        
        logger.info("Found %d images to process", len(image_files))
        
        results = []
        all_categorized = []
        
        for i, image_path in enumerate(image_files, 1):
            logger.info("Processing %d/%d: %s", i, len(image_files), image_path.name)
            
            result = self.process_single(
                str(image_path),
                output_dir=str(output_dir),
                save_annotated=save_annotated
            )
            results.append(result)
            
            if result.success:
                all_categorized.append(result.categorized_invoice)
            
            # GPU memory cleanup
            if i % cleanup_interval == 0:
                gc.collect()
                try:
                    import paddle
                    paddle.device.cuda.empty_cache()
                except Exception:
                    pass
                logger.info("Cleared GPU memory at %d/%d", i, len(image_files))
        
        # Save batch summary
        self._save_batch_summary(output_dir, results, all_categorized)  # pyright: ignore[reportArgumentType]
        
        successful = sum(1 for r in results if r.success)
        logger.info("Batch complete: %d/%d successful", successful, len(results))
        
        return results
    
    def _save_outputs(
        self,
        basename: str,
        output_dir: str,
        categorized: CategorizedInvoice,
        ocr_text: str
    ):
        """Save individual invoice outputs."""
        output_dir = Path(output_dir)  # pyright: ignore[reportAssignmentType]
        output_dir.mkdir(parents=True, exist_ok=True)  # pyright: ignore[reportAttributeAccessIssue]
        
        # Save JSON
        self.formatter.to_json(categorized, output_dir / f"{basename}.json")  # pyright: ignore[reportOperatorIssue]
        
        # Save raw OCR text
        with open(output_dir / f"{basename}_ocr.txt", 'w') as f:  # pyright: ignore[reportOperatorIssue]
            f.write(ocr_text)
    
    def _save_batch_summary(
        self,
        output_dir: Path,
        results: List[PipelineResult],
        categorized_invoices: List[CategorizedInvoice]
    ):
        """Save batch processing summary."""
        
        # Summary JSON
        summary = {
            "total_processed": len(results),
            "successful": sum(1 for r in results if r.success),
            "failed": sum(1 for r in results if not r.success),
            "categories": {},
            "priorities": {},
            "failed_files": [r.source_path for r in results if not r.success]
        }
        
        for inv in categorized_invoices:
            cat = inv.category
            summary["categories"][cat] = summary["categories"].get(cat, 0) + 1
            
            pri = inv.priority
            summary["priorities"][pri] = summary["priorities"].get(pri, 0) + 1
        
        with open(output_dir / "batch_summary.json", 'w') as f:
            json.dump(summary, f, indent=2)
        
        # Export all to Excel (if available)
        if categorized_invoices:
            try:
                self.formatter.to_excel(categorized_invoices, output_dir / "all_invoices.xlsx")
            except ImportError:
                logger.warning("Excel export skipped (openpyxl not installed)")
            
            # CSV export
            self.formatter.to_csv(categorized_invoices, output_dir / "all_invoices.csv")
        
        logger.info("Saved batch summary to %s", output_dir)


def main():
    parser = argparse.ArgumentParser(
        description="Full Invoice Processing Pipeline"
    )
    parser.add_argument("input", help="Input image or directory")
    parser.add_argument("-o", "--output", default="./output", help="Output directory")
    parser.add_argument("--annotated", action="store_true", help="Save annotated images")
    parser.add_argument("--confidence", type=float, default=0.5, help="Min classification confidence")
    parser.add_argument("--rules", help="Path to custom rules JSON file")
    parser.add_argument("--cleanup-interval", type=int, default=50, help="GPU cleanup interval")
    
    args = parser.parse_args()
    
    # Initialize pipeline
    pipeline = InvoicePipeline(
        min_confidence=args.confidence,
        rules_file=args.rules
    )
    
    input_path = Path(args.input)
    
    if input_path.is_file():
        # Single image
        result = pipeline.process_single(
            str(input_path),
            output_dir=args.output,
            save_annotated=args.annotated
        )
        
        if result.success:
            print(f"\n{'='*50}")
            print("INVOICE PROCESSING RESULT")
            print(f"{'='*50}")
            print(f"Invoice Number: {result.parsed_invoice.invoice_number}")
            print(f"Date: {result.parsed_invoice.date}")
            print(f"Vendor: {result.parsed_invoice.vendor_name}")
            print(f"Total: ${result.parsed_invoice.total_amount}")
            print(f"Line Items: {len(result.parsed_invoice.line_items)}")
            print(f"\nCategory: {result.categorized_invoice.category}")
            print(f"Priority: {result.categorized_invoice.priority}")
            print(f"Tags: {result.categorized_invoice.tags}")
            print(f"Folder: {result.categorized_invoice.folder}")
        else:
            print(f"Error: {result.error}")
    
    elif input_path.is_dir():
        # Batch processing
        results = pipeline.process_batch(
            str(input_path),
            args.output,
            save_annotated=args.annotated,
            cleanup_interval=args.cleanup_interval
        )
        
        print(f"\nProcessed {len(results)} images")
        print(f"Results saved to: {args.output}")
    
    else:
        print(f"Error: Input not found: {input_path}")
        return 1
    
    return 0


if __name__ == "__main__":
    exit(main())