# AI use disclaimer

Large language models have been used in the development of this application, for fast-prototyping and error-checking. The readme file has been generated using LLMs, and manually reviewed and edited.

# Invoice Processing Pipeline

A Python-based invoice processing system that extracts, parses, classifies, and categorizes invoice data from images using OCR and rule-based engines.

## Overview

This pipeline automates invoice processing by:

1. Preprocessing invoice images for optimal OCR performance
2. Extracting text using PaddleOCR
3. Parsing structured data (invoice numbers, dates, amounts, line items)
4. Classifying line items into product categories
5. Applying configurable business rules for categorization
6. Exporting results to JSON, CSV, and Excel formats

## Features

- **Image Preprocessing**: Automatic deskewing, noise reduction, contrast enhancement, and border removal
- **OCR Engine**: PaddleOCR integration with configurable confidence thresholds
- **Text Parsing**: Regex-based extraction with validation and false-positive prevention
- **Product Classification**: Keyword-based classification with optional fuzzy matching
- **Rule Engine**: Configurable business rules for invoice categorization, tagging, and routing
- **Batch Processing**: Process entire directories with GPU memory management
- **Multiple Export Formats**: JSON, CSV, and Excel with customizable options

## Usage

### Command Line

Process a single invoice:

```bash
python -m invoice_pipeline.main /path/to/invoice.jpg -o ./output
```

Process a directory of invoices:

```bash
python -m invoice_pipeline.main /path/to/invoices/ -o ./results --annotated
```

### Command Line Options

| Option | Description |
|--------|-------------|
| `-o, --output` | Output directory (default: `./output`) |
| `--annotated` | Save images with OCR bounding boxes |
| `--confidence` | Minimum classification confidence (default: 0.5) |
| `--rules` | Path to custom rules JSON file |
| `--cleanup-interval` | GPU memory cleanup interval (default: 50) |

### Programmatic Usage

```python
from invoice_pipeline import InvoicePipeline

pipeline = InvoicePipeline(min_confidence=0.7)

# Process single invoice
result = pipeline.process_single("invoice.jpg", output_dir="./output")

print(f"Invoice: {result.parsed_invoice.invoice_number}")
print(f"Total: {result.parsed_invoice.total_amount}")
print(f"Category: {result.categorized_invoice.category}")

# Process batch
results = pipeline.process_batch("./invoices/", "./output/")
```

## Configuration

### Preprocessing Settings

```python
from invoice_pipeline.config import PreprocessingConfig

config = PreprocessingConfig(
    target_dpi=300,
    convert_to_grayscale=True,
    enable_deskewing=True,
    enable_noise_reduction=True,
    enable_clahe=True
)
```

### Custom Rules

Create a JSON file with custom categorization rules:

```json
{
  "name": "custom_rules",
  "default_category": "general",
  "rules": [
    {
      "name": "high_value_invoice",
      "priority": 100,
      "conditions": {
        "conditions": [
          {"field": "total_amount", "operator": "greater_than", "value": 10000}
        ],
        "logical_operator": "and"
      },
      "actions": [
        {"action_type": "set_priority", "value": "high"},
        {"action_type": "add_tag", "value": "high-value"}
      ]
    }
  ]
}
```

### Product Categories

Add custom product categories:

```python
from invoice_pipeline.classification import ProductClassifier
from invoice_pipeline.config.categories import ProductCategory

classifier = ProductClassifier()
classifier.add_category(ProductCategory(
    name="custom_category",
    display_name="Custom Category",
    keywords=["keyword1", "keyword2"]
))
```


## Output Format

### JSON Output

```json
{
  "invoice_number": "INV-12345",
  "date": "2024-01-15",
  "vendor_name": "Acme Corp",
  "total_amount": 1250.00,
  "line_items": [...],
  "categorization": {
    "category": "office_expenses",
    "priority": "normal",
    "tags": ["recurring-vendor"]
  }
}
```

### Batch Summary

Batch processing generates:
- Individual JSON files per invoice
- `all_invoices.csv` - Combined invoice data
- `all_invoices.xlsx` - Excel workbook with summary sheets
- `batch_summary.json` - Processing statistics

## Supported Categories

Default product categories include:
- Office Supplies
- Electronics
- Furniture
- Software
- Cleaning Supplies
- Breakroom Supplies
- Shipping and Packaging
- Professional Services
- Travel and Entertainment
